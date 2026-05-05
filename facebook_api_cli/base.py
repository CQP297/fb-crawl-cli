from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

GRAPHQL_URL = "https://www.facebook.com/api/graphql/"
DEFAULT_CONFIG_PATH = Path("config.json")
DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


@dataclass
class FacebookApiConfig:
    # Required fields (must be provided)
    cookie_string: str
    fb_dtsg: str
    lsd: str
    doc_id: str
    # Optional fields (with defaults)
    graphql_form_params: dict[str, str] | None = None
    graphql_template_params: dict[str, str] | None = None
    user_agent: str = DEFAULT_USER_AGENT
    proxy: str | None = None
    timeout_seconds: int = 30
    max_retries: int = 3
    delay_seconds: float = 1.0
    output_dir: str = "outputs"
    save_raw: bool = True
    save_parsed: bool = True

    @property
    def cookies(self) -> dict[str, str]:
        return parse_cookie_string(self.cookie_string)

    @property
    def user_id(self) -> str:
        return self.cookies.get("c_user", "0")

    @property
    def proxies(self) -> dict[str, str] | None:
        if not self.proxy:
            return None
        return {"http": self.proxy, "https": self.proxy}


def load_config(path: str | Path = DEFAULT_CONFIG_PATH) -> FacebookApiConfig:
    cfg_path = Path(path)
    if not cfg_path.exists():
        raise FileNotFoundError(
            f"Config not found: {cfg_path}\n"
            f"\nTo create config with required credentials from curl:\n"
            f"  1. Copy a Facebook GraphQL request from Browser DevTools\n"
            f"  2. Run: facebook-api-cli auth extract-curl --curl-file request.curl\n"
            f"  3. Or: facebook-api-cli auth parse-curl --curl-file request.curl\n"
            f"\nRequired fields: cookie_string, fb_dtsg, lsd, doc_id"
        )
    data = json.loads(cfg_path.read_text(encoding="utf-8"))
    allowed = FacebookApiConfig.__dataclass_fields__.keys()
    try:
        return FacebookApiConfig(**{k: v for k, v in data.items() if k in allowed})
    except TypeError as exc:
        raise RuntimeError(
            f"Missing required config fields. {str(exc)}\n"
            f"\nRequired fields: cookie_string, fb_dtsg, lsd, doc_id\n"
            f"To extract from curl: facebook-api-cli auth extract-curl --curl-file request.curl"
        ) from exc


def save_config(config: FacebookApiConfig, path: str | Path = DEFAULT_CONFIG_PATH) -> None:
    cfg_path = Path(path)
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    cfg_path.write_text(
        json.dumps(asdict(config), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def parse_cookie_string(cookie_string: str) -> dict[str, str]:
    cookies: dict[str, str] = {}
    for part in (cookie_string or "").split(";"):
        part = part.strip()
        if "=" not in part:
            continue
        key, _, value = part.partition("=")
        cookies[key.strip()] = value.strip()
    return cookies


def cookie_string_from_dict(cookies: dict[str, str]) -> str:
    return ";".join(f"{k}={v}" for k, v in cookies.items())


def mask_value(value: str, *, left: int = 8, right: int = 4) -> str:
    if not value:
        return ""
    if len(value) <= left + right + 3:
        return "*" * len(value)
    return f"{value[:left]}...{value[-right:]}"


def now_slug() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def base_graphql_headers(
    config: FacebookApiConfig,
    *,
    friendly_name: str,
    referer: str = "https://www.facebook.com/",
    lsd: str | None = None,
) -> dict[str, str]:
    headers = {
        "accept": "*/*",
        "accept-language": "en-US,en;q=0.9,vi;q=0.8",
        "content-type": "application/x-www-form-urlencoded",
        "origin": "https://www.facebook.com",
        "referer": referer,
        "user-agent": config.user_agent or DEFAULT_USER_AGENT,
        "x-fb-friendly-name": friendly_name,
    }
    header_lsd = lsd or config.lsd
    if header_lsd:
        headers["x-fb-lsd"] = header_lsd
    return headers


def html_headers(config: FacebookApiConfig, referer: str = "https://www.facebook.com/") -> dict[str, str]:
    return {
        "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "accept-language": "en-US,en;q=0.9,vi;q=0.8",
        "referer": referer,
        "user-agent": config.user_agent or DEFAULT_USER_AGENT,
    }


def base_payload(config: FacebookApiConfig, *, doc_id: str, variables: dict[str, Any]) -> dict[str, str]:
    user_id = config.user_id
    payload = dict(config.graphql_form_params or {})
    payload.update({
        "av": user_id,
        "__user": user_id,
        "__a": "1",
        "fb_dtsg": config.fb_dtsg or "",
        "doc_id": doc_id,
        "variables": json.dumps(variables, ensure_ascii=False),
    })
    if config.lsd:
        payload["lsd"] = config.lsd
    return payload


class FacebookRequester:
    def __init__(self, config: FacebookApiConfig) -> None:
        self.config = config
        self.session = requests.Session()

    def post_graphql(self, *, headers: dict[str, str], data: dict[str, str]) -> requests.Response:
        last_error: Exception | None = None
        for attempt in range(1, self.config.max_retries + 1):
            try:
                response = self.session.post(
                    GRAPHQL_URL,
                    headers=headers,
                    data=data,
                    cookies=self.config.cookies or None,
                    proxies=self.config.proxies,
                    timeout=self.config.timeout_seconds,
                )
                if response.status_code == 200:
                    return response
                last_error = RuntimeError(f"HTTP {response.status_code}: {response.text[:300]}")
            except Exception as exc:  # noqa: BLE001
                last_error = exc
            if attempt < self.config.max_retries:
                time.sleep(self.config.delay_seconds * attempt)
        raise RuntimeError(f"Facebook GraphQL request failed: {last_error}")

    def get_html(self, url: str, *, headers: dict[str, str] | None = None) -> requests.Response:
        last_error: Exception | None = None
        for attempt in range(1, self.config.max_retries + 1):
            try:
                response = self.session.get(
                    url,
                    headers=headers or html_headers(self.config),
                    cookies=self.config.cookies or None,
                    proxies=self.config.proxies,
                    timeout=self.config.timeout_seconds,
                )
                if response.status_code == 200:
                    return response
                last_error = RuntimeError(f"HTTP {response.status_code}: {response.text[:300]}")
            except Exception as exc:  # noqa: BLE001
                last_error = exc
            if attempt < self.config.max_retries:
                time.sleep(self.config.delay_seconds * attempt)
        raise RuntimeError(f"Facebook HTML request failed: {last_error}")


def output_path(config: FacebookApiConfig, command: str, suffix: str) -> Path:
    out_dir = Path(config.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    return out_dir / f"{command}_{now_slug()}.{suffix}"


def save_raw_response(config: FacebookApiConfig, command: str, text: str) -> str | None:
    if not config.save_raw:
        return None
    path = output_path(config, command, "raw.txt")
    path.write_text(text, encoding="utf-8")
    return str(path)


def save_json_output(
    config: FacebookApiConfig, command: str, data: dict[str, Any], output: str | None = None
) -> str | None:
    if not config.save_parsed and not output:
        return None
    path = Path(output) if output else output_path(config, command, "json")
    if not path.is_absolute():
        path = Path(config.output_dir) / path if output else path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return str(path)


def write_json_path(path: str | Path, data: dict[str, Any]) -> None:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def build_result_envelope(
    *,
    request_type: str,
    doc_id: str | None,
    friendly_name: str | None,
    variables: dict[str, Any],
    status_code: int,
    raw_path: str | None,
    parsed: dict[str, Any],
    url: str = GRAPHQL_URL,
) -> dict[str, Any]:
    return {
        "request": {
            "type": request_type,
            "url": url,
            "doc_id": doc_id,
            "friendly_name": friendly_name,
            "variables": variables,
        },
        "response": {
            "status_code": status_code,
            "raw_path": raw_path,
            "parsed_path": None,
        },
        "parsed": parsed,
    }
