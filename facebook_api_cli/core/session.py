from __future__ import annotations

import threading


class FbSession:
    """Holds Facebook session credentials used by helper extractors."""

    def __init__(
        self,
        cookie_string: str = "",
        fb_dtsg: str = "",
        user_agent: str = "Mozilla/5.0",
    ) -> None:
        self._lock = threading.Lock()
        self._cookie_string = cookie_string
        self._fb_dtsg = fb_dtsg
        self._user_agent = user_agent

    @property
    def cookie_string(self) -> str:
        with self._lock:
            return self._cookie_string

    @property
    def fb_dtsg(self) -> str:
        with self._lock:
            return self._fb_dtsg

    @property
    def user_agent(self) -> str:
        with self._lock:
            return self._user_agent

    @property
    def cookies(self) -> dict[str, str]:
        with self._lock:
            cookie_string = self._cookie_string
        if not cookie_string:
            return {}
        cookies: dict[str, str] = {}
        for part in cookie_string.split(";"):
            part = part.strip()
            if "=" not in part:
                continue
            key, _, value = part.partition("=")
            cookies[key.strip()] = value.strip()
        return cookies

    @property
    def user_id(self) -> str:
        return self.cookies.get("c_user", "0")

