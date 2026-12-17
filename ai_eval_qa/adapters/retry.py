"""Retry a provider call when it is rate-limiting or returning a 5xx.

A 401 or a 400 is the caller's problem and is raised on the first attempt.
The wait doubles each time. There is no jitter, so a test can record the
exact delays by passing its own ``sleep``.
"""

from __future__ import annotations

import re
import time
from typing import Any, Callable

from ai_eval_qa.errors import AdapterError, TransientHTTPError

_STATUS = re.compile(r"^HTTP (\d{3})\b")


def call_with_retry(
    transport: Callable[..., dict[str, Any]],
    url: str,
    headers: dict[str, str],
    payload: dict[str, Any],
    timeout: float,
    *,
    max_retries: int = 2,
    base_delay: float = 0.5,
    sleep: Callable[[float], None] = time.sleep,
) -> dict[str, Any]:
    """Call ``transport`` and retry transient HTTP failures.

    ``max_retries`` is the number of extra attempts after the first one.
    """
    if max_retries < 0:
        raise AdapterError("max_retries cannot be negative.")
    attempt = 0
    while True:
        try:
            return transport(url, headers, payload, timeout)
        except TransientHTTPError as exc:
            error: AdapterError = exc
        except AdapterError as exc:
            if _transient_status(exc) is None:
                raise
            error = exc
        if attempt >= max_retries:
            raise error
        sleep(base_delay * (2**attempt))
        attempt += 1


def _transient_status(exc: AdapterError) -> int | None:
    match = _STATUS.match(str(exc))
    if match is None:
        return None
    code = int(match.group(1))
    if code == 429 or 500 <= code <= 599:
        return code
    return None
