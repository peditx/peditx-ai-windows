"""Persistent settings: loading with defaults and validation, and saving."""
from __future__ import annotations

import json
from typing import Any

from .constants import (
    ACCESS_MODES,
    DEFAULT_TIMEOUT,
    DEFAULT_TOOL_STEPS,
    MAX_TIMEOUT,
    MIN_TIMEOUT,
    THINKING_EFFORTS,
    TOOL_STEP_OPTIONS,
)
from .paths import AppPaths

AppConfig = dict[str, Any]


class ConfigStore:
    """Reads and writes the private config file."""

    def __init__(self, paths: AppPaths) -> None:
        self._paths = paths

    def load(self) -> AppConfig:
        raw = self._read_raw()
        legacy = {key: str(raw.get(key, "")) for key in ("endpoint", "model", "api_key")}
        sources = self._normalize_sources(raw.get("api_sources"))
        active = str(raw.get("active_api_source", "default"))
        if not sources:
            sources = [{"id": "default", "name": "Default API", **legacy}]
        if not any(source["id"] == active for source in sources):
            active = sources[0]["id"]
        selected = next(source for source in sources if source["id"] == active)
        return {
            "endpoint": selected["endpoint"] or legacy["endpoint"],
            "model": selected["model"] or legacy["model"],
            "api_key": selected["api_key"] or legacy["api_key"],
            "api_sources": sources,
            "active_api_source": active,
            "max_tool_steps": self._tool_steps(raw),
            "mode": self._choice(raw, "mode", ACCESS_MODES, "observe"),
            "thinking_effort": self._choice(raw, "thinking_effort", THINKING_EFFORTS, "auto"),
            "workspace_path": str(raw.get("workspace_path", self._paths.default_workspace)),
            "persist_sessions": bool(raw.get("persist_sessions", True)),
            "remote_url": str(raw.get("remote_url", "")),
            "remote_branch": str(raw.get("remote_branch", "main")),
            "timeout": self._timeout(raw),
        }

    def save(self, config: AppConfig) -> None:
        """Write the config, mirroring the top-level connection into the active source."""
        active = config.get("active_api_source")
        for source in config.get("api_sources") or []:
            if source.get("id") == active:
                source.update(
                    endpoint=config.get("endpoint", ""),
                    model=config.get("model", ""),
                    api_key=config.get("api_key", ""),
                )
                break
        self._paths.app_dir.mkdir(parents=True, exist_ok=True)
        self._paths.config_file.write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")

    def clear(self) -> None:
        try:
            self._paths.config_file.unlink()
        except FileNotFoundError:
            pass

    # --- helpers ---------------------------------------------------------
    def _read_raw(self) -> dict[str, Any]:
        try:
            value = json.loads(self._paths.config_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return value if isinstance(value, dict) else {}

    @staticmethod
    def _normalize_sources(raw_sources: Any) -> list[dict[str, str]]:
        if not isinstance(raw_sources, list):
            return []
        return [
            {
                "id": str(item.get("id", "")),
                "name": str(item.get("name", "API connection")),
                "endpoint": str(item.get("endpoint", "")),
                "model": str(item.get("model", "")),
                "api_key": str(item.get("api_key", "")),
            }
            for item in raw_sources
            if isinstance(item, dict) and item.get("id")
        ]

    @staticmethod
    def _timeout(raw: dict[str, Any]) -> int:
        try:
            requested = int(raw.get("timeout", DEFAULT_TIMEOUT))
        except (TypeError, ValueError):
            return DEFAULT_TIMEOUT
        return min(MAX_TIMEOUT, max(MIN_TIMEOUT, requested))

    @staticmethod
    def _tool_steps(raw: dict[str, Any]) -> int:
        try:
            candidate = int(raw.get("max_tool_steps", DEFAULT_TOOL_STEPS))
        except (TypeError, ValueError):
            return DEFAULT_TOOL_STEPS
        return candidate if candidate in TOOL_STEP_OPTIONS else DEFAULT_TOOL_STEPS

    @staticmethod
    def _choice(raw: dict[str, Any], key: str, allowed: frozenset[str], default: str) -> str:
        value = raw.get(key)
        return value if value in allowed else default
