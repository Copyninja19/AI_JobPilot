"""Conservative skill evidence checks and evidence-aware improvement wording."""

import unittest

from ai.analyzer import SYSTEM_INSTRUCTION, _clean_analysis, _normalize_skill_groups, _rescue_missing_skills, _validate_matched_skill_evidence, _validate_missing_skill_evidence
from ai.explain import build_improvements
from ai.schemas import AnalyzeResponse, GeminiAnalysis, MissingSkill
from ai.scoring import calculate_match_score


def make_analysis(*, matched_skills=None, missing_skills=None):
    return GeminiAnalysis(
        candidate_summary="Candidate summary.",
        target_role="Developer",
        matched_skills=matched_skills or [],
        missing_skills=missing_skills or [],
        relevant_experience=[],
        resume_strengths=[],
        resume_weaknesses=[],
        ats_keywords=[],
        keyword_gaps=[],
        recommendations=[],
    )


class EvidenceValidationTests(unittest.TestCase):
    def test_prompt_keeps_related_technologies_distinct(self):
        prompt = " ".join(SYSTEM_INSTRUCTION.split())
        for distinction in (
            "Java is not JavaScript", "MySQL is not MongoDB", "React is not Node.js", "GitHub alone does not prove Git",
            "Docker is not Kubernetes", "REST APIs are not GraphQL", "Spring Boot is not Django",
            "unit testing is not integration testing",
        ):
            with self.subTest(distinction=distinction):
                self.assertIn(distinction, prompt)

    def test_indirect_evidence_requires_an_exact_resume_excerpt(self):
        analysis = make_analysis(missing_skills=[{
            "skill": "REST APIs", "importance": "high", "status": "indirect", "evidence": "Integrated APIs for checkout",
        }])

        result = _validate_missing_skill_evidence(_clean_analysis(analysis), "Project: Integrated APIs for checkout.")

        self.assertEqual(result.missing_skills[0].status, "indirect")
        self.assertEqual(result.missing_skills[0].evidence, "Integrated APIs for checkout")

    def test_invented_or_unverifiable_evidence_is_removed(self):
        analysis = make_analysis(missing_skills=[{
            "skill": "MongoDB", "importance": "high", "status": "indirect", "evidence": "Used MongoDB for storage",
        }])

        result = _validate_missing_skill_evidence(_clean_analysis(analysis), "Database project used PostgreSQL.")

        self.assertEqual(result.missing_skills[0].status, "not_demonstrated")
        self.assertIsNone(result.missing_skills[0].evidence)

    def test_literal_skill_mentions_in_aspirational_or_negative_context_are_not_rescued(self):
        for resume in ("Interested in learning Docker.", "No experience with Docker."):
            with self.subTest(resume=resume):
                result = _rescue_missing_skills(
                    make_analysis(missing_skills=[{"skill": "Docker", "importance": "high"}]), resume
                )
                self.assertEqual(result.matched_skills, [])
                self.assertEqual(result.missing_skills[0].status, "not_demonstrated")
                self.assertIsNone(result.missing_skills[0].evidence)

    def test_exposure_is_indirect_evidence_but_not_a_matched_skill(self):
        result = _rescue_missing_skills(
            make_analysis(missing_skills=[{"skill": "Docker", "importance": "high"}]),
            "Familiar with Docker.",
        )
        self.assertEqual(result.matched_skills, [])
        self.assertEqual(result.missing_skills[0].status, "indirect")
        self.assertEqual(result.missing_skills[0].evidence, "Familiar with Docker.")

    def test_matched_claim_with_exposure_only_evidence_is_demoted(self):
        result = _validate_matched_skill_evidence(
            make_analysis(matched_skills=[{"skill": "Docker", "evidence": "Familiar with Docker"}]),
            "Familiar with Docker.",
            "Docker experience is required.",
        )
        self.assertEqual(result.matched_skills, [])
        self.assertEqual(result.missing_skills[0].status, "indirect")
        self.assertEqual(result.missing_skills[0].evidence, "Familiar with Docker")

    def test_matched_claim_without_resume_support_becomes_a_gap_only_when_job_grounded(self):
        grounded = _validate_matched_skill_evidence(
            make_analysis(matched_skills=[{"skill": "Docker", "evidence": "Used Docker in production"}]),
            "Built a web application.",
            "Docker experience is required.",
        )
        unrelated = _validate_matched_skill_evidence(
            make_analysis(matched_skills=[{"skill": "Docker", "evidence": "Used Docker in production"}]),
            "Built a web application.",
            "Experience with Java is required.",
        )
        self.assertEqual(grounded.matched_skills, [])
        self.assertEqual([(item.skill, item.importance) for item in grounded.missing_skills], [("Docker", "medium")])
        self.assertEqual(unrelated.matched_skills, [])
        self.assertEqual(unrelated.missing_skills, [])

    def test_matched_claim_cannot_reuse_an_unrelated_but_real_resume_excerpt(self):
        result = _validate_matched_skill_evidence(
            make_analysis(matched_skills=[{"skill": "React", "evidence": "Built an order tracker."}]),
            "Built an order tracker.",
            "React experience is required.",
        )
        self.assertEqual(result.matched_skills, [])
        self.assertEqual([(item.skill, item.status) for item in result.missing_skills], [("React", "not_demonstrated")])

    def test_explicit_strong_equivalent_evidence_remains_matched(self):
        result = _validate_matched_skill_evidence(
            make_analysis(matched_skills=[{"skill": "Software testing", "evidence": "Wrote pytest unit tests."}]),
            "Wrote pytest unit tests.",
            "Software testing practices are required.",
        )
        self.assertEqual([item.skill for item in result.matched_skills], ["Software testing"])

    def test_grouped_skill_evidence_is_not_reused_for_another_skill(self):
        analysis = make_analysis(missing_skills=[{
            "skill": "React, Node.js", "importance": "high", "status": "indirect", "evidence": "Built a React interface",
        }])

        result = _clean_analysis(_normalize_skill_groups(analysis))

        self.assertEqual([(item.skill, item.status) for item in result.missing_skills], [
            ("React", "indirect"), ("Node.js", "not_demonstrated"),
        ])
        self.assertIsNone(result.missing_skills[1].evidence)

    def test_shared_suffix_skills_keep_evidence_aligned_with_canonical_names(self):
        analysis = make_analysis(missing_skills=[{
            "skill": "Unit and integration tests", "importance": "high", "status": "indirect",
            "evidence": "Project: wrote unit and integration tests",
        }])
        normalized = _clean_analysis(_normalize_skill_groups(analysis))
        validated = _validate_missing_skill_evidence(normalized, "Project: wrote unit and integration tests")
        self.assertEqual([item.skill for item in validated.missing_skills], ["Unit tests", "Integration tests"])
        self.assertTrue(all(item.status == "indirect" for item in validated.missing_skills))
        self.assertTrue(all(item.evidence == "Project: wrote unit and integration tests" for item in validated.missing_skills))

    def test_not_demonstrated_never_retains_an_evidence_claim(self):
        analysis = make_analysis(missing_skills=[{
            "skill": "Docker", "importance": "medium", "status": "not_demonstrated", "evidence": "Docker project",
        }])

        result = _validate_missing_skill_evidence(_clean_analysis(analysis), "Docker project")

        self.assertEqual(result.missing_skills[0].status, "not_demonstrated")
        self.assertIsNone(result.missing_skills[0].evidence)

    def test_older_skill_records_default_to_no_evidence(self):
        old_missing_skill = MissingSkill(skill="Docker", importance="high")
        self.assertEqual(old_missing_skill.status, "not_demonstrated")
        self.assertIsNone(old_missing_skill.evidence)

    def test_analyze_response_defaults_evidence_availability_for_new_results(self):
        analysis = make_analysis()
        body = AnalyzeResponse(**analysis.model_dump(), overall_score=0, score_breakdown=[])
        self.assertTrue(body.skill_evidence_available)


class EvidenceImprovementTests(unittest.TestCase):
    def test_indirect_evidence_recommends_clarifying_real_experience(self):
        analysis = make_analysis(missing_skills=[{
            "skill": "REST APIs", "importance": "high", "status": "indirect", "evidence": "Integrated APIs for checkout",
        }])

        item = next(i for i in build_improvements(analysis) if i.skills == ["REST APIs"])
        self.assertIn("contains related evidence", item.detail)
        self.assertNotIn("Integrated APIs for checkout", item.detail)
        self.assertIn("If you genuinely have this experience", item.detail)
        self.assertNotIn("Add it only if you genuinely", item.detail)

    def test_no_evidence_recommendation_remains_truthful(self):
        analysis = make_analysis(missing_skills=[{
            "skill": "Docker", "importance": "high", "status": "not_demonstrated", "evidence": None,
        }])

        item = next(i for i in build_improvements(analysis) if i.skills == ["Docker"])
        self.assertIn("no clear evidence was found", item.detail)
        self.assertIn("only if you genuinely have this experience", item.detail)

    def test_evidence_status_does_not_change_the_score(self):
        indirect = make_analysis(missing_skills=[{
            "skill": "MongoDB", "importance": "high", "status": "indirect", "evidence": "Used PostgreSQL for storage",
        }])
        not_demonstrated = make_analysis(missing_skills=[{
            "skill": "MongoDB", "importance": "high", "status": "not_demonstrated", "evidence": None,
        }])

        self.assertEqual(calculate_match_score(indirect), calculate_match_score(not_demonstrated))

    def test_matched_skill_is_demonstrated_and_is_not_suggested_as_missing(self):
        analysis = make_analysis(
            matched_skills=[{"skill": "React", "evidence": "Built the marketplace UI with React"}],
            missing_skills=[{"skill": "Node.js", "importance": "medium", "status": "not_demonstrated"}],
        )

        suggestions = build_improvements(analysis)
        self.assertEqual([skill for item in suggestions for skill in item.skills], ["Node.js"])


if __name__ == "__main__":
    unittest.main()
