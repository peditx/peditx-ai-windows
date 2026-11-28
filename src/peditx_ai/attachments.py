"""Local storage for image attachments referenced by saved conversations."""
from __future__ import annotations

import base64
import json
import re
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from .constants import MAX_ATTACHMENT_BYTES
from .paths import AppPaths
from .util import decode_base64

MAX_TOTAL_BYTES = 50_000_000
_URL_PATTERN = re.compile(r"peditx-attachment://([0-9a-f]{32})")
# Declared MIME type -> expected leading bytes (None means "checked separately", for WebP).
_IMAGE_SIGNATURES: dict[str, bytes | tuple[bytes, ...] | None] = {
    "image/png": b"\x89PNG\r\n\x1a\n",
    "image/jpeg": b"\xff\xd8\xff",
    "image/gif": (b"GIF87a", b"GIF89a"),
    "image/webp": None,
}


class AttachmentStore:
    def __init__(self, paths: AppPaths) -> None:
        self._dir = paths.attachments_dir

    def save_image(self, name: object, mime: str, data: object) -> dict[str, str]:
        if mime not in _IMAGE_SIGNATURES:
            raise ValueError("Attach PNG, JPEG, GIF, or WebP images, or a text-based file.")
        raw = decode_base64(data, "Invalid image data.")
        if not raw or len(raw) > MAX_ATTACHMENT_BYTES:
            raise ValueError("Each image must be smaller than 8 MB.")
        if not self._matches_type(mime, raw):
            raise ValueError("The image contents do not match the declared image type.")

        self._dir.mkdir(parents=True, exist_ok=True)
        used = sum(p.stat().st_size for p in self._dir.glob("*.bin") if p.is_file())
        if used + len(raw) > MAX_TOTAL_BYTES:
            raise ValueError("Local image attachments reached the 50 MB limit. Delete saved chats to free space.")

        attachment_id = uuid.uuid4().hex
        safe_name = Path(str(name)).name.replace("\x00", "")[:180] or "image"
        (self._dir / f"{attachment_id}.bin").write_bytes(raw)
        meta = {"id": attachment_id, "name": safe_name, "mime": mime}
        (self._dir / f"{attachment_id}.json").write_text(
            json.dumps(meta, ensure_ascii=False), encoding="utf-8"
        )
        return {**meta, "url": "peditx-attachment://" + attachment_id}

    def resolve_images(self, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Return a copy of ``messages`` with attachment URLs replaced by inline data URLs."""
        resolved = json.loads(json.dumps(messages, ensure_ascii=False))
        for image in _image_blocks(resolved):
            match = _URL_PATTERN.fullmatch(str(image.get("url", "")))
            if match:
                image["url"] = self._data_url(match.group(1))
        return resolved

    def prune(self, sessions: dict[str, Any]) -> None:
        """Delete attachments no saved conversation references any more."""
        if not self._dir.is_dir():
            return
        keep = set()
        for session in sessions.values():
            for image in _image_blocks(session.get("messages", [])):
                match = _URL_PATTERN.fullmatch(str(image.get("url", "")))
                if match:
                    keep.add(match.group(1))
        for meta in self._dir.glob("*.json"):
            if meta.stem in keep:
                continue
            try:
                meta.unlink()
                (self._dir / f"{meta.stem}.bin").unlink(missing_ok=True)
            except OSError:
                pass

    # --- helpers ---------------------------------------------------------
    def _data_url(self, attachment_id: str) -> str:
        meta = json.loads((self._dir / f"{attachment_id}.json").read_text(encoding="utf-8"))
        data = (self._dir / f"{attachment_id}.bin").read_bytes()
        if meta.get("id") != attachment_id or len(data) > MAX_ATTACHMENT_BYTES:
            raise ValueError("A saved image attachment is missing or invalid.")
        return f"data:{meta['mime']};base64," + base64.b64encode(data).decode("ascii")

    @staticmethod
    def _matches_type(mime: str, raw: bytes) -> bool:
        signature = _IMAGE_SIGNATURES[mime]
        if signature is None:
            return len(raw) >= 12 and raw.startswith(b"RIFF") and raw[8:12] == b"WEBP"
        return raw.startswith(signature)


def _image_blocks(messages: list[Any]) -> Iterator[dict[str, Any]]:
    """Yield every ``image_url`` payload dict found in message content blocks."""
    for message in messages:
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, list):
            continue
        for block in content:
            if isinstance(block, dict) and block.get("type") == "image_url":
                image = block.get("image_url")
                if isinstance(image, dict):
                    yield image
