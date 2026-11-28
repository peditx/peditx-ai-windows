"""Path rules that decide what the file tools may touch, per access mode."""
from __future__ import annotations

import os
from pathlib import Path

from ..config import ConfigStore
from ..paths import AppPaths

_SENSITIVE_DIRS = frozenset(
    {
        ".ssh", ".gnupg", ".pki", "keyrings", "google-chrome", "chromium", "mozilla",
        ".mozilla", ".codex", ".claude", ".opencode", ".hermes", ".aws",
    }
)
_CREDENTIAL_NAMES = frozenset(
    {
        "auth.json", "credentials", "cookies", "cookie", "token", "secret", "secrets",
        "api_key", "api-key", "id_rsa", "id_ed25519",
    }
)
_REMOTE_BLOCKED = frozenset(
    {
        ".ssh", ".gnupg", ".aws", ".pki", "keyrings", ".mozilla", "google-chrome", "chromium",
        "firefox", "shadow", "gshadow", "id_rsa", "id_ed25519", "authorized_keys",
        "credentials", "secrets", ".env",
    }
)
_MAX_REMOTE_PATH = 2048


class PathPolicy:
    """Resolves and vets local paths for the file tools."""

    def __init__(self, paths: AppPaths, config: ConfigStore) -> None:
        self._paths = paths
        self._config = config

    def resolve(self, raw: object, mode: str) -> Path:
        path = Path(os.path.expandvars(os.path.expanduser(str(raw)))).resolve()
        self._reject_private_data(path)
        if any(part.casefold() in _SENSITIVE_DIRS for part in path.parts):
            raise ValueError(
                "Access to this sensitive directory is blocked, including inside the selected workspace."
            )
        if path.name.casefold() in _CREDENTIAL_NAMES:
            raise ValueError("This file looks like a credential and cannot be accessed by file tools.")

        workspace = Path(self._config.load()["workspace_path"]).expanduser().resolve()
        if path == workspace or workspace in path.parents or mode == "full":
            return path
        home = Path.home().resolve()
        if path != home and home not in path.parents:
            raise ValueError(
                "Limited and ask modes can only access your home folder and the selected PeDitX-AI workspace."
            )
        return path

    def _reject_private_data(self, path: Path) -> None:
        app_dir = self._paths.app_dir.resolve()
        state_dir = self._paths.state_dir.resolve()
        private = {self._paths.config_file.resolve(), app_dir, state_dir}
        if path in private or app_dir in path.parents or state_dir in path.parents:
            raise ValueError(
                "PeDitX-AI private configuration and saved chat data are not available to file tools."
            )


def validate_remote_path(raw: object) -> str:
    """Vet an absolute path on an SSH host; credential-bearing locations are refused."""
    value = str(raw or "")
    if not value.startswith("/") or len(value) > _MAX_REMOTE_PATH or any(ord(c) < 32 for c in value):
        raise ValueError("Use a valid absolute path on the remote host.")
    if any(part.casefold() in _REMOTE_BLOCKED for part in Path(value).parts) or (
        Path(value).name.casefold() in _REMOTE_BLOCKED
    ):
        raise ValueError(
            "This path may contain credentials or authentication data and is blocked for "
            "structured remote file operations."
        )
    return value
