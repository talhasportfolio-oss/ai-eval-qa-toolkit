"""JSON API and static files for the local run dashboard.

Binds to 127.0.0.1 unless you pass another host. Prompt text can include
customer details, so the default is the loopback interface. Model output is
returned as JSON and the page inserts it with textContent, not as HTML.
"""

from __future__ import annotations

import json
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from ai_eval_qa.baseline import compare_runs, comparison_to_dict
from ai_eval_qa.storage import RunStore

STATIC_DIR = Path(__file__).resolve().parent / "static"

_CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
}


class DashboardServer(ThreadingHTTPServer):
    """HTTP server that keeps the database path for its handler."""

    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, server_address: tuple[str, int], db_path: str | Path) -> None:
        self.db_path = str(db_path)
        super().__init__(server_address, DashboardHandler)


class DashboardHandler(BaseHTTPRequestHandler):
    """GET routes for the API and the static page. Other methods are rejected."""

    server: DashboardServer

    def do_GET(self) -> None:  # noqa: N802 - stdlib handler name
        try:
            self._get()
        except BrokenPipeError:
            return
        except Exception as exc:  # the page should see a JSON error, not a traceback
            traceback.print_exc()
            self._send(500, {"error": f"{type(exc).__name__}: {exc}"}, json_body=True)

    def do_POST(self) -> None:  # noqa: N802
        self._send(405, {"error": "Only GET is supported."}, json_body=True)

    def do_PUT(self) -> None:  # noqa: N802
        self._send(405, {"error": "Only GET is supported."}, json_body=True)

    def do_DELETE(self) -> None:  # noqa: N802
        self._send(405, {"error": "Only GET is supported."}, json_body=True)

    def log_message(self, fmt: str, *args) -> None:
        # The terminal is for the URL and for tracebacks. Request lines drown that out.
        return

    def _get(self) -> None:
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        query = parse_qs(parsed.query)
        if path == "/api/runs":
            self._runs(query)
            return
        if path.startswith("/api/runs/"):
            self._run_detail(path.removeprefix("/api/runs/"))
            return
        if path == "/api/compare":
            self._compare(query)
            return
        if path == "/api/baselines":
            self._baselines()
            return
        if path == "/favicon.ico":
            # Browsers ask for this even when the page links an SVG icon.
            self.send_response(204)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if path.startswith("/api/"):
            self._send(404, {"error": "Not found."}, json_body=True)
            return
        self._static(path)

    def _store(self) -> RunStore:
        return RunStore(self.server.db_path)

    def _runs(self, query: dict[str, list[str]]) -> None:
        raw_limit = query.get("limit", ["100"])[0]
        try:
            limit = int(raw_limit)
        except (TypeError, ValueError):
            self._send(400, {"error": "limit must be an integer."}, json_body=True)
            return
        if limit < 1:
            self._send(400, {"error": "limit must be at least 1."}, json_body=True)
            return
        runs = [run.to_summary() for run in self._store().list_runs(limit)]
        self._send(200, {"runs": runs}, json_body=True)

    def _run_detail(self, raw_id: str) -> None:
        run_id = _parse_id(raw_id)
        if run_id is None:
            self._send(400, {"error": "Run id must be an integer."}, json_body=True)
            return
        run = self._store().get_run(run_id)
        if run is None:
            self._send(404, {"error": f"Run {run_id} was not found."}, json_body=True)
            return
        self._send(200, run.to_detail(), json_body=True)

    def _baselines(self) -> None:
        baselines = [item.to_dict() for item in self._store().list_baselines()]
        self._send(200, {"baselines": baselines}, json_body=True)

    def _compare(self, query: dict[str, list[str]]) -> None:
        base_id = _parse_id(query.get("base", [None])[0])
        head_id = _parse_id(query.get("head", [None])[0])
        if base_id is None or head_id is None:
            self._send(400, {"error": "base and head must be run ids."}, json_body=True)
            return
        try:
            max_drop = float(query.get("max_pass_rate_drop", ["0"])[0])
            max_p95 = float(query.get("max_p95_increase", ["0.2"])[0])
        except (TypeError, ValueError):
            self._send(400, {"error": "Thresholds must be numbers."}, json_body=True)
            return
        if max_drop < 0 or max_p95 < 0:
            self._send(400, {"error": "Thresholds cannot be negative."}, json_body=True)
            return
        store = self._store()
        base = store.get_run(base_id)
        head = store.get_run(head_id)
        if base is None or head is None:
            missing = base_id if base is None else head_id
            self._send(404, {"error": f"Run {missing} was not found."}, json_body=True)
            return
        comparison = compare_runs(
            base,
            head,
            max_pass_rate_drop=max_drop,
            max_p95_increase=max_p95,
        )
        self._send(200, comparison_to_dict(base, head, comparison), json_body=True)

    def _static(self, path: str) -> None:
        target = resolve_static(path)
        if target is None:
            self._send(404, b"Not found.\n", content_type="text/plain; charset=utf-8")
            return
        content_type = _CONTENT_TYPES.get(target.suffix, "application/octet-stream")
        self._send(200, target.read_bytes(), content_type=content_type)

    def _send(
        self,
        status: int,
        body: dict | list | bytes,
        *,
        json_body: bool = False,
        content_type: str | None = None,
    ) -> None:
        if json_body:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            content_type = "application/json; charset=utf-8"
        elif isinstance(body, bytes):
            data = body
        else:
            data = str(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type or "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)


def resolve_static(url_path: str) -> Path | None:
    """Map a URL path to a file under the static directory, or return None.

    ``resolve`` plus ``relative_to`` is what stops ``/../`` from leaving the
    static directory.
    """
    relative = url_path.lstrip("/")
    if relative in ("", "index.html"):
        relative = "index.html"
    root = STATIC_DIR.resolve()
    candidate = (root / relative).resolve()
    try:
        candidate.relative_to(root)
    except ValueError:
        return None
    if not candidate.is_file():
        return None
    return candidate


def make_server(db_path: str | Path, host: str = "127.0.0.1", port: int = 8765) -> DashboardServer:
    """Build a server. Use port 0 in tests and read ``server_address`` after."""
    return DashboardServer((host, port), db_path)


def serve(db_path: str | Path, host: str = "127.0.0.1", port: int = 8765) -> None:
    """Serve until Ctrl+C. Prints the URL it actually bound."""
    server = make_server(db_path, host, port)
    bound_host, bound_port = server.server_address[:2]
    if isinstance(bound_host, bytes):
        bound_host = bound_host.decode("utf-8", errors="replace")
    print(f"Dashboard: {_url(str(bound_host), int(bound_port))}")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()


def _url(host: str, port: int) -> str:
    if ":" in host:
        return f"http://[{host}]:{port}/"
    return f"http://{host}:{port}/"


def _parse_id(value: str | None) -> int | None:
    if value is None or not str(value).isdigit():
        return None
    return int(value)
