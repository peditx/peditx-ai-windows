"""Keeping the conversation within the model's context budget."""
from __future__ import annotations

import json
from typing import Any

from .constants import MAX_CONTEXT_CHARS

Message = dict[str, Any]


def trim_history(
    messages: list[Message], max_chars: int = MAX_CONTEXT_CHARS
) -> tuple[list[Message], int]:
    """Drop the oldest turns until the history fits ``max_chars``.

    Never cuts between an assistant tool call and its tool results. Returns the
    (possibly shortened) history and the number of dropped messages.
    """
    sizes = [len(json.dumps(message, ensure_ascii=False)) for message in messages]
    if sum(sizes) <= max_chars:
        return messages, 0

    cut = len(messages)
    used = 0
    for index in range(len(messages) - 1, -1, -1):
        if used + sizes[index] > max_chars:
            cut = index
            break
        used += sizes[index]
    while cut < len(messages) and messages[cut].get("role") == "tool":
        cut += 1
    if cut <= 0 or cut >= len(messages):
        return messages, 0

    note = {
        "role": "user",
        "content": f"({cut} earlier message(s) were trimmed to fit the context limit "
        "and are not shown.)",
    }
    return [note] + messages[cut:], cut
