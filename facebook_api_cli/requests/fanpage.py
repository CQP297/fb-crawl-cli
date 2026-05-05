from __future__ import annotations

import json
from typing import Any

from facebook_api_cli.base import (
    FacebookApiConfig,
    FacebookRequester,
    base_graphql_headers,
    base_payload,
    build_result_envelope,
    save_json_output,
    save_raw_response,
)
from facebook_api_cli.core.http_client import HttpClient
from facebook_api_cli.core.session import FbSession
from facebook_api_cli.core.url_utils import extract_page_id_from_url
from facebook_api_cli.models.fanpage import (
    FanpagePostsEnvelopeModel,
    FanpageTimelineVariablesModel,
)
from facebook_api_cli.parsers.post_parser import (
    extract_edges_and_cursor,
    node_to_post_dict,
    parse_timeline_response,
)

FRIENDLY_NAME = "ProfileCometTimelineFeedRefetchQuery"


def _response_error(response_text: str) -> dict[str, Any] | None:
    text = response_text.strip()
    if text.startswith("for (;;);"):
        text = text[len("for (;;);") :].strip()
    try:
        first = json.loads(text.split("\n")[0])
    except Exception:  # noqa: BLE001
        return None
    if isinstance(first, dict) and first.get("error"):
        return first
    if isinstance(first, dict) and first.get("errors"):
        return first
    return None


def fanpage_url_from_username(username: str) -> str:
    if username.startswith(("http://", "https://")):
        return username
    return f"https://www.facebook.com/{username.strip('/')}/"


def resolve_fanpage_id(
    config: FacebookApiConfig, *, username: str | None = None, url: str | None = None
) -> str | None:
    target_url = url or (fanpage_url_from_username(username) if username else None)
    if not target_url:
        return None
    http = HttpClient(
        proxies=config.proxies,
        max_retries=config.max_retries,
        base_timeout=config.timeout_seconds,
    )
    session = FbSession(
        cookie_string=config.cookie_string,
        fb_dtsg=config.fb_dtsg,
        user_agent=config.user_agent,
    )
    return extract_page_id_from_url(target_url, http, session)


def build_timeline_variables(
    fanpage_id: str, cursor: str | None = None
) -> dict[str, Any]:
    """Build timeline variables for fanpage posts query.
    Based on ProfileCometTimelineFeedRefetchQuery parameters.
    """
    variables = FanpageTimelineVariablesModel(id=fanpage_id, cursor=cursor)
    return variables.model_dump(mode="python")


def build_timeline_headers(config: FacebookApiConfig, referer: str) -> dict[str, str]:
    return base_graphql_headers(config, friendly_name=FRIENDLY_NAME, referer=referer)


def fetch_fanpage_posts(
    config: FacebookApiConfig,
    *,
    fanpage_id: str | None,
    username: str | None,
    limit: int,
    url: str | None = None,
    cursor: str | None = None,
    output: str | None = None,
    doc_id: str | None = None,
) -> dict[str, Any]:
    if not fanpage_id:
        fanpage_id = resolve_fanpage_id(config, username=username, url=url)
    if not fanpage_id:
        raise RuntimeError(
            "Cannot resolve fanpage_id. Provide --fanpage-id or a valid --username/--url."
        )

    requester = FacebookRequester(config)
    # Use provided doc_id or config.doc_id (required)
    request_doc_id = doc_id or config.doc_id
    if not request_doc_id:
        raise RuntimeError(
            "doc_id is required. Extract from Facebook curl with: "
            "facebook-api-cli auth extract-curl --curl-file request.curl"
        )
    referer = url or (
        fanpage_url_from_username(username)
        if username
        else f"https://www.facebook.com/profile.php?id={fanpage_id}"
    )
    items: list[dict[str, Any]] = []
    raw_paths: list[str] = []
    next_cursor = cursor
    last_status = 0
    first_variables: dict[str, Any] = {}

    while len(items) < limit:
        variables = build_timeline_variables(fanpage_id, next_cursor)
        if not first_variables:
            first_variables = variables
        headers = build_timeline_headers(config, referer)
        payload = base_payload(config, doc_id=request_doc_id, variables=variables)

        # Add ProfileCometTimelineFeedRefetchQuery specific parameters
        # Use template parameters from config if available, otherwise use defaults
        if config.graphql_template_params:
            payload.update(config.graphql_template_params)
        else:
            payload.update(
                {
                    "__crn": "comet.fbweb.CometProfileTimelineListViewRoute",
                    "fb_api_caller_class": "RelayModern",
                    "fb_api_req_friendly_name": FRIENDLY_NAME,
                    "server_timestamps": "true",
                }
            )

        if config.lsd:
            payload["lsd"] = config.lsd
        response = requester.post_graphql(headers=headers, data=payload)
        last_status = response.status_code
        raw_path = save_raw_response(config, "fanpage-posts", response.text)
        if raw_path:
            raw_paths.append(raw_path)
        if error := _response_error(response.text):
            summary = (
                error.get("errorSummary")
                or error.get("message")
                or "Facebook GraphQL error"
            )
            description = (
                error.get("errorDescription")
                or error.get("error")
                or error.get("errors")
            )
            raise RuntimeError(f"{summary}: {description}. Raw saved to {raw_path}")

        blocks = parse_timeline_response(response.text)
        edges, next_cursor = extract_edges_and_cursor(blocks)
        if not edges:
            break

        for node in edges:
            post = node_to_post_dict(node)
            if not post:
                continue
            reactions = post.get("engagement", {}).get("reactions")
            if isinstance(reactions, dict):
                for item in reactions.values():
                    if isinstance(item, dict):
                        item.pop("user_ids", None)
            if not post.get("fanpage_id"):
                post["fanpage_id"] = fanpage_id
            if post.get("type") in {"post", "reel", "video"}:
                post["type"] = f"fanpage_{post['type']}"
            post["username"] = username
            items.append(post)
            if len(items) >= limit:
                break

        if not next_cursor:
            break

    parsed = {"items": items, "count": len(items), "next_cursor": next_cursor}
    envelope = build_result_envelope(
        request_type="fanpage-posts",
        doc_id=request_doc_id,
        friendly_name=FRIENDLY_NAME,
        variables=first_variables,
        status_code=last_status,
        raw_path=raw_paths[-1] if raw_paths else None,
        parsed=parsed,
    )
    envelope["response"]["raw_paths"] = raw_paths
    validated = FanpagePostsEnvelopeModel.model_validate(envelope)
    envelope_data = validated.model_dump(mode="json")
    parsed_path = save_json_output(config, "fanpage-posts", envelope_data, output)
    envelope_data["response"]["parsed_path"] = parsed_path
    return envelope_data
