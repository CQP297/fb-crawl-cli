from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

REACTION_TYPES = ("like", "love", "care", "haha", "wow", "sad", "angry")

_FB_ID_TO_TYPE = {
    "1635855486666999": "like",
    "1678524932434102": "love",
    "7028065980896945": "care",
    "115940658764963": "haha",
    "478547315650144": "wow",
    "908563459236466": "sad",
    "444813342392137": "angry",
}

_FB_NAME_TO_TYPE = {
    "like": "like",
    "thích": "like",
    "love": "love",
    "yêu thích": "love",
    "care": "care",
    "thương thương": "care",
    "haha": "haha",
    "wow": "wow",
    "sad": "sad",
    "buồn": "sad",
    "angry": "angry",
    "phẫn nộ": "angry",
}


def _empty_reactions() -> dict[str, dict[str, Any]]:
    return {reaction: {"count": 0, "user_ids": []} for reaction in REACTION_TYPES}


def unix_epoch_to_iso_z(ts: int) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_reaction_count_reduced(value: Any) -> int:
    if value is None:
        return 0
    if isinstance(value, int):
        return value
    normalized = str(value).strip().replace(",", "")
    if not normalized:
        return 0
    if normalized[-1] in ("K", "k"):
        try:
            return int(float(normalized[:-1]) * 1000)
        except ValueError:
            return 0
    if normalized[-1] in ("M", "m"):
        try:
            return int(float(normalized[:-1]) * 1_000_000)
        except ValueError:
            return 0
    try:
        return int(normalized)
    except ValueError:
        return 0


def engagement_from_total_only(total: Any) -> dict[str, dict[str, Any]]:
    reactions = _empty_reactions()
    reactions["like"]["count"] = parse_reaction_count_reduced(total)
    return reactions


def reaction_block_from_top_reactions(summary: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    reactions = _empty_reactions()
    for item in summary:
        raw_count = item.get("reaction_count")
        count = int(raw_count) if isinstance(raw_count, (int, float)) else 0
        reaction = item.get("reaction") or {}
        reaction_id = str(reaction.get("id") or "")
        reaction_name = str(reaction.get("localized_name") or "").strip().lower()
        reaction_type = _FB_ID_TO_TYPE.get(reaction_id) or _FB_NAME_TO_TYPE.get(reaction_name)
        if reaction_type:
            reactions[reaction_type]["count"] += count
    return reactions


def engagement_reactions_dict_from_block(block: Any) -> dict[str, dict[str, Any]]:
    if not isinstance(block, dict):
        return _empty_reactions()
    normalized = _empty_reactions()
    for reaction in REACTION_TYPES:
        item = block.get(reaction)
        if isinstance(item, dict):
            normalized[reaction]["count"] = int(item.get("count", 0) or 0)
            normalized[reaction]["user_ids"] = list(item.get("user_ids", []) or [])
    return normalized

