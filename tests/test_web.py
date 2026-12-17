"""HTTP API for the local dashboard."""

from __future__ import annotations

import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from ai_eval_qa.adapters.mock import MockAdapter
from ai_eval_qa.loader import suite_from_mapping
from ai_eval_qa.runner import run_suites
from ai_eval_qa.storage import RunStore
from ai_eval_qa.web.server import make_server, resolve_static


def _suite(output: str):
    return suite_from_mapping(
        {
            "name": "Dashboard",
            "cases": [
                {
                    "id": "answer",
                    "prompt": "Say yes, and do not leak a customer email.",
                    "locale": "en-GB",
                    "tags": ["support"],
                    "rubric": "The reply should agree.",
                    "mock_output": output,
                    "assertions": {"required_keywords": ["yes"]},
                }
            ],
        }
    )


class WebApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "history.db"
        store = RunStore(self.db_path)
        self.base_id = store.save_run(run_suites([_suite("yes")], MockAdapter(latency_ms=10)))
        self.head_id = store.save_run(run_suites([_suite("no")], MockAdapter(latency_ms=40)))
        store.save_baseline("known-good", self.base_id)
        self.server = make_server(self.db_path, "127.0.0.1", 0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.port = self.server.server_address[1]

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(5)
        self._tmp.cleanup()

    def test_runs_detail_baselines_and_compare(self) -> None:
        index = self._request("GET", "/")
        self.assertEqual(index.status, 200)
        self.assertIn(b"ai-eval-qa", index.body)
        self.assertIn(b"styles.css", index.body)
        css = self._request("GET", "/styles.css")
        self.assertEqual(css.status, 200)
        self.assertIn(b"--bg", css.body)
        script = self._request("GET", "/app.js")
        self.assertEqual(script.status, 200)
        self.assertIn(b"textContent", script.body)

        runs = self._json("GET", "/api/runs")
        self.assertEqual([item["id"] for item in runs["runs"]], [self.head_id, self.base_id])
        self.assertEqual(runs["runs"][0]["failed"], 1)

        detail = self._json("GET", f"/api/runs/{self.base_id}")
        self.assertEqual(detail["cases"][0]["prompt"], "Say yes, and do not leak a customer email.")
        self.assertEqual(detail["cases"][0]["output"], "yes")
        self.assertTrue(detail["cases"][0]["checks"])

        baselines = self._json("GET", "/api/baselines")
        self.assertEqual(baselines["baselines"][0]["name"], "known-good")
        self.assertEqual(baselines["baselines"][0]["run_id"], self.base_id)

        compared = self._json("GET", f"/api/compare?base={self.base_id}&head={self.head_id}")
        self.assertTrue(compared["regressed"])
        kinds = {item["kind"] for item in compared["regressions"]}
        self.assertIn("case", kinds)
        self.assertEqual(compared["cases"][0]["base_output"], "yes")
        self.assertEqual(compared["cases"][0]["head_output"], "no")
        self.assertEqual(compared["cases"][0]["status"], "regression")

    def test_errors_and_path_traversal(self) -> None:
        missing = self._request("GET", "/api/runs/999")
        self.assertEqual(missing.status, 404)
        self.assertIn(b"not found", missing.body.lower())
        bad = self._request("GET", "/api/compare?base=nope&head=1")
        self.assertEqual(bad.status, 400)
        posted = self._request("POST", "/api/runs")
        self.assertEqual(posted.status, 405)
        escaped = self._request("GET", "/%2e%2e/%2e%2e/pyproject.toml")
        self.assertEqual(escaped.status, 404)
        icon = self._request("GET", "/favicon.ico")
        self.assertEqual(icon.status, 204)
        svg = self._request("GET", "/favicon.svg")
        self.assertEqual(svg.status, 200)
        self.assertIn(b"<svg", svg.body)
        self.assertIsNone(resolve_static("/../pyproject.toml"))
        self.assertIsNotNone(resolve_static("/index.html"))

    def _json(self, method: str, path: str) -> dict:
        response = self._request(method, path)
        self.assertEqual(response.status, 200, response.body)
        return json.loads(response.body.decode("utf-8"))

    def _request(self, method: str, path: str):
        url = f"http://127.0.0.1:{self.port}{path}"
        request = urllib.request.Request(url, method=method)
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return _Response(response.status, response.read())
        except urllib.error.HTTPError as exc:
            return _Response(exc.code, exc.read())


class _Response:
    def __init__(self, status: int, body: bytes) -> None:
        self.status = status
        self.body = body


if __name__ == "__main__":
    unittest.main()
