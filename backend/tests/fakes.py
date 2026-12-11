"""Shared test helpers. Nothing here talks to the real Gemini service."""

import json
from types import SimpleNamespace

from google.genai import errors

PRIMARY = "primary-model"
FALLBACK = "fallback-model"

# Marker strings let tests prove that user content never reaches the logs.
RESUME = "ZEBRA-RESUME-MARKER. Skills: Java, React, SQL, Git. Built an order tracker with React and Java."
JOB_DESCRIPTION = "ZEBRA-JD-MARKER. We need Java, React, SQL, Docker and AWS experience."
API_KEY = "test-key-DO-NOT-LOG"
ERROR_DETAILS = "SECRET-ERROR-DETAILS"

_STATUS = {429: "RESOURCE_EXHAUSTED", 500: "INTERNAL", 502: "BAD_GATEWAY", 503: "UNAVAILABLE", 504: "DEADLINE_EXCEEDED",
           400: "INVALID_ARGUMENT", 401: "UNAUTHENTICATED", 403: "PERMISSION_DENIED", 404: "NOT_FOUND"}

VALID_ANALYSIS = {
    "candidate_summary": "Junior full stack developer.",
    "target_role": "Software Engineer",
    "matched_skills": [{"skill": "Java", "evidence": "Skills: Java"}, {"skill": "React", "evidence": "Built an order tracker with React"}],
    "missing_skills": [{"skill": "Docker", "importance": "medium"}, {"skill": "AWS", "importance": "high"}],
    "relevant_experience": ["Order tracker project"],
    "resume_strengths": ["Strong core stack"],
    "resume_weaknesses": ["No cloud experience"],
    "ats_keywords": ["Java", "React"],
    "keyword_gaps": ["Docker", "AWS"],
    "recommendations": ["Add measurable results"],
}
VALID_JSON = json.dumps(VALID_ANALYSIS)


def api_error(code: int) -> errors.APIError:
    """A real google-genai error, built the same way the SDK builds it from an HTTP response."""
    error_class = errors.ServerError if code >= 500 else errors.ClientError
    return error_class(code, {"error": {"message": ERROR_DETAILS, "status": _STATUS[code]}})


class ScriptedGemini:
    """Stands in for genai.Client. `script` maps a model name to a list of outcomes, used one per call:
    an Exception is raised, a string is returned as the response text.
    A call that is not in the script (an extra retry, or an unexpected fallback) fails the test.
    """

    def __init__(self, script, on_call=None):
        self.script = {model: list(outcomes) for model, outcomes in script.items()}
        self.calls = []
        self.on_call = on_call
        self.models = self  # so that client.models.generate_content(...) works

    def __call__(self, **client_kwargs):  # used in place of the genai.Client class
        return self

    def generate_content(self, model, contents, config):
        self.calls.append(SimpleNamespace(model=model, contents=contents, config=config))
        if self.on_call:
            self.on_call(config)
        outcomes = self.script.get(model)
        if not outcomes:
            raise AssertionError(f"Unexpected extra call to model {model!r}")
        outcome = outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return SimpleNamespace(text=outcome)

    @property
    def models_called(self):
        return [call.model for call in self.calls]
