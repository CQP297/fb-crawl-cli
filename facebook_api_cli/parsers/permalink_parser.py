from __future__ import annotations

from typing import Any, Iterator

from facebook_api_cli.parsers.post_parser import extract_media


def _iter_dicts(obj: Any) -> Iterator[dict[str, Any]]:
    if isinstance(obj, dict):
        yield obj
        for value in obj.values():
            yield from _iter_dicts(value)
    elif isinstance(obj, list):
        for item in obj:
            yield from _iter_dicts(item)


def _extract_media_items_from_graphql(data: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    seen: set[str] = set()

    def add_item(item: dict[str, Any]) -> None:
        url = item.get("url")
        if not url or not isinstance(url, str) or url in seen:
            return
        seen.add(url)
        out.append(dict(item))

    for node in _iter_dicts(data):
        attachments = node.get("attachments")
        if isinstance(attachments, list) and attachments:
            try:
                for item in extract_media({"attachments": attachments}):
                    add_item(item)
            except Exception:  # noqa: BLE001
                pass

    if out:
        return out

    for node in _iter_dicts(data):
        typename = str(node.get("__typename") or "")
        if typename == "Video":
            playable_url = node.get("playable_url")
            if isinstance(playable_url, str) and playable_url:
                add_item({"type": "video", "url": playable_url})
        for image_key in ("photo_image", "blurred_image", "image"):
            image_node = node.get(image_key)
            if isinstance(image_node, dict) and image_node.get("uri"):
                uri = image_node["uri"]
                if isinstance(uri, str) and uri.startswith("http"):
                    add_item({"type": "photo", "url": uri})
        if typename == "Photo":
            image = node.get("image")
            if isinstance(image, dict) and image.get("uri"):
                add_item({"type": "photo", "url": image["uri"]})

    return out

