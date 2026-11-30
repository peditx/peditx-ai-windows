"""The JSON API behind the web UI: one method per endpoint."""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ..documents import extract_document_attachment
from ..services import Services

DEFAULT_BODY_LIMIT = 2_000_000
LARGE_BODY_LIMIT = 12_000_000
_LARGE_BODY_PATHS = frozenset({"/api/chat", "/api/attachment"})
MAX_CHAT_MESSAGES = 2000  # model_client.trim_history bounds context; this is only a sanity cap

JsonObject = dict[str, Any]


class NotFound(Exception):
    """Raised for an unknown conversation; the server answers 404."""


class ApiController:
    """Maps API paths to service calls. Handlers return JSON-serializable dicts."""

    def __init__(self, services: Services) -> None:
        self._s = services
        self.get_routes: dict[str, Callable[[], JsonObject]] = {
            "/api/config": self.get_config,
            "/api/persona": self.get_persona,
            "/api/sessions": self.get_sessions,
        }
        self.post_routes: dict[str, Callable[[JsonObject], JsonObject]] = {
            "/api/models": self.discover_models,
            "/api/workspace/choose": self.choose_workspace,
            "/api/workspace": self.set_workspace,
            "/api/attachment": self.add_attachment,
            "/api/persona/save": self.save_persona_doc,
            "/api/skills/discover": self.discover_skills,
            "/api/skills/install": self.install_skill,
            "/api/skills/delete": self.remove_skill,
            "/api/remote/config": self.save_remote_config,
            "/api/remote/pull": self.pull_remote,
            "/api/remote/push": self.push_remote,
            "/api/config": self.save_config,
            "/api/quick-settings": self.save_quick_settings,
            "/api/chat": self.chat,
            "/api/execute": self.execute_tool,
            "/api/clear": self.clear_config,
            "/api/session/save": self.save_session,
            "/api/session/delete": self.delete_session,
            "/api/session/clear": self.clear_sessions,
        }

    @staticmethod
    def body_limit(path: str) -> int:
        return LARGE_BODY_LIMIT if path in _LARGE_BODY_PATHS else DEFAULT_BODY_LIMIT

    # --- GET -------------------------------------------------------------
    def get_config(self) -> JsonObject:
        return self._s.settings.public_view()

    def get_persona(self) -> JsonObject:
        config = self._s.config.load()
        return {
            "documents": self._s.persona.read_docs(),
            "remote_url": config.get("remote_url", ""),
            "remote_branch": config.get("remote_branch", "main"),
            "skills": self._s.skills.catalog(),
        }

    def get_sessions(self) -> JsonObject:
        return {
            "sessions": self._s.sessions.summaries(),
            "enabled": self._s.config.load()["persist_sessions"],
        }

    def get_session(self, session_id: str) -> JsonObject:
        session = self._s.sessions.get(session_id)
        if not session:
            raise NotFound("Conversation not found.")
        return session

    # --- settings and workspace -----------------------------------------
    def save_config(self, body: JsonObject) -> JsonObject:
        self._s.settings.update(body)
        return {"ok": True}

    def save_quick_settings(self, body: JsonObject) -> JsonObject:
        return self._s.settings.quick_update(body)

    def choose_workspace(self, body: JsonObject) -> JsonObject:
        chosen = self._s.workspace.choose_folder()
        return {"cancelled": True} if chosen is None else {"workspace_path": chosen}

    def set_workspace(self, body: JsonObject) -> JsonObject:
        return {"workspace_path": self._s.settings.set_workspace(body.get("workspace_path", ""))}

    def clear_config(self, body: JsonObject) -> JsonObject:
        self._s.config.clear()
        return {"ok": True}

    # --- model -----------------------------------------------------------
    def discover_models(self, body: JsonObject) -> JsonObject:
        return {"models": self._s.model.list_models()}

    def chat(self, body: JsonObject) -> JsonObject:
        messages = body.get("messages", [])
        if not isinstance(messages, list) or len(messages) > MAX_CHAT_MESSAGES:
            raise ValueError("Invalid or oversized conversation history.")
        return {"message": self._s.model.complete(messages, allow_tools=not body.get("no_tools"))}

    def execute_tool(self, body: JsonObject) -> JsonObject:
        mode = body.get("mode", "observe")
        if mode != self._s.config.load()["mode"]:
            raise ValueError("Access mode changed. Refresh the page.")
        return self._s.tools.run(body.get("name", ""), body.get("args", {}), mode)

    # --- attachments -----------------------------------------------------
    def add_attachment(self, body: JsonObject) -> JsonObject:
        mime = str(body.get("mime", ""))
        name = str(body.get("name", "attachment"))
        data = body.get("data", "")
        if mime.startswith("image/"):
            return self._s.attachments.save_image(name, mime, data)
        return extract_document_attachment(name, mime, data)

    # --- memory and skills -----------------------------------------------
    def save_persona_doc(self, body: JsonObject) -> JsonObject:
        self._s.persona.write_doc(body.get("name", ""), body.get("content", ""))
        return {"ok": True}

    def discover_skills(self, body: JsonObject) -> JsonObject:
        return {"skills": self._s.skills.discover_in_git(body.get("repo_url", ""))}

    def install_skill(self, body: JsonObject) -> JsonObject:
        return self._s.skills.install_from_git(body.get("repo_url", ""), body.get("subdir", ""))

    def remove_skill(self, body: JsonObject) -> JsonObject:
        self._s.skills.remove(body.get("name", ""))
        return {"ok": True}

    # --- remote sync -----------------------------------------------------
    def save_remote_config(self, body: JsonObject) -> JsonObject:
        self._s.settings.update_remote(body)
        return {"ok": True}

    def pull_remote(self, body: JsonObject) -> JsonObject:
        return {"message": self._s.remote_sync.pull()}

    def push_remote(self, body: JsonObject) -> JsonObject:
        return {"message": self._s.remote_sync.push()}

    # --- sessions --------------------------------------------------------
    def save_session(self, body: JsonObject) -> JsonObject:
        self._s.sessions.save(body.get("id", ""), body.get("title", "Untitled chat"), body.get("messages", []))
        return {"ok": True}

    def delete_session(self, body: JsonObject) -> JsonObject:
        self._s.sessions.delete(str(body.get("id", "")))
        return {"ok": True}

    def clear_sessions(self, body: JsonObject) -> JsonObject:
        self._s.sessions.clear()
        return {"ok": True}
