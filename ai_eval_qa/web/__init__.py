"""Local dashboard for run history. Stdlib HTTP server, no extra packages."""

from ai_eval_qa.web.server import make_server, serve

__all__ = ["make_server", "serve"]
