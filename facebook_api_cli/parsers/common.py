from __future__ import annotations

import json
from typing import Any


def parse_first_json(response_text: str) -> dict[str, Any]:
    text = response_text.strip()
    if text.startswith("for (;;);"):
        text = text[len("for (;;);") :].strip()
    return json.loads(text.split("\n")[0].strip())


def iter_dicts(obj: Any):
    if isinstance(obj, dict):
        yield obj
        for value in obj.values():
            yield from iter_dicts(value)
    elif isinstance(obj, list):
        for item in obj:
            yield from iter_dicts(item)
