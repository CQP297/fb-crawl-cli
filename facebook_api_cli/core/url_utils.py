from __future__ import annotations

import base64
import re
from html import unescape
from urllib.parse import parse_qs, urlparse

from facebook_api_cli.core.http_client import HttpClient
from facebook_api_cli.core.session import FbSession

_REEL_RE = re.compile(r"/reel/(\d+)", re.I)
_UZPF_RE = re.compile(r'"storyID"\s*:\s*"(Uzpf[^"\\]+)"')

_PAGE_ID_PATTERNS = (
    re.compile(r"/profile\.php\?id=(\d+)", re.I),
    re.compile(r"[?&]id=(\d+)\b", re.I),
    re.compile(r"/pages/[^/]+/(\d+)\b", re.I),
    re.compile(r"/pg/[^/?#]+-(\d+)\b", re.I),
)

_PAGE_ID_HTML_PATTERNS = (
    re.compile(r'"pageID"\s*:\s*"(\d+)"'),
    re.compile(r'"page_id"\s*:\s*"(\d+)"'),
    re.compile(r'"profile_id"\s*:\s*"(\d+)"'),
    re.compile(r'"entity_id"\s*:\s*"(\d+)"'),
    re.compile(r'"delegate_page_id"\s*:\s*"(\d+)"'),
    re.compile(r"fb://page/\?id=(\d+)"),
)

_HTML_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept-Language": "en-US,en;q=0.9",
}


def _extract_page_id_from_text(text: str) -> str | None:
    for pattern in _PAGE_ID_HTML_PATTERNS:
        match = pattern.search(text)
        if match:
            return match.group(1)
    return None


def _extract_page_id_from_url(url: str) -> str | None:
    for pattern in _PAGE_ID_PATTERNS:
        match = pattern.search(url)
        if match:
            return match.group(1)
    parsed = urlparse(url)
    query = parse_qs(parsed.query)
    id_values = query.get("id")
    if id_values:
        candidate = str(id_values[0])
        if candidate.isdigit():
            return candidate
    return None


def extract_page_id_from_url(url: str, http: HttpClient, session: FbSession) -> str | None:
    direct = _extract_page_id_from_url(url)
    if direct:
        return direct

    try:
        response = http.get(url, headers=_HTML_HEADERS, cookies=session.cookies or None)
    except Exception:  # noqa: BLE001
        return None

    html = response.text
    html_match = _extract_page_id_from_text(html)
    if html_match:
        return html_match

    og_match = re.search(r'<meta property="og:url" content="([^"]+)"', html)
    if og_match:
        og_url = unescape(og_match.group(1))
        return _extract_page_id_from_url(og_url)
    return None


def best_relay_story_id_for_post(html: str, post_id: str, url: str) -> str | None:
    matches = list(_UZPF_RE.finditer(html))
    if not matches:
        return None
    if len(matches) == 1:
        return matches[0].group(1)

    anchors: list[int] = []
    pfbid_match = re.search(r"/posts/(pfbid[A-Za-z0-9_-]+)", url)
    if pfbid_match:
        token = pfbid_match.group(1)
        position = html.find(token)
        if position >= 0:
            anchors.append(position)

    for match in re.finditer(re.escape(post_id), html):
        anchors.append(match.start())

    if not anchors:
        return matches[0].group(1)

    def score(match: re.Match[str]) -> int:
        midpoint = (match.start() + match.end()) // 2
        return min(abs(midpoint - anchor) for anchor in anchors)

    return min(matches, key=score).group(1)


def extract_reel_fanpage_id(url: str) -> str | None:
    match = _REEL_RE.search(url)
    return match.group(1) if match else None


def extract_regular_post_fanpage_id(
    url: str,
    http: HttpClient,
    session: FbSession,
) -> tuple[str | None, str | None]:
    try:
        response = http.get(url, headers=_HTML_HEADERS, cookies=session.cookies or None)
        html = response.text
    except Exception:  # noqa: BLE001
        return None, None

    relay_story_id: str | None = None
    uzpf_match = _UZPF_RE.search(html)
    if uzpf_match:
        relay_story_id = uzpf_match.group(1)

    if session.cookies:
        story_id_match = re.search(r'"storyID":"([^"]+)"', html)
        if story_id_match:
            raw_story = story_id_match.group(1)
            if not relay_story_id and raw_story.startswith("Uzpf"):
                relay_story_id = raw_story
            try:
                decoded = base64.b64decode(raw_story).decode("utf-8")
                parts = decoded.split(":")
                if len(parts) >= 2:
                    return parts[-1], relay_story_id
            except Exception:  # noqa: BLE001
                pass

    og_match = re.search(r'<meta property="og:url" content="([^"]+)"', html)
    if og_match:
        og_url = unescape(og_match.group(1))
        post_match = re.search(r"/posts/(?:[^/]+/)?(\d+)", og_url) or re.search(
            r"story_fbid=(\d+)", og_url
        )
        if post_match:
            post_id = post_match.group(1)
            relay = best_relay_story_id_for_post(html, post_id, url) or relay_story_id
            return post_id, relay

    return None, relay_story_id

