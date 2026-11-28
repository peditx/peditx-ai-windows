"""Small helpers shared by several services."""
from __future__ import annotations

import base64
import binascii
import os
from pathlib import Path


def atomic_write_text(path: Path, text: str) -> None:
    """Write through a temp file so a crash never leaves a half-written file."""
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(text, encoding="utf-8")
    os.replace(temp, path)


def decode_base64(data: object, error_message: str) -> bytes:
    """Strictly decode base64 request data, raising ValueError(error_message) on bad input."""
    try:
        return base64.b64decode(str(data), validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError(error_message) from exc
