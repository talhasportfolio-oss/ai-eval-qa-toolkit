"""Small JSON POST helper built on ``urllib.request``."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from ai_eval_qa.errors import AdapterError


def post_json(
    url: str,
    headers: dict[str, str],
    payload: dict[str, Any],
    timeout: float = 60.0,
) -> dict[str, Any]:
    """POST ``payload`` as JSON and return the decoded object."""
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:500]
        raise AdapterError(f"HTTP {exc.code} from {url}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise AdapterError(f"Request to {url} failed: {exc.reason}") from exc
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise AdapterError(f"Response from {url} was not valid JSON.") from exc
    if not isinstance(parsed, dict):
        raise AdapterError(f"Response from {url} was not a JSON object.")
    return parsed
