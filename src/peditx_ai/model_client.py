"""Talking to the user's OpenAI Chat Completions-compatible endpoint."""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from .api_errors import api_error
from .attachments import AttachmentStore
from .config import AppConfig, ConfigStore
from .history import trim_history
from .persona import PersonaStore
from .prompts import SYSTEM_PROMPT
from .skills import SkillLibrary
from .tool_schemas import TOOLS

MAX_PAYLOAD_BYTES = 30_000_000
_CHAT_RESPONSE_LIMIT = 4_000_000
_MODELS_RESPONSE_LIMIT = 2_000_000
_MODELS_TIMEOUT = 45
_PROFILE_DOC_CHARS = 25_000
_PLAN_MODE_NOTE = (
    ". Inspect relevant local or explicitly named remote resources, then provide an ordered plan. "
    "Do not call mutating tools or claim changes were made; wait for the user to switch to "
    "Ask or Full access."
)
_CHAT_SUFFIX = "/chat/completions"
_UNREACHABLE = "Could not reach the API endpoint ({reason}). Check the API URL and that your tunnel is up."


class ModelClient:
    def __init__(
        self,
        config: ConfigStore,
        persona: PersonaStore,
        skills: SkillLibrary,
        attachments: AttachmentStore,
    ) -> None:
        self._config = config
        self._persona = persona
        self._skills = skills
        self._attachments = attachments

    def complete(self, messages: list[dict], allow_tools: bool = True) -> dict[str, Any]:
        """Send the conversation and return the assistant message."""
        config = self._config.load()
        if not config["endpoint"] or not config["model"] or not config["api_key"]:
            raise ValueError("Enter and save the API URL, model, and key in Settings first.")

        payload = json.dumps(self._build_request(config, messages, allow_tools)).encode()
        if len(payload) > MAX_PAYLOAD_BYTES:
            raise ValueError(
                "This request with its images and history is larger than the 30 MB limit. "
                "Start a new chat or attach fewer files."
            )
        timeout = config["timeout"]
        request = urllib.request.Request(
            self._chat_url(config),
            data=payload,
            headers=self._headers(config, json_body=True),
            method="POST",
        )
        raw = self._send(
            request,
            timeout,
            _CHAT_RESPONSE_LIMIT,
            "API request failed",
            f"The API endpoint did not answer within {timeout} seconds. "
            'Start a new chat, or raise "timeout" in the config file.',
        )
        choices = self._parse_chat_response(raw).get("choices") or []
        if not choices:
            raise ValueError("The response had no choices. Check Chat Completions compatibility.")
        return choices[0].get("message", {})

    def list_models(self) -> list[str]:
        config = self._config.load()
        if not config["endpoint"] or not config["api_key"]:
            raise ValueError("Save the API URL and key first.")
        base = self._base_url(config)
        url = (base[: -len(_CHAT_SUFFIX)] if base.endswith(_CHAT_SUFFIX) else base) + "/models"
        request = urllib.request.Request(url, headers=self._headers(config), method="GET")
        raw = self._send(
            request,
            _MODELS_TIMEOUT,
            _MODELS_RESPONSE_LIMIT,
            "Model list request failed",
            "The API endpoint did not answer within 45 seconds.",
        )
        entries = json.loads(raw).get("data", [])
        models = sorted({str(x.get("id")) for x in entries if isinstance(x, dict) and x.get("id")})
        if not models:
            raise ValueError("The API returned no models in the standard /models format.")
        return models

    # --- request building ------------------------------------------------
    def _build_request(self, config: AppConfig, messages: list[dict], allow_tools: bool) -> dict[str, Any]:
        trimmed, _ = trim_history(messages)
        system_prompt = self._system_prompt(config)
        history = self._attachments.resolve_images(trimmed)
        request: dict[str, Any] = {
            "model": config["model"],
            "messages": [{"role": "system", "content": system_prompt}, *history],
            "tools": TOOLS,
            "tool_choice": "auto" if allow_tools else "none",
        }
        if config["thinking_effort"] != "auto":
            request["reasoning_effort"] = config["thinking_effort"]
        request["stream"] = False
        return request

    def _system_prompt(self, config: AppConfig) -> str:
        mode = config["mode"]
        workspace = Path(config["workspace_path"]).expanduser().resolve()
        workspace_context = (
            "\n\n<designated_workspace>\n"
            f"The user-selected PeDitX-AI workspace is: {workspace}\n"
            "Use this folder for project and file work when relevant. It is separate from "
            "OS-managed system folders. "
            "Do not scan it broadly; inspect only paths relevant to the user's request. "
            "It may be an already-mounted SMB share. Never mount it, change mount settings, or "
            "request/store SMB credentials. "
            "Access to files still follows the active access mode and the user's confirmation "
            "choices.\n</designated_workspace>"
        )
        documents = self._persona.read_docs()
        profile = (
            "\n\n<user_profile>\n"
            + "\n\n".join(
                f"<{Path(name).stem.lower()}>\n{text[:_PROFILE_DOC_CHARS]}\n</{Path(name).stem.lower()}>"
                for name, text in documents.items()
            )
            + "\n</user_profile>"
        )
        skill_index = (
            "\n\n<available_skills>\n"
            + "\n".join(
                f"- {item['name']}: {item['description']} (read_skill name={item['name']})"
                for item in self._skills.catalog()
            )
            + "\n</available_skills>"
        )
        mode_note = _PLAN_MODE_NOTE if mode == "plan" else ""
        return (
            SYSTEM_PROMPT + "\nYou are PeDitX-AI.\nAccess mode: " + mode + mode_note
            + workspace_context + profile + skill_index
        )

    # --- transport -------------------------------------------------------
    @staticmethod
    def _base_url(config: AppConfig) -> str:
        return config["endpoint"].rstrip("/")

    def _chat_url(self, config: AppConfig) -> str:
        base = self._base_url(config)
        return base if base.endswith(_CHAT_SUFFIX) else base + _CHAT_SUFFIX

    @staticmethod
    def _headers(config: AppConfig, json_body: bool = False) -> dict[str, str]:
        headers = {"Authorization": "Bearer " + config["api_key"]}
        if json_body:
            headers["Content-Type"] = "application/json"
        return headers

    @staticmethod
    def _send(
        request: urllib.request.Request,
        timeout: int,
        read_limit: int,
        failure_label: str,
        timeout_message: str,
    ) -> bytes:
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read(read_limit)
        except urllib.error.HTTPError as exc:
            body = exc.read(4000).decode(errors="replace")
            raise ValueError(api_error(failure_label, exc.code, body)) from exc
        except urllib.error.URLError as exc:
            raise ValueError(_UNREACHABLE.format(reason=exc.reason)) from exc
        except TimeoutError as exc:
            raise ValueError(timeout_message) from exc

    @staticmethod
    def _parse_chat_response(raw: bytes) -> dict[str, Any]:
        try:
            return json.loads(raw)
        except ValueError:
            pass
        # Some OpenAI-compatible gateways answer with an event-stream body:
        # one complete JSON frame followed by "data: [DONE]".
        try:
            return json.loads(raw.split(b"data:", 1)[0])
        except ValueError as exc:
            raise ValueError("The API returned a response that is not valid JSON.") from exc
