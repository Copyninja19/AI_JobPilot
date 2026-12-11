"""The deterministic match score. These pin the formula so a change to it cannot go unnoticed.

Weights: matched skills 45, required-skills coverage 25, ATS keyword coverage 20, relevant experience 10.
"""

import unittest

from ai.schemas import GeminiAnalysis
from ai.scoring import TextIndex, build_inputs, calculate_match_score, normalize_term, split_skill_group
from ai.explain import build_improvements, build_score_factors
from ai.analyzer import _clean_analysis, _normalize_skill_groups, _rescue_missing_skills


def make_analysis(**overrides):
    fields = dict(candidate_summary="s", target_role="r", matched_skills=[], missing_skills=[], relevant_experience=[],
                  resume_strengths=[], resume_weaknesses=[], ats_keywords=[], keyword_gaps=[], recommendations=[])
    fields.update(overrides)
    return GeminiAnalysis(**fields)


def matched(*names):
    return [{"skill": name, "evidence": "evidence"} for name in names]


def missing(*pairs):
    return [{"skill": name, "importance": importance} for name, importance in pairs]


class NormalizationTests(unittest.TestCase):
    def test_variants_compare_equal(self):
        self.assertEqual(normalize_term("Node.js"), normalize_term("nodejs"))
        self.assertEqual(normalize_term("node js"), normalize_term("Node.js"))
        self.assertEqual(normalize_term("K8s"), normalize_term("Kubernetes"))
        self.assertEqual(normalize_term("REST APIs"), normalize_term("REST API"))
        self.assertEqual(normalize_term("Unit tests"), normalize_term("Unit testing"))
        self.assertEqual(normalize_term("Integration tests"), normalize_term("Integration testing"))
        self.assertEqual(normalize_term("Amazon Web Services"), normalize_term("AWS"))

    def test_independent_skills_split_from_grouped_requirements(self):
        cases = {
            "C++, Java, Python, or JavaScript": ["C++", "Java", "Python", "JavaScript"],
            "Node.js, Spring Boot, Django": ["Node.js", "Spring Boot", "Django"],
            "Docker, Kubernetes": ["Docker", "Kubernetes"],
            "MySQL, PostgreSQL, MongoDB": ["MySQL", "PostgreSQL", "MongoDB"],
            "React, Angular, Vue": ["React", "Angular", "Vue"],
            "Cloud platforms, Docker, CI/CD": ["Cloud platforms", "Docker", "CI/CD"],
            "MongoDB, PostgreSQL, MySQL": ["MongoDB", "PostgreSQL", "MySQL"],
        }
        for grouped, expected in cases.items():
            with self.subTest(grouped=grouped):
                self.assertEqual(split_skill_group(grouped), expected)

    def test_analysis_cleanup_splits_matched_and_missing_output(self):
        analysis = make_analysis(
            matched_skills=matched("C++, Java, Python, or JavaScript"),
            missing_skills=missing(("Cloud platforms, Docker, CI/CD", "high")),
        )
        cleaned = _clean_analysis(_normalize_skill_groups(analysis))
        self.assertEqual([item.skill for item in cleaned.matched_skills], ["C++", "Java", "Python", "JavaScript"])
        self.assertEqual([item.skill for item in cleaned.missing_skills], ["Cloud platforms", "Docker", "CI/CD"])

    def test_established_technical_phrases_are_protected_during_splitting(self):
        cases = {
            "Unit tests": ["Unit tests"],
            "Software testing and unit tests": ["Software testing and unit tests"],
            "Unit testing": ["Unit testing"],
            "Integration tests": ["Integration tests"],
            "Integration testing": ["Integration testing"],
            "Data Structures": ["Data Structures"],
            "Algorithms": ["Algorithms"],
            "Data Structures and Algorithms": ["Data Structures and Algorithms"],
            "Object-Oriented Programming": ["Object-Oriented Programming"],
            "OOP": ["OOP"],
            "REST APIs": ["REST APIs"],
            "RESTful APIs": ["RESTful APIs"],
            "Operating Systems": ["Operating Systems"],
            "Computer Networks": ["Computer Networks"],
            "Code Reviews": ["Code Reviews"],
            "CI/CD": ["CI/CD"],
            "Cloud Platforms": ["Cloud Platforms"],
            "DSA": ["DSA"],
            "Backend Development": ["Backend Development"],
            "Software Testing": ["Software Testing"],
        }
        for phrase, expected in cases.items():
            with self.subTest(phrase=phrase):
                self.assertEqual(split_skill_group(phrase), expected)

    def test_protected_phrases_still_split_from_other_list_items(self):
        self.assertEqual(split_skill_group("Unit tests and Integration tests"), ["Unit tests", "Integration tests"])
        self.assertEqual(split_skill_group("Data Structures, Algorithms"), ["Data Structures", "Algorithms"])
        cleaned = _clean_analysis(_normalize_skill_groups(make_analysis(missing_skills=missing(("Unit tests", "high")))))
        self.assertEqual([item.skill for item in cleaned.missing_skills], ["Unit tests"])
        self.assertNotIn("Unit", [item.skill for item in cleaned.missing_skills])

    def test_shared_testing_suffix_expands_to_two_complete_concepts(self):
        cases = {
            "Unit and integration tests": ["Unit tests", "Integration tests"],
            "Unit and integration testing": ["Unit tests", "Integration tests"],
            "Unit, integration tests": ["Unit tests", "Integration tests"],
            "  UNIT ,  Integration TESTING  ": ["Unit tests", "Integration tests"],
        }
        for grouped, expected in cases.items():
            with self.subTest(grouped=grouped):
                raw = make_analysis(missing_skills=missing((grouped, "high")))
                normalized = _clean_analysis(_normalize_skill_groups(raw))
                names = [item.skill for item in normalized.missing_skills]
                self.assertEqual(names, expected)
                self.assertNotIn("Unit", names)
                self.assertNotIn("Integration", names)

    def test_alias_groups_have_one_stable_display_name_and_matching_key(self):
        raw = make_analysis(missing_skills=missing(
            ("RESTful APIs, REST APIs", "high"), ("OOP and Object-Oriented Programming", "medium"),
            ("DSA", "low"),
        ))
        normalized = _clean_analysis(_normalize_skill_groups(raw))
        self.assertEqual([item.skill for item in normalized.missing_skills], [
            "REST APIs", "Object-Oriented Programming", "Data Structures and Algorithms",
        ])

    def test_scoring_and_explanations_consume_the_analyzer_skill_list_without_resplitting(self):
        from ai.scoring import normalize_term

        raw = make_analysis(missing_skills=missing(("Unit and integration tests, Node.js", "high")))
        canonical = _clean_analysis(_normalize_skill_groups(raw))
        canonical = _clean_analysis(_rescue_missing_skills(canonical, "No relevant testing experience."))
        names = [item.skill for item in canonical.missing_skills]
        self.assertEqual(names, ["Unit tests", "Integration tests", "Node.js"])

        inputs = build_inputs(canonical)
        self.assertEqual(inputs.missing_weights, {
            normalize_term(name): 1.0 for name in names
        })
        self.assertEqual({skill for item in build_improvements(canonical) for skill in item.skills}, set(names))
        factor_text = " ".join(f"{item.title} {item.detail}" for item in build_score_factors(canonical))
        for name in names:
            self.assertIn(name, factor_text)
        self.assertNotIn("Unit, integration tests", factor_text)

    def test_semantic_aliases_and_distinct_technologies(self):
        self.assertEqual(normalize_term("REST APIs"), normalize_term("RESTful APIs"))
        self.assertEqual(normalize_term("OOP"), normalize_term("Object-Oriented Programming"))
        self.assertEqual(normalize_term("DSA"), normalize_term("Data Structures and Algorithms"))
        for left, right in (("Git", "GitHub"), ("Docker", "Kubernetes"), ("AWS", "Azure"),
                            ("Java", "JavaScript"), ("MySQL", "PostgreSQL"), ("React", "React Native")):
            with self.subTest(left=left, right=right):
                self.assertNotEqual(normalize_term(left), normalize_term(right))
        for left, right in (("React", "Node.js"), ("REST APIs", "GraphQL"),
                            ("Spring Boot", "Django"), ("Unit testing", "Integration testing")):
            with self.subTest(left=left, right=right):
                self.assertNotEqual(normalize_term(left), normalize_term(right))

    def test_java_does_not_match_javascript_and_go_is_case_sensitive(self):
        self.assertFalse(TextIndex("JavaScript").contains("Java"))
        self.assertFalse(TextIndex("we go to market").contains("Go"))

    def test_shared_suffix_testing_phrases_are_searchable_as_complete_concepts(self):
        index = TextIndex("Projects: wrote unit and integration tests.")
        self.assertTrue(index.contains("Unit tests"))
        self.assertTrue(index.contains("Integration testing"))

    def test_related_technologies_do_not_count_as_literal_evidence(self):
        for text, skill in (("GitHub profile", "Git"), ("MySQL database", "MongoDB"),
                            ("React interface", "Node.js"), ("GraphQL endpoint", "REST APIs"),
                            ("Spring Boot service", "Django")):
            with self.subTest(text=text, skill=skill):
                self.assertFalse(TextIndex(text).contains(skill))

    def test_score_and_improvement_impact_count_individual_skills(self):
        analysis = _clean_analysis(_normalize_skill_groups(make_analysis(missing_skills=missing(("Node.js, Spring Boot, Django", "high")))))
        inputs = build_inputs(analysis)
        self.assertEqual(len(inputs.missing_weights), 3)
        self.assertEqual(calculate_match_score(analysis), calculate_match_score(analysis))
        improvements = build_improvements(analysis)
        self.assertEqual({skill for item in improvements for skill in item.skills}, {"Node.js", "Spring Boot", "Django"})
        factors = build_score_factors(analysis)
        self.assertTrue(any("3 requested skills" in item.detail for item in factors))

    def test_different_languages_stay_different(self):
        self.assertNotEqual(normalize_term("C++"), normalize_term("C"))
        self.assertNotEqual(normalize_term("C#"), normalize_term("C"))

    def test_text_index_is_case_insensitive_and_understands_variants(self):
        index = TextIndex("Built REST API services with ReactJS and Node.js. Used CI/CD and DOCKER.")
        for term in ("react", "REST APIs", "node js", "CI/CD", "docker"):
            self.assertTrue(index.contains(term), term)
        self.assertFalse(index.contains("Kubernetes"))

    def test_ordinary_words_do_not_count_as_one_letter_languages(self):
        index = TextIndex("we go to market, c is fine")
        self.assertFalse(index.contains("Go"))
        self.assertFalse(index.contains("C"))


class ScoreTests(unittest.TestCase):
    def score(self, **overrides):
        return calculate_match_score(make_analysis(**overrides))

    def test_empty_analysis_scores_zero(self):
        self.assertEqual(self.score()[0], 0)

    def test_complete_analysis_scores_100(self):
        overall, _ = self.score(matched_skills=matched("a", "b", "c"), relevant_experience=list("wxyz"), ats_keywords=["k1", "k2"])
        self.assertEqual(overall, 100)

    def test_nothing_covered_scores_zero(self):
        overall, _ = self.score(missing_skills=missing(("a", "high"), ("b", "high")), keyword_gaps=["k1"])
        self.assertEqual(overall, 0)

    def test_formula_matches_a_hand_calculation(self):
        # skills: 4 matched / 7 total * 45 = 25.714
        # gaps:   weighted missing = 1 + 1 + 0.6 = 2.6; severity = 2.6 / (4 + 2.6) = 0.394; 25 * 0.606 = 15.152
        # ATS:    3 found / (3 + 2) * 20 = 12
        # experience: 3 / 4 * 10 = 7.5          total 60.37 -> 60
        analysis = make_analysis(
            matched_skills=matched("Java", "React", "SQL", "Git"),
            missing_skills=missing(("Docker", "high"), ("AWS", "high"), ("Spring Boot", "medium")),
            relevant_experience=["a", "b", "c"],
            ats_keywords=["REST API", "Java", "Agile"],
            keyword_gaps=["Docker", "CI/CD"],
        )
        overall, breakdown = calculate_match_score(analysis)
        self.assertEqual(overall, 60)
        self.assertEqual([component.value for component in breakdown], [57, 61, 60, 75])

    def test_the_same_analysis_always_gives_the_same_score(self):
        analysis = make_analysis(matched_skills=matched("a", "b"), missing_skills=missing(("c", "medium")), ats_keywords=["k"])
        self.assertEqual(calculate_match_score(analysis), calculate_match_score(analysis))

    def test_importance_changes_the_score(self):
        high = self.score(matched_skills=matched("a"), missing_skills=missing(("b", "high")))[0]
        low = self.score(matched_skills=matched("a"), missing_skills=missing(("b", "low")))[0]
        self.assertLess(high, low)

    def test_duplicates_and_matched_missing_overlap_count_once(self):
        overall, _ = self.score(matched_skills=matched("React", "react.js", "ReactJS"), missing_skills=missing(("React", "high")))
        self.assertEqual(overall, 70)  # 1 matched skill, nothing missing: 45 + 25

    def test_keyword_listed_as_found_and_as_gap_counts_as_a_gap(self):
        _, breakdown = self.score(ats_keywords=["Docker"], keyword_gaps=["docker"])
        self.assertEqual(breakdown[2].value, 0)

    def test_score_is_always_a_whole_number_from_0_to_100(self):
        for count in range(0, 30, 3):
            overall, breakdown = self.score(
                matched_skills=matched(*[f"m{i}" for i in range(count)]),
                missing_skills=missing(*[(f"x{i}", "high") for i in range(count // 2)]),
                relevant_experience=["e"] * count,
                ats_keywords=[f"k{i}" for i in range(count)],
            )
            self.assertIsInstance(overall, int)
            self.assertTrue(0 <= overall <= 100)
            self.assertTrue(all(0 <= component.value <= 100 for component in breakdown))

    def test_breakdown_has_the_four_components_with_the_clear_wording(self):
        _, breakdown = self.score(matched_skills=matched("a"))
        self.assertEqual([c.label for c in breakdown], ["Skills matched", "Required-skills coverage", "ATS keyword coverage", "Relevant experience"])
        self.assertIn("Measures how well your resume covers the job's required skills. Higher is better.", breakdown[1].detail)


if __name__ == "__main__":
    unittest.main()
