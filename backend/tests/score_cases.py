"""Deterministic sample analyses used to prove the score never changes.

`random_analysis` builds the same 300 analyses every run (fixed seed). tests/data/golden_scores.json holds the
scores the ORIGINAL scoring code produced for them, recorded before the explanation feature was added.
"""

import random

from ai.schemas import GeminiAnalysis

IMPORTANCES = ("high", "medium", "low")


def make_analysis(**overrides) -> GeminiAnalysis:
    fields = dict(candidate_summary="s", target_role="r", matched_skills=[], missing_skills=[], relevant_experience=[],
                  resume_strengths=[], resume_weaknesses=[], ats_keywords=[], keyword_gaps=[], recommendations=[])
    fields.update(overrides)
    return GeminiAnalysis(**fields)


def random_analysis(rng: random.Random) -> GeminiAnalysis:
    names = [f"Skill{i}" for i in range(40)]
    rng.shuffle(names)
    matched_count, missing_count = rng.randint(0, 12), rng.randint(0, 10)
    keywords = [f"Term{i}" for i in range(40)]
    rng.shuffle(keywords)
    found_count, gap_count = rng.randint(0, 12), rng.randint(0, 10)
    return make_analysis(
        matched_skills=[{"skill": n, "evidence": "e"} for n in names[:matched_count]],
        missing_skills=[{"skill": n, "importance": rng.choice(IMPORTANCES)} for n in names[matched_count : matched_count + missing_count]],
        relevant_experience=["item"] * rng.randint(0, 6),
        ats_keywords=keywords[:found_count],
        keyword_gaps=keywords[found_count : found_count + gap_count],
    )


def golden_analyses(count: int = 300) -> list[GeminiAnalysis]:
    rng = random.Random(2026)
    return [random_analysis(rng) for _ in range(count)]


def user_example_analysis() -> GeminiAnalysis:
    """The 69/100 example: skills 67%, required-skills coverage 74%, ATS 67%, experience 75%."""
    return make_analysis(
        matched_skills=[{"skill": f"Matched{i}", "evidence": "e"} for i in range(10)],
        missing_skills=[{"skill": "Software Testing", "importance": "high"}, {"skill": "Cloud Deployment", "importance": "high"},
                        {"skill": "Agile Methodologies", "importance": "medium"}, {"skill": "DevOps Practices", "importance": "medium"},
                        {"skill": "Code Reviews", "importance": "low"}],
        relevant_experience=["Project A", "Project B", "Internship"],
        ats_keywords=[f"Found{i}" for i in range(12)],
        keyword_gaps=["unit testing", "Jira", "Scrum", "CI/CD", "Docker", "Kubernetes"],
    )
