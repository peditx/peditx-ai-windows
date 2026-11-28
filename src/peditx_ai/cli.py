"""Interactive terminal chat and the one-off configuration commands."""
from __future__ import annotations

import json
import secrets
import sys
from getpass import getpass
from typing import Any
from urllib.parse import urlparse

from .constants import READ_ONLY_MODES, READ_ONLY_TOOLS
from .services import Services

DEFAULT_TITLE = "CLI conversation"
RESUME_LIST_SIZE = 10
_YES = {"y", "yes"}


def _confirm(question: str) -> bool:
    return input(question).strip().casefold() in _YES


def _error(message: str) -> None:
    print(message, file=sys.stderr)


class CliApp:
    def __init__(self, services: Services) -> None:
        self._services = services

    # --- configuration commands -----------------------------------------
    def configure(self) -> None:
        config = self._services.config.load()
        endpoint = input(f"OpenAI-compatible API base URL [{config['endpoint']}]: ").strip() or config["endpoint"]
        parsed = urlparse(endpoint)
        if not endpoint or parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError(
                "Enter a complete API URL that starts with https:// (or http:// for a trusted local endpoint)."
            )
        model = input(f"Model ID [{config['model']}]: ").strip() or config["model"]
        key = getpass("API key (press Enter to keep the saved key): ").strip() or config["api_key"]
        if not key:
            raise ValueError("An API key is required.")
        config.update(endpoint=endpoint.rstrip("/"), model=model, api_key=key)
        self._services.config.save(config)
        print("Saved the API endpoint, model, and key in the private PeDitX-AI config file.")

    def list_models(self) -> None:
        for model in self._services.model.list_models():
            print(model)

    def choose_model(self) -> str:
        models = self._services.model.list_models()
        print("Available models:")
        for number, model in enumerate(models, 1):
            print(f"  {number}. {model}")
        choice = input("Choose a model number (or type its exact ID): ").strip()
        if choice.isdigit() and 1 <= int(choice) <= len(models):
            model = models[int(choice) - 1]
        elif choice in models:
            model = choice
        else:
            raise ValueError("No matching model was selected.")
        config = self._services.config.load()
        config["model"] = model
        self._services.config.save(config)
        print("Saved model: " + model)
        return model

    def set_mode(self, mode: str) -> bool:
        """Save the access mode; returns False if enabling Full access was not confirmed."""
        if mode == "full":
            print(
                "Full access can run arbitrary commands as your Windows user and on explicitly named "
                "SSH hosts, and change files on both. SMB mounts and memory changes still require confirmation."
            )
            if input("Type FULL to enable it: ").strip() != "FULL":
                print("Access mode unchanged.")
                return False
        config = self._services.config.load()
        config["mode"] = mode
        self._services.config.save(config)
        print("Access mode set to: " + mode)
        return True

    # --- chat ------------------------------------------------------------
    def run(self, initial_prompt: str | None = None) -> int:
        """Run the chat; returns the process exit code."""
        config = self._services.config.load()
        if not config["endpoint"] or not config["api_key"]:
            _error(
                "No API connection is configured yet. Run `assist --configure` to enter the "
                "endpoint, model, and API key, then retry."
            )
            return 2
        if not config["model"]:
            try:
                self.choose_model()
            except Exception as exc:
                _error("Could not select a model: " + str(exc))
                return 2
            config = self._services.config.load()

        print(f"PeDitX-AI CLI · {config['model']} · access: {config['mode']}")
        messages: list[dict[str, Any]] = []
        session_id = secrets.token_urlsafe(18)
        title = DEFAULT_TITLE
        if not initial_prompt and config["persist_sessions"]:
            resumed = self._offer_resume()
            if resumed:
                session_id, title, messages = resumed

        print("Type /exit to leave. Saved conversations can be resumed next time.\n")

        def persist() -> None:
            if config["persist_sessions"] and any(m.get("role") == "user" for m in messages):
                try:
                    self._services.sessions.save(session_id, title, messages)
                except (OSError, ValueError, PermissionError) as exc:
                    _error("\nCould not save conversation: " + str(exc))

        if initial_prompt:
            messages.append({"role": "user", "content": initial_prompt})
            title = initial_prompt[:72]
            try:
                self._turn(messages)
                persist()
            except (OSError, ValueError) as exc:
                _error(f"\nError: {exc}")
                return 1
            return 0

        while True:
            try:
                prompt = input("You> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not prompt:
                continue
            if prompt.casefold() in {"/exit", "/quit"}:
                break
            messages.append({"role": "user", "content": prompt})
            if title == DEFAULT_TITLE:
                title = prompt[:72]
            try:
                self._turn(messages)
                persist()
            except (OSError, ValueError) as exc:
                _error(f"\nError: {exc}")
                persist()
        return 0

    def _offer_resume(self) -> tuple[str, str, list[dict[str, Any]]] | None:
        saved = self._services.sessions.summaries()
        if not saved:
            return None
        print("\nSaved conversations:")
        for number, item in enumerate(saved[:RESUME_LIST_SIZE], 1):
            print(f"  {number}. {item['title']}")
        choice = input("Resume a conversation by number, or press Enter for a new one: ").strip()
        if not (choice.isdigit() and 1 <= int(choice) <= min(RESUME_LIST_SIZE, len(saved))):
            return None
        item = saved[int(choice) - 1]
        record = self._services.sessions.get(item["id"]) or {}
        print(f"Resumed: {item['title']}\n")
        return item["id"], item["title"], record.get("messages", [])

    def _turn(self, messages: list[dict[str, Any]]) -> None:
        """Answer the last user message, running tool calls until the model is done."""
        limit = self._services.config.load()["max_tool_steps"]
        step = 0
        while limit == 0 or step < limit:
            step += 1
            message = self._services.model.complete(messages)
            self._print_assistant(message)
            messages.append(message)
            calls = message.get("tool_calls") or []
            if not calls:
                return
            for call in calls:
                messages.append(self._run_tool_call(call))
        if messages and messages[-1].get("role") == "tool":
            message = self._services.model.complete(messages, allow_tools=False)
            self._print_assistant(message)
            messages.append(message)
        print(f"\nReached the {limit}-step limit. Raise Maximum work steps in Settings or send another message to continue.")

    def _run_tool_call(self, call: dict[str, Any]) -> dict[str, Any]:
        function = call.get("function", {})
        name = function.get("name", "")
        try:
            args = json.loads(function.get("arguments") or "{}")
        except ValueError:
            args = {}
        mode = self._services.config.load()["mode"]
        print(f"\n[tool: {name}] {json.dumps(args, ensure_ascii=False)}")

        result = self._execute_with_approval(name, args, mode)
        output = result.get("output") or result.get("error") or json.dumps(result, ensure_ascii=False)
        print("[result]\n" + str(output)[:12000])
        return {
            "role": "tool",
            "tool_call_id": call.get("id", ""),
            "content": json.dumps(result, ensure_ascii=False),
        }

    def _execute_with_approval(self, name: str, args: dict[str, Any], mode: str) -> dict[str, Any]:
        allowed = mode not in READ_ONLY_MODES or name in READ_ONLY_TOOLS
        approved = mode != "ask"
        if mode == "ask" and allowed:
            approved = _confirm("Allow this operation? [y/N] ")
        elif name == "smb_connect":
            print("Requested SMB mount:\n" + json.dumps(args, ensure_ascii=False))
            approved = _confirm("Mount this share through the operating system? [y/N] ")
        elif mode == "full" and name == "update_memory":
            print("Proposed saved memory:\n" + str(args.get("content", "")))
            approved = _confirm("Save this memory change? [y/N] ")

        if not allowed:
            return {"error": "The current limited access mode blocks this tool."}
        if not approved:
            return {"denied": True, "message": "The user denied this operation."}
        return self._services.tools.run(name, args, mode)

    @staticmethod
    def _print_assistant(message: dict[str, Any]) -> None:
        content = message.get("content")
        if content:
            text = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)
            print("\nAI> " + text)
