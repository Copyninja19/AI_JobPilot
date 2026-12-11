"""Explains the score and suggests improvements. Deterministic: no AI and no extra Gemini request.

Everything here is derived from the analysis Gemini already returned, using the same formula as scoring.py.

WHY YOU SCORED THIS WAY
    Each of the four score components is turned into a short positive or negative factor, written from the
    real counts and names in the analysis. The factors that earned or cost the most points come first.

HOW TO IMPROVE YOUR SCORE
    1. Missing skills and keyword gaps are grouped, so one topic is one suggestion (a missing "Software Testing"
       skill and a "unit testing" keyword gap become a single item, not two).
    2. Each suggestion gets an estimated effect on the score. It is found by re-running the scoring formula on a
       hypothetical resume in which that skill or keyword is present.
    3. Suggestions are ordered by priority (high, medium, low), then by estimated effect.

ABOUT THE ESTIMATES
    They are estimates, not promises. They assume the change is genuinely true for the candidate and that the
    analysis would recognise it. Whether a skill counts is a judgement made by Gemini on the edited resume, so the
    skill part of an estimate can differ. A keyword is checked literally, so a keyword part is reliable only if the
    exact term appears on the resume. Estimates are made one at a time against the current score, so they do not
    add up exactly. Suggestions only ever say to add something if the candidate genuinely has the experience.
"""

import re

from .schemas import GeminiAnalysis, Improvement, ScoreFactor
from .scoring import (
    EXPERIENCE_FULL_CREDIT_ITEMS,
    IMPORTANCE_WEIGHT,
    WEIGHT_ATS,
    WEIGHT_EXPERIENCE,
    WEIGHT_MATCHED,
    WEIGHT_MISSING_IMPACT,
    ScoreInputs,
    build_inputs,
    ats_display_lists,
    compute_points,
    normalize_term,
    total_points,
    with_keywords_found,
    with_skill_demonstrated,
)

MAX_POSITIVE_FACTORS = 3
MAX_NEGATIVE_FACTORS = 3
MAX_IMPROVEMENTS = 6
MAX_NAMES_SHOWN = 4
KEYWORD_ONLY_MEDIUM_PRIORITY_POINTS = 1.0  # a lone keyword worth at least this much is "medium", otherwise "low"

_PRIORITY_ORDER = {"high": 0, "medium": 1, "low": 2}
_IMPORTANCE_BY_WEIGHT = {weight: name for name, weight in IMPORTANCE_WEIGHT.items()}


# --- small text helpers ---


def _plural(count: int, singular: str, plural: str | None = None) -> str:
    return singular if count == 1 else (plural or singular + "s")


def _join(names: list[str], limit: int = MAX_NAMES_SHOWN) -> str:
    """'Java, React and SQL' / 'Java, React, SQL, Git and 3 more'."""
    shown, extra = names[:limit], len(names) - limit
    if extra > 0:
        return ", ".join(shown) + f" and {extra} more"
    return shown[0] if len(shown) == 1 else ", ".join(shown[:-1]) + " and " + shown[-1]


def _half_up(value: float) -> int:
    return int(value + 0.5)


# --- ordered, de-duplicated names taken from the analysis ---


def _unique_in_order(names: list[str], allowed_keys=None) -> list[str]:
    seen, result = set(), []
    for name in names:
        key = normalize_term(name)
        if key and key not in seen and (allowed_keys is None or key in allowed_keys):
            seen.add(key)
            result.append(name.strip())
    return result


def _missing_skills(analysis: GeminiAnalysis, inputs: ScoreInputs) -> list[tuple[str, str]]:
    """(name, importance) for every skill that really counts as missing, most important first."""
    strongest: dict[str, tuple[str, str]] = {}
    for item in analysis.missing_skills:
        name = item.skill
        key = normalize_term(name)
        if key in inputs.missing_weights:
            current = strongest.get(key)
            if current is None or _PRIORITY_ORDER[item.importance] < _PRIORITY_ORDER[current[1]]:
                strongest[key] = (current[0] if current else name.strip(), item.importance)
    return sorted(strongest.values(), key=lambda pair: _PRIORITY_ORDER[pair[1]])  # stable: keeps Gemini's order


# =============================== Why you scored this way ===============================


def build_score_factors(analysis: GeminiAnalysis) -> list[ScoreFactor]:
    inputs = build_inputs(analysis)
    points = compute_points(inputs)

    matched_names = _unique_in_order([s.skill for s in analysis.matched_skills], inputs.matched)
    matched_names.extend(
        group.name for group in inputs.alternative_requirements if group.matched and group.name not in matched_names
    )
    missing = _missing_skills(analysis, inputs)
    missing.extend(
        (group.name, group.importance)
        for group in inputs.alternative_requirements
        if not group.matched
    )
    ats_names, gap_names_raw = ats_display_lists(analysis)
    found_names = _unique_in_order(ats_names, inputs.found_keywords)
    gap_names = _unique_in_order(gap_names_raw, inputs.keyword_gaps)

    matched_count, missing_count = len(inputs.matched), len(inputs.missing_weights)
    total_skills = matched_count + missing_count
    keyword_total = len(found_names) + len(gap_names)
    experience = inputs.experience_items

    candidates: list[tuple[float, ScoreFactor]] = []  # (how many points this factor is about, factor)

    # Skills
    if matched_count:
        ratio = matched_count / total_skills
        title = "Strong match on the job's skills" if ratio >= 0.75 else "Good match on the job's skills" if ratio >= 0.5 else "Some of the job's skills match"
        detail = (f"{matched_count} of {total_skills} skills the job asks for {_plural(matched_count, 'is', 'are')} demonstrated, including {_join(matched_names)}. "
                  f"Skill alignment contributed {points[0]:.1f} of {WEIGHT_MATCHED} points, and required-skills coverage contributed {points[1]:.1f} of {WEIGHT_MISSING_IMPACT} points.")
        candidates.append((points[0], ScoreFactor(tone="positive", title=title, detail=detail)))
    if missing_count:
        high = sum(1 for _, importance in missing if importance == "high")
        lost = WEIGHT_MATCHED + WEIGHT_MISSING_IMPACT - points[0] - points[1]
        importance_note = f" ({high} high importance)" if high else ""
        detail = (
            f"{missing_count} requested {_plural(missing_count, 'skill')} {_plural(missing_count, 'is', 'are')} not clearly demonstrated"
            f"{importance_note}: {_join([name for name, _ in missing])}. "
            f"Skill alignment contributed {points[0]:.1f} of {WEIGHT_MATCHED} points, and required-skills coverage contributed {points[1]:.1f} of {WEIGHT_MISSING_IMPACT} points (gaps cost about {lost:.0f} points)."
        )
        candidates.append((lost, ScoreFactor(tone="negative", title="Skill gaps reduced your score", detail=detail)))

    # ATS keywords
    if found_names and len(found_names) / keyword_total >= 0.5:
        title = "Good keyword coverage" if len(found_names) / keyword_total >= 0.7 else "Some keyword coverage"
        detail = f"{len(found_names)} of {keyword_total} important job terms appear on your resume, such as {_join(found_names)}. ATS keyword coverage contributed {points[2]:.1f} of {WEIGHT_ATS} points."
        candidates.append((points[2], ScoreFactor(tone="positive", title=title, detail=detail)))
    if gap_names:
        lost = WEIGHT_ATS - points[2]
        detail = (
            f"{len(gap_names)} important job {_plural(len(gap_names), 'term')} {_plural(len(gap_names), 'is', 'are')} not on your resume: "
            f"{_join(gap_names)}. ATS keyword coverage contributed {points[2]:.1f} of {WEIGHT_ATS} points (gaps cost about {lost:.1f} points)."
        )
        candidates.append((lost, ScoreFactor(tone="negative", title="ATS keyword gaps", detail=detail)))

    # Experience
    if experience >= 2:
        title = "Strong relevant experience" if experience >= EXPERIENCE_FULL_CREDIT_ITEMS else "Relevant experience found"
        detail = f"{experience} relevant experience items were identified. {EXPERIENCE_FULL_CREDIT_ITEMS} or more earns full credit."
        candidates.append((points[3], ScoreFactor(tone="positive", title=title, detail=detail)))
    else:
        lost = WEIGHT_EXPERIENCE - points[3]
        title = "Limited relevant experience" if experience == 1 else "No relevant experience identified"
        detail = (
            f"{'Only 1 relevant experience item was' if experience == 1 else 'No relevant experience items were'} identified. "
            f"{EXPERIENCE_FULL_CREDIT_ITEMS} or more earns full credit, so this cost about {lost:.1f} of {WEIGHT_EXPERIENCE} points."
        )
        candidates.append((lost, ScoreFactor(tone="negative", title=title, detail=detail)))

    def top(tone: str, limit: int) -> list[ScoreFactor]:
        chosen = sorted((c for c in candidates if c[1].tone == tone), key=lambda c: c[0], reverse=True)
        return [factor for _, factor in chosen[:limit]]

    return top("positive", MAX_POSITIVE_FACTORS) + top("negative", MAX_NEGATIVE_FACTORS)


# =============================== How to improve your score ===============================

_STOP_WORDS = {
    "and", "or", "of", "the", "for", "with", "in", "to", "a", "an", "on", "as", "such", "including", "using", "based",
    "related", "software", "development", "application", "applications", "system", "systems", "tool", "tools",
    "framework", "frameworks", "methodology", "methodologies", "practice", "practices", "experience", "knowledge",
    "skill", "skills", "understanding", "strong", "good", "solutions",
}


def _stem(word: str) -> str:
    if word.endswith("ing") and len(word) > 5:
        word = word[:-3]
        if len(word) > 2 and word[-1] == word[-2]:
            word = word[:-1]  # debugging -> debugg -> debug
    elif word.endswith("s") and len(word) > 3 and not word.endswith("ss"):
        word = word[:-1]
    return word


_STOP_STEMS = {_stem(word) for word in _STOP_WORDS}


def _topic_words(text: str) -> set[str]:
    """The meaningful words of a skill or keyword, for deciding whether two gaps are about the same topic."""
    words = {_stem(word) for word in re.findall(r"[a-z0-9+#]+", text.lower()) if len(word) > 1}
    return words - _STOP_STEMS


def _group_keywords_with_skills(skills: list[tuple[str, str]], keywords: list[str]) -> tuple[dict[str, list[str]], list[str]]:
    """Attach each keyword gap to the missing skill it is about (most shared words, then the more important skill).

    Returns ({skill name: [its keywords]}, [keywords that match no skill]).
    """
    skill_words = {name: _topic_words(name) for name, _ in skills}
    grouped: dict[str, list[str]] = {name: [] for name, _ in skills}
    standalone = []
    for keyword in keywords:
        words = _topic_words(keyword)
        best_name, best_overlap = None, 0
        for name, _ in skills:  # skills are already ordered most important first
            overlap = len(words & skill_words[name])
            if overlap > best_overlap:
                best_name, best_overlap = name, overlap
        if best_name:
            grouped[best_name].append(keyword)
        else:
            standalone.append(keyword)
    return grouped, standalone


def impact_label(low: float, high: float) -> str:
    """'+4–5 pts', '+2 pts', 'up to +3 pts', or 'less than 1 pt'. Always an estimate."""
    if high < 0.5:
        return "less than 1 pt"
    low_rounded, high_rounded = _half_up(low), _half_up(high)
    if low_rounded == high_rounded:
        return f"+{high_rounded} {_plural(high_rounded, 'pt')}"
    if low_rounded == 0:
        return f"up to +{high_rounded} pts"
    return f"+{low_rounded}–{high_rounded} pts"


_SKILL_REASON = {
    "high": "The job lists this as a key requirement",
    "medium": "The job mentions this as a preferred skill",
    "low": "The job mentions this as a nice-to-have",
}


def build_improvements(analysis: GeminiAnalysis) -> list[Improvement]:
    inputs = build_inputs(analysis)
    base = total_points(inputs)

    skills = _missing_skills(analysis, inputs)
    missing_alternatives = [group for group in inputs.alternative_requirements if not group.matched]
    evidence_by_skill = {
        normalize_term(item.skill): (item.status, item.evidence)
        for item in analysis.missing_skills
    }
    _, gap_names = ats_display_lists(analysis)
    keywords = _unique_in_order(gap_names, inputs.keyword_gaps)
    grouped, standalone = _group_keywords_with_skills(
        [*skills, *((group.name, group.importance) for group in missing_alternatives)], keywords
    )

    improvements: list[Improvement] = []

    for name, importance in skills:
        related = grouped[name]
        evidence_status, evidence = evidence_by_skill.get(normalize_term(name), ("not_demonstrated", None))
        with_skill = with_skill_demonstrated(inputs, normalize_term(name))
        with_both = with_keywords_found(with_skill, [normalize_term(k) for k in related])
        low = max(0.0, total_points(with_skill) - base)  # the skill is recognised, but the exact keywords are not used
        high = max(low, total_points(with_both) - base)  # the skill is recognised and the keywords appear too
        if evidence_status == "indirect" and evidence:
            detail = (
                f"Your resume contains related evidence, but this does not clearly establish {name}. "
                f"If you genuinely have this experience, make the relevant work explicit. Otherwise, don't claim it."
            )
        else:
            detail = (
                f"{_SKILL_REASON[importance]}, and no clear evidence was found in your resume. Add it only if you genuinely have this "
                "experience, for example from a project, internship, or coursework."
            )
        if related:
            detail += f" The job's wording for this includes: {_join(related)}."
        improvements.append(
            Improvement(
                priority=importance, title=f"Show evidence of {name}", detail=detail, skills=[name], keywords=related,
                impact_min=round(low, 1), impact_max=round(high, 1), impact_label=impact_label(low, high),
            )
        )

    for group in missing_alternatives:
        related = grouped[group.name]
        with_requirement = with_skill_demonstrated(inputs, group.key)
        with_keywords = with_keywords_found(with_requirement, [normalize_term(k) for k in related])
        gain = max(0.0, total_points(with_requirement) - base)
        upper_gain = max(gain, total_points(with_keywords) - base)
        options = list(group.alternatives)
        option_text = " or ".join(options)
        detail = (
            f"The job accepts any one of these alternatives. No clear evidence for an option was found in your resume. "
            f"If you genuinely have one of them, make that experience explicit; do not claim the others."
        )
        if related:
            detail += f" The job's wording for this includes: {_join(related)}."
        improvements.append(
            Improvement(
                priority=group.importance,
                title=f"Show evidence of one option: {option_text}",
                detail=detail,
                skills=options,
                keywords=related,
                impact_min=round(gain, 1),
                impact_max=round(upper_gain, 1),
                impact_label=impact_label(gain, upper_gain),
            )
        )

    for keyword in standalone:
        gain = max(0.0, total_points(with_keywords_found(inputs, [normalize_term(keyword)])) - base)
        improvements.append(
            Improvement(
                priority="medium" if gain >= KEYWORD_ONLY_MEDIUM_PRIORITY_POINTS else "low",
                title=f"Use the term \u201c{keyword}\u201d if it accurately describes your work",
                detail=(
                    "This wording appears in the job description but not on your resume. Use it only if it honestly describes "
                    "something you have done. Do not add keywords just to match the posting."
                ),
                skills=[], keywords=[keyword], impact_min=round(gain, 1), impact_max=round(gain, 1), impact_label=impact_label(gain, gain),
            )
        )

    improvements.sort(key=lambda item: (_PRIORITY_ORDER[item.priority], -item.impact_max, item.title))
    return improvements[:MAX_IMPROVEMENTS]


def explain_score(analysis: GeminiAnalysis) -> tuple[list[ScoreFactor], list[Improvement]]:
    return build_score_factors(analysis), build_improvements(analysis)
