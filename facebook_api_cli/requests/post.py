from __future__ import annotations

import base64
import re
from html import unescape
from typing import Any

from facebook_api_cli.base import (
    FacebookApiConfig,
    FacebookRequester,
    base_graphql_headers,
    build_result_envelope,
    html_headers,
    save_json_output,
    save_raw_response,
    utc_now_iso,
)
from facebook_api_cli.core.url_utils import (
    best_relay_story_id_for_post,
    extract_reel_fanpage_id,
)
from facebook_api_cli.db.serialization import (
    engagement_from_total_only,
    engagement_reactions_dict_from_block,
    reaction_block_from_top_reactions,
    unix_epoch_to_iso_z,
)
from facebook_api_cli.models.post import PostEnvelopeModel
from facebook_api_cli.parsers.common import iter_dicts, parse_first_json
from facebook_api_cli.parsers.permalink_parser import _extract_media_items_from_graphql

SINGLE_POST_DOC_ID = "26468083612825385"
SINGLE_POST_FRIENDLY_NAME = "CometSinglePostDialogQuery"
REACTIONS_DOC_ID = "33437545572555426"
REACTIONS_FRIENDLY_NAME = "CometUFIReactionsDialogQuery"
DEFAULT_REACTION_TYPE_ID = "1635855486666999"

_STORY_ID_RE = re.compile(r'"storyID"\s*:\s*"(Uzpf[^"\\]+)"')
_LSD_TOKEN_RE = re.compile(r'"LSD",\[\],\{"token":"([^"]+)"')
_JAZOEST_RES = (
    re.compile(r'name="jazoest"\s+value="(\d+)"'),
    re.compile(r'name=\\"jazoest\\"\s+value=\\"(\d+)\\"'),
    re.compile(r'"jazoest","(\d+)"'),
)


def _extract_lsd(html: str) -> str | None:
    match = _LSD_TOKEN_RE.search(html)
    return match.group(1) if match else None


def _extract_jazoest(html: str) -> str | None:
    for pattern in _JAZOEST_RES:
        match = pattern.search(html)
        if match:
            return match.group(1)
    return None


def _extract_story_id(html: str) -> str | None:
    match = _STORY_ID_RE.search(html)
    return match.group(1) if match else None


def _extract_post_id_from_url_or_html(url: str, html: str) -> str | None:
    patterns = (
        r"/reel/(\d+)",
        r"story_fbid=(\d+)",
        r"/posts/(?:[^/]+/)?(\d+)",
        r"/videos/(\d+)",
        r"fbid=(\d+)",
    )
    for pattern in patterns:
        match = re.search(pattern, url)
        if match:
            return match.group(1)
    og_match = re.search(r'<meta property="og:url" content="([^"]+)"', html)
    if og_match:
        og_url = unescape(og_match.group(1))
        for pattern in patterns:
            match = re.search(pattern, og_url)
            if match:
                return match.group(1)
    story_match = re.search(r'"post_id"\s*:\s*"?(\d+)"?', html)
    return story_match.group(1) if story_match else None


def build_single_post_payload(
    config: FacebookApiConfig, story_id: str, lsd: str | None, jazoest: str | None
) -> dict[str, str]:
    payload = {
        "av": config.user_id,
        "__user": config.user_id,
        "__a": "1",
        "fb_dtsg": config.fb_dtsg,
        "doc_id": SINGLE_POST_DOC_ID,
        "variables": f'{{"storyID":"{story_id}","shouldChangeRelayUserID":false}}',
        "fb_api_caller_class": "RelayModern",
        "fb_api_req_friendly_name": SINGLE_POST_FRIENDLY_NAME,
        "server_timestamps": "true",
    }
    if lsd:
        payload["lsd"] = lsd
    if jazoest:
        payload["jazoest"] = jazoest
    return payload


def build_reactions_payload(
    config: FacebookApiConfig, post_id: str, lsd: str | None, jazoest: str | None
) -> dict[str, str]:
    feedback_id = base64.b64encode(f"feedback:{post_id}".encode()).decode()
    payload = {
        "av": config.user_id,
        "__user": config.user_id,
        "__a": "1",
        "fb_dtsg": config.fb_dtsg,
        "doc_id": REACTIONS_DOC_ID,
        "variables": (
            f'{{"feedbackTargetID":"{feedback_id}","reactionID":"{DEFAULT_REACTION_TYPE_ID}","scale":2}}'
        ),
        "fb_api_caller_class": "RelayModern",
        "fb_api_req_friendly_name": REACTIONS_FRIENDLY_NAME,
        "server_timestamps": "true",
    }
    if lsd:
        payload["lsd"] = lsd
    if jazoest:
        payload["jazoest"] = jazoest
    return payload


def _as_int(value: Any) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    if isinstance(value, str) and value.isdigit():
        return int(value)
    return None


def _parse_single_post_data(data: dict[str, Any]) -> dict[str, Any]:
    reaction_total = 0
    comments_count = 0
    shares_count = 0
    created_ts = None
    fanpage_id = None
    fanpage_name = None
    content = ""

    for node in iter_dicts(data):
        rc = node.get("reaction_count")
        if isinstance(rc, dict) and (count := _as_int(rc.get("count"))) is not None:
            reaction_total = max(reaction_total, count)
        sc = node.get("share_count")
        if isinstance(sc, dict) and (count := _as_int(sc.get("count"))) is not None:
            shares_count = max(shares_count, count)
        comments = node.get("comments")
        if isinstance(comments, dict) and isinstance(comments.get("total_count"), int):
            comments_count = max(comments_count, comments["total_count"])
        if created_ts is None and isinstance(node.get("creation_time"), int):
            created_ts = node["creation_time"]
        if (
            not content
            and isinstance(node.get("message"), dict)
            and isinstance(node["message"].get("text"), str)
        ):
            content = node["message"]["text"]
        actors = node.get("actors")
        if (
            not fanpage_id
            and isinstance(actors, list)
            and actors
            and isinstance(actors[0], dict)
        ):
            fanpage_id = str(actors[0].get("id") or "") or None
            fanpage_name = actors[0].get("name")
        owning = node.get("owning_profile")
        if isinstance(owning, dict):
            fanpage_id = fanpage_id or (
                str(owning.get("id")) if owning.get("id") else None
            )
            fanpage_name = fanpage_name or owning.get("name")

    return {
        "reaction_total": reaction_total,
        "comments_count": comments_count,
        "shares_count": shares_count,
        "created_at": unix_epoch_to_iso_z(created_ts) if created_ts else None,
        "fanpage_id": fanpage_id,
        "fanpage_name": fanpage_name,
        "content": content,
        "media": _extract_media_items_from_graphql(data),
    }


def _parse_reactions(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    for node in iter_dicts(data):
        top_reactions = node.get("top_reactions")
        if isinstance(top_reactions, dict) and isinstance(
            top_reactions.get("summary"), list
        ):
            return engagement_reactions_dict_from_block(
                reaction_block_from_top_reactions(top_reactions["summary"])
            )
    total = 0
    for node in iter_dicts(data):
        rc = node.get("reaction_count")
        if isinstance(rc, dict) and (count := _as_int(rc.get("count"))) is not None:
            total = max(total, count)
    return engagement_reactions_dict_from_block(engagement_from_total_only(total))


def fetch_post_metadata(
    config: FacebookApiConfig,
    *,
    url: str,
    post_id: str | None = None,
    story_id: str | None = None,
    as_reel: bool = False,
    output: str | None = None,
) -> dict[str, Any]:
    requester = FacebookRequester(config)
    raw_paths: list[str] = []

    html_response = requester.get_html(url, headers=html_headers(config, url))
    html_raw_path = save_raw_response(config, "post-html", html_response.text)
    if html_raw_path:
        raw_paths.append(html_raw_path)

    resolved_post_id = (
        post_id
        or extract_reel_fanpage_id(url)
        or _extract_post_id_from_url_or_html(url, html_response.text)
    )
    resolved_story_id = (
        story_id
        or (
            best_relay_story_id_for_post(html_response.text, resolved_post_id, url)
            if resolved_post_id
            else None
        )
        or _extract_story_id(html_response.text)
    )
    lsd = _extract_lsd(html_response.text)
    jazoest = _extract_jazoest(html_response.text)

    reactions = engagement_reactions_dict_from_block(engagement_from_total_only(0))
    reaction_status = 0
    if resolved_post_id and config.fb_dtsg:
        reaction_payload = build_reactions_payload(
            config, resolved_post_id, lsd, jazoest
        )
        reaction_headers = base_graphql_headers(
            config,
            friendly_name=REACTIONS_FRIENDLY_NAME,
            referer=url,
            lsd=lsd,
        )
        reaction_response = requester.post_graphql(
            headers=reaction_headers, data=reaction_payload
        )
        reaction_status = reaction_response.status_code
        reaction_raw_path = save_raw_response(
            config, "post-reactions", reaction_response.text
        )
        if reaction_raw_path:
            raw_paths.append(reaction_raw_path)
        reaction_json = parse_first_json(reaction_response.text)
        if not reaction_json.get("errors"):
            reactions = _parse_reactions(reaction_json.get("data") or {})

    post_data = {
        "reaction_total": 0,
        "comments_count": 0,
        "shares_count": 0,
        "created_at": None,
        "fanpage_id": None,
        "fanpage_name": None,
        "content": "",
        "media": [],
    }
    single_status = html_response.status_code
    if resolved_story_id and config.fb_dtsg:
        single_payload = build_single_post_payload(
            config, resolved_story_id, lsd, jazoest
        )
        single_headers = base_graphql_headers(
            config,
            friendly_name=SINGLE_POST_FRIENDLY_NAME,
            referer=url,
            lsd=lsd,
        )
        single_response = requester.post_graphql(
            headers=single_headers, data=single_payload
        )
        single_status = single_response.status_code
        single_raw_path = save_raw_response(config, "post-single", single_response.text)
        if single_raw_path:
            raw_paths.append(single_raw_path)
        single_json = parse_first_json(single_response.text)
        if not single_json.get("errors"):
            post_data = _parse_single_post_data(single_json.get("data") or {})

    parsed_item = {
        "post_id": resolved_post_id or "",
        "fanpage_id": post_data.get("fanpage_id"),
        "fanpage_name": post_data.get("fanpage_name"),
        "type": "fanpage_reel" if as_reel else "fanpage_post",
        "content": post_data.get("content") or "",
        "permalink": url,
        "media": post_data.get("media") or [],
        "engagement": {
            "reactions": reactions,
            "comments_count": post_data.get("comments_count") or 0,
            "shares_count": post_data.get("shares_count") or 0,
        },
        "created_at": post_data.get("created_at"),
        "crawled_at": utc_now_iso(),
        "story_id": resolved_story_id,
        "ytdlp_reel": None,
    }
    parsed = {
        "item": parsed_item,
        "count": 1 if resolved_post_id or resolved_story_id else 0,
    }
    envelope = build_result_envelope(
        request_type="reel" if as_reel else "post",
        doc_id=SINGLE_POST_DOC_ID,
        friendly_name=SINGLE_POST_FRIENDLY_NAME,
        variables={
            "url": url,
            "post_id": resolved_post_id,
            "story_id": resolved_story_id,
        },
        status_code=single_status or reaction_status,
        raw_path=raw_paths[-1] if raw_paths else None,
        parsed=parsed,
        url=url,
    )
    envelope["response"]["raw_paths"] = raw_paths
    # Validate with model before saving
    validated = PostEnvelopeModel.model_validate(envelope)
    envelope_data = validated.model_dump(mode="json")
    parsed_path = save_json_output(
        config, "reel" if as_reel else "post", envelope_data, output
    )
    envelope["response"]["parsed_path"] = parsed_path
    return envelope
