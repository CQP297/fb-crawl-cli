from __future__ import annotations

import random
import time
from typing import Any

import requests

GRAPHQL_URL = "https://www.facebook.com/api/graphql/"

_RETRY_STATUS_CODES = {429, 403, 503, 502, 500}


def _is_ip_blocked(status_code: int, response_text: str = "") -> bool:
    if status_code in (403, 429):
        return True
    blocked_phrases = ("checkpoint", "login", "blocked", "rate limit")
    lowered = response_text.lower()
    return any(phrase in lowered for phrase in blocked_phrases)


class HttpClient:
    """HTTP client with retry and backoff for Facebook endpoints."""

    def __init__(
        self,
        proxies: dict[str, str] | None = None,
        max_retries: int = 5,
        base_timeout: int = 30,
    ) -> None:
        self.proxies = proxies
        self.max_retries = max_retries
        self.base_timeout = base_timeout
        self._session = requests.Session()

    def post(
        self,
        url: str,
        headers: dict[str, str],
        data: Any,
        cookies: dict[str, str] | None = None,
    ) -> requests.Response:
        last_error: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                response = self._session.post(
                    url,
                    headers=headers,
                    data=data,
                    proxies=self.proxies,
                    cookies=cookies,
                    timeout=self.base_timeout,
                )
                if response.status_code == 200:
                    return response
                if response.status_code in _RETRY_STATUS_CODES or _is_ip_blocked(
                    response.status_code, response.text
                ):
                    if attempt < self.max_retries:
                        time.sleep(self._backoff(attempt))
                    continue
                raise RuntimeError(f"HTTP {response.status_code}: {response.text[:300]}")
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                if attempt < self.max_retries:
                    time.sleep(self._backoff(attempt))
        raise RuntimeError(f"HttpClient: failed after {self.max_retries} attempts for {url}: {last_error}")

    def get(
        self,
        url: str,
        headers: dict[str, str] | None = None,
        cookies: dict[str, str] | None = None,
    ) -> requests.Response:
        return self._session.get(
            url,
            headers=headers or {},
            cookies=cookies,
            proxies=self.proxies,
            timeout=self.base_timeout,
        )

    @staticmethod
    def _backoff(attempt: int) -> float:
        base = 2**attempt
        jitter = random.uniform(0, base * 0.3)
        return base + jitter

