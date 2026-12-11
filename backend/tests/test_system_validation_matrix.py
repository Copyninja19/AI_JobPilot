"""Category-driven invariants for normalization and repeated evidence mentions."""

import unittest

from ai.analyzer import _normalize_skill_groups, _rescue_missing_skills, _validate_matched_skill_evidence
from ai.ats import build_ats_concepts, normalize_ats_term
from ai.schemas import GeminiAnalysis
from ai.scoring import TextIndex, canonical_skill_name, normalize_term, split_skill_group


def analysis(**overrides):
    fields = dict(
        candidate_summary="Summary", target_role="Developer", matched_skills=[], missing_skills=[],
        relevant_experience=[], resume_strengths=[], resume_weaknesses=[], ats_keywords=[], keyword_gaps=[],
        recommendations=[],
    )
    fields.update(overrides)
    return GeminiAnalysis(**fields)


class CategoryNormalizationMatrixTests(unittest.TestCase):
    def test_approved_wording_variants_converge_by_category(self):
        # Each row checks spelling, punctuation, abbreviation, or established synonym
        # behavior within a category. Unknown terms are intentionally not aliased.
        equivalent_groups = {
            "languages": (("JavaScript", "Java Script"), ("Go", "Golang")),
            "frameworks": (("React", "React.js"), ("Node.js", "Node JS")),
            "databases": (("PostgreSQL", "Postgres"),),
            "cloud": (("AWS", "Amazon Web Services"),),
            "apis": (("REST APIs", "RESTful APIs"),),
            "testing": (("Unit tests", "Unit testing"), ("Integration tests", "Integration testing")),
            "devops": (("CI/CD", "Continuous Integration and Continuous Deployment"),),
            "fundamentals": (
                ("Data Structures and Algorithms", "Data Structures & Algorithms"),
                ("OOP", "Object-Oriented Programming"),
            ),
        }
        for category, groups in equivalent_groups.items():
            for variants in groups:
                with self.subTest(category=category, variants=variants):
                    self.assertEqual(len({normalize_ats_term(value) for value in variants}), 1)

    def test_related_technologies_and_concepts_remain_distinct(self):
        distinct_pairs = (
            ("Java", "JavaScript"), ("Git", "GitHub"), ("Docker", "Kubernetes"),
            ("MySQL", "PostgreSQL"), ("React", "Angular"), ("REST APIs", "GraphQL"),
            ("Unit testing", "Integration testing"), ("Operating Systems", "Computer Networks"),
        )
        for left, right in distinct_pairs:
            with self.subTest(left=left, right=right):
                self.assertNotEqual(normalize_term(left), normalize_term(right))

    def test_phrase_matching_respects_boundaries_for_short_and_compound_names(self):
        cases = (
            ("JavaScript engineer", "Java", False),
            ("we go to market", "Go", False),
            ("Built a service with Java.", "Java", True),
            ("GitHub profile", "Git", False),
            ("Used Git for version control.", "Git", True),
            ("React Native application", "React", False),
            ("Spring Boot service", "Spring", False),
        )
        for text, concept, expected in cases:
            with self.subTest(text=text, concept=concept):
                self.assertEqual(TextIndex(text).contains(concept), expected)

    def test_independently_demonstrable_categories_split_but_compounds_stay_intact(self):
        groups = (
            ("C++, Java, Python, JavaScript", ["C++", "Java", "Python", "JavaScript"]),
            ("Node.js, Spring Boot, Django", ["Node.js", "Spring Boot", "Django"]),
            ("MySQL, PostgreSQL, MongoDB", ["MySQL", "PostgreSQL", "MongoDB"]),
            ("Docker and Kubernetes", ["Docker", "Kubernetes"]),
            ("Unit tests and Integration testing", ["Unit tests", "Integration testing"]),
            ("Data Structures and Algorithms", ["Data Structures and Algorithms"]),
            ("Operating Systems, Computer Networks", ["Operating Systems", "Computer Networks"]),
            ("REST APIs, CI/CD, Cloud Platforms", ["REST APIs", "CI/CD", "Cloud Platforms"]),
        )
        for source, expected in groups:
            with self.subTest(source=source):
                self.assertEqual(split_skill_group(source), expected)

    def test_skill_and_ats_layers_share_canonical_display_for_protected_concepts(self):
        concepts = ("Unit tests", "Integration testing", "RESTful APIs", "OOP", "Data Structures & Algorithms")
        for phrase in concepts:
            with self.subTest(phrase=phrase):
                skill_name = canonical_skill_name(phrase)
                ats_name = build_ats_concepts([phrase], "")[0].display_name
                self.assertEqual(ats_name, skill_name)


class RepeatedEvidenceContextTests(unittest.TestCase):
    def test_ats_uses_strongest_occurrence_independent_of_order(self):
        for resume in (
            "Familiar with Docker. Used Docker in a deployed project.",
            "Used Docker in a deployed project. Familiar with Docker.",
        ):
            with self.subTest(resume=resume):
                concept = build_ats_concepts(["Docker"], resume)[0]
                self.assertEqual(concept.context, "strong")
                self.assertIn("Used Docker", concept.evidence_excerpt)

    def test_exposure_and_negative_remain_weak_when_no_strong_occurrence_exists(self):
        cases = (
            ("Familiar with Docker. Coursework in Docker.", "exposure"),
            ("Interested in learning Docker. No experience with Docker.", "non_evidence"),
        )
        for resume, expected in cases:
            with self.subTest(resume=resume):
                self.assertEqual(build_ats_concepts(["Docker"], resume)[0].context, expected)

    def test_skill_evidence_validation_uses_later_strong_occurrence(self):
        resume = "Familiar with Docker.\nProjects: Used Docker to deploy a service."
        raw = analysis(matched_skills=[{"skill": "Docker", "evidence": "Familiar with Docker"}])
        checked = _validate_matched_skill_evidence(raw, resume, "Docker experience required.")
        self.assertEqual([item.skill for item in checked.matched_skills], ["Docker"])
        self.assertIn("Used Docker", checked.matched_skills[0].evidence)

    def test_missing_skill_rescue_uses_later_strong_occurrence(self):
        resume = "Interested in learning Kubernetes.\nProject: Deployed the service using Kubernetes."
        raw = analysis(missing_skills=[{"skill": "Kubernetes", "importance": "high"}])
        checked = _rescue_missing_skills(_normalize_skill_groups(raw), resume)
        self.assertEqual([item.skill for item in checked.matched_skills], ["Kubernetes"])
        self.assertEqual(checked.missing_skills, [])


if __name__ == "__main__":
    unittest.main()
