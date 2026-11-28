"""The user-selected workspace folder: validation, creation, and the folder picker."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

from .config import ConfigStore
from .paths import AppPaths

# Forces UTF-8 on both sides so non-ASCII paths (Persian folder names) survive
# the round trip through Windows PowerShell 5.1.
_FOLDER_DIALOG_SCRIPT = (
    "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; "
    "Add-Type -AssemblyName System.Windows.Forms; "
    "$d=New-Object System.Windows.Forms.FolderBrowserDialog; "
    "$d.Description='Choose PeDitX-AI workspace'; "
    "if($d.ShowDialog() -eq 'OK'){ $d.SelectedPath }"
)


class WorkspaceService:
    def __init__(self, paths: AppPaths, config: ConfigStore) -> None:
        self._paths = paths
        self._config = config

    def initialize(self) -> None:
        """Create the default workspace on first run; custom folders are never created."""
        configured = Path(self._config.load()["workspace_path"]).expanduser()
        if configured == self._paths.default_workspace:
            configured.mkdir(parents=True, exist_ok=True)

    def current(self) -> Path:
        return Path(self._config.load()["workspace_path"]).expanduser().resolve()

    def validate(self, raw: object) -> str:
        """Return the resolved path, or raise if it is not a safe dedicated data folder."""
        path = Path(os.path.expandvars(os.path.expanduser(str(raw)))).resolve()
        if not path.is_absolute() or not path.is_dir():
            raise ValueError("Choose an existing, mounted folder for the PeDitX-AI workspace.")

        home = self._paths.home.resolve()
        blocked_roots = self._system_roots() + self._private_roots()
        if path == home or any(path == root or root in path.parents for root in blocked_roots):
            raise ValueError(
                "Choose a dedicated data folder, not a system or PeDitX-AI private configuration folder."
            )

        # Another user's profile is off limits; this account's own profile stays usable.
        users_root = Path(os.environ.get("SystemDrive", r"C:")) / "Users"
        if users_root.is_absolute() and users_root.resolve() in path.parents and home not in path.parents:
            raise ValueError(
                "Choose a folder inside your own user profile or on another drive, "
                "not another user's profile."
            )
        if path.anchor and path.parent == path:
            raise ValueError("Choose a specific folder on the drive, not the drive root itself.")
        if not os.access(path, os.R_OK):
            raise PermissionError("The PeDitX-AI workspace folder is not readable by this user.")
        return str(path)

    def choose_folder(self) -> str | None:
        """Show the Windows folder picker; return the validated path, or None if cancelled."""
        selected = subprocess.run(
            ["powershell", "-NoProfile", "-STA", "-Command", _FOLDER_DIALOG_SCRIPT],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=300,
        )
        if selected.returncode or not selected.stdout.strip():
            return None
        return self.validate(selected.stdout.strip())

    # --- helpers ---------------------------------------------------------
    @staticmethod
    def _system_roots() -> list[Path]:
        """Windows system locations stay blocked: OS, program installs, and system-wide data."""
        env = os.environ
        return [
            Path(env.get("SystemRoot", r"C:\Windows")),
            Path(env.get("ProgramFiles", r"C:\Program Files")),
            Path(env.get("ProgramFiles(x86)", r"C:\Program Files (x86)")),
            Path(env.get("ProgramData", r"C:\ProgramData")),
        ]

    def _private_roots(self) -> list[Path]:
        paths = self._paths
        return [
            paths.app_dir.resolve(),
            paths.config_home.resolve(),
            paths.state_home.resolve(),
            (paths.home / "AppData").resolve(),
        ]
