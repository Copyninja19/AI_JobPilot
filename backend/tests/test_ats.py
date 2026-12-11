"""Deterministic ATS concept normalization, phrase matching, and context classification."""

import unittest

from ai.analyzer import _reconcile_keywords, _rescue_missing_skills
from ai.ats import build_ats_concepts, normalize_ats_term
from ai.explain import build_improvements, build_score_factors
from ai.schemas import AnalyzeResponse, GeminiAnalysis
from ai.scoring import build_inputs, calculate_match_score


def analysis(**overrides):
    fields = dict(
        candidate_summary="Summary", target_role="Developer", matched_skills=[], missing_skills=[],
        relevant_experience=[], resume_strengths=[], resume_weaknesses=[], ats_keywords=[],
        keyword_gaps=[], recommendations=[],
    )
    fields.update(overrides)
    return GeminiAnalysis(**fields)


class ATSNormalizationTests(unittest.TestCase):
    def test_approved_aliases_share_canonical_keys(self):
        cases = (
            ("REST API", "REST APIs"), ("RESTful API", "REST APIs"),
            ("OOP", "Object-Oriented Programming"), ("Object Oriented Programming", "OOP"),
            ("JS", "JavaScript"), ("TS", "TypeScript"),
            ("Postgres", "PostgreSQL"), ("Mongo", "MongoDB"),
            ("K8s", "Kubernetes"), ("CI/CD", "Continuous Integration and Continuous Deployment"),
            ("EC2", "AWS EC2"), ("RESTful services", "REST API"),
        )
        for alias, canonical in cases:
            with self.subTest(alias=alias):
                self.assertEqual(normalize_ats_term(alias), normalize_ats_term(canonical))

    def test_alias_concepts_are_deduplicated_and_keep_source_phrases(self):
        concepts = build_ats_concepts(
            ["REST API", "REST APIs", "RESTful API", "RESTful APIs", "REST API development"],
            "Experience developing RESTful APIs.",
        )
        self.assertEqual(len(concepts), 1)
        self.assertEqual(concepts[0].display_name, "REST APIs")
        self.assertEqual(concepts[0].normalized_key, normalize_ats_term("REST APIs"))
        self.assertEqual(len(concepts[0].source_phrases), 5)
        self.assertEqual(concepts[0].match_type, "alias")

    def test_exact_and_high_confidence_alias_phrase_matches(self):
        cases = (
            ("Python", "Python", "exact"),
            ("Node.js", "NodeJS", "exact"),
            ("Postgres", "PostgreSQL database", "exact"),
            ("REST APIs", "Experience developing RESTful APIs", "alias"),
            ("OOP", "Object-Oriented Programming", "exact"),
            ("JavaScript", "JS", "alias"),
            ("TypeScript", "TS", "alias"),
            ("Kubernetes", "K8s", "alias"),
            ("CI/CD", "Continuous Integration and Continuous Deployment", "alias"),
            ("AWS EC2", "EC2", "alias"),
            ("MongoDB", "Mongo", "alias"),
        )
        for term, resume, match_type in cases:
            with self.subTest(term=term, resume=resume):
                concept = build_ats_concepts([term], resume)[0]
                self.assertIn(concept.context, {"strong", "exposure"})
                self.assertEqual(concept.match_type, match_type)

    def test_ampersand_and_worded_conjunction_are_equivalent_phrases(self):
        concept = build_ats_concepts(
            ["Data Structures and Algorithms"],
            "Core CS Fundamentals: Data Structures & Algorithms",
        )[0]
        self.assertEqual(concept.context, "strong")
        self.assertEqual(concept.match_type, "alias")
        self.assertEqual(normalize_ats_term("Data Structures & Algorithms"), normalize_ats_term("Data Structures and Algorithms"))

    def test_distinct_technologies_do_not_cross_match(self):
        cases = (
            ("Java", "JavaScript"), ("C", "C++"), ("React", "React Native"),
            ("Node.js", "JavaScript"), ("Docker", "Kubernetes"), ("AWS", "GCP"),
            ("MySQL", "PostgreSQL"), ("Spring", "Spring Boot"),
            ("Django", "Flask"), ("Git", "GitHub"),
        )
        for requirement, resume in cases:
            with self.subTest(requirement=requirement, resume=resume):
                concept = build_ats_concepts([requirement], resume)[0]
                self.assertEqual(concept.context, "absent")

    def test_go_does_not_match_ordinary_lowercase_usage(self):
        concept = build_ats_concepts(["Go"], "We go to market with the product.")[0]
        self.assertEqual(concept.context, "absent")


class ATSContextTests(unittest.TestCase):
    def test_candidate_context_is_strong(self):
        for resume in (
            "Used Docker.", "Built with Docker.", "Deployed using Docker.", "Worked with Docker.",
        ):
            with self.subTest(resume=resume):
                concept = build_ats_concepts(["Docker"], resume)[0]
                self.assertEqual(concept.context, "strong")

    def test_exposure_context_counts_as_terminology_presence(self):
        for resume in ("Familiar with Docker.", "Coursework in Docker.", "Coursework included Docker."):
            with self.subTest(resume=resume):
                concept = build_ats_concepts(["Docker"], resume)[0]
                self.assertEqual(concept.context, "exposure")
                self.assertEqual(concept.match_type, "exact")

    def test_aspirational_negative_and_job_requirement_context_is_not_evidence(self):
        for resume in (
            "Interested in learning Docker.", "No experience with Docker.",
            "Job requirements included Docker.", "Requirements included Docker.",
            "Job requirements:\n- Docker",
        ):
            with self.subTest(resume=resume):
                concept = build_ats_concepts(["Docker"], resume)[0]
                self.assertEqual(concept.context, "non_evidence")

    def test_absent_concept_is_not_evidence(self):
        concept = build_ats_concepts(["Docker"], "Built an API service.")[0]
        self.assertEqual(concept.context, "absent")
        self.assertEqual(concept.match_type, "none")

    def test_repeated_resume_mentions_count_as_one_concept(self):
        once = build_ats_concepts(["Docker"], "Used Docker.")
        repeated = build_ats_concepts(["Docker"], "Used Docker in projects. Docker was used again.")
        self.assertEqual(len(once), 1)
        self.assertEqual(len(repeated), 1)
        first_analysis = _reconcile_keywords(analysis(ats_keywords=["Docker"]), "Used Docker.")
        repeated_analysis = _reconcile_keywords(analysis(ats_keywords=["Docker"]), "Used Docker. Docker. Docker.")
        self.assertEqual(calculate_match_score(first_analysis), calculate_match_score(repeated_analysis))

    def test_strong_and_exposure_each_count_once_under_equal_weight_ats_formula(self):
        strong = _reconcile_keywords(analysis(ats_keywords=["Docker"]), "Used Docker.")
        exposure = _reconcile_keywords(analysis(ats_keywords=["Docker"]), "Familiar with Docker.")
        self.assertEqual(build_inputs(strong).found_keywords, build_inputs(exposure).found_keywords)
        self.assertEqual(calculate_match_score(strong), calculate_match_score(exposure))


class ATSPipelineTests(unittest.TestCase):
    def test_dsa_resume_wording_is_not_a_false_ats_gap_or_improvement(self):
        resume = "Core CS Fundamentals: Data Structures & Algorithms"
        raw = analysis(
            missing_skills=[{"skill": "Data Structures and Algorithms", "importance": "high"}],
            keyword_gaps=["Data Structures and Algorithms"],
        )
        rescued = _rescue_missing_skills(raw, resume)
        normalized = _reconcile_keywords(rescued, resume)

        self.assertEqual([item.skill for item in normalized.matched_skills], ["Data Structures and Algorithms"])
        self.assertEqual(normalized.keyword_gaps, [])
        self.assertEqual(build_inputs(normalized).found_keywords, frozenset({normalize_ats_term("Data Structures and Algorithms")}))
        self.assertFalse(any("Data Structures and Algorithms" in item.title for item in build_improvements(normalized)))

    def test_aws_or_azure_satisfies_one_skill_requirement_but_ats_counts_terms_separately(self):
        from ai.analyzer import _normalize_job_requirements
        from ai.schemas import JobRequirement

        jd = "Required: AWS or Azure."
        resume = "Used AWS to deploy a project."
        raw = analysis(
            matched_skills=[{"skill": "AWS", "evidence": "Used AWS to deploy a project."}],
            job_requirements=[JobRequirement(
                name="AWS or Azure", kind="skill", tier="core_required", source_text=jd,
                alternatives=["AWS", "Azure"],
            )],
            ats_keywords=["AWS", "Azure"],
        )
        requirements = _normalize_job_requirements(raw, jd)
        normalized = _reconcile_keywords(requirements, resume, jd)
        inputs = build_inputs(normalized)

        self.assertEqual(normalized.job_requirements[0].skill_status, "matched")
        self.assertEqual(len(inputs.matched), 1)
        self.assertEqual([item.display_name for item in normalized.ats_concepts], ["AWS", "Azure"])
        self.assertEqual([item.context for item in normalized.ats_concepts], ["strong", "absent"])
        self.assertEqual(inputs.found_keywords, frozenset({"aws"}))
        self.assertEqual(inputs.keyword_gaps, frozenset({"azure"}))

    def test_ats_terms_not_found_in_the_job_description_are_discarded(self):
        raw = analysis(ats_keywords=["Docker", "Kubernetes"], keyword_gaps=["Git"])
        normalized = _reconcile_keywords(raw, "Used Docker.", "Docker experience is required.")
        self.assertEqual([item.display_name for item in normalized.ats_concepts], ["Docker"])
        self.assertEqual(normalized.keyword_gaps, [])

    def test_canonical_concepts_flow_through_score_explanations_improvements_and_api(self):
        raw = analysis(
            ats_keywords=["RESTful APIs", "Postgres", "Docker"],
            keyword_gaps=["REST API development", "Mongo", "K8s"],
        )
        normalized = _reconcile_keywords(raw, "Worked with REST APIs and PostgreSQL. Familiar with Docker.")

        self.assertEqual([item.display_name for item in normalized.ats_concepts], ["REST APIs", "PostgreSQL", "Docker", "MongoDB", "Kubernetes"])
        self.assertEqual(normalized.ats_keywords, ["REST APIs", "PostgreSQL", "Docker"])
        self.assertEqual(normalized.keyword_gaps, ["MongoDB", "Kubernetes"])
        inputs = build_inputs(normalized)
        self.assertEqual(inputs.found_keywords, frozenset({"restapi", "postgresql", "docker"}))
        self.assertEqual(inputs.keyword_gaps, frozenset({"mongodb", normalize_ats_term("Kubernetes")}))

        factors = build_score_factors(normalized)
        factor_text = " ".join(f"{item.title} {item.detail}" for item in factors)
        self.assertIn("REST APIs", factor_text)
        self.assertIn("PostgreSQL", factor_text)
        self.assertIn("MongoDB", factor_text)
        improvements = build_improvements(normalized)
        self.assertIn("MongoDB", " ".join(f"{item.title} {item.detail}" for item in improvements))
        response = AnalyzeResponse(**normalized.model_dump(), overall_score=0, score_breakdown=[])
        self.assertEqual(response.ats_concepts, normalized.ats_concepts)

    def test_reconcile_assigns_weak_and_non_evidence_contexts_to_right_lists(self):
        normalized = _reconcile_keywords(
            analysis(ats_keywords=["Docker", "Kubernetes"], keyword_gaps=["Git"]),
            "Familiar with Docker. Interested in learning Kubernetes.",
        )
        self.assertEqual(normalized.ats_keywords, ["Docker"])
        self.assertEqual(normalized.keyword_gaps, ["Kubernetes", "Git"])
        self.assertEqual([item.context for item in normalized.ats_concepts], ["exposure", "non_evidence", "absent"])

    def test_reconciliation_is_deterministic_and_internal_concepts_are_not_in_gemini_schema(self):
        from ai.analyzer import _generation_config
        from ai.schemas import GeminiOutput

        raw = analysis(ats_keywords=["RESTful APIs", "Postgres"], keyword_gaps=["Docker"])
        first = _reconcile_keywords(raw, "Worked with REST APIs. PostgreSQL database.")
        second = _reconcile_keywords(raw, "Worked with REST APIs. PostgreSQL database.")
        self.assertEqual(first, second)
        self.assertIs(_generation_config(1000).response_schema, GeminiOutput)


if __name__ == "__main__":
    unittest.main()
