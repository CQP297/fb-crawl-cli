from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any

import requests


def strip_fb_prefix(text: str) -> str:
    text = text.strip()
    if text.startswith("for (;;);"):
        text = text[len("for (;;);") :]
    return text.strip()


def parse_fb_json(response_text: str) -> dict[str, Any]:
    text = strip_fb_prefix(response_text)
    first_line = text.split("\n")[0].strip()
    return json.loads(first_line)


def extract_data_blocks(raw_text: str) -> list[dict[str, Any]]:
    blocks: list[dict[str, Any]] = []
    index = 0
    length = len(raw_text)

    while True:
        data_index = raw_text.find('"data"', index)
        if data_index == -1:
            break
        brace_start = raw_text.find("{", data_index)
        if brace_start == -1:
            break

        depth = 0
        for cursor in range(brace_start, length):
            if raw_text[cursor] == "{":
                depth += 1
            elif raw_text[cursor] == "}":
                depth -= 1
                if depth == 0:
                    try:
                        blocks.append(json.loads(raw_text[brace_start : cursor + 1]))
                    except Exception:  # noqa: BLE001
                        pass
                    index = cursor + 1
                    break
        else:
            break

    return [block for block in blocks if isinstance(block, dict)]


def parse_timeline_response(response_text: str) -> list[dict[str, Any]]:
    clean = strip_fb_prefix(response_text)
    blocks = extract_data_blocks(clean)
    for block in blocks:
        block.pop("errors", None)
        block.pop("extensions", None)
    return blocks


def extract_post_content(node: dict[str, Any]) -> str:
    try:
        message = (
            node.get("comet_sections", {})
            .get("content", {})
            .get("story", {})
            .get("message")
            or {}
        )
        if message.get("text"):
            return message["text"]

        direct_message = node.get("message") or {}
        if direct_message.get("text"):
            return direct_message["text"]

        for attachment in node.get("attachments") or []:
            caption = (
                attachment.get("styles", {})
                .get("attachment", {})
                .get("description", {})
                .get("text", "")
            )
            if caption:
                return caption
    except Exception:  # noqa: BLE001
        pass
    return ""


def extract_regular_post_fanpage_id(node: dict[str, Any]) -> str:
    post_id = node.get("post_id") or node.get("id", "")
    if not post_id:
        post_id = node.get("feedback", {}).get("id", "")
    return str(post_id)


def extract_permalink(node: dict[str, Any]) -> str | None:
    try:
        story_url = (
            node.get("comet_sections", {})
            .get("content", {})
            .get("story", {})
            .get("url")
        )
        if story_url:
            return story_url
        attachments = node.get("attachments") or []
        if attachments:
            attachment_url = attachments[0].get("styles", {}).get("attachment", {}).get("url")
            if attachment_url:
                return attachment_url
        return node.get("permalink_url") or node.get("url")
    except Exception:  # noqa: BLE001
        return None


def extract_created_time(node: dict[str, Any]) -> str | None:
    # Try multiple paths for creation_time
    paths = [
        # Path 1: comet_sections.<section>.story.creation_time
        lambda: _find_creation_time_in_comet_sections(node.get("comet_sections", {})),
        # Path 2: direct creation_time in node
        lambda: node.get("creation_time"),
        # Path 3: feedback.creation_time
        lambda: node.get("feedback", {}).get("creation_time"),
    ]

    for get_ts in paths:
        try:
            ts = get_ts()
            if ts:
                return datetime.fromtimestamp(int(ts), tz=timezone.utc).isoformat()
        except Exception:
            continue

    return None


def _find_creation_time_in_comet_sections(comet_sections: dict[str, Any]) -> int | None:
    """Search for creation_time in comet_sections."""
    # Iterate over all sections in comet_sections
    for key, section in comet_sections.items():
        if not isinstance(section, dict):
            continue

        # Check if this section has story.creation_time
        story = section.get("story", {})
        if isinstance(story, dict) and story.get("creation_time"):
            return story["creation_time"]

        # Check nested sections (e.g., content.story.creation_time)
        if isinstance(story, dict):
            for subkey, subsection in story.items():
                if isinstance(subsection, dict) and subsection.get("creation_time"):
                    return subsection["creation_time"]

    return None


def extract_comment_count(node: dict[str, Any]) -> int:
    paths: list[tuple[str, ...]] = [
        ("feedback", "comment_rendering_instance", "comments", "total_count"),
        (
            "comet_sections",
            "feedback",
            "story",
            "story_ufi_container",
            "story",
            "feedback_context",
            "feedback_target_with_context",
            "comment_rendering_instance",
            "comments",
            "total_count",
        ),
        (
            "comet_sections",
            "feedback",
            "story",
            "story_ufi_container",
            "story",
            "feedback_context",
            "feedback_target_with_context",
            "comet_ufi_summary_and_actions_renderer",
            "feedback",
            "comment_rendering_instance",
            "comments",
            "total_count",
        ),
    ]
    for path in paths:
        cursor: Any = node
        try:
            for key in path:
                cursor = cursor[key]
            if isinstance(cursor, int):
                return cursor
        except (KeyError, TypeError, IndexError):
            continue
    return 0


def extract_reactions(node: dict[str, Any]) -> dict[str, Any]:
    reactions: dict[str, Any] = {
        reaction: {"count": 0, "user_ids": []}
        for reaction in ("like", "love", "care", "haha", "wow", "sad", "angry")
    }
    try:
        feedback = node.get("feedback") or {}
        edges = feedback.get("top_reactions", {}).get("edges", [])
        for edge in edges:
            reaction_type = edge.get("node", {}).get("key", "").lower()
            count = edge.get("reaction_count", 0)
            if reaction_type in reactions:
                reactions[reaction_type]["count"] = count
    except Exception:  # noqa: BLE001
        pass
    return reactions


def extract_shares_count(node: dict[str, Any]) -> int:
    try:
        return (node.get("feedback", {}).get("share_count", {}).get("count", 0)) or 0
    except Exception:  # noqa: BLE001
        return 0


def fetch_video_view_count(video_id: str) -> int:
    if not video_id:
        return 0

    url = f"https://www.facebook.com/watch/?v={video_id}"
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.5",
    }
    try:
        response = requests.get(url, headers=headers, timeout=10)
        html = response.text

        view_match = re.search(r'\bviewCount\s*:\s*["\']([\d,\.]+)["\']', html)
        if view_match:
            return int(view_match.group(1).replace(",", "").replace(".", ""))

        view_match = re.search(r'video_view_count["\']\s*:\s*(\d+)', html)
        if view_match:
            return int(view_match.group(1))

        view_match = re.search(r'"play_count"\s*:\s*(\d+)', html)
        if view_match:
            return int(view_match.group(1))
    except Exception:  # noqa: BLE001
        pass
    return 0


def _extract_video_url(video_node: dict[str, Any]) -> str | None:
    # Path 1: video_grid_renderer.video (most common in response)
    grid_renderer = video_node.get("video_grid_renderer", {})
    if grid_renderer:
        video_data = grid_renderer.get("video", {})
        if video_data:
            # Check direct URL fields in video_data
            url = video_data.get("browser_native_hd_url") or video_data.get("browser_native_sd_url")
            if url:
                return url
            # Check videoDeliveryLegacyFields inside video_data
            legacy = video_data.get("videoDeliveryLegacyFields", {})
            if legacy:
                url = legacy.get("browser_native_hd_url") or legacy.get("browser_native_sd_url")
                if url:
                    return url

    # Path 2: videoDeliveryLegacyFields directly on video_node
    legacy = video_node.get("videoDeliveryLegacyFields", {})
    if legacy:
        url = legacy.get("browser_native_hd_url") or legacy.get("browser_native_sd_url")
        if url:
            return url

    # Path 3: Direct fields on video_node
    url = video_node.get("browser_native_hd_url") or video_node.get("browser_native_sd_url")
    if url:
        return url

    # Path 4: Check if video_node itself has the URL fields (different structure)
    url = video_node.get("url") or video_node.get("permalink_url")
    if url:
        # If it's a reel URL, return it (we can use it as the video URL)
        if "/reel/" in str(url):
            return url

    # Path 5: Check nested media for URL
    media = video_node.get("media", {})
    if media:
        url = media.get("browser_native_hd_url") or media.get("browser_native_sd_url")
        if url:
            return url
        url = media.get("url") or media.get("permalink_url")
        if url and "/reel/" in str(url):
            return url

    # Path 6: Fallback to permalink
    return video_node.get("permalink_url") or video_node.get("url")


def extract_media(node: dict[str, Any]) -> list[dict[str, Any]]:
    def parse_video_node(video_node: dict[str, Any]) -> dict[str, Any] | None:
        video_url = _extract_video_url(video_node)
        
        # Fallback: If URL not found, try to construct reel URL from video ID
        if not video_url:
            video_id = video_node.get("id")
            if video_id:
                # Check if there's a permalink_url in the node
                permalink = video_node.get("permalink_url") or video_node.get("url")
                if permalink:
                    video_url = permalink
                else:
                    # Construct reel URL (not ideal, but better than nothing)
                    video_url = f"https://www.facebook.com/reel/{video_id}/"

        video_id = video_node.get("id")
        view_count = fetch_video_view_count(video_id) if video_id else 0

        # Extract duration - check playable_duration_in_ms first (exists in response)
        duration = None
        if video_node.get("playable_duration_in_ms"):
            duration = float(video_node["playable_duration_in_ms"]) / 1000.0
        elif video_node.get("length_in_second"):
            duration = float(video_node["length_in_second"])

        # Extract thumbnail
        thumbnail = None
        # Try thumbnailImage first
        thumb_img = video_node.get("thumbnailImage", {})
        if isinstance(thumb_img, dict) and thumb_img.get("uri"):
            thumbnail = thumb_img["uri"]
        # Try preferred_thumbnail
        if not thumbnail:
            preferred = video_node.get("preferred_thumbnail", {})
            if isinstance(preferred, dict):
                img = preferred.get("image", {})
                if isinstance(img, dict):
                    thumbnail = img.get("uri")
        # Try image field
        if not thumbnail:
            img = video_node.get("image", {})
            if isinstance(img, dict):
                thumbnail = img.get("uri")
        # Try viewer_image
        if not thumbnail:
            viewer_img = video_node.get("viewer_image", {})
            if isinstance(viewer_img, dict) and viewer_img.get("uri"):
                thumbnail = viewer_img["uri"]

        # Get dimensions from video_grid_renderer if available
        width = video_node.get("width")
        height = video_node.get("height")
        grid_video = video_node.get("video_grid_renderer", {}).get("video", {})
        if grid_video:
            width = width or grid_video.get("width")
            height = height or grid_video.get("height")

        return {
            "type": "video",
            "url": video_url,
            "video_id": video_id,
            "width": width,
            "height": height,
            "duration_seconds": duration,
            "view_count": view_count,
            "thumbnail_url": thumbnail,
        }

    media_items: list[dict[str, Any]] = []
    seen_urls: set[str] = set()  # Track URLs to avoid duplicates

    # Process all attachments
    for attachment in node.get("attachments") or []:
        # Get the attachment info from styles.attachment
        styles = attachment.get("styles") or {}
        info = styles.get("attachment") or {}

        # Check if this is an album post (has all_subattachments)
        all_subattachments = info.get("all_subattachments") or {}

        if all_subattachments.get("nodes"):
            # Album post - process each subattachment
            for sub_attachment in all_subattachments.get("nodes", []):
                media_node = sub_attachment.get("media") or {}
                if not media_node:
                    continue

                if media_node.get("__typename") == "Photo":
                    image = media_node.get("image", {})
                    if isinstance(image, dict) and image.get("uri"):
                        url = image["uri"]
                        if url not in seen_urls:
                            seen_urls.add(url)
                            media_items.append({"type": "photo", "url": url})
                elif media_node.get("__typename") == "Video":
                    video_info = parse_video_node(media_node)
                    if video_info and video_info.get("url") not in seen_urls:
                        seen_urls.add(video_info["url"])
                        media_items.append(video_info)
        else:
            # Single media post (non-album)
            single_media = info.get("media") or {}
            if not single_media:
                # Check attachment directly (for reel posts)
                single_media = attachment.get("media") or {}

            if single_media:
                if single_media.get("__typename") == "Photo":
                    image = single_media.get("image", {})
                    if isinstance(image, dict) and image.get("uri"):
                        url = image["uri"]
                        if url not in seen_urls:
                            seen_urls.add(url)
                            media_items.append({"type": "photo", "url": url})
                elif single_media.get("__typename") == "Video":
                    video_info = parse_video_node(single_media)
                    if video_info and video_info.get("url") not in seen_urls:
                        seen_urls.add(video_info["url"])
                        media_items.append(video_info)

    return media_items


def is_reel(node: dict[str, Any]) -> bool:
    # Check permalink URL for /reel/
    url = extract_permalink(node) or ""
    if "/reel/" in url:
        return True

    # Check attachments for reel URLs
    for attachment in node.get("attachments") or []:
        info = attachment.get("styles", {}).get("attachment") or {}

        # Check main media
        media = info.get("media") or {}
        media_url = media.get("permalink_url") or media.get("url") or ""
        if "/reel/" in str(media_url):
            return True

        # Check subattachments
        for sub in info.get("all_subattachments", {}).get("nodes", []):
            sub_media = sub.get("media") or {}
            sub_url = sub_media.get("permalink_url") or sub_media.get("url") or ""
            if "/reel/" in str(sub_url):
                return True

    return False


def detect_post_type(node: dict[str, Any]) -> str:
    """Detect the type of post: album, reel, video, photo, or post"""
    # Check for album style (multiple media items in all_subattachments)
    for attachment in node.get("attachments") or []:
        info = attachment.get("styles", {}).get("attachment") or {}
        if info.get("all_subattachments", {}).get("count", 0) > 1:
            return "album"

    # Check for reel
    if is_reel(node):
        return "reel"

    # Check for single video
    for attachment in node.get("attachments") or []:
        info = attachment.get("styles", {}).get("attachment") or {}
        media = info.get("media") or {}
        if media.get("__typename") == "Video":
            return "video"

        # Check subattachments for video
        for sub in info.get("all_subattachments", {}).get("nodes", []):
            sub_media = sub.get("media") or {}
            if sub_media.get("__typename") == "Video":
                return "video"

    # Check for single photo
    for attachment in node.get("attachments") or []:
        info = attachment.get("styles", {}).get("attachment") or {}
        media = info.get("media") or {}
        if media.get("__typename") == "Photo":
            return "photo"

    return "post"


def _extract_fanpage_id(node: dict[str, Any]) -> str | None:
    owning = node.get("feedback", {}).get("owning_profile", {})
    if isinstance(owning, dict) and owning.get("id"):
        return str(owning["id"])
    actors = (
        node.get("comet_sections", {})
        .get("content", {})
        .get("story", {})
        .get("actors", [])
    )
    if isinstance(actors, list) and actors and isinstance(actors[0], dict):
        actor_id = actors[0].get("id")
        if actor_id:
            return str(actor_id)
    return None


def node_to_post_dict(
    node: dict[str, Any],
    fanpage_id: str | None = None,
) -> dict[str, Any] | None:
    post_id = extract_regular_post_fanpage_id(node)
    if not post_id:
        return None

    resolved_fanpage_id = fanpage_id or _extract_fanpage_id(node)
    return {
        "post_id": post_id,
        "fanpage_id": resolved_fanpage_id,
        "type": detect_post_type(node),
        "content": extract_post_content(node),
        "permalink": extract_permalink(node),
        "media": extract_media(node),
        "engagement": {
            "reactions": extract_reactions(node),
            "comments_count": extract_comment_count(node),
            "shares_count": extract_shares_count(node),
        },
        "created_at": extract_created_time(node),
        "crawled_at": datetime.now(tz=timezone.utc).isoformat(),
    }


def extract_edges_and_cursor(blocks: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], str | None]:
    edges: list[dict[str, Any]] = []
    cursor: str | None = None

    for block in blocks:
        # Format 1: block has node.timeline_list_feed_units.edges
        node_block = block.get("node") or {}
        timeline = node_block.get("timeline_list_feed_units") or block.get("timeline_list_feed_units")
        if timeline:
            for edge in timeline.get("edges", []):
                node = edge.get("node", {})
                if node:
                    edges.append(node)
            page_info = timeline.get("page_info", {})
            if page_info.get("has_next_page"):
                cursor = page_info.get("end_cursor")
            continue

        # Format 2: block is an edge itself (has node directly)
        if "node" in block and "cursor" in block:
            node = block.get("node", {})
            if node and node.get("__typename") == "Story":
                edges.append(node)
            continue

        # Format 3: block has node directly (GraphQL streaming response)
        if "node" in block and isinstance(block.get("node"), dict):
            node = block["node"]
            # Check if it's a Story (post)
            if node.get("__typename") == "Story":
                edges.append(node)
            # Check if it has page_info
            if "page_info" in block:
                page_info = block["page_info"]
                if page_info.get("has_next_page"):
                    cursor = page_info.get("end_cursor")

    return edges, cursor

