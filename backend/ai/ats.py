"""Canonical ATS concepts and deterministic phrase/context matching."""

import re

from .schemas import ATSConcept
from .scoring import (
    TextIndex,
    _CASE_SENSITIVE_TERMS,
    _DISTINCT_COMPOUND_EXTENSIONS,
    _TOKEN_PATTERN,
    aliases_for_term,
    known_alias_keys,
    normalize_term,
)

# Small ATS-only additions to the shared normalizer. These are common, unambiguous
# expansions; they do not change the skill matching equivalence rules.
_ATS_EXTRA_ALIAS_GROUPS = {
    "mongodb": ("Mongo",),
    "cicd": (
        "Continuous Integration / Continuous Deployment",
        "Continuous Integration and Continuous Deployment",
        "Continuous Integration / Continuous Delivery",
        "Continuous Integration and Continuous Delivery",
    ),
    "awsec2": ("EC2", "Amazon EC2"),
    "restapi": ("RESTful service", "RESTful services", "REST API development", "RESTful API development"),
}
_EXTRA_ALIAS_KEYS = {
    normalize_term(alias): key
    for key, aliases in _ATS_EXTRA_ALIAS_GROUPS.items()
    for alias in aliases
}
_SHARED_TESTING_SUFFIX_OCCURRENCE = re.compile(
    r"(?<![A-Za-z0-9])(?P<unit>unit)\s*(?:,|\band\b)\s*"
    r"(?P<integration>integration)\s+(?P<suffix>tests?|testing)(?![A-Za-z0-9])",
    re.IGNORECASE,
)
_CANONICAL_DISPLAY = {
    "unittesting": "Unit tests",
    "integrationtesting": "Integration tests",
    "datastructuresandalgorithm": "Data Structures and Algorithms",
    "restapi": "REST APIs",
    "oop": "Object-Oriented Programming",
    "node": "Node.js",
    "react": "React",
    "vue": "Vue",
    "javascript": "JavaScript",
    "typescript": "TypeScript",
    "postgresql": "PostgreSQL",
    "mongodb": "MongoDB",
    "kubernete": "Kubernetes",
    "aws": "AWS",
    "gcp": "GCP",
    "go": "Go",
    "machinelearning": "Machine Learning",
    "cicd": "CI/CD",
    "awsec2": "AWS EC2",
}
_GENERIC = {
    "development", "developer", "experience", "application", "project", "skills", "skill",
    "candidate", "ability", "knowledge", "team", "work", "working", "strong", "software",
    "solutions", "role", "years", "requirements", "environment", "responsibilities", "position",
    "company", "technology", "technologies", "proficiency", "proficient", "familiarity",
    "expertise", "understanding", "excellent", "good", "great", "including", "etc",
    "software development", "application development", "problem solving", "communication skills",
    "work experience", "team player",
}
_GENERIC_KEYS = {normalize_term(term) for term in _GENERIC}

_NON_EVIDENCE_CONTEXT = re.compile(
    r"\b(?:interested\s+in\s+learning|not\s+interested\s+in|want(?:s)?\s+to\s+learn|learning|"
    r"no\s+(?:prior\s+)?experience\s+with|not\s+experienced\s+with|"
    r"never\s+used|without\s+experience\s+with|no\s+knowledge\s+of|"
    r"job\s+requirements?\s+(?:included|include|require|requires|list(?:ed)?)|"
    r"requirements?\s+(?:included|include|require|requires|list(?:ed)?)|"
    r"job\s+description\s+(?:included|include|requires?))\b[^.!?;\n]{0,100}$",
    re.IGNORECASE,
)
_EXPOSURE_CONTEXT = re.compile(
    r"\b(?:familiar\s+with|coursework\s+(?:in|on|included)|introductory\s+(?:work|coursework)\s+in)"
    r"\b[^.!?;\n]{0,100}$",
    re.IGNORECASE,
)
_STRONG_CONTEXT = re.compile(
    r"\b(?:used|built\s+with|deployed\s+using|worked\s+with)\b[^.!?;\n]{0,100}$",
    re.IGNORECASE,
)
_COPIED_SECTION_HEADER = re.compile(
    r"(?:^|\n)\s*(?:job\s+description|job\s+requirements?|requirements?)\s*:?\s*(?:\n\s*[-*•]?\s*)?$",
    re.IGNORECASE,
)


def normalize_ats_term(text: str) -> str:
    """Normalize a keyword using existing aliases plus the small ATS-only additions."""
    key = normalize_term(text)
    if key in _EXTRA_ALIAS_KEYS:
        return _EXTRA_ALIAS_KEYS[key]

    # A requirement may be expressed as a concept plus a modifier, e.g. "REST API
    # development". Resolve only when a known technical alias is a complete phrase.
    tokens = _TOKEN_PATTERN.findall(text)
    best: tuple[int, str] | None = None
    aliases = _all_aliases()
    for start in range(len(tokens)):
        for end in range(start + 1, min(len(tokens), start + 8) + 1):
            phrase = " ".join(tokens[start:end])
            phrase_key = normalize_term(phrase)
            phrase_key = _EXTRA_ALIAS_KEYS.get(phrase_key, phrase_key)
            if phrase_key in aliases:
                candidate = (end - start, phrase_key)
                if best is None or candidate[0] > best[0]:
                    best = candidate
    return best[1] if best else key


def _all_aliases() -> set[str]:
    keys = known_alias_keys()
    keys.update(normalize_term(alias) for alias in _CANONICAL_DISPLAY.values())
    keys.update(_EXTRA_ALIAS_KEYS.values())
    return keys


def _display_name(key: str, source: str) -> str:
    return _CANONICAL_DISPLAY.get(key, source.strip())


def _surface_key(text: str) -> str:
    key = re.sub(r"[^a-z0-9+#]+", "", text.casefold())
    return key[:-1] if len(key) > 4 and key.endswith("s") and not key.endswith("ss") else key


def _aliases(key: str) -> list[str]:
    names = set(aliases_for_term(key))
    # Keep actual user-facing forms instead of internal normalized keys.
    for canonical, aliases in _ATS_EXTRA_ALIAS_GROUPS.items():
        if canonical == key:
            names.update(aliases)
    display = _CANONICAL_DISPLAY.get(key)
    if display:
        names.add(display)
    return sorted(names, key=str.casefold)


def _concept_key(source: str) -> str:
    return normalize_ats_term(source)


def _find_phrases(text: str, phrase: str, key: str) -> list[tuple[int, int, str]]:
    """Return every exact/alias occurrence, preserving compound boundaries."""
    index = TextIndex(text)
    if normalize_term(phrase) in _CASE_SENSITIVE_TERMS and not index.contains(phrase):
        return []
    tokens = list(_TOKEN_PATTERN.finditer(text))
    phrase_length = len(_TOKEN_PATTERN.findall(phrase))
    found = []
    seen = set()
    for start in range(len(tokens)):
        for length in range(max(1, phrase_length - 1), min(len(tokens) - start, phrase_length + 1) + 1):
            window = tokens[start : start + length]
            matched = " ".join(token.group(0) for token in window)
            matched_key = normalize_term(matched)
            matched_key = _EXTRA_ALIAS_KEYS.get(matched_key, matched_key)
            if matched_key == key:
                compound_keys = _DISTINCT_COMPOUND_EXTENSIONS.get(key, set())
                if any(
                    normalize_term(" ".join(token.group(0) for token in tokens[start : start + length + extra])) in compound_keys
                    for extra in range(1, min(3, len(tokens) - start - length) + 1)
                ):
                    continue
                occurrence = (window[0].start(), window[-1].end(), matched)
                if occurrence[:2] not in seen:
                    seen.add(occurrence[:2])
                    found.append(occurrence)
    # TextIndex expands this tightly controlled shared-suffix form before matching;
    # preserve the same behavior here while retaining offsets into the original text.
    testing_keys = {
        normalize_term("Unit testing"): "unit",
        normalize_term("Integration testing"): "integration",
    }
    requested_part = testing_keys.get(key)
    if requested_part:
        for match in _SHARED_TESTING_SUFFIX_OCCURRENCE.finditer(text):
            start = match.start(requested_part)
            end = match.end("suffix")
            occurrence = (start, end, text[start:end])
            if occurrence[:2] not in seen:
                seen.add(occurrence[:2])
                found.append(occurrence)
    return found


def _find_phrase(text: str, phrase: str, key: str) -> tuple[int, int, str] | None:
    """Compatibility helper returning the first exact/alias occurrence."""
    matches = _find_phrases(text, phrase, key)
    return matches[0] if matches else None


def _context_for(text: str, start: int) -> str:
    before = text[:start]
    boundary = max((before.rfind(mark) for mark in ("\n", ".", "!", "?", ";", ",")), default=-1)
    context_start = boundary + 1
    context_text = before[context_start:]
    if _NON_EVIDENCE_CONTEXT.search(context_text) or _COPIED_SECTION_HEADER.search(before[max(0, start - 200) :]):
        return "non_evidence"
    if _EXPOSURE_CONTEXT.search(context_text):
        return "exposure"
    if _STRONG_CONTEXT.search(context_text):
        return "strong"
    # A bare term in a resume is still ATS terminology; the category reflects positive
    # candidate text without claiming that it proves the skill.
    return "strong"


def build_ats_concepts(source_terms: list[str], resume_text: str) -> list[ATSConcept]:
    """Deduplicate job terms into canonical concepts and classify resume phrase/context."""
    concepts: dict[str, dict] = {}
    for source in source_terms:
        source = source.strip()
        if not source:
            continue
        key = _concept_key(source)
        if not key or key in _GENERIC_KEYS:
            continue
        record = concepts.setdefault(key, {"sources": [], "display": _display_name(key, source)})
        if source.casefold() not in {item.casefold() for item in record["sources"]}:
            record["sources"].append(source)

    results = []
    for key, record in concepts.items():
        alternatives = list(dict.fromkeys([*record["sources"], *_aliases(key), record["display"]]))
        matches = []
        for phrase in alternatives:
            for match in _find_phrases(resume_text, phrase, key):
                matches.append((match[0], match[1], match[2], phrase, _context_for(resume_text, match[0])))
        if not matches:
            context, match_type, matched_phrase, excerpt = "absent", "none", None, None
        else:
            # Repeated mentions can have different evidentiary value. Prefer the
            # strongest supported context, then the earliest occurrence for stability.
            context_rank = {"non_evidence": 0, "exposure": 1, "strong": 2}
            start, end, matched_phrase, requested_phrase, context = max(
                matches, key=lambda match: (context_rank[match[4]], -match[0])
            )
            match_type = "exact" if _surface_key(matched_phrase) == _surface_key(record["display"]) else "alias"
            sentence_start = max((resume_text.rfind(mark, 0, start) for mark in ("\n", ".", "!", "?", ";")), default=-1) + 1
            sentence_end_candidates = [pos for mark in ("\n", ".", "!", "?", ";") if (pos := resume_text.find(mark, end)) >= 0]
            sentence_end = min(sentence_end_candidates, default=len(resume_text))
            excerpt = " ".join(resume_text[sentence_start:sentence_end].split())[:240] or matched_phrase
        results.append(ATSConcept(
            display_name=record["display"],
            normalized_key=key,
            aliases=_aliases(key),
            source_phrases=record["sources"],
            match_type=match_type,
            context=context,
            matched_phrase=matched_phrase,
            evidence_excerpt=excerpt,
        ))
    return results
