"""Retry and fallback behaviour of the Gemini service, using scripted fakes.

No real Gemini calls are made and no real waiting happens, so these tests pass even when
Gemini is overloaded, rate limited, or you are offline.

Run from the backend folder:  python -m unittest discover -s tests -t .
"""

import os
import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

import ai.analyzer as analyzer
import main
from ai.analyzer import AnalysisError

from .fakes import API_KEY, ERROR_DETAILS, FALLBACK, JOB_DESCRIPTION, PRIMARY, RESUME, VALID_JSON, ScriptedGemini, api_error

BUSY_MESSAGE = "AI service is temporarily busy. Please try again in a moment."


class ResilienceTestCase(unittest.TestCase):
    fallback_configured = True

    def setUp(self):
        env = {"GEMINI_API_KEY": API_KEY, "GEMINI_MODEL": PRIMARY, "GEMINI_FALLBACK_MODEL": FALLBACK if self.fallback_configured else ""}
        environment = patch.dict(os.environ, env)
        environment.start()
        self.addCleanup(environment.stop)

        self.sleeps = []
        for name, replacement in {"_sleep": self.sleeps.append, "_jitter": lambda low, high: 0.0}.items():
            patcher = patch.object(analyzer, name, replacement)
            patcher.start()
            self.addCleanup(patcher.stop)

    def run_analysis(self, script, **fake_options):
        gemini = ScriptedGemini(script, **fake_options)
        with patch.object(analyzer.genai, "Client", gemini):
            return analyzer.analyze_resume(RESUME, JOB_DESCRIPTION), gemini

    def run_failing_analysis(self, script, **fake_options):
        gemini = ScriptedGemini(script, **fake_options)
        with patch.object(analyzer.genai, "Client", gemini), self.assertRaises(AnalysisError) as caught:
            analyzer.analyze_resume(RESUME, JOB_DESCRIPTION)
        return caught.exception, gemini


class RetryTests(ResilienceTestCase):
    def test_a_primary_succeeds_immediately(self):
        result, gemini = self.run_analysis({PRIMARY: [VALID_JSON]})
        self.assertEqual(gemini.models_called, [PRIMARY])
        self.assertEqual(self.sleeps, [])
        self.assertEqual(result.target_role, "Software Engineer")

    def test_b_503_then_success_retries(self):
        result, gemini = self.run_analysis({PRIMARY: [api_error(503), VALID_JSON]})
        self.assertEqual(gemini.models_called, [PRIMARY, PRIMARY])
        self.assertEqual(self.sleeps, [2.0])
        self.assertEqual(result.target_role, "Software Engineer")

    def test_backoff_doubles_between_attempts(self):
        _, gemini = self.run_analysis({PRIMARY: [api_error(503), api_error(503), VALID_JSON]})
        self.assertEqual(gemini.models_called, [PRIMARY] * 3)
        self.assertEqual(self.sleeps, [2.0, 4.0])

    def test_jitter_is_added_to_the_wait(self):
        with patch.object(analyzer, "_jitter", lambda low, high: high):  # maximum jitter
            self.run_analysis({PRIMARY: [api_error(503), api_error(503), VALID_JSON]})
        self.assertEqual(self.sleeps, [2.5, 5.0])  # +25%

    def test_f_429_is_retried(self):
        _, gemini = self.run_analysis({PRIMARY: [api_error(429), VALID_JSON]})
        self.assertEqual(gemini.models_called, [PRIMARY, PRIMARY])

    def test_every_transient_http_code_is_retried(self):
        for code in (429, 500, 502, 503, 504):
            with self.subTest(code=code):
                _, gemini = self.run_analysis({PRIMARY: [api_error(code), VALID_JSON]})
                self.assertEqual(gemini.models_called, [PRIMARY, PRIMARY])

    def test_i_timeouts_and_connection_failures_are_retried(self):
        failures = [httpx.ReadTimeout("slow"), httpx.ConnectError("refused"), httpx.ConnectTimeout("slow"), TimeoutError(), ConnectionError()]
        for failure in failures:
            with self.subTest(failure=type(failure).__name__):
                _, gemini = self.run_analysis({PRIMARY: [failure, VALID_JSON]})
                self.assertEqual(gemini.models_called, [PRIMARY, PRIMARY])

    def test_primary_stops_after_three_attempts(self):
        gemini = ScriptedGemini({PRIMARY: [api_error(503)] * 3})  # a 4th primary call would fail the test
        with patch.object(analyzer.genai, "Client", gemini), patch.object(analyzer, "_fallback_model_name", lambda _: None):
            with self.assertRaises(AnalysisError):
                analyzer.analyze_resume(RESUME, JOB_DESCRIPTION)
        self.assertEqual(gemini.models_called, [PRIMARY] * 3)
        self.assertEqual(self.sleeps, [2.0, 4.0])  # no wait after the last attempt


class PermanentErrorTests(ResilienceTestCase):
    def assert_not_retried(self, error, expected_status, expected_text):
        failure, gemini = self.run_failing_analysis({PRIMARY: [error]})
        self.assertEqual(gemini.models_called, [PRIMARY], "must not retry and must not use the fallback")
        self.assertEqual(self.sleeps, [])
        self.assertEqual(failure.status_code, expected_status)
        self.assertIn(expected_text, failure.message)
        self.assertNotIn(ERROR_DETAILS, failure.message)
        self.assertNotIn(API_KEY, failure.message)

    def test_g_401_invalid_key_is_not_retried(self):
        self.assert_not_retried(api_error(401), 503, "API key")

    def test_403_is_not_retried(self):
        self.assert_not_retried(api_error(403), 503, "API key")

    def test_h_404_model_not_found_is_not_retried(self):
        self.assert_not_retried(api_error(404), 503, "GEMINI_MODEL")

    def test_400_bad_request_is_not_retried(self):
        self.assert_not_retried(api_error(400), 500, "configuration is invalid")

    def test_unexpected_exception_is_not_retried(self):
        self.assert_not_retried(ValueError("bug"), 500, "configuration is invalid")


class FallbackTests(ResilienceTestCase):
    def test_c_after_three_failures_the_fallback_is_tried(self):
        _, gemini = self.run_analysis({PRIMARY: [api_error(503)] * 3, FALLBACK: [VALID_JSON]})
        self.assertEqual(gemini.models_called, [PRIMARY, PRIMARY, PRIMARY, FALLBACK])
        self.assertEqual(self.sleeps, [2.0, 4.0], "no waiting before the fallback")

    def test_d_fallback_success_returns_a_normal_result(self):
        result, _ = self.run_analysis({PRIMARY: [api_error(503)] * 3, FALLBACK: [VALID_JSON]})
        self.assertEqual(result.target_role, "Software Engineer")
        self.assertEqual([item.skill for item in result.matched_skills], ["Java", "React"])

    def test_fallback_uses_the_same_prompt_schema_and_settings(self):
        _, gemini = self.run_analysis({PRIMARY: [api_error(503)] * 3, FALLBACK: [VALID_JSON]})
        first, last = gemini.calls[0], gemini.calls[-1]
        self.assertEqual((first.model, last.model), (PRIMARY, FALLBACK))
        self.assertEqual(first.contents, last.contents)
        for setting in ("system_instruction", "response_mime_type", "response_schema", "temperature"):
            self.assertEqual(getattr(first.config, setting), getattr(last.config, setting), setting)
        self.assertEqual(last.config.temperature, 0)
        self.assertEqual(last.config.response_mime_type, "application/json")

    def test_e_both_unavailable_gives_a_clean_temporary_error(self):
        failure, gemini = self.run_failing_analysis({PRIMARY: [api_error(503)] * 3, FALLBACK: [api_error(503)]})
        self.assertEqual(gemini.models_called, [PRIMARY, PRIMARY, PRIMARY, FALLBACK])
        self.assertEqual((failure.status_code, failure.message), (503, BUSY_MESSAGE))

    def test_rate_limit_that_never_clears_keeps_the_rate_limit_message(self):
        failure, _ = self.run_failing_analysis({PRIMARY: [api_error(429)] * 3, FALLBACK: [api_error(429)]})
        self.assertEqual(failure.status_code, 429)
        self.assertIn("rate limit", failure.message)

    def test_misconfigured_fallback_reports_the_primary_outage(self):
        failure, gemini = self.run_failing_analysis({PRIMARY: [api_error(503)] * 3, FALLBACK: [api_error(404)]})
        self.assertEqual(gemini.models_called, [PRIMARY, PRIMARY, PRIMARY, FALLBACK])
        self.assertEqual((failure.status_code, failure.message), (503, BUSY_MESSAGE))

    def test_malformed_output_from_the_fallback_is_handled_as_before(self):
        failure, _ = self.run_failing_analysis({PRIMARY: [api_error(503)] * 3, FALLBACK: ["{not json"]})
        self.assertEqual(failure.status_code, 502)
        self.assertIn("unexpected response", failure.message)

    def test_fallback_is_not_used_for_a_permanent_primary_error(self):
        for code in (400, 401, 403, 404):
            with self.subTest(code=code):
                _, gemini = self.run_failing_analysis({PRIMARY: [api_error(code)]})
                self.assertEqual(gemini.models_called, [PRIMARY])


class NoFallbackConfiguredTests(ResilienceTestCase):
    fallback_configured = False

    def test_without_a_fallback_the_service_unavailable_error_is_returned(self):
        failure, gemini = self.run_failing_analysis({PRIMARY: [api_error(503)] * 3})
        self.assertEqual(gemini.models_called, [PRIMARY] * 3)
        self.assertEqual((failure.status_code, failure.message), (503, BUSY_MESSAGE))

    def test_a_fallback_equal_to_the_primary_is_ignored(self):
        with patch.dict(os.environ, {"GEMINI_FALLBACK_MODEL": PRIMARY}):
            _, gemini = self.run_failing_analysis({PRIMARY: [api_error(503)] * 3})
        self.assertEqual(gemini.models_called, [PRIMARY] * 3)


class TimeBudgetTests(ResilienceTestCase):
    def test_retrying_is_bounded_even_if_every_request_hangs(self):
        clock = {"now": 0.0}
        elapsed_by_timeouts = []

        def hang(config):  # a request that uses its whole timeout, then fails
            timeout_s = config.http_options.timeout / 1000
            elapsed_by_timeouts.append(timeout_s)
            clock["now"] += timeout_s

        def sleep(seconds):
            self.sleeps.append(seconds)
            clock["now"] += seconds

        with patch.object(analyzer, "_now", lambda: clock["now"]), patch.object(analyzer, "_sleep", sleep):
            failure, gemini = self.run_failing_analysis(
                {PRIMARY: [httpx.ReadTimeout("hang")] * 3, FALLBACK: [httpx.ReadTimeout("hang")]}, on_call=hang
            )

        self.assertEqual(failure.message, BUSY_MESSAGE)
        self.assertEqual(gemini.models_called, [PRIMARY, PRIMARY, FALLBACK])  # the budget ended the 3rd primary attempt
        self.assertEqual(elapsed_by_timeouts, [60.0, 28.0, 45.0])  # timeouts shrink to fit the remaining time
        self.assertLessEqual(clock["now"], analyzer.PRIMARY_BUDGET_SECONDS + analyzer.FALLBACK_BUDGET_SECONDS)

    def test_every_request_has_a_timeout(self):
        _, gemini = self.run_analysis({PRIMARY: [VALID_JSON]})
        self.assertEqual(gemini.calls[0].config.http_options.timeout, analyzer.REQUEST_TIMEOUT_MS)


class MalformedResponseTests(ResilienceTestCase):
    def test_j_malformed_json_keeps_the_existing_handling(self):
        for bad in ("{not json", '{"hello": "world"}', "", '{"matched_skills": "wrong type"}'):
            with self.subTest(response=bad):
                failure, gemini = self.run_failing_analysis({PRIMARY: [bad]})
                self.assertEqual(gemini.models_called, [PRIMARY], "a bad answer is not a transient outage")
                self.assertEqual(failure.status_code, 502)
                self.assertEqual(self.sleeps, [])


class LoggingTests(ResilienceTestCase):
    def logs_for(self, script, expect_error=False):
        with self.assertLogs("jobpilot.analyzer", level="DEBUG") as captured:
            if expect_error:
                self.run_failing_analysis(script)
            else:
                self.run_analysis(script)
        return "\n".join(captured.output)

    def test_retry_and_fallback_are_logged(self):
        text = self.logs_for({PRIMARY: [api_error(503)] * 3, FALLBACK: [VALID_JSON]})
        self.assertIn("primary model attempt 1/3 failed with 503; retrying", text)
        self.assertIn("primary model attempt 3/3 failed with 503", text)
        self.assertIn("primary model unavailable after retries; trying fallback model", text)
        self.assertIn("fallback model succeeded", text)

    def test_permanent_errors_are_logged(self):
        text = self.logs_for({PRIMARY: [api_error(401)]}, expect_error=True)
        self.assertIn("non-retryable error 401", text)

    def test_logs_never_contain_secrets_or_user_content(self):
        scripts = [
            ({PRIMARY: [api_error(503)] * 3, FALLBACK: [VALID_JSON]}, False),
            ({PRIMARY: [api_error(503)] * 3, FALLBACK: [api_error(503)]}, True),
            ({PRIMARY: [api_error(401)]}, True),
            ({PRIMARY: [httpx.ReadTimeout(f"{API_KEY} {RESUME}")] * 3}, True),
        ]
        for script, expect_error in scripts:
            text = self.logs_for(script, expect_error)
            for secret in (API_KEY, "ZEBRA-RESUME-MARKER", "ZEBRA-JD-MARKER", ERROR_DETAILS):
                self.assertNotIn(secret, text)


class HttpEndpointTests(ResilienceTestCase):
    """The same behaviour as the frontend sees it, through POST /api/analyze."""

    def post(self, script):
        with patch.object(analyzer.genai, "Client", ScriptedGemini(script)):
            return TestClient(main.app).post("/api/analyze", json={"resume_text": RESUME, "job_description": JOB_DESCRIPTION})

    def test_retry_then_success_returns_the_normal_response(self):
        response = self.post({PRIMARY: [api_error(503), VALID_JSON]})
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(0 <= body["overall_score"] <= 100)
        self.assertEqual(body["target_role"], "Software Engineer")

    def test_primary_and_fallback_results_are_identical(self):
        from_primary = self.post({PRIMARY: [VALID_JSON]}).json()
        from_fallback = self.post({PRIMARY: [api_error(503)] * 3, FALLBACK: [VALID_JSON]}).json()
        self.assertEqual(from_primary, from_fallback)  # same structure and same deterministic score

    def test_total_outage_is_a_clean_503(self):
        response = self.post({PRIMARY: [api_error(503)] * 3, FALLBACK: [api_error(503)]})
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"detail": BUSY_MESSAGE})

    def test_error_responses_never_leak_secrets(self):
        for script in ({PRIMARY: [api_error(401)]}, {PRIMARY: [api_error(404)]}, {PRIMARY: [api_error(503)] * 3, FALLBACK: [api_error(503)]}):
            body = self.post(script).text
            for secret in (API_KEY, ERROR_DETAILS, "Traceback"):
                self.assertNotIn(secret, body)


if __name__ == "__main__":
    unittest.main()
