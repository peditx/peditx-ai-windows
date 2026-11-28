"""Validating and applying settings changes requested through the web UI."""
from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

from .config import AppConfig, ConfigStore
from .constants import ACCESS_MODES, THINKING_EFFORTS, TOOL_STEP_OPTIONS
from .git_utils import safe_remote_url
from .workspace import WorkspaceService

MAX_API_SOURCES = 20
MAX_SOURCE_NAME_CHARS = 80


def _validated_mode(value: object) -> str:
    if value not in ACCESS_MODES:
        raise ValueError("Invalid access mode.")
    return value  # type: ignore[return-value]


def _validated_thinking(value: object) -> str:
    if value not in THINKING_EFFORTS:
        raise ValueError("Invalid thinking effort.")
    return value  # type: ignore[return-value]


def _validated_tool_steps(value: object) -> int:
    message = "Choose one of the available work step limits."
    try:
        steps = int(value)  # type: ignore[call-overload]
    except (TypeError, ValueError):
        raise ValueError(message) from None
    if steps not in TOOL_STEP_OPTIONS:
        raise ValueError(message)
    return steps


class SettingsService:
    def __init__(self, config: ConfigStore, workspace: WorkspaceService) -> None:
        self._config = config
        self._workspace = workspace

    def public_view(self) -> dict[str, Any]:
        """Settings for the UI; API keys are reduced to a "has key" flag."""
        c = self._config.load()
        return {
            "endpoint": c["endpoint"],
            "model": c["model"],
            "mode": c["mode"],
            "thinking_effort": c["thinking_effort"],
            "workspace_path": c["workspace_path"],
            "has_key": bool(c["api_key"]),
            "api_sources": [
                {
                    "id": s["id"],
                    "name": s["name"],
                    "endpoint": s["endpoint"],
                    "model": s["model"],
                    "has_key": bool(s["api_key"]),
                }
                for s in c["api_sources"]
            ],
            "active_api_source": c["active_api_source"],
            "max_tool_steps": c["max_tool_steps"],
            "persist_sessions": c["persist_sessions"],
        }

    def update(self, body: dict[str, Any]) -> None:
        """Apply the full Settings form."""
        old = self._config.load()
        active = str(body.get("active_api_source", old["active_api_source"]))
        prior_active = next((s for s in old["api_sources"] if s["id"] == active), {})
        key = str(body.get("api_key", "")) or str(prior_active.get("api_key", ""))

        mode = _validated_mode(body.get("mode", "observe"))
        endpoint = str(body.get("endpoint", ""))
        model = str(body.get("model", ""))
        if endpoint and urlparse(endpoint).scheme not in {"http", "https"}:
            raise ValueError("The API URL must use http or https.")
        thinking = _validated_thinking(body.get("thinking_effort", old["thinking_effort"]))
        max_tool_steps = _validated_tool_steps(body.get("max_tool_steps", old["max_tool_steps"]))
        workspace = self._workspace.validate(body.get("workspace_path", old["workspace_path"]))
        persist_sessions = bool(body.get("persist_sessions", old["persist_sessions"]))

        sources = self._merged_sources(body, old, active, endpoint, model, key)
        if not sources:
            sources = [{"id": "default", "name": "Default API", "endpoint": endpoint, "model": model, "api_key": key}]
            active = "default"
        if not any(s["id"] == active for s in sources):
            raise ValueError("Choose a saved API source.")

        self._config.save(
            {
                "endpoint": endpoint,
                "model": model,
                "api_key": key,
                "api_sources": sources,
                "active_api_source": active,
                "max_tool_steps": max_tool_steps,
                "mode": mode,
                "thinking_effort": thinking,
                "workspace_path": workspace,
                "persist_sessions": persist_sessions,
                "remote_url": old.get("remote_url", ""),
                "remote_branch": old.get("remote_branch", "main"),
                "timeout": old["timeout"],
            }
        )

    def quick_update(self, body: dict[str, Any]) -> dict[str, Any]:
        """Apply the composer's quick controls (model, mode, thinking, work steps)."""
        updated = dict(self._config.load())
        if "model" in body:
            updated["model"] = str(body["model"]).strip()
        if "mode" in body:
            updated["mode"] = _validated_mode(body["mode"])
        if "thinking_effort" in body:
            updated["thinking_effort"] = _validated_thinking(body["thinking_effort"])
        if "max_tool_steps" in body:
            updated["max_tool_steps"] = _validated_tool_steps(body["max_tool_steps"])
        self._config.save(updated)
        return {
            "ok": True,
            "model": updated["model"],
            "mode": updated["mode"],
            "thinking_effort": updated["thinking_effort"],
            "max_tool_steps": updated["max_tool_steps"],
        }

    def set_workspace(self, raw: object) -> str:
        config = self._config.load()
        config["workspace_path"] = self._workspace.validate(raw)
        self._config.save(config)
        return config["workspace_path"]

    def update_remote(self, body: dict[str, Any]) -> None:
        config = self._config.load()
        config["remote_url"] = safe_remote_url(body["remote_url"]) if body.get("remote_url") else ""
        config["remote_branch"] = str(body.get("remote_branch", "main")).strip() or "main"
        self._config.save(config)

    # --- helpers ---------------------------------------------------------
    @staticmethod
    def _merged_sources(
        body: dict[str, Any], old: AppConfig, active: str, endpoint: str, model: str, key: str
    ) -> list[dict[str, str]]:
        """Merge submitted API sources with stored ones; only the active source takes new values."""
        incoming = body.get("api_sources", old["api_sources"])
        if not isinstance(incoming, list):
            raise ValueError("API sources must be a list.")
        if len(incoming) > MAX_API_SOURCES:
            raise ValueError("You can save up to 20 API sources.")

        previous = {s["id"]: s for s in old["api_sources"]}
        sources = []
        for item in incoming:
            if not isinstance(item, dict):
                continue
            source_id = str(item.get("id", "")).strip()
            name = str(item.get("name", "")).strip()[:MAX_SOURCE_NAME_CHARS]
            if not source_id or not name:
                continue
            prior = previous.get(source_id, {})
            is_active = source_id == active
            sources.append(
                {
                    "id": source_id,
                    "name": name,
                    "endpoint": endpoint if is_active else str(prior.get("endpoint", "")),
                    "model": model if is_active else str(prior.get("model", "")),
                    "api_key": key
                    if is_active and body.get("api_key")
                    else str(prior.get("api_key", "")),
                }
            )
        return sources
