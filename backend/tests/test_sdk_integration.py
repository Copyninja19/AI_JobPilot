"""The REAL google-genai SDK against a local fake Gemini server (127.0.0.1 only).

The scripted fakes in test_gemini_resilience.py prove the retry logic. These tests prove the error
classification matches what the installed SDK actually raises: ServerError/ClientError for HTTP errors,
httpx errors for timeouts and refused connections. Google's servers are never contacted.
"""

import http.server
import json
import os
import socket
import threading
import time
import unittest
from unittest.mock import patch

from google import genai
from google.genai import types

import ai.analyzer as analyzer
from ai.analyzer import AnalysisError

from .fakes import API_KEY, FALLBACK, JOB_DESCRIPTION, PRIMARY, RESUME, VALID_JSON

ERROR_STATUS = {503: "UNAVAILABLE", 429: "RESOURCE_EXHAUSTED", 401: "UNAUTHENTICATED", 404: "NOT_FOUND", 400: "INVALID_ARGUMENT", 500: "INTERNAL"}


class FakeGeminiServer:
    """Serves scripted replies per model. Each script item is an HTTP error code, 'ok', or ('slow', seconds)."""

    def __init__(self, script):
        self.script = {model: list(items) for model, items in script.items()}
        self.requests = []
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def handle(self):  # the client may hang up on a slow reply; that is expected here
                try:
                    super().handle()
                except (BrokenPipeError, ConnectionResetError):
                    pass

            def do_POST(self):
                self.rfile.read(int(self.headers.get("content-length", 0)))
                model = self.path.rsplit("/", 1)[-1].split(":")[0]
                outer.requests.append(model)
                item = (outer.script.get(model) or ["unexpected"]).pop(0) if outer.script.get(model) else "unexpected"
                if isinstance(item, tuple):
                    time.sleep(item[1])
                    item = "ok"
                if item == "ok":
                    code, body = 200, {"candidates": [{"content": {"role": "model", "parts": [{"text": VALID_JSON}]}, "finishReason": "STOP"}]}
                else:
                    code = 599 if item == "unexpected" else item
                    body = {"error": {"code": code, "message": "fake error", "status": ERROR_STATUS.get(code, "UNKNOWN")}}
                payload = json.dumps(body).encode()
                self.send_response(code)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def unused_local_url() -> str:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return f"http://127.0.0.1:{probe.getsockname()[1]}"


class RealSdkTestCase(unittest.TestCase):
    def setUp(self):
        environment = patch.dict(os.environ, {"GEMINI_API_KEY": API_KEY, "GEMINI_MODEL": PRIMARY, "GEMINI_FALLBACK_MODEL": FALLBACK})
        environment.start()
        self.addCleanup(environment.stop)
        self.sleeps = []
        patcher = patch.object(analyzer, "_sleep", self.sleeps.append)  # no real waiting
        patcher.start()
        self.addCleanup(patcher.stop)

    def analyze_against(self, base_url):
        real_client = genai.Client

        def client_pointed_at_fake_server(**kwargs):  # keeps the app's own client options, only redirects the URL
            options = types.HttpOptions(base_url=base_url, timeout=kwargs["http_options"].timeout)
            return real_client(api_key=kwargs["api_key"], http_options=options)

        with patch.object(analyzer.genai, "Client", client_pointed_at_fake_server):
            return analyzer.analyze_resume(RESUME, JOB_DESCRIPTION)

    def serve(self, script):
        server = FakeGeminiServer(script)
        self.addCleanup(server.close)
        return server


class RealSdkTests(RealSdkTestCase):
    def test_success_end_to_end_with_the_real_sdk(self):
        server = self.serve({PRIMARY: ["ok"]})
        result = self.analyze_against(server.url)
        self.assertEqual(server.requests, [PRIMARY])
        self.assertEqual(result.target_role, "Software Engineer")

    def test_sdk_makes_one_request_per_attempt_so_our_retry_count_is_exact(self):
        server = self.serve({PRIMARY: [503, 503, 503], FALLBACK: [503]})
        with self.assertRaises(AnalysisError):
            self.analyze_against(server.url)
        self.assertEqual(server.requests, [PRIMARY, PRIMARY, PRIMARY, FALLBACK])

    def test_real_503_then_success(self):
        server = self.serve({PRIMARY: [503, "ok"]})
        self.analyze_against(server.url)
        self.assertEqual(server.requests, [PRIMARY, PRIMARY])

    def test_real_429_is_retried(self):
        server = self.serve({PRIMARY: [429, "ok"]})
        self.analyze_against(server.url)
        self.assertEqual(server.requests, [PRIMARY, PRIMARY])

    def test_real_500_is_retried(self):
        server = self.serve({PRIMARY: [500, "ok"]})
        self.analyze_against(server.url)
        self.assertEqual(server.requests, [PRIMARY, PRIMARY])

    def test_real_primary_outage_then_fallback_succeeds(self):
        server = self.serve({PRIMARY: [503, 503, 503], FALLBACK: ["ok"]})
        result = self.analyze_against(server.url)
        self.assertEqual(server.requests, [PRIMARY, PRIMARY, PRIMARY, FALLBACK])
        self.assertEqual(result.target_role, "Software Engineer")

    def test_real_permanent_errors_are_not_retried_and_never_use_the_fallback(self):
        for code in (401, 404, 400):
            with self.subTest(code=code):
                server = self.serve({PRIMARY: [code], FALLBACK: ["ok"]})
                with self.assertRaises(AnalysisError):
                    self.analyze_against(server.url)
                self.assertEqual(server.requests, [PRIMARY])

    def test_real_timeout_is_retried(self):
        server = self.serve({PRIMARY: [("slow", 1.5), "ok"]})
        with patch.object(analyzer, "REQUEST_TIMEOUT_MS", 400):  # real httpx.ReadTimeout after 0.4s
            self.analyze_against(server.url)
        self.assertEqual(server.requests, [PRIMARY, PRIMARY])

    def test_real_connection_refused_is_retried_then_reported_as_temporary(self):
        with self.assertRaises(AnalysisError) as caught:
            self.analyze_against(unused_local_url())
        self.assertEqual(len(self.sleeps), 2)  # primary retried twice before moving to the fallback
        self.assertEqual(caught.exception.status_code, 503)
        self.assertEqual(caught.exception.message, "AI service is temporarily busy. Please try again in a moment.")


if __name__ == "__main__":
    unittest.main()
