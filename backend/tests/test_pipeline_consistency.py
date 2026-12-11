"""Deterministic end-to-end regressions for cross-section analysis consistency."""

import unittest

from ai.analyzer import (
    _clean_analysis,
    _normalize_job_requirements,
    _normalize_skill_groups,
    _reconcile_keywords,
    _rescue_missing_skills,
    _validate_matched_skill_evidence,
    _validate_missing_skill_evidence,
)
from ai.explain import build_improvements
from ai.schemas import GeminiAnalysis, JobRequirement
from ai.scoring import build_inputs


def analysis(**overrides):
    fields = dict(
        candidate_summary="Summary", target_role="Software Engineer Intern", matched_skills=[], missing_skills=[],
        relevant_experience=[], resume_strengths=[], resume_weaknesses=[], ats_keywords=[], keyword_gaps=[],
        recommendations=[], job_requirements=[],
    )
    fields.update(overrides)
    return GeminiAnalysis(**fields)


def run_deterministic_pipeline(raw, resume, job_description):
    result = _normalize_skill_groups(raw)
    result = _validate_matched_skill_evidence(result, resume, job_description)
    result = _rescue_missing_skills(result, resume)
    result = _validate_missing_skill_evidence(_clean_analysis(result), resume)
    result = _normalize_job_requirements(result, job_description)
    return _reconcile_keywords(result, resume, job_description)


class PipelineConsistencyTests(unittest.TestCase):
    def test_explicit_required_preferred_or_and_dsa_wording_stays_consistent(self):
        job_description = (
            "Required: Python or Java. Data Structures and Algorithms are required. "
            "Preferred: AWS or Azure."
        )
        resume = (
            "Projects: Used Python. Core CS Fundamentals: Data Structures & Algorithms. "
            "Familiar with AWS."
        )
        raw = analysis(
            missing_skills=[
                {"skill": "Python", "importance": "high"},
                {"skill": "Java", "importance": "high"},
                {"skill": "Data Structures and Algorithms", "importance": "high"},
                {"skill": "AWS", "importance": "medium"},
                {"skill": "Azure", "importance": "medium"},
            ],
            ats_keywords=["Data Structures and Algorithms", "AWS", "Azure"],
            job_requirements=[
                JobRequirement(name="Python or Java", kind="skill", tier="core_required", source_text="Required: Python or Java.", alternatives=["Python", "Java"]),
                JobRequirement(name="Data Structures and Algorithms", kind="skill", tier="core_required", source_text="Data Structures and Algorithms are required."),
                JobRequirement(name="AWS or Azure", kind="skill", tier="preferred", source_text="Preferred: AWS or Azure.", alternatives=["AWS", "Azure"]),
            ],
        )

        result = run_deterministic_pipeline(raw, resume, job_description)
        inputs = build_inputs(result)
        improvements = build_improvements(result)
        requirements = {item.name: item for item in result.job_requirements}
        concepts = {item.display_name: item for item in result.ats_concepts}

        self.assertEqual(requirements["Python or Java"].skill_status, "matched")
        self.assertEqual(requirements["Data Structures and Algorithms"].skill_status, "matched")
        self.assertEqual(requirements["AWS or Azure"].tier, "preferred")
        self.assertEqual(requirements["AWS or Azure"].skill_status, "missing")
        self.assertEqual(concepts["Data Structures and Algorithms"].context, "strong")
        self.assertEqual(concepts["AWS"].context, "exposure")
        self.assertEqual(concepts["Azure"].context, "absent")
        self.assertNotIn("Data Structures and Algorithms", [skill.skill for skill in result.missing_skills])
        self.assertEqual(len(inputs.matched), 2)  # one Python-or-Java group plus DSA
        self.assertEqual(len(inputs.missing_weights), 1)  # one AWS-or-Azure group
        self.assertFalse(any("Data Structures and Algorithms" in item.title for item in improvements))
        self.assertTrue(any("AWS or Azure" in item.title for item in improvements))

    def test_mixed_format_jd_keeps_aspiration_out_of_matched_skills_and_keeps_independent_gap(self):
        job_description = "The team uses React or Node.js. Node.js is also required for backend services. SQL experience is a plus."
        resume = "Interested in learning React. No experience with Docker. Familiar with SQL."
        raw = analysis(
            missing_skills=[
                {"skill": "React", "importance": "medium"},
                {"skill": "Node.js", "importance": "high"},
                {"skill": "SQL", "importance": "low"},
                {"skill": "Docker", "importance": "medium"},
            ],
            ats_keywords=["React", "Node.js", "SQL", "Docker"],
            job_requirements=[
                JobRequirement(name="React or Node.js", kind="skill", tier="unclear", source_text="The team uses React or Node.js.", alternatives=["React", "Node.js"]),
                JobRequirement(name="Node.js", kind="skill", tier="core_required", source_text="Node.js is also required for backend services."),
                JobRequirement(name="SQL", kind="skill", tier="preferred", source_text="SQL experience is a plus."),
            ],
        )

        result = run_deterministic_pipeline(raw, resume, job_description)
        inputs = build_inputs(result)
        status = {item.skill: item.status for item in result.missing_skills}
        requirements = {item.name: item for item in result.job_requirements}
        concepts = {item.display_name: item.context for item in result.ats_concepts}

        self.assertEqual(result.matched_skills, [])
        self.assertEqual(status["React"], "not_demonstrated")
        self.assertEqual(status["Node.js"], "not_demonstrated")
        self.assertEqual(status["SQL"], "indirect")
        self.assertNotIn("Docker", status)  # not stated by the JD, so it cannot be a score gap
        self.assertEqual(concepts["React"], "non_evidence")
        self.assertEqual(concepts["SQL"], "exposure")
        self.assertNotIn("Docker", concepts)
        self.assertEqual(requirements["React or Node.js"].skill_status, "missing")
        self.assertEqual(requirements["Node.js"].skill_status, "missing")
        self.assertIn("node", inputs.missing_weights)
        self.assertEqual(len(inputs.missing_weights), 3)  # OR group, independent Node.js, and preferred SQL
        self.assertTrue(any(item.skills == ["Node.js"] for item in build_improvements(result)))


if __name__ == "__main__":
    unittest.main()
