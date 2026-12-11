"""Deterministic match scoring. The AI never decides the score; this module does.

The score is computed from the structured analysis Gemini returns, using fixed weights.
The same analysis always produces the same score.

FORMULA (total 100 points)
--------------------------
1. Matched skills ........ 45 points
       matched_ratio = matched / (matched + missing)
       points = 45 * matched_ratio
   "How many of the skills the job asks for does the resume show?"

2. Required-skills coverage .. 25 points
       Each missing skill has a weight by importance: high 1.0, medium 0.6, low 0.3.
       weighted_missing = sum of those weights
       severity = weighted_missing / (matched + weighted_missing)
       points = 25 * (1 - severity)
   "How well does the resume cover the job's required skills, counting serious gaps more?"
   Missing a high-importance skill costs far more than a nice-to-have. With no missing
   skills this component is a full 25. Higher is better.

3. ATS keyword coverage ... 20 points
       coverage = found_keywords / (found_keywords + keyword_gaps)
       points = 20 * coverage
   "Would a keyword scanner find the job's important terms on this resume?"

4. Relevant experience .... 10 points
       points = 10 * min(relevant_experience_items, 4) / 4
   A simple proxy: four or more relevant experiences/projects earns full credit.

If the analysis finds no skills at all (nothing to compare), the two skill components
score 0 rather than guessing. The final score is rounded to a whole number and clamped to 0-100.

WHAT THE SCORE IS (AND IS NOT)
------------------------------
It is an estimate of how closely a resume lines up with one job description. It is not
a prediction of whether anyone will be hired.

NORMALIZATION
-------------
Skills and keywords are compared after normalizing: lowercase, separators removed
("Node.js" == "node js"), simple plurals removed ("APIs" == "API"), and a small alias table
("K8s" == "Kubernetes"). Duplicates are counted once, and a skill listed as both matched and
missing counts as matched.
"""

import re
from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import Mapping

from .schemas import GeminiAnalysis, ScoreComponent

WEIGHT_MATCHED = 45
WEIGHT_MISSING_IMPACT = 25
WEIGHT_ATS = 20
WEIGHT_EXPERIENCE = 10

IMPORTANCE_WEIGHT = {"high": 1.0, "medium": 0.6, "low": 0.3}
EXPERIENCE_FULL_CREDIT_ITEMS = 4

# Spelled in readable form; normalized when the module loads.
_RAW_ALIASES = {
    "react.js": "react",
    "node.js": "node",
    "vue.js": "vue",
    "postgres": "postgresql",
    "k8s": "kubernetes",
    "golang": "go",
    "js": "javascript",
    "ts": "typescript",
    "amazon web services": "aws",
    "google cloud platform": "gcp",
    "google cloud": "gcp",
    "restful api": "rest api",
    "unit test": "unit testing",
    "integration test": "integration testing",
    "object-oriented programming": "oop",
    "object oriented programming": "oop",
    "dsa": "data structures and algorithms",
    "ml": "machine learning",
    "ci cd": "ci/cd",
}


def _base_key(text: str) -> str:
    # Preserve the meaning of an ampersand as a conjunction. ATS phrase matching
    # tokenizes punctuation, so this also keeps "A & B" equivalent to "A and B".
    text = re.sub(r"\s*&\s*", " and ", text)
    key = re.sub(r"[\s._\-/]+", "", text.lower().strip())
    if len(key) > 4 and key.endswith("s") and not key.endswith("ss"):
        key = key[:-1]
    return key


_ALIASES = {_base_key(source): _base_key(target) for source, target in _RAW_ALIASES.items()}

_CANONICAL_SKILL_NAMES = {
    _base_key("unit testing"): "Unit tests",
    _base_key("integration testing"): "Integration tests",
    _base_key("rest api"): "REST APIs",
    _base_key("oop"): "Object-Oriented Programming",
    _base_key("data structures and algorithms"): "Data Structures and Algorithms",
}


def normalize_term(text: str) -> str:
    """Canonical form used to compare skills and keywords."""
    key = _base_key(text)
    return _ALIASES.get(key, key)


def aliases_for_term(text: str) -> list[str]:
    """Known spellings from the shared high-confidence alias table for this normalized key."""
    key = normalize_term(text)
    return sorted({source for source, target in _RAW_ALIASES.items() if normalize_term(target) == key})


def known_alias_keys() -> set[str]:
    """Keys on either side of the shared, high-confidence alias table."""
    return {normalize_term(value) for pair in _RAW_ALIASES.items() for value in pair}


def canonical_skill_name(text: str) -> str:
    """Return a stable display name for known aliases; leave other names intact."""
    key = normalize_term(text)
    return _CANONICAL_SKILL_NAMES.get(key, text.strip())


_SHARED_TESTING_SUFFIX = re.compile(
    r"(?<![A-Za-z0-9])unit\s*(?:,|\band\b)\s*integration\s+(tests?|testing)(?![A-Za-z0-9])",
    re.IGNORECASE,
)


_PROTECTED_SKILL_PHRASE = re.compile(
    r"(?<![A-Za-z0-9])(?:"
    r"data\s+structures\s+and\s+algorithms|"
    r"software\s+testing\s+and\s+unit\s+(?:tests?|testing)|"
    r"unit\s+tests?|unit\s+testing|integration\s+tests?|integration\s+testing|"
    r"data\s+structures|algorithms|dsa|object[\s-]+oriented\s+programming|oop|"
    r"rest(?:ful)?\s+apis?|operating\s+systems|computer\s+networks|"
    r"code\s+reviews?|ci\s*/\s*cd|cloud\s+platforms|backend\s+development|software\s+testing"
    r")(?![A-Za-z0-9])",
    re.IGNORECASE,
)


def split_skill_group(skill: str) -> list[str]:
    """Split enumerated skills while protecting established technical phrases as whole units."""
    text = skill.strip()
    if not text:
        return []

    # In controlled shared-suffix forms, both modifiers describe the same testing noun.
    # Expand to complete phrases before protecting and splitting the resulting list.
    text = _SHARED_TESTING_SUFFIX.sub(
        lambda match: f"Unit {match.group(1)}, Integration {match.group(1)}", text
    )

    protected: dict[str, str] = {}

    def hold_phrase(match: re.Match) -> str:
        token = f"__SKILL_PHRASE_{len(protected)}__"
        protected[token] = match.group(0)
        return token

    held_text = _PROTECTED_SKILL_PHRASE.sub(hold_phrase, text)
    parts = [re.sub(r"^(?:and|or)\s+", "", part.strip(" \t,;"), flags=re.IGNORECASE)
             for part in re.split(r"\s*,\s*|\s*;\s*|\s+\bor\b\s+|\s+\band\b\s+", held_text, flags=re.IGNORECASE)]
    parts = [part for part in parts if part]
    for index, part in enumerate(parts):
        for token, phrase in protected.items():
            part = part.replace(token, phrase)
        parts[index] = part
    return parts or [text]


# --- Finding a term in free text (used to double-check the AI's keyword and skill claims) ---

_TOKEN_PATTERN = re.compile(r"(?:&|[A-Za-z0-9+#]+(?:[.\-/][A-Za-z0-9+#]+)*)")  # keeps C++, C#, Node.js, CI/CD whole
_MAX_PHRASE_WORDS = 4
# One- and two-letter names that are also ordinary words or letters. Only an exact-case match counts.
_CASE_SENSITIVE_TERMS = {"go", "r", "c", "d"}
# Controlled longer concepts that must not satisfy their shorter prefix concept.
# This registry is shared by skill/evidence and ATS phrase matching.
_DISTINCT_COMPOUND_EXTENSIONS = {
    normalize_term("React"): {normalize_term("React Native")},
    normalize_term("Spring"): {normalize_term("Spring Boot")},
}


class TextIndex:
    """Fast, case-insensitive 'does this text mention this term?' lookup.

    Terms are compared in normalized form, so "ReactJS" finds "React", "REST API" finds
    "REST APIs", and "node js" finds "Node.js".
    """

    def __init__(self, text: str):
        # The same controlled shared-suffix form is common in resumes and evidence excerpts.
        text = _SHARED_TESTING_SUFFIX.sub(
            lambda match: f"Unit {match.group(1)}, Integration {match.group(1)}", text
        )
        tokens = _TOKEN_PATTERN.findall(text)
        self._raw_tokens = set(tokens)
        self._tokens = tokens
        self._phrases = {
            normalize_term(" ".join(tokens[start : start + length]))
            for length in range(1, _MAX_PHRASE_WORDS + 1)
            for start in range(len(tokens) - length + 1)
        }

    def contains(self, term: str) -> bool:
        key = normalize_term(term)
        if not key:
            return False
        if key in _CASE_SENSITIVE_TERMS:
            return term.strip() in self._raw_tokens
        if key not in self._phrases:
            return False
        extensions = _DISTINCT_COMPOUND_EXTENSIONS.get(key, set())
        if not extensions:
            return True
        for start in range(len(self._tokens)):
            for length in range(1, min(_MAX_PHRASE_WORDS, len(self._tokens) - start) + 1):
                if normalize_term(" ".join(self._tokens[start : start + length])) != key:
                    continue
                extends_to_distinct_concept = any(
                    normalize_term(" ".join(self._tokens[start : start + extension_length])) in extensions
                    for extension_length in range(length + 1, min(_MAX_PHRASE_WORDS, len(self._tokens) - start) + 1)
                )
                if not extends_to_distinct_concept:
                    return True
        return False


def _unique_terms(terms: list[str]) -> set[str]:
    return {normalized for term in terms if (normalized := normalize_term(term))}


def ats_display_lists(analysis: GeminiAnalysis) -> tuple[list[str], list[str]]:
    """Return matched and unmatched canonical ATS names, with a legacy-list fallback."""
    if analysis.ats_concepts:
        matched = [item.display_name for item in analysis.ats_concepts if item.context in {"strong", "exposure"}]
        gaps = [item.display_name for item in analysis.ats_concepts if item.context in {"non_evidence", "absent"}]
        return matched, gaps
    return analysis.ats_keywords, analysis.keyword_gaps


@dataclass(frozen=True)
class AlternativeRequirement:
    """One explicit OR requirement, represented as one scoreable skill item."""

    key: str
    name: str
    alternatives: tuple[str, ...]
    matched: bool
    importance: str


@dataclass(frozen=True)
class ScoreInputs:
    """Everything the formula needs, already normalized. The explanation code reuses this to ask
    "what would the score be if this skill were demonstrated?" with exactly the same formula."""

    matched: frozenset[str]  # normalized skills the resume demonstrates
    missing_weights: Mapping[str, float]  # normalized missing skill -> importance weight
    found_keywords: frozenset[str]  # normalized job keywords found on the resume
    keyword_gaps: frozenset[str]  # normalized job keywords not found
    experience_items: int
    alternative_requirements: tuple[AlternativeRequirement, ...] = ()


def build_inputs(analysis: GeminiAnalysis) -> ScoreInputs:
    # Skills have already been split and canonicalized by analyzer.py.
    matched = _unique_terms([item.skill for item in analysis.matched_skills])

    # Strongest importance wins if a missing skill is listed twice. Anything also matched is ignored.
    missing_weights: dict[str, float] = {}
    for item in analysis.missing_skills:
        key = normalize_term(item.skill)
        if key and key not in matched:
            missing_weights[key] = max(missing_weights.get(key, 0.0), IMPORTANCE_WEIGHT[item.importance])

    # An explicit OR clause is one requirement, not one gap per absent option. Keep an
    # option as a separate score item only when a non-OR requirement cites it elsewhere.
    requirements = [item for item in analysis.job_requirements if item.kind == "skill"]
    alternative_groups = [item for item in requirements if item.skill_link_mode == "any" and item.canonical_skill_keys]
    standalone_sources: dict[str, list[str]] = {}
    for item in requirements:
        if item.skill_link_mode == "any":
            continue
        for key in item.canonical_skill_keys:
            standalone_sources.setdefault(key, []).extend(item.source_phrases or [item.source_text])

    scored_alternatives: list[AlternativeRequirement] = []
    priority_order = {"low": 0, "medium": 1, "high": 2}
    for group in alternative_groups:
        keys = set(group.canonical_skill_keys)
        group_sources = [" ".join(value.split()).casefold() for value in (group.source_phrases or [group.source_text])]
        independent = {
            key for key in keys
            if any(
                candidate and not any(candidate in phrase or phrase in candidate for phrase in group_sources)
                for candidate in (" ".join(value.split()).casefold() for value in standalone_sources.get(key, []))
            )
        }
        if keys <= independent:
            continue

        group_key = "__job_or__:" + "|".join(sorted(keys))
        for key in keys - independent:
            matched.discard(key)
            missing_weights.pop(key, None)

        if group.skill_status == "matched":
            # If an independently required option already satisfies the OR group,
            # count that canonical skill once instead of adding a synthetic group item.
            if independent & matched:
                continue
            matched.add(group_key)
            scored_alternatives.append(AlternativeRequirement(
                key=group_key,
                name=group.name,
                alternatives=tuple(group.alternatives or group.canonical_skill_names),
                matched=True,
                importance="high",
            ))
        elif group.skill_status == "missing":
            option_items = [item for item in analysis.missing_skills if normalize_term(item.skill) in keys - independent]
            if option_items:
                strongest = max(option_items, key=lambda item: priority_order[item.importance])
                missing_weights[group_key] = IMPORTANCE_WEIGHT[strongest.importance]
                scored_alternatives.append(AlternativeRequirement(
                    key=group_key,
                    name=group.name,
                    alternatives=tuple(group.alternatives or group.canonical_skill_names),
                    matched=False,
                    importance=strongest.importance,
                ))

    # New analyses score one item per canonical concept. Older stored/test analyses keep
    # their original string-list interpretation.
    if analysis.ats_concepts:
        gaps = {item.normalized_key for item in analysis.ats_concepts if item.context in {"non_evidence", "absent"}}
        found = {item.normalized_key for item in analysis.ats_concepts if item.context in {"strong", "exposure"}} - gaps
    else:
        # A keyword listed as both found and a gap counts as a gap.
        gaps = _unique_terms(analysis.keyword_gaps)
        found = _unique_terms(analysis.ats_keywords) - gaps

    return ScoreInputs(
        matched=frozenset(matched),
        missing_weights=MappingProxyType(missing_weights),
        found_keywords=frozenset(found),
        keyword_gaps=frozenset(gaps),
        experience_items=len([item for item in analysis.relevant_experience if item.strip()]),
        alternative_requirements=tuple(scored_alternatives),
    )


def compute_ratios(inputs: ScoreInputs) -> tuple[float, float, float, float]:
    """(matched skills, required-skills coverage, ATS keyword coverage, relevant experience), each 0 to 1."""
    matched_count = len(inputs.matched)
    total_skills = matched_count + len(inputs.missing_weights)

    # 1 and 2: skills. With nothing to compare, both score 0 instead of guessing.
    if total_skills:
        matched_ratio = matched_count / total_skills
        severity = sum(inputs.missing_weights.values()) / (matched_count + sum(inputs.missing_weights.values()))
        impact_ratio = 1 - severity
    else:
        matched_ratio = impact_ratio = 0.0

    # 3: ATS keywords
    keyword_total = len(inputs.found_keywords) + len(inputs.keyword_gaps)
    ats_ratio = len(inputs.found_keywords) / keyword_total if keyword_total else 0.0

    # 4: experience
    experience_ratio = min(inputs.experience_items, EXPERIENCE_FULL_CREDIT_ITEMS) / EXPERIENCE_FULL_CREDIT_ITEMS

    return matched_ratio, impact_ratio, ats_ratio, experience_ratio


def compute_points(inputs: ScoreInputs) -> tuple[float, float, float, float]:
    """Points earned in each of the four components. Their sum, rounded, is the overall score."""
    matched_ratio, impact_ratio, ats_ratio, experience_ratio = compute_ratios(inputs)
    return (
        WEIGHT_MATCHED * matched_ratio,
        WEIGHT_MISSING_IMPACT * impact_ratio,
        WEIGHT_ATS * ats_ratio,
        WEIGHT_EXPERIENCE * experience_ratio,
    )


def total_points(inputs: ScoreInputs) -> float:
    return sum(compute_points(inputs))


def round_score(raw_points: float) -> int:
    return max(0, min(100, int(raw_points + 0.5)))


# --- "What if" helpers for the improvement estimates (same formula, hypothetical inputs) ---


def with_skill_demonstrated(inputs: ScoreInputs, skill_key: str) -> ScoreInputs:
    """Inputs as they would be if a currently missing skill were shown on the resume."""
    return replace(
        inputs,
        matched=inputs.matched | {skill_key},
        missing_weights=MappingProxyType({k: w for k, w in inputs.missing_weights.items() if k != skill_key}),
    )


def with_keywords_found(inputs: ScoreInputs, keyword_keys) -> ScoreInputs:
    """Inputs as they would be if these keyword gaps appeared on the resume."""
    keys = frozenset(keyword_keys)
    return replace(inputs, found_keywords=inputs.found_keywords | (keys & inputs.keyword_gaps), keyword_gaps=inputs.keyword_gaps - keys)


def calculate_match_score(analysis: GeminiAnalysis) -> tuple[int, list[ScoreComponent]]:
    """Return (overall_score 0-100, breakdown of the four components)."""
    inputs = build_inputs(analysis)
    matched_ratio, impact_ratio, ats_ratio, experience_ratio = compute_ratios(inputs)
    points = compute_points(inputs)
    overall = round_score(sum(points))

    matched_count = len(inputs.matched)
    missing_count = len(inputs.missing_weights)
    keyword_total = len(inputs.found_keywords) + len(inputs.keyword_gaps)

    # `value` is the percentage of the component's points that was earned. `earned` and `max_points`
    # are the points themselves; the four `earned` values add up to the overall score before rounding.
    breakdown = [
        ScoreComponent(
            key="matched_skills",
            label="Skills matched",
            value=round(matched_ratio * 100),
            earned=round(points[0], 1),
            max_points=WEIGHT_MATCHED,
            detail=f"How many of the job's skills appear on your resume: {matched_count} of {matched_count + missing_count}.",
        ),
        ScoreComponent(
            key="required_skills_coverage",
            label="Required-skills coverage",
            value=round(impact_ratio * 100),
            earned=round(points[1], 1),
            max_points=WEIGHT_MISSING_IMPACT,
            detail="Measures how well your resume covers the job's required skills. Higher is better.",
        ),
        ScoreComponent(
            key="ats_keyword_coverage",
            label="ATS keyword coverage",
            value=round(ats_ratio * 100),
            earned=round(points[2], 1),
            max_points=WEIGHT_ATS,
            detail=f"Important job keywords found on your resume: {len(inputs.found_keywords)} of {keyword_total}.",
        ),
        ScoreComponent(
            key="relevant_experience",
            label="Relevant experience",
            value=round(experience_ratio * 100),
            earned=round(points[3], 1),
            max_points=WEIGHT_EXPERIENCE,
            detail=f"Relevant experience items found on your resume: {inputs.experience_items}. Four or more earns full credit.",
        ),
    ]
    return overall, breakdown
