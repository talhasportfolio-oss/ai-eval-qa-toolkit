"""Mock and HTTP model adapters."""

from __future__ import annotations

import io
import json
import os
import unittest
import urllib.error
import urllib.request
from email.message import Message
from unittest import mock

from ai_eval_qa.adapters import create_adapter
from ai_eval_qa.adapters.anthropic import AnthropicAdapter
from ai_eval_qa.adapters.http import post_json
from ai_eval_qa.adapters.openai import OpenAIAdapter
from ai_eval_qa.errors import AdapterError, TransientHTTPError


class AdapterTests(unittest.TestCase):
    def test_openai_request_and_usage(self) -> None:
        captured = {}

        def transport(url, headers, payload, timeout):
            captured["url"] = url
            captured["headers"] = headers
            captured["payload"] = payload
            captured["timeout"] = timeout
            return {
                "choices": [{"message": {"content": "Hello from the model."}}],
                "usage": {"prompt_tokens": 11, "completion_tokens": 4},
            }

        adapter = OpenAIAdapter(api_key="sk-test", model="gpt-4o-mini", timeout=15, transport=transport)
        response = adapter.complete("Say hello", system="Be brief")
        self.assertEqual(response.text, "Hello from the model.")
        self.assertEqual(response.prompt_tokens, 11)
        self.assertEqual(response.completion_tokens, 4)
        self.assertGreaterEqual(response.latency_ms, 0)
        self.assertEqual(captured["url"], "https://api.openai.com/v1/chat/completions")
        self.assertEqual(captured["headers"]["Authorization"], "Bearer sk-test")
        self.assertEqual(captured["payload"]["temperature"], 0)
        self.assertEqual(captured["payload"]["messages"][0], {"role": "system", "content": "Be brief"})
        self.assertEqual(captured["payload"]["messages"][1]["role"], "user")
        self.assertEqual(captured["timeout"], 15)
        self.assertNotIn("sk-test", response.text)

    def test_openai_estimates_tokens_when_usage_is_absent(self) -> None:
        def transport(url, headers, payload, timeout):
            del url, headers, payload, timeout
            return {"choices": [{"message": {"content": "abcd"}}]}

        response = OpenAIAdapter(api_key="sk-test", transport=transport).complete("hi")
        self.assertEqual(response.completion_tokens, 1)

    def test_openai_rejects_a_body_without_choices(self) -> None:
        def transport(url, headers, payload, timeout):
            del url, headers, payload, timeout
            return {"choices": []}

        adapter = OpenAIAdapter(api_key="sk-test", transport=transport)
        with self.assertRaises(AdapterError):
            adapter.complete("hi")

    def test_anthropic_request_shape(self) -> None:
        captured = {}

        def transport(url, headers, payload, timeout):
            captured["url"] = url
            captured["headers"] = headers
            captured["payload"] = payload
            del timeout
            return {
                "content": [{"type": "text", "text": "Bonjour."}],
                "usage": {"input_tokens": 6, "output_tokens": 2},
            }

        adapter = AnthropicAdapter(api_key="ant-test", model="claude-3-5-haiku-latest", transport=transport)
        response = adapter.complete("Say hello", system="Be brief")
        self.assertEqual(response.text, "Bonjour.")
        self.assertEqual(response.prompt_tokens, 6)
        self.assertEqual(response.completion_tokens, 2)
        self.assertEqual(captured["url"], "https://api.anthropic.com/v1/messages")
        self.assertEqual(captured["headers"]["x-api-key"], "ant-test")
        self.assertEqual(captured["headers"]["anthropic-version"], "2023-06-01")
        self.assertEqual(captured["payload"]["system"], "Be brief")
        self.assertEqual(captured["payload"]["messages"], [{"role": "user", "content": "Say hello"}])
        self.assertNotIn("ant-test", response.text)

    def test_missing_api_keys(self) -> None:
        env = os.environ.copy()
        env.pop("OPENAI_API_KEY", None)
        env.pop("ANTHROPIC_API_KEY", None)
        with mock.patch.dict(os.environ, env, clear=True):
            with self.assertRaises(AdapterError) as openai_error:
                OpenAIAdapter()
            with self.assertRaises(AdapterError) as anthropic_error:
                AnthropicAdapter()
        self.assertIn("OPENAI_API_KEY", str(openai_error.exception))
        self.assertIn("ANTHROPIC_API_KEY", str(anthropic_error.exception))

    def test_create_adapter_names(self) -> None:
        self.assertEqual(create_adapter("mock").name, "mock")
        self.assertEqual(create_adapter("mock", model="demo").model, "demo")
        with self.assertRaises(AdapterError):
            create_adapter("other")

    def test_post_json_http_and_url_errors(self) -> None:
        http_error = urllib.error.HTTPError(
            url="https://api.openai.com/v1/chat/completions",
            code=401,
            msg="Unauthorized",
            hdrs=Message(),
            fp=io.BytesIO(b'{"error":"bad key"}'),
        )
        with mock.patch("urllib.request.urlopen", side_effect=http_error):
            with self.assertRaises(AdapterError) as caught:
                post_json("https://api.openai.com/v1/chat/completions", {}, {"model": "x"})
        self.assertIn("401", str(caught.exception))
        self.assertNotIn("Bearer", str(caught.exception))

        with mock.patch("urllib.request.urlopen", side_effect=urllib.error.URLError("offline")):
            with self.assertRaises(AdapterError) as offline:
                post_json("https://api.anthropic.com/v1/messages", {}, {"model": "x"})
        self.assertIn("offline", str(offline.exception))

    def test_post_json_decodes_a_success_body(self) -> None:
        class _Response:
            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, traceback):
                return False

            def read(self):
                return b'{"ok": true}'

        def fake_urlopen(request, timeout):
            self.assertIsInstance(request, urllib.request.Request)
            self.assertEqual(json.loads(request.data.decode("utf-8")), {"hello": "world"})
            self.assertEqual(timeout, 5)
            return _Response()

        with mock.patch("urllib.request.urlopen", fake_urlopen):
            body = post_json("https://example.test/v1", {"Content-Type": "application/json"}, {"hello": "world"}, timeout=5)
        self.assertEqual(body, {"ok": True})

    def test_post_json_marks_429_and_503_as_transient(self) -> None:
        for code in (429, 503):
            http_error = urllib.error.HTTPError(
                url="https://api.openai.com/v1/chat/completions",
                code=code,
                msg="no",
                hdrs=Message(),
                fp=io.BytesIO(b"busy"),
            )
            with mock.patch("urllib.request.urlopen", side_effect=http_error):
                with self.assertRaises(TransientHTTPError) as caught:
                    post_json("https://api.openai.com/v1/chat/completions", {}, {"model": "x"})
            self.assertEqual(caught.exception.status, code)
            self.assertIn(str(code), str(caught.exception))

    def test_openai_retries_429_with_backoff_then_succeeds(self) -> None:
        calls = {"n": 0}
        delays: list[float] = []

        def transport(url, headers, payload, timeout):
            del url, headers, payload, timeout
            calls["n"] += 1
            if calls["n"] < 3:
                raise TransientHTTPError(429, "HTTP 429 from https://api.openai.com/v1/chat/completions: slow")
            return {
                "choices": [{"message": {"content": "ok"}}],
                "usage": {"prompt_tokens": 2, "completion_tokens": 1},
            }

        adapter = OpenAIAdapter(
            api_key="sk-test",
            transport=transport,
            max_retries=2,
            retry_base_delay=0.25,
            sleep=delays.append,
        )
        response = adapter.complete("hi")
        self.assertEqual(response.text, "ok")
        self.assertEqual(calls["n"], 3)
        self.assertEqual(delays, [0.25, 0.5])

    def test_openai_does_not_retry_a_401(self) -> None:
        calls = {"n": 0}

        def transport(url, headers, payload, timeout):
            del url, headers, payload, timeout
            calls["n"] += 1
            raise AdapterError("HTTP 401 from https://api.openai.com/v1/chat/completions: no")

        adapter = OpenAIAdapter(api_key="sk-test", transport=transport, max_retries=2, sleep=lambda _delay: None)
        with self.assertRaises(AdapterError) as caught:
            adapter.complete("hi")
        self.assertIn("401", str(caught.exception))
        self.assertEqual(calls["n"], 1)

    def test_anthropic_retries_a_500_then_gives_up(self) -> None:
        calls = {"n": 0}

        def transport(url, headers, payload, timeout):
            del url, headers, payload, timeout
            calls["n"] += 1
            raise TransientHTTPError(500, "HTTP 500 from https://api.anthropic.com/v1/messages: down")

        adapter = AnthropicAdapter(
            api_key="ant-test",
            transport=transport,
            max_retries=2,
            retry_base_delay=0,
            sleep=lambda _delay: None,
        )
        with self.assertRaises(TransientHTTPError):
            adapter.complete("hi")
        self.assertEqual(calls["n"], 3)


if __name__ == "__main__":
    unittest.main()
