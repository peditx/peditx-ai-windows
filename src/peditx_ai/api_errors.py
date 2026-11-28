"""Turning gateway and provider error bodies into one readable line."""
from __future__ import annotations

import json
import re

API_HINTS = {
    401: "check the API key",
    403: "the gateway refused access",
    404: "endpoint not found — check the base URL ends with /v1, or the gateway tunnel is down",
    408: "the gateway timed out",
    429: "rate limited",
    500: "gateway server error",
    502: "gateway unreachable",
    503: "gateway unavailable",
    504: "gateway timed out",
}

_HTML_HEADING = re.compile(r"<(?:title|h1)[^>]*>(.*?)</(?:title|h1)>", re.I | re.S)


def api_error(what: str, code: int, body: str) -> str:
    """Format an HTTP failure as one line; proxies often answer with an HTML error page."""
    text = (body or "").strip()
    if "<" in text and ">" in text:
        match = _HTML_HEADING.search(text)
        text = (
            re.sub(r"\s+", " ", match.group(1)) if match else "the server returned an HTML error page"
        )
    else:
        text = " ".join(_json_error_text(text).split())
    text = text[:300].strip()

    message = f"{what} ({code})"
    if code in API_HINTS:
        message += " — " + API_HINTS[code]
    if text:
        message += f": {text}"
    return message


def _json_error_text(text: str) -> str:
    try:
        data = json.loads(text)
    except ValueError:
        return text
    if not isinstance(data, dict):
        return text
    error = data.get("error")
    if isinstance(error, dict):
        return str(error.get("message") or "")
    if isinstance(error, str):
        return error
    return str(data.get("message") or data.get("detail") or "")
