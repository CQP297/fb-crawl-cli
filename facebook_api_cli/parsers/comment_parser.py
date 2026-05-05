from __future__ import annotations

import base64
import json
from datetime import datetime, timezone
from typing import Any


def parse_fb_json(response_text: str) -> dict[str, Any]:
    text = response_text.strip()
    if text.startswith("for (;;);"):
        text = text[len("for (;;);") :]
    first_line = text.split("\n")[0].strip()
    return json.loads(first_line)


def extract_comment_id(node: dict[str, Any]) -> str:
    return str(node.get("legacy_fbid") or node.get("id", ""))


def extract_author(node: dict[str, Any]) -> dict[str, Any]:
    author = node.get("author") or {}
    return {
        "user_id": str(author.get("id") or author.get("legacy_fbid") or ""),
        "name": author.get("name") or author.get("short_name"),
        "profile_url": author.get("url"),
    }


def extract_comment_content(node: dict[str, Any]) -> str:
    body = node.get("body") or {}
    return body.get("text", "")


def extract_comment_reactions(node: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {
        reaction: {"count": 0, "user_ids": []}
        for reaction in ("like", "love", "care", "haha", "wow", "sad", "angry")
    }
    try:
        feedback = node.get("feedback") or {}
        reactors = feedback.get("reactors", {})
        result["like"]["count"] = int(reactors.get("count_reduced", 0) or 0)
    except Exception:  # noqa: BLE001
        pass
    return result


def extract_comment_created_time(node: dict[str, Any]) -> str | None:
    try:
        ts = node.get("created_time") or node.get("timestamp")
        if ts:
            return datetime.fromtimestamp(int(ts), tz=timezone.utc).isoformat()
    except Exception:  # noqa: BLE001
        pass
    return None


def extract_reply_count(node: dict[str, Any]) -> int:
    try:
        feedback = node.get("feedback") or {}
        return feedback.get("replies_connection", {}).get("count", 0) or 0
    except Exception:  # noqa: BLE001
        return 0


def node_to_comment_dict(
    node: dict[str, Any],
    post_id: str,
    parent_comment_id: str | None = None,
    depth: int = 0,
) -> dict[str, Any] | None:
    comment_id = extract_comment_id(node)
    if not comment_id:
        return None

    author = extract_author(node)
    return {
        "comment_id": comment_id,
        "post_id": post_id,
        "parent_comment_id": parent_comment_id,
        "depth": depth,
        "content": extract_comment_content(node),
        "author_user_id": author["user_id"],
        "author": author,
        "engagement": {
            "reactions": extract_comment_reactions(node),
            "comments_count": extract_reply_count(node),
            "shares_count": 0,
        },
        "created_at": extract_comment_created_time(node),
        "crawled_at": datetime.now(tz=timezone.utc).isoformat(),
    }


def post_id_to_feedback_id(post_id: str) -> str:
    return base64.b64encode(f"feedback:{post_id}".encode()).decode()


def extract_comments_page(
    data: dict[str, Any],
) -> tuple[list[dict[str, Any]], str | None]:
    comments_block = (
        data.get("data", {})
        .get("node", {})
        .get("comment_rendering_instance_for_feed_location", {})
        .get("comments", {})
    )
    edges = comments_block.get("edges", [])
    nodes = [edge["node"] for edge in edges if "node" in edge]
    page_info = comments_block.get("page_info", {})
    cursor = page_info.get("end_cursor") if page_info.get("has_next_page") else None
    return nodes, cursor


def extract_replies_page(data: dict[str, Any]) -> list[dict[str, Any]]:
    edges = (
        data.get("data", {})
        .get("node", {})
        .get("replies_connection", {})
        .get("edges", [])
    )
    return [edge["node"] for edge in edges if "node" in edge]

