"""Saved conversations kept in the per-user state folder."""
from __future__ import annotations

import json
import re
import threading
import time
from typing import Any

from .attachments import AttachmentStore
from .config import ConfigStore
from .constants import MAX_SAVED_SESSIONS
from .paths import AppPaths
from .util import atomic_write_text

MAX_MESSAGES = 2000  # MAX_ENCODED_BYTES is the real bound
MAX_ENCODED_BYTES = 4_000_000
_SESSION_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")


class SessionStore:
    def __init__(self, paths: AppPaths, config: ConfigStore, attachments: AttachmentStore) -> None:
        self._paths = paths
        self._config = config
        self._attachments = attachments
        self._lock = threading.Lock()

    def load_all(self) -> dict[str, dict[str, Any]]:
        try:
            value = json.loads(self._paths.sessions_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return value if isinstance(value, dict) else {}

    def get(self, session_id: str) -> dict[str, Any] | None:
        return self.load_all().get(session_id)

    def summaries(self) -> list[dict[str, Any]]:
        summaries = (
            {"id": s.get("id"), "title": s.get("title", "Untitled chat"), "updated": s.get("updated", 0)}
            for s in self.load_all().values()
        )
        return sorted(summaries, key=lambda s: s["updated"], reverse=True)

    def save(self, session_id: object, title: object, messages: object) -> None:
        if not self._config.load()["persist_sessions"]:
            raise PermissionError("Local chat saving is turned off in Settings.")
        if not isinstance(session_id, str) or not _SESSION_ID.fullmatch(session_id):
            raise ValueError("Invalid conversation ID.")
        if not isinstance(messages, list) or not messages or len(messages) > MAX_MESSAGES:
            raise ValueError("Invalid or oversized conversation history.")
        encoded = json.dumps(messages, ensure_ascii=False, separators=(",", ":")).encode()
        if len(encoded) > MAX_ENCODED_BYTES:
            raise ValueError("This conversation is larger than the 4 MB local storage limit.")

        with self._lock:
            sessions = self.load_all()
            sessions[session_id] = {
                "id": session_id,
                "title": str(title)[:100],
                "updated": int(time.time()),
                "messages": messages,
            }
            newest_first = sorted(sessions.items(), key=lambda pair: pair[1].get("updated", 0), reverse=True)
            sessions = dict(newest_first[:MAX_SAVED_SESSIONS])
            self._write(sessions)
            self._attachments.prune(sessions)

    def delete(self, session_id: str) -> None:
        with self._lock:
            sessions = self.load_all()
            sessions.pop(session_id, None)
            if sessions:
                self._write(sessions)
            else:
                self._remove_file()
            self._attachments.prune(sessions)

    def clear(self) -> None:
        with self._lock:
            self._remove_file()
            self._attachments.prune({})

    # --- helpers ---------------------------------------------------------
    def _write(self, sessions: dict[str, Any]) -> None:
        self._paths.state_dir.mkdir(parents=True, exist_ok=True)
        atomic_write_text(self._paths.sessions_file, json.dumps(sessions, ensure_ascii=False))

    def _remove_file(self) -> None:
        try:
            self._paths.sessions_file.unlink()
        except FileNotFoundError:
            pass
