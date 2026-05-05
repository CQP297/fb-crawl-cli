from __future__ import annotations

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
from facebook_api_cli.models.comments import (
    CommentsEnvelopeModel,
    CommentsVariablesModel,
    RepliesEnvelopeModel,
    RepliesVariablesModel,
)
from facebook_api_cli.parsers.comment_parser import (
    extract_comments_page,
    extract_replies_page,
    node_to_comment_dict,
    parse_fb_json,
    post_id_to_feedback_id,
)

COMMENTS_DOC_ID = "25550760954572974"
COMMENTS_FRIENDLY_NAME = "CommentsListComponentsPaginationQuery"
REPLIES_DOC_ID = "26570577339199586"
REPLIES_FRIENDLY_NAME = "Depth1CommentsListPaginationQuery"


def build_comments_variables(feedback_id: str, cursor: str | None, feed_location: str) -> dict[str, Any]:
    model = CommentsVariablesModel(
        commentsAfterCount=-1,
        commentsAfterCursor=cursor,
        commentsIntentToken="REVERSE_CHRONOLOGICAL_UNFILTERED_INTENT_V1",
        feedLocation=feed_location,
        focusCommentID=None,
        scale=2,
        useDefaultActor=False,
        id=feedback_id,
    )
    return model.model_dump(mode="python")


def build_replies_variables(comment_feedback_id: str, expansion_token: str) -> dict[str, Any]:
    model = RepliesVariablesModel(
        clientKey=None,
        expansionToken=expansion_token,
        feedLocation="POST_PERMALINK_DIALOG",
        focusCommentID=None,
        scale=2,
        useDefaultActor=False,
        id=comment_feedback_id,
    )
    return model.model_dump(mode="python")


def fetch_comments(
    config: FacebookApiConfig,
    *,
    post_id: str,
    feedback_id: str | None,
    max_comments: int,
    cursor: str | None = None,
    feed_location: str = "DEDICATED_COMMENTING_SURFACE",
    output: str | None = None,
) -> dict[str, Any]:
    requester = FacebookRequester(config)
    fb_id = feedback_id or post_id_to_feedback_id(post_id)
    items: list[dict[str, Any]] = []
    raw_paths: list[str] = []
    next_cursor = cursor
    last_status = 0
    first_variables: dict[str, Any] = {}

    while len(items) < max_comments:
        variables = build_comments_variables(fb_id, next_cursor, feed_location)
        if not first_variables:
            first_variables = variables
        headers = base_graphql_headers(config, friendly_name=COMMENTS_FRIENDLY_NAME)
        payload = base_payload(config, doc_id=COMMENTS_DOC_ID, variables=variables)
        response = requester.post_graphql(headers=headers, data=payload)
        last_status = response.status_code
        raw_path = save_raw_response(config, "comments", response.text)
        if raw_path:
            raw_paths.append(raw_path)
        data = parse_fb_json(response.text)
        nodes, next_cursor = extract_comments_page(data)
        if not nodes:
            break
        for node in nodes:
            comment = node_to_comment_dict(node, post_id=post_id, depth=0)
            if not comment:
                continue
            feedback = node.get("feedback") or {}
            expansion_info = feedback.get("expansion_info") or {}
            comment["_feedback_id"] = feedback.get("id", "")
            comment["_expansion_token"] = expansion_info.get("expansion_token", "")
            items.append(comment)
            if len(items) >= max_comments:
                break
        if not next_cursor:
            break

    parsed = {"items": items, "count": len(items), "next_cursor": next_cursor}
    envelope = build_result_envelope(
        request_type="comments",
        doc_id=COMMENTS_DOC_ID,
        friendly_name=COMMENTS_FRIENDLY_NAME,
        variables=first_variables,
        status_code=last_status,
        raw_path=raw_paths[-1] if raw_paths else None,
        parsed=parsed,
    )
    envelope["response"]["raw_paths"] = raw_paths
    # Validate with model before saving
    validated = CommentsEnvelopeModel.model_validate(envelope)
    envelope_data = validated.model_dump(mode="json")
    parsed_path = save_json_output(config, "comments", envelope_data, output)
    envelope["response"]["parsed_path"] = parsed_path
    return envelope


def fetch_replies(
    config: FacebookApiConfig,
    *,
    post_id: str,
    parent_comment_id: str,
    comment_feedback_id: str,
    expansion_token: str,
    output: str | None = None,
) -> dict[str, Any]:
    requester = FacebookRequester(config)
    variables = build_replies_variables(comment_feedback_id, expansion_token)
    headers = base_graphql_headers(config, friendly_name=REPLIES_FRIENDLY_NAME)
    payload = base_payload(config, doc_id=REPLIES_DOC_ID, variables=variables)
    response = requester.post_graphql(headers=headers, data=payload)
    raw_path = save_raw_response(config, "replies", response.text)
    data = parse_fb_json(response.text)
    nodes = extract_replies_page(data)
    items = [
        comment
        for node in nodes
        if (comment := node_to_comment_dict(node, post_id=post_id, parent_comment_id=parent_comment_id, depth=1))
    ]
    parsed = {"items": items, "count": len(items), "next_cursor": None}
    envelope = build_result_envelope(
        request_type="replies",
        doc_id=REPLIES_DOC_ID,
        friendly_name=REPLIES_FRIENDLY_NAME,
        variables=variables,
        status_code=response.status_code,
        raw_path=raw_path,
        parsed=parsed,
    )
    # Validate with model before saving
    validated = RepliesEnvelopeModel.model_validate(envelope)
    envelope_data = validated.model_dump(mode="json")
    parsed_path = save_json_output(config, "replies", envelope_data, output)
    envelope["response"]["parsed_path"] = parsed_path
    return envelope
