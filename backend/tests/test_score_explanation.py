"""Score transparency: the score itself must not change, and the explanations must be honest and data-driven.

A  breakdown adds up            B  earned points match the score        C  the score is unchanged
D  priority order               E  no duplicated gaps                   F  explanations follow the data
G  suggestions never tell users to claim skills they lack
"""

import json
import re
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import ai.analyzer as analyzer
import main
from ai.explain import build_improvements, build_score_factors, impact_label
from ai.schemas import AnalyzeResponse
from ai.scoring import build_inputs, calculate_match_score, round_score, total_points

from .fakes import JOB_DESCRIPTION, PRIMARY, RESUME, ScriptedGemini
from .score_cases import golden_analyses, make_analysis, user_example_analysis
from .test_gemini_resilience import ResilienceTestCase

with open(Path(__file__).parent / "data" / "golden_scores.json") as golden_file:
    GOLDEN = json.load(golden_file)


def skills(*names):
    return [{"skill": name, "evidence": "e"} for name in names]


def missing(*pairs):
    return [{"skill": name, "importance": importance} for name, importance in pairs]


class BreakdownTests(unittest.TestCase):
    def test_a_the_four_components_add_up_to_the_score(self):
        for analysis in [*golden_analyses(), user_example_analysis()]:
            overall, breakdown = calculate_match_score(analysis)
            self.assertEqual(sum(c.max_points for c in breakdown), 100)
            self.assertEqual([c.max_points for c in breakdown], [45, 25, 20, 10])
            for component in breakdown:
                self.assertTrue(0 <= component.earned <= component.max_points)
            # earned points are shown to 1 decimal, so they can differ from the exact total by at most 4 x 0.05
            raw_total = total_points(build_inputs(analysis))
            self.assertLessEqual(abs(sum(c.earned for c in breakdown) - raw_total), 0.2 + 1e-9)
            self.assertLessEqual(abs(sum(c.earned for c in breakdown) - overall), 0.7)

    def test_the_four_keys_are_stable(self):
        _, breakdown = calculate_match_score(user_example_analysis())
        self.assertEqual([c.key for c in breakdown], ["matched_skills", "required_skills_coverage", "ats_keyword_coverage", "relevant_experience"])

    def test_b_earned_points_are_the_points_behind_the_score(self):
        for analysis in golden_analyses():
            overall, breakdown = calculate_match_score(analysis)
            self.assertEqual(overall, round_score(total_points(build_inputs(analysis))))

    def test_b_earned_points_equal_what_the_original_code_showed(self):
        for analysis, golden in zip(golden_analyses(), GOLDEN):
            _, breakdown = calculate_match_score(analysis)
            shown_before = [re.search(r"\(([\d.]+) of", detail).group(1) for detail in golden["details"]]
            self.assertEqual([f"{c.earned:.1f}" for c in breakdown], shown_before)


class ScoreUnchangedTests(unittest.TestCase):
    def test_c_300_analyses_score_exactly_as_the_original_code_did(self):
        for index, (analysis, golden) in enumerate(zip(golden_analyses(), GOLDEN)):
            overall, breakdown = calculate_match_score(analysis)
            self.assertEqual(overall, golden["overall"], f"analysis #{index}")
            self.assertEqual([c.value for c in breakdown], golden["values"], f"analysis #{index}")

    def test_c_the_69_out_of_100_example_still_scores_69(self):
        overall, breakdown = calculate_match_score(user_example_analysis())
        self.assertEqual(overall, 69)
        self.assertEqual([c.value for c in breakdown], [67, 74, 67, 75])
        self.assertEqual([c.earned for c in breakdown], [30.0, 18.5, 13.3, 7.5])

    def test_the_explanation_code_never_changes_the_score(self):
        analysis = user_example_analysis()
        before = calculate_match_score(analysis)
        build_score_factors(analysis), build_improvements(analysis)
        self.assertEqual(calculate_match_score(analysis), before)


class ImprovementTests(unittest.TestCase):
    def test_d_high_priority_comes_first(self):
        analysis = make_analysis(
            matched_skills=skills("Java", "SQL"),
            missing_skills=missing(("Low One", "low"), ("Medium One", "medium"), ("High One", "high"), ("High Two", "high"), ("Medium Two", "medium")),
            keyword_gaps=["Terraform", "Ansible"],
        )
        ranks = {"high": 0, "medium": 1, "low": 2}
        improvements = build_improvements(analysis)
        self.assertEqual([ranks[i.priority] for i in improvements], sorted(ranks[i.priority] for i in improvements))
        self.assertEqual({i.title for i in improvements[:2]}, {"Show evidence of High One", "Show evidence of High Two"})

    def test_d_order_holds_for_every_sample_analysis(self):
        ranks = {"high": 0, "medium": 1, "low": 2}
        for analysis in golden_analyses():
            priorities = [ranks[i.priority] for i in build_improvements(analysis)]
            self.assertEqual(priorities, sorted(priorities))

    def test_e_a_skill_and_its_keywords_become_one_suggestion(self):
        analysis = make_analysis(
            matched_skills=skills("Java"),
            missing_skills=missing(("Software Testing", "high")),
            keyword_gaps=["unit testing", "testing", "Software testing"],
            ats_keywords=["Java"],
        )
        improvements = build_improvements(analysis)
        self.assertEqual(len(improvements), 1)
        self.assertEqual(improvements[0].skills, ["Software Testing"])
        # three different terms, but one topic: they are folded into the skill's suggestion, not listed separately
        self.assertEqual(set(improvements[0].keywords), {"unit testing", "testing", "Software testing"})

    def test_e_the_same_gap_is_never_listed_twice(self):
        for analysis in [*golden_analyses(), user_example_analysis()]:
            improvements = build_improvements(analysis)
            keywords = [k.lower() for item in improvements for k in item.keywords]
            names = [n.lower() for item in improvements for n in item.skills]
            self.assertEqual(len(keywords), len(set(keywords)))
            self.assertEqual(len(names), len(set(names)))

    def test_e_spelling_variants_are_one_gap(self):
        analysis = make_analysis(
            matched_skills=skills("Java"),
            missing_skills=missing(("React", "high"), ("ReactJS", "medium"), ("react.js", "low")),
            keyword_gaps=["Docker", "docker"],
        )
        improvements = build_improvements(analysis)
        self.assertEqual(sum(1 for i in improvements if i.skills), 1)
        self.assertEqual(sum(1 for i in improvements if i.keywords == ["Docker"]), 1)

    def test_estimates_match_the_real_formula_on_an_edited_analysis(self):
        original = user_example_analysis()
        base = total_points(build_inputs(original))
        item = next(i for i in build_improvements(original) if i.skills == ["Software Testing"])

        skill_only = make_analysis(
            matched_skills=[*original.matched_skills, {"skill": "Software Testing", "evidence": "e"}],
            missing_skills=[m for m in original.missing_skills if m.skill != "Software Testing"],
            relevant_experience=original.relevant_experience, ats_keywords=original.ats_keywords, keyword_gaps=original.keyword_gaps,
        )
        skill_and_keyword = skill_only.model_copy(update={
            "ats_keywords": [*original.ats_keywords, "unit testing"], "keyword_gaps": [k for k in original.keyword_gaps if k != "unit testing"],
        })
        self.assertAlmostEqual(item.impact_min, total_points(build_inputs(skill_only)) - base, places=1)
        self.assertAlmostEqual(item.impact_max, total_points(build_inputs(skill_and_keyword)) - base, places=1)
        self.assertLess(item.impact_min, item.impact_max)

    def test_estimates_are_sane(self):
        for analysis in golden_analyses():
            for item in build_improvements(analysis):
                self.assertTrue(0 <= item.impact_min <= item.impact_max <= 100)
                self.assertTrue(item.impact_label.endswith(("pt", "pts")))
        self.assertLessEqual(len(build_improvements(user_example_analysis())), 6)

    def test_impact_labels(self):
        self.assertEqual(impact_label(4.4, 5.2), "+4–5 pts")
        self.assertEqual(impact_label(2.0, 2.0), "+2 pts")
        self.assertEqual(impact_label(0.9, 0.9), "+1 pt")
        self.assertEqual(impact_label(0.3, 0.4), "less than 1 pt")
        self.assertEqual(impact_label(0.2, 2.6), "up to +3 pts")

    def test_g_suggestions_never_tell_users_to_claim_skills_they_lack(self):
        forbidden = re.compile(r"(?i)\badd (it|them|this|these|\w+( \w+)?) to your resume|guarantee|definitely|will (improve|increase|raise)|stuff|just to match(?! the posting)")
        for analysis in [*golden_analyses(), user_example_analysis()]:
            for item in build_improvements(analysis):
                text = f"{item.title} {item.detail} {item.impact_label}"
                self.assertIsNone(forbidden.search(text), text)
                self.assertRegex(item.detail, r"(?i)genuinely|honestly")   # every suggestion is conditional on real experience
                if item.skills:
                    self.assertTrue(item.title.startswith("Show evidence of"), item.title)
                else:
                    self.assertIn("if it accurately describes your work", item.title)
                    self.assertIn("Do not add keywords just to match the posting", item.detail)


class WhyYouScoredTests(unittest.TestCase):
    def test_f_factors_use_the_real_numbers_and_names(self):
        factors = build_score_factors(user_example_analysis())
        text = " ".join(f"{f.title} {f.detail}" for f in factors)
        self.assertIn("10 of 15 skills", text)
        self.assertIn("5 requested skills", text)
        self.assertIn("(2 high importance)", text)
        self.assertIn("Software Testing", text)
        self.assertIn("12 of 18 important job terms", text)
        self.assertIn("6 important job terms are not on your resume", text)
        self.assertIn("3 relevant experience items", text)
        self.assertEqual([f.tone for f in factors], ["positive", "positive", "positive", "negative", "negative"])

    def test_f_factors_change_when_the_analysis_changes(self):
        strong = make_analysis(
            matched_skills=skills("Java", "Python", "C++", "JavaScript"), relevant_experience=["a", "b", "c", "d"],
            ats_keywords=["Java", "Python", "REST API"],
        )
        weak = make_analysis(
            matched_skills=skills("Java"), missing_skills=missing(("Docker", "high"), ("AWS", "high"), ("Kubernetes", "medium")),
            relevant_experience=["a"], ats_keywords=["Java"], keyword_gaps=["Docker", "AWS", "Terraform"],
        )
        strong_factors, weak_factors = build_score_factors(strong), build_score_factors(weak)
        self.assertNotEqual([f.title for f in strong_factors], [f.title for f in weak_factors])
        self.assertTrue(all(f.tone == "positive" for f in strong_factors))                     # nothing negative to report
        self.assertIn("Java, Python, C++ and JavaScript", " ".join(f.detail for f in strong_factors))
        self.assertIn("Strong relevant experience", [f.title for f in strong_factors])
        weak_titles = [f.title for f in weak_factors if f.tone == "negative"]
        self.assertIn("Skill gaps reduced your score", weak_titles)
        self.assertIn("ATS keyword gaps", weak_titles)
        self.assertIn("Limited relevant experience", weak_titles)
        self.assertIn("Docker, AWS and Kubernetes", " ".join(f.detail for f in weak_factors))   # real names, most important first

    def test_f_no_gaps_means_no_gap_factor(self):
        titles = [f.title for f in build_score_factors(make_analysis(matched_skills=skills("Java", "SQL"), ats_keywords=["Java"], relevant_experience=["a", "b"]))]
        self.assertNotIn("Skill gaps reduced your score", titles)
        self.assertNotIn("ATS keyword gaps", titles)

    def test_an_empty_analysis_still_explains_itself(self):
        factors = build_score_factors(make_analysis())
        self.assertEqual([f.title for f in factors], ["No relevant experience identified"])

    def test_factor_counts_are_bounded(self):
        for analysis in golden_analyses():
            factors = build_score_factors(analysis)
            self.assertLessEqual(sum(f.tone == "positive" for f in factors), 3)
            self.assertLessEqual(sum(f.tone == "negative" for f in factors), 3)


class EndpointTests(ResilienceTestCase):
    GEMINI_OUTPUT = {
        "candidate_summary": "Junior developer.", "target_role": "Software Engineer",
        "matched_skills": [{"skill": "Java", "evidence": "Skills: Java"}, {"skill": "React", "evidence": "Built an order tracker with React"}],
        "missing_skills": [
            {"skill": "Software Testing", "importance": "high", "status": "indirect", "evidence": "Built an order tracker"},
            {"skill": "Docker", "importance": "medium", "status": "not_demonstrated", "evidence": None},
        ],
        "relevant_experience": ["Order tracker project"], "resume_strengths": ["a"], "resume_weaknesses": ["b"], "recommendations": ["c"],
        "ats_keywords": ["Java", "React"],
        # generic words Gemini should not have listed; they must never become "important gaps"
        "keyword_gaps": ["unit testing", "Docker", "candidate", "team", "work", "development", "experience", "application", "responsibilities"],
    }

    def post(self, output=None, resume_text=RESUME, job_description=JOB_DESCRIPTION):
        gemini = ScriptedGemini({PRIMARY: [json.dumps(output or self.GEMINI_OUTPUT)] * 2})
        with patch.object(analyzer.genai, "Client", gemini):
            response = TestClient(main.app).post("/api/analyze", json={"resume_text": resume_text, "job_description": job_description})
        return response, gemini

    def test_response_has_the_new_fields_and_still_validates(self):
        response, _ = self.post(job_description=f"{JOB_DESCRIPTION} Software testing and unit testing are required.")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        AnalyzeResponse.model_validate(body)
        for key in ("overall_score", "score_breakdown", "score_factors", "improvements", "matched_skills", "missing_skills", "ats_keywords", "keyword_gaps", "skill_evidence_available"):
            self.assertIn(key, body)
        self.assertTrue(body["skill_evidence_available"])
        self.assertTrue(any(item["status"] == "indirect" and item["evidence"] == "Built an order tracker" for item in body["missing_skills"]))
        self.assertEqual([c["key"] for c in body["score_breakdown"]], ["matched_skills", "required_skills_coverage", "ats_keyword_coverage", "relevant_experience"])
        self.assertTrue(all({"earned", "max_points", "value"} <= set(c) for c in body["score_breakdown"]))

    def test_endpoint_returns_the_same_deduplicated_canonical_ats_concepts_used_by_scoring(self):
        output = {
            **self.GEMINI_OUTPUT,
            "ats_keywords": ["RESTful APIs", "REST APIs", "Docker", "Postgres"],
            "keyword_gaps": ["REST API development", "K8s", "Git"],
        }
        resume = "Worked with REST APIs. PostgreSQL database. Familiar with Docker. Interested in learning Kubernetes. Job requirements included Git."
        job_description = f"{JOB_DESCRIPTION} REST APIs, Docker, Postgres, K8s, and Git are required."
        response, _ = self.post(output, resume_text=resume, job_description=job_description)
        self.assertEqual(response.status_code, 200)
        body = response.json()
        concepts = body["ats_concepts"]
        self.assertEqual([item["display_name"] for item in concepts], ["REST APIs", "Docker", "PostgreSQL", "Kubernetes", "Git"])
        self.assertEqual(body["ats_keywords"], ["REST APIs", "Docker", "PostgreSQL"])
        self.assertEqual(body["keyword_gaps"], ["Kubernetes", "Git"])
        self.assertEqual([item["context"] for item in concepts], ["strong", "exposure", "strong", "non_evidence", "non_evidence"])
        analysis = make_analysis(**{key: body[key] for key in (
            "matched_skills", "missing_skills", "relevant_experience", "ats_keywords", "keyword_gaps",
        )}, ats_concepts=concepts)
        self.assertEqual(body["score_breakdown"][2]["earned"], calculate_match_score(analysis)[1][2].earned)

    def test_the_endpoint_score_equals_the_score_function(self):
        body, _ = self.post()[0].json(), None
        analysis = make_analysis(**{k: body[k] for k in ("matched_skills", "missing_skills", "relevant_experience", "ats_keywords", "keyword_gaps")})
        self.assertEqual(body["overall_score"], calculate_match_score(analysis)[0])

    def test_no_extra_gemini_request_is_made_for_the_explanation(self):
        _, gemini = self.post()
        self.assertEqual(len(gemini.calls), 1)

    def test_generic_words_never_appear_as_gaps_or_suggestions(self):
        body = self.post(job_description=f"{JOB_DESCRIPTION} Software testing and unit testing are required.")[0].json()
        generic = {"candidate", "team", "work", "development", "experience", "application", "responsibilities"}
        self.assertFalse(generic & {k.lower() for k in body["keyword_gaps"]})
        shown = " ".join(f"{i['title']} {i['detail']} {' '.join(i['keywords'])}" for i in body["improvements"]).lower()
        for word in generic:
            self.assertNotRegex(shown, rf"“{word}”")
        from ai.scoring import normalize_term

        self.assertTrue(any(
            i["skills"] == ["Software Testing"]
            and any(normalize_term(keyword) == normalize_term("Unit testing") for keyword in i["keywords"])
            for i in body["improvements"]
        ))

    def test_same_input_gives_identical_explanations(self):
        first, second = self.post()[0].json(), self.post()[0].json()
        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
