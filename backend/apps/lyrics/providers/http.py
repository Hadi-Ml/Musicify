"""Shared HTTP plumbing for lyric providers.

Kept deliberately small: one session, a sane UA, a bounded timeout and a single
retry for transient upstream failures. Providers call :func:`fetch_json`, which
tests monkeypatch so no provider test ever touches the network.
"""

from __future__ import annotations

from typing import Any

import requests
from django.conf import settings

DEFAULT_TIMEOUT = 6
RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class HttpError(Exception):
    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


_session: requests.Session | None = None


def get_session() -> requests.Session:
    global _session
    if _session is None:
        session = requests.Session()
        session.headers.update(
            {
                "User-Agent": getattr(
                    settings, "LYRICS_USER_AGENT", "Musicify/0.2 (+https://musicify.local)"
                ),
                "Accept": "application/json",
            }
        )
        _session = session
    return _session


def reset_session() -> None:
    """Drop the cached session (used by tests that change the user agent)."""
    global _session
    _session = None


def fetch_json(
    url: str,
    params: dict[str, Any] | None = None,
    *,
    timeout: int | None = None,
) -> Any:
    """GET a URL and decode JSON, retrying once on transient failures."""
    timeout = timeout or getattr(settings, "LYRICS_HTTP_TIMEOUT", DEFAULT_TIMEOUT)
    session = get_session()
    last_error: Exception | None = None

    for attempt in range(2):
        try:
            response = session.get(url, params=params, timeout=timeout)
        except requests.Timeout:
            last_error = HttpError("request timed out")
            if attempt == 0:
                continue
            raise last_error
        except requests.RequestException as exc:
            raise HttpError(str(exc)) from exc

        if response.status_code in RETRYABLE_STATUS and attempt == 0:
            continue
        if response.status_code >= 400:
            raise HttpError(
                f"upstream returned HTTP {response.status_code}",
                status_code=response.status_code,
            )
        try:
            return response.json()
        except ValueError as exc:
            raise HttpError("upstream returned invalid JSON") from exc

    raise last_error or HttpError("request failed")
