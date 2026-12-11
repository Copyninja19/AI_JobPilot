"""Job Intelligence remains a sourced, additive description of the job requirements."""

import unittest
import json
import os
from unittest.mock import patch

import ai.analyzer as analyzer_module
from ai.analyzer import _normalize_job_requirements, analyze_resume
from ai.schemas import AnalyzeResponse, GeminiAnalysis, JobRequirement
from ai.scoring import build_inputs, calculate_match_score
from ai.explain import build_improvements, build_score_factors
from .fakes import API_KEY, FALLBACK, JOB_DESCRIPTION, PRIMARY, RESUME, ScriptedGemini, VALID_ANALYSIS


def analysis(**overrides):
    fields = {
        "candidate_summary": "Summary", "target_role": "Intern", "matched_skills": [],
        "missing_skills": [], "relevant_experience": [], "resume_strengths": [],
        "resume_weaknesses": [], "ats_keywords": [], "keyword_gaps": [], "recommendations": [],
    }
    fields.update(overrides)
    return GeminiAnalysis(**fields)


class JobIntelligenceTests(unittest.TestCase):
    def test_normalizes_skill_aliases_and_deduplicates_grounded_requirements(self):
        raw = analysis(job_requirements=[
            JobRequirement(name="RESTful APIs", kind="skill", tier="preferred", source_text="Experience with RESTful APIs preferred."),
            JobRequirement(name="REST APIs", kind="skill", tier="preferred", source_text="Experience with REST APIs preferred."),
            JobRequirement(name="OOP", kind="skill", tier="core_required", source_text="Knowledge of OOP required."),
            JobRequirement(name="Object-Oriented Programming", kind="skill", tier="core_required", source_text="Object-Oriented Programming required."),
        ])
        result = _normalize_job_requirements(raw, "Experience with RESTful APIs preferred. Experience with REST APIs preferred. Knowledge of OOP required. Object-Oriented Programming required.")
        self.assertEqual(len(result.job_requirements), 2)
        rest, oop = result.job_requirements
        self.assertEqual((rest.name, rest.canonical_skill_keys), ("RESTful APIs", ["restapi"]))
        self.assertEqual(len(rest.source_phrases), 2)
        self.assertEqual((oop.name, oop.canonical_skill_keys), ("OOP", ["oop"]))

    def test_explicit_or_alternatives_stay_one_requirement_group(self):
        raw = analysis(job_requirements=[JobRequirement(
            name="Java or Python", kind="skill", tier="core_required",
            source_text="Proficiency in Java or Python is required.", alternatives=["Java", "Python"],
        )])
        result = _normalize_job_requirements(raw, "Proficiency in Java or Python is required.")
        self.assertEqual(len(result.job_requirements), 1)
        requirement = result.job_requirements[0]
        self.assertEqual(requirement.name, "Java or Python")
        self.assertEqual(requirement.alternatives, ["Java", "Python"])
        self.assertEqual(requirement.canonical_skill_keys, ["java", "python"])

    def test_or_aliases_that_canonicalize_to_one_option_do_not_create_a_fake_group(self):
        raw = analysis(job_requirements=[JobRequirement(
            name="React or React.js", kind="skill", tier="preferred",
            source_text="React or React.js is preferred.", alternatives=["React", "React.js"],
        )])
        result = _normalize_job_requirements(raw, "React or React.js is preferred.")
        requirement = result.job_requirements[0]
        self.assertEqual(requirement.name, "React or React.js")
        self.assertEqual(requirement.canonical_skill_keys, ["react"])
        self.assertEqual(requirement.skill_link_mode, "single")
        self.assertEqual(requirement.alternatives, [])

    def test_simple_or_phrase_is_preserved_even_if_alternatives_array_is_omitted(self):
        raw = analysis(job_requirements=[JobRequirement(
            name="Java or Python", kind="skill", tier="core_required",
            source_text="Proficiency in Java or Python is required.",
        )])
        result = _normalize_job_requirements(raw, "Proficiency in Java or Python is required.")
        self.assertEqual(result.job_requirements[0].alternatives, ["Java", "Python"])
        self.assertEqual(result.job_requirements[0].canonical_skill_keys, ["java", "python"])

    def test_invalid_source_excerpt_is_dropped_and_unclear_tier_is_preserved(self):
        raw = analysis(job_requirements=[
            JobRequirement(name="Docker", kind="skill", tier="core_required", source_text="Docker is mandatory."),
            JobRequirement(name="Team collaboration", kind="responsibility", tier="unclear", source_text="Collaborate with the engineering team."),
        ])
        result = _normalize_job_requirements(raw, "Collaborate with the engineering team.")
        self.assertEqual(len(result.job_requirements), 1)
        self.assertEqual(result.job_requirements[0].tier, "unclear")
        self.assertEqual(result.job_requirements[0].kind, "responsibility")

    def test_non_skill_requirement_types_do_not_become_skills(self):
        raw = analysis(job_requirements=[
            JobRequirement(name="Implement backend features", kind="responsibility", tier="core_required", source_text="Implement backend features."),
            JobRequirement(name="Bachelor's degree", kind="education", tier="core_required", source_text="Bachelor's degree required."),
        ])
        result = _normalize_job_requirements(raw, "Implement backend features. Bachelor's degree required.")
        self.assertEqual([item.canonical_skill_keys for item in result.job_requirements], [[], []])

    def test_and_list_remains_separate_requirements_and_status_links_to_skill_analysis(self):
        raw = analysis(
            matched_skills=[{"skill": "Docker", "evidence": "Used Docker"}],
            missing_skills=[{"skill": "Kubernetes", "importance": "medium"}],
            job_requirements=[
                JobRequirement(name="Docker", kind="skill", tier="core_required", source_text="Docker and Kubernetes are required."),
                JobRequirement(name="Kubernetes", kind="skill", tier="core_required", source_text="Docker and Kubernetes are required."),
            ],
        )
        result = _normalize_job_requirements(raw, "Docker and Kubernetes are required.")
        self.assertEqual([item.name for item in result.job_requirements], ["Docker", "Kubernetes"])
        self.assertEqual([item.skill_status for item in result.job_requirements], ["matched", "missing"])

    def test_composite_and_list_links_each_constituent_and_reports_partial_status(self):
        raw = analysis(
            matched_skills=[{"skill": "DBMS", "evidence": "Used DBMS"}, {"skill": "Data Structures", "evidence": "DS"}],
            missing_skills=[
                {"skill": "SQL", "importance": "high"}, {"skill": "Operating Systems", "importance": "high"},
                {"skill": "Computer Networks", "importance": "high"}, {"skill": "Algorithms", "importance": "high"},
            ],
            job_requirements=[
                JobRequirement(name="DBMS, SQL, operating systems, and computer networks", kind="skill", tier="core_required", source_text="DBMS, SQL, operating systems, and computer networks are required."),
                JobRequirement(name="Data Structures and Algorithms", kind="skill", tier="core_required", source_text="Data Structures and Algorithms are required."),
            ],
        )
        result = _normalize_job_requirements(
            raw,
            "DBMS, SQL, operating systems, and computer networks are required. Data Structures and Algorithms are required.",
        )
        grouped, dsa = result.job_requirements
        self.assertEqual(grouped.name, "DBMS, SQL, operating systems, and computer networks")
        self.assertEqual(grouped.canonical_skill_names, ["DBMS", "SQL", "operating systems", "computer networks"])
        self.assertEqual(grouped.skill_link_mode, "all")
        self.assertEqual(grouped.skill_status, "partial")
        self.assertEqual(dsa.canonical_skill_names, ["Data Structures", "Algorithms"])
        self.assertEqual(dsa.canonical_skill_alias_keys, ["datastructuresandalgorithm"])
        self.assertEqual(dsa.skill_status, "partial")

    def test_sourced_software_testing_practices_links_to_assessed_software_testing(self):
        raw = analysis(
            missing_skills=[{"skill": "Software testing", "importance": "high"}],
            job_requirements=[JobRequirement(
                name="Software testing practices", kind="skill", tier="core_required",
                source_text="Software testing practices are required.",
            )],
        )
        result = _normalize_job_requirements(raw, "Software testing practices are required.")
        requirement = result.job_requirements[0]
        self.assertEqual(requirement.canonical_skill_names, ["Software testing"])
        self.assertEqual(requirement.canonical_skill_keys, ["softwaretesting"])
        self.assertEqual(requirement.skill_status, "missing")

    def test_composite_dsa_matches_canonical_or_both_assessed_constituents(self):
        requirement = JobRequirement(
            name="Data Structures and Algorithms", kind="skill", tier="core_required",
            source_text="Data Structures and Algorithms required.",
        )
        canonical = _normalize_job_requirements(
            analysis(matched_skills=[{"skill": "Data Structures and Algorithms", "evidence": "DSA"}], job_requirements=[requirement]),
            "Data Structures and Algorithms required.",
        )
        constituents = _normalize_job_requirements(
            analysis(matched_skills=[{"skill": "Data Structures", "evidence": "DS"}, {"skill": "Algorithms", "evidence": "Algo"}], job_requirements=[requirement]),
            "Data Structures and Algorithms required.",
        )
        self.assertEqual(canonical.job_requirements[0].skill_status, "matched")
        self.assertEqual(constituents.job_requirements[0].skill_status, "matched")

    def test_programming_language_proficiency_only_links_languages_named_in_the_jd(self):
        requirement = JobRequirement(
            name="Programming language proficiency", kind="skill", tier="core_required",
            source_text="Programming language proficiency is required.",
        )
        raw = analysis(
            matched_skills=[{"skill": "Java", "evidence": "Java"}],
            missing_skills=[{"skill": "Python", "importance": "high"}],
            job_requirements=[requirement],
        )
        no_languages = _normalize_job_requirements(raw, "Programming language proficiency is required.")
        named_raw = raw.model_copy(update={"job_requirements": [requirement.model_copy(update={
            "source_text": "Programming language proficiency is required, including Java and Python."
        })]})
        named_languages = _normalize_job_requirements(named_raw, "Programming language proficiency is required, including Java and Python.")
        self.assertEqual(no_languages.job_requirements[0].canonical_skill_names, [])
        self.assertEqual(named_languages.job_requirements[0].canonical_skill_names, ["Java", "Python"])

    def test_satisfied_or_group_is_one_scored_requirement_not_several_alternatives(self):
        options = ["React", "Node.js", "Spring Boot", "Django"]
        raw = analysis(
            matched_skills=[{"skill": "React", "evidence": "Built with React"}],
            missing_skills=[{"skill": item, "importance": "high"} for item in options[1:]],
            job_requirements=[JobRequirement(
                name="React or Node.js or Spring Boot or Django", kind="skill", tier="core_required",
                source_text="React or Node.js or Spring Boot or Django required.", alternatives=options,
            )],
        )
        normalized = _normalize_job_requirements(raw, "React or Node.js or Spring Boot or Django required.")
        inputs = build_inputs(normalized)
        self.assertEqual(normalized.job_requirements[0].skill_status, "matched")
        self.assertEqual(len(inputs.matched), 1)
        self.assertEqual(inputs.missing_weights, {})
        self.assertEqual(len(build_improvements(normalized)), 0)
        self.assertTrue(all(item.requirement_status == "alternative" for item in normalized.missing_skills))
        # Alternative status changes gap accounting only; capability evidence stays explicitly unshown.
        self.assertTrue(all(item.status == "not_demonstrated" for item in normalized.missing_skills))
        self.assertEqual(inputs.found_keywords, frozenset())
        self.assertEqual(inputs.keyword_gaps, frozenset())

    def test_preferred_react_or_group_is_traceable_without_calling_react_core_required(self):
        options = ["React", "Node.js"]
        jd = "Preferred: React or Node.js."
        raw = analysis(
            matched_skills=[{"skill": "React", "evidence": "Built the storefront UI with React."}],
            missing_skills=[{"skill": "Node.js", "importance": "medium"}],
            job_requirements=[JobRequirement(
                name="React or Node.js", kind="skill", tier="preferred", source_text=jd, alternatives=options,
            )],
        )
        normalized = _normalize_job_requirements(raw, jd)
        inputs = build_inputs(normalized)
        self.assertEqual(normalized.job_requirements[0].tier, "preferred")
        self.assertEqual(normalized.job_requirements[0].skill_status, "matched")
        self.assertEqual([item.skill for item in normalized.matched_skills], ["React"])
        self.assertEqual(normalized.matched_skills[0].evidence, "Built the storefront UI with React.")
        self.assertEqual(normalized.job_requirements[0].source_text, jd)
        self.assertEqual(len(inputs.matched), 1)
        factor_text = " ".join(item.detail for item in build_score_factors(normalized))
        self.assertIn("React or Node.js", factor_text)

    def test_unmatched_or_group_is_one_improvement_and_one_score_gap(self):
        options = ["React", "Node.js", "Spring Boot", "Django"]
        raw = analysis(
            missing_skills=[{"skill": item, "importance": "high"} for item in options],
            job_requirements=[JobRequirement(
                name="React or Node.js or Spring Boot or Django", kind="skill", tier="core_required",
                source_text="React or Node.js or Spring Boot or Django required.", alternatives=options,
            )],
        )
        normalized = _normalize_job_requirements(raw, "React or Node.js or Spring Boot or Django required.")
        inputs = build_inputs(normalized)
        improvements = build_improvements(normalized)
        self.assertEqual(normalized.job_requirements[0].skill_status, "missing")
        self.assertEqual(len(inputs.missing_weights), 1)
        self.assertEqual(len(improvements), 1)
        self.assertEqual(set(improvements[0].skills), set(options))

    def test_independent_requirement_outside_or_group_remains_a_gap(self):
        options = ["React", "Node.js", "Spring Boot", "Django"]
        raw = analysis(
            matched_skills=[{"skill": "React", "evidence": "Built with React"}],
            missing_skills=[{"skill": item, "importance": "high"} for item in options[1:]],
            job_requirements=[
                JobRequirement(name="React or Node.js or Spring Boot or Django", kind="skill", tier="preferred", source_text="React or Node.js or Spring Boot or Django preferred.", alternatives=options),
                JobRequirement(name="Node.js", kind="skill", tier="core_required", source_text="Node.js is also independently required."),
            ],
        )
        normalized = _normalize_job_requirements(raw, "React or Node.js or Spring Boot or Django preferred. Node.js is also independently required.")
        inputs = build_inputs(normalized)
        self.assertEqual(normalized.job_requirements[0].skill_status, "matched")
        self.assertIn("node", inputs.missing_weights)
        self.assertEqual(len(inputs.matched), 1)  # the OR group, not React plus each absent alternative
        self.assertEqual(normalized.missing_skills[0].requirement_status, "required")

    def test_repeated_independent_alternative_requirement_is_scored_once(self):
        options = ["React", "Node.js", "Spring Boot", "Django"]
        raw = analysis(
            matched_skills=[{"skill": "React", "evidence": "Built with React"}],
            missing_skills=[{"skill": item, "importance": "high"} for item in options[1:]],
            job_requirements=[
                JobRequirement(name="React or Node.js or Spring Boot or Django", kind="skill", tier="preferred", source_text="React or Node.js or Spring Boot or Django preferred.", alternatives=options),
                JobRequirement(name="Node.js", kind="skill", tier="core_required", source_text="Node.js is independently required."),
                JobRequirement(name="Node.js", kind="skill", tier="core_required", source_text="Node.js is also mandatory."),
            ],
        )
        normalized = _normalize_job_requirements(
            raw,
            "React or Node.js or Spring Boot or Django preferred. Node.js is independently required. Node.js is also mandatory.",
        )
        inputs = build_inputs(normalized)
        self.assertEqual(len(inputs.matched), 1)
        self.assertEqual(inputs.missing_weights, {"node": 1.0})
        self.assertEqual(len([item for item in normalized.job_requirements if item.canonical_skill_keys == ["node"]]), 1)

    def test_matched_independent_option_is_not_counted_twice_with_its_or_group(self):
        options = ["React", "Node.js"]
        jd = "React or Node.js is preferred. Node.js is also required."
        raw = analysis(
            matched_skills=[
                {"skill": "React", "evidence": "Built with React"},
                {"skill": "Node.js", "evidence": "Built services with Node.js"},
            ],
            job_requirements=[
                JobRequirement(name="React or Node.js", kind="skill", tier="preferred", source_text="React or Node.js is preferred.", alternatives=options),
                JobRequirement(name="Node.js", kind="skill", tier="core_required", source_text="Node.js is also required."),
            ],
        )
        normalized = _normalize_job_requirements(raw, jd)
        inputs = build_inputs(normalized)
        self.assertEqual(inputs.matched, frozenset({"node"}))
        self.assertEqual(len(inputs.matched), 1)

    def test_existing_single_gemini_response_can_include_requirements_through_normalized_api_model(self):
        payload = dict(VALID_ANALYSIS)
        payload["job_requirements"] = [{
            "name": "Docker", "kind": "skill", "tier": "preferred",
            "source_text": "Docker experience is preferred.",
        }]
        gemini = ScriptedGemini({PRIMARY: [json.dumps(payload)]})
        env = {"GEMINI_API_KEY": API_KEY, "GEMINI_MODEL": PRIMARY, "GEMINI_FALLBACK_MODEL": FALLBACK}
        with patch.dict(os.environ, env), patch.object(analyzer_module.genai, "Client", gemini):
            result = analyze_resume(RESUME, f"{JOB_DESCRIPTION} Docker experience is preferred.")
        self.assertEqual(gemini.models_called, [PRIMARY])
        self.assertEqual(result.job_requirements[0].canonical_skill_keys, ["docker"])
        self.assertEqual(result.job_requirements[0].tier, "preferred")
        response = AnalyzeResponse(**result.model_dump(), overall_score=0, score_breakdown=[])
        self.assertEqual(response.job_requirements, result.job_requirements)

    def test_job_intelligence_does_not_change_existing_score(self):
        original = analysis(missing_skills=[{"skill": "Docker", "importance": "high"}], keyword_gaps=["Docker"])
        enriched = original.model_copy(update={"job_requirements": [JobRequirement(
            name="Docker", kind="skill", tier="optional", source_text="Docker is a bonus.", canonical_skill_keys=["docker"]
        )]})
        self.assertEqual(calculate_match_score(original), calculate_match_score(enriched))

    def test_older_saved_analysis_without_job_requirements_remains_compatible(self):
        legacy = analysis()
        self.assertEqual(legacy.job_requirements, [])
        self.assertEqual(build_inputs(legacy).matched, frozenset())
        self.assertEqual(AnalyzeResponse(**legacy.model_dump(), overall_score=0, score_breakdown=[]).job_requirements, [])


if __name__ == "__main__":
    unittest.main()
