from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import parse_qs, unquote

from facebook_api_cli.base import (
    FacebookApiConfig,
    cookie_string_from_dict,
    load_config,
    mask_value,
    parse_cookie_string,
    save_config,
)

STATIC_COOKIES = {
    "ps_l": "1",
    "ps_n": "1",
    "dpr": "1",
    "ar_debug": "1",
}

GRAPHQL_CONTEXT_PARAM_KEYS = {
    "__aaid",
    "__req",
    "__hs",
    "dpr",
    "__ccg",
    "__rev",
    "__s",
    "__hsi",
    "__dyn",
    "__csr",
    "__hsdp",
    "__hblp",
    "__sjsp",
    "__comet_req",
    "jazoest",
    "__spin_r",
    "__spin_b",
    "__spin_t",
    "__jssesw",
    "__crn",
    "fb_api_caller_class",
    "server_timestamps",
}

GRAPHQL_TEMPLATE_PARAM_KEYS = {
    "__aaid",
    "__user",
    "__a",
    "__hs",
    "dpr",
    "__ccg",
    "__comet_req",
    "__crn",
    "fb_api_caller_class",
    "fb_api_req_friendly_name",
    "server_timestamps",
    "av",
}


def parse_curl_form_params(curl_text: str) -> dict[str, list[str]]:
    params: dict[str, list[str]] = {}
    for data_match in re.finditer(
        r"(?:--data-raw|--data-urlencode|--data|-d)\s+['\"]([^'\"]+)['\"]",
        curl_text,
        re.MULTILINE | re.DOTALL,
    ):
        for key, values in parse_qs(
            data_match.group(1).strip(), keep_blank_values=True
        ).items():
            params.setdefault(key, []).extend(values)
    return params


def parse_curl_auth(curl_text: str) -> tuple[str, str, str, str | None]:
    """Extract cookie string, fb_dtsg, lsd, and user-agent from a copied Facebook cURL."""
    cookies_str = ""
    user_agent = None

    cookie_patterns = (
        r"(?:^|\s)-b\s+['\"]([^'\"]+)['\"]",
        r"(?:^|\s)--cookie\s+['\"]([^'\"]+)['\"]",
        r"(?:-H|--header)\s+['\"]cookie:\s*([^'\"]+)['\"]",
        r"(?:-H|--header)\s+['\"]Cookie:\s*([^'\"]+)['\"]",
    )
    for pattern in cookie_patterns:
        match = re.search(pattern, curl_text, re.MULTILINE | re.DOTALL)
        if match:
            cookies_str = match.group(1).strip()
            break

    ua_match = re.search(
        r"(?:-H|--header)\s+['\"]user-agent:\s*([^'\"]+)['\"]", curl_text, re.I
    )
    if ua_match:
        user_agent = ua_match.group(1).strip()

    params = parse_curl_form_params(curl_text)

    lsd = ""
    lsd_header_match = re.search(
        r"(?:-H|--header)\s+['\"]x-fb-lsd:\s*([^'\"]+)['\"]", curl_text, re.I
    )
    if lsd_header_match:
        lsd = lsd_header_match.group(1).strip()
    fb_dtsg = ""
    if "fb_dtsg" in params:
        fb_dtsg = params["fb_dtsg"][-1]
    if not lsd and "lsd" in params:
        lsd = params["lsd"][-1]
    if not fb_dtsg:
        match = re.search(r"fb_dtsg=([^&\s'\"\\\\]+)", curl_text)
        if match:
            fb_dtsg = unquote(match.group(1))
    if not lsd:
        match = re.search(r"lsd=([^&\s'\"\\\\]+)", curl_text)
        if match:
            lsd = unquote(match.group(1))

    if not cookies_str and not fb_dtsg:
        raise ValueError(
            "Could not find cookies (-b/--cookie/-H Cookie) or fb_dtsg in cURL."
        )

    return cookies_str, fb_dtsg, lsd, user_agent


def update_config_auth(
    config_path: str | Path,
    *,
    cookie_string: str | None = None,
    fb_dtsg: str | None = None,
    lsd: str | None = None,
    graphql_form_params: dict[str, str] | None = None,
    graphql_template_params: dict[str, str] | None = None,
    doc_id: str | None = None,
    user_agent: str | None = None,
) -> FacebookApiConfig:
    config = (
        load_config(config_path)
        if Path(config_path).exists()
        else FacebookApiConfig(
            cookie_string="",
            fb_dtsg="",
            lsd="",
            doc_id="26992583990379276",
        )
    )
    if cookie_string is not None:
        config.cookie_string = cookie_string.strip()
    if fb_dtsg is not None:
        config.fb_dtsg = fb_dtsg.strip()
    if lsd is not None:
        config.lsd = lsd.strip()
    if graphql_form_params is not None:
        config.graphql_form_params = graphql_form_params
    if graphql_template_params is not None:
        config.graphql_template_params = graphql_template_params
    if doc_id is not None:
        config.doc_id = doc_id.strip()
    if user_agent:
        config.user_agent = user_agent.strip()
    save_config(config, config_path)
    return config


def parse_curl_to_config(config_path: str | Path, curl_text: str) -> FacebookApiConfig:
    cookie_string, fb_dtsg, lsd, user_agent = parse_curl_auth(curl_text)
    params = parse_curl_form_params(curl_text)

    # Extract template parameters for all requests
    graphql_template_params = {
        key: values[-1]
        for key, values in params.items()
        if key in GRAPHQL_TEMPLATE_PARAM_KEYS and values
    }

    # Extract doc_id
    doc_id = ""
    if "doc_id" in params and params["doc_id"]:
        doc_id = params["doc_id"][-1]

    return update_config_auth(
        config_path,
        cookie_string=cookie_string,
        fb_dtsg=fb_dtsg,
        lsd=lsd,
        graphql_template_params=graphql_template_params,
        doc_id=doc_id,
        user_agent=user_agent,
    )


def auth_summary(config: FacebookApiConfig) -> str:
    cookies = parse_cookie_string(config.cookie_string)
    cookie_preview = (
        mask_value(config.cookie_string, left=32, right=12)
        if config.cookie_string
        else "empty"
    )
    fb_dtsg_str = "found " + mask_value(config.fb_dtsg) if config.fb_dtsg else "empty"
    lsd_str = "found " + mask_value(config.lsd) if config.lsd else "empty"
    return "\n".join(
        [
            f"Cookies: {len(cookies)} pairs",
            f"Cookie preview: {cookie_preview}",
            f"fb_dtsg: {fb_dtsg_str}",
            f"lsd: {lsd_str}",
            f"GraphQL context params: {len(config.graphql_form_params or {})}",
        ]
    )


def extract_curl_auth(curl_text: str) -> dict[str, str]:
    """Extract doc_id, fb_dtsg, and cookies from a copied Facebook cURL.

    Returns a dict with:
    - doc_id: GraphQL query document ID
    - fb_dtsg: Facebook CSRF token
    - cookies: Cookie string from the request
    - lsd: LSD token if present
    """
    params = parse_curl_form_params(curl_text)

    # Extract doc_id
    doc_id = ""
    if "doc_id" in params and params["doc_id"]:
        doc_id = params["doc_id"][-1]

    # Extract fb_dtsg
    fb_dtsg = ""
    if "fb_dtsg" in params and params["fb_dtsg"]:
        fb_dtsg = params["fb_dtsg"][-1]
    if not fb_dtsg:
        match = re.search(r"fb_dtsg=([^&\s'\"\\\\]+)", curl_text)
        if match:
            fb_dtsg = unquote(match.group(1))

    # Extract lsd from header or params
    lsd = ""
    lsd_header_match = re.search(
        r"(?:-H|--header)\s+['\"]x-fb-lsd:\s*([^'\"]+)['\"]", curl_text, re.I
    )
    if lsd_header_match:
        lsd = lsd_header_match.group(1).strip()
    if not lsd and "lsd" in params and params["lsd"]:
        lsd = params["lsd"][-1]

    # Extract cookies
    cookies_str = ""
    cookie_patterns = (
        r"(?:^|\s)-b\s+['\"]([^'\"]+)['\"]",
        r"(?:^|\s)--cookie\s+['\"]([^'\"]+)['\"]",
        r"(?:-H|--header)\s+['\"]cookie:\s*([^'\"]+)['\"]",
        r"(?:-H|--header)\s+['\"]Cookie:\s*([^'\"]+)['\"]",
    )
    for pattern in cookie_patterns:
        match = re.search(pattern, curl_text, re.MULTILINE | re.DOTALL)
        if match:
            cookies_str = match.group(1).strip()
            break

    return {
        "doc_id": doc_id,
        "fb_dtsg": fb_dtsg,
        "lsd": lsd,
        "cookies": cookies_str,
    }
