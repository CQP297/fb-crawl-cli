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
from facebook_api_cli.models.media import MediaEnvelopeModel, MediaVariablesModel
from facebook_api_cli.parsers.post_parser import parse_timeline_response

DOC_ID = "26168653472729001"
FRIENDLY_NAME = "CometPhotoRootContentQuery"


def build_photo_variables(node_id: str, post_id: str) -> dict[str, Any]:
    model = MediaVariablesModel(
        isMediaset=True,
        renderLocation="comet_media_viewer",
        nodeID=node_id,
        mediasetToken=f"pcb.{post_id}",
        scale=2,
        feedLocation="COMET_MEDIA_VIEWER",
        feedbackSource=65,
        focusCommentID=None,
        privacySelectorRenderLocation="COMET_MEDIA_VIEWER",
        useDefaultActor=False,
        shouldShowComments=True,
    )
    return model.model_dump(mode="python")


def _extract_media_page(blocks: list[dict[str, Any]], current_node: str) -> tuple[dict[str, Any] | None, str | None]:
    image_url = None
    next_node = None
    for block in blocks:
        if "currMedia" in block:
            image_url = (block.get("currMedia") or {}).get("image", {}).get("uri")
        if "nextMediaAfterNodeId" in block and block.get("nextMediaAfterNodeId"):
            next_node = block["nextMediaAfterNodeId"].get("id")
    item = {"type": "photo", "id": current_node, "url": image_url} if image_url else None
    return item, next_node


def fetch_media(
    config: FacebookApiConfig,
    *,
    post_id: str,
    node_id: str,
    max_items: int,
    output: str | None = None,
) -> dict[str, Any]:
    requester = FacebookRequester(config)
    items: list[dict[str, Any]] = []
    raw_paths: list[str] = []
    current_node = node_id
    visited: set[str] = set()
    last_status = 0
    first_variables: dict[str, Any] = {}

    while current_node and current_node not in visited and len(items) < max_items:
        visited.add(current_node)
        variables = build_photo_variables(current_node, post_id)
        if not first_variables:
            first_variables = variables
        headers = base_graphql_headers(config, friendly_name=FRIENDLY_NAME)
        payload = base_payload(config, doc_id=DOC_ID, variables=variables)
        response = requester.post_graphql(headers=headers, data=payload)
        last_status = response.status_code
        raw_path = save_raw_response(config, "media", response.text)
        if raw_path:
            raw_paths.append(raw_path)

        blocks = parse_timeline_response(response.text)
        item, next_node = _extract_media_page(blocks, current_node)
        if item:
            items.append(item)
        if not next_node:
            break
        current_node = next_node

    next_node_id = current_node if current_node not in visited else None
    parsed = {"items": items, "count": len(items), "next_node_id": next_node_id}
    envelope = build_result_envelope(
        request_type="media",
        doc_id=DOC_ID,
        friendly_name=FRIENDLY_NAME,
        variables=first_variables,
        status_code=last_status,
        raw_path=raw_paths[-1] if raw_paths else None,
        parsed=parsed,
    )
    envelope["response"]["raw_paths"] = raw_paths
    # Validate with model before saving
    validated = MediaEnvelopeModel.model_validate(envelope)
    envelope_data = validated.model_dump(mode="json")
    parsed_path = save_json_output(config, "media", envelope_data, output)
    envelope["response"]["parsed_path"] = parsed_path
    return envelope
