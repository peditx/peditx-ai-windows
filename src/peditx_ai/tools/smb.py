"""Mapping an SMB share through the Windows network redirector."""
from __future__ import annotations

import re
import subprocess
from typing import Any

from ..config import ConfigStore
from ..constants import READ_ONLY_MODES
from ..workspace import WorkspaceService

_SERVER = re.compile(r"[A-Za-z0-9][A-Za-z0-9.-]*")
_SHARE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._$ -]*")
_MAX_SERVER_CHARS = 253
_MAX_SHARE_CHARS = 120


class SmbTool:
    def __init__(self, workspace: WorkspaceService, config: ConfigStore) -> None:
        self._workspace = workspace
        self._config = config

    def connect(self, args: dict, mode: str) -> dict[str, Any]:
        if mode in READ_ONLY_MODES:
            raise PermissionError(
                "Read-only modes cannot mount SMB shares. Choose Ask every time to approve this connection."
            )
        server = str(args.get("server", ""))
        share = str(args.get("share", ""))
        if len(server) > _MAX_SERVER_CHARS or not _SERVER.fullmatch(server) or ".." in server:
            raise ValueError(
                "Enter only the SMB server name or IP address; do not include a URL or username."
            )
        if len(share) > _MAX_SHARE_CHARS or not _SHARE.fullmatch(share) or share in {".", ".."}:
            raise ValueError("Enter one SMB share name without a path or credentials.")

        unc = f"\\\\{server}\\{share}"
        # Map the share without prompting for credentials; a saved credential or an
        # already-connected session from Explorer lets net use succeed silently.
        result = subprocess.run(
            ["net", "use", unc], capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL
        )
        if result.returncode:
            raise RuntimeError(
                "Windows could not connect to that share. Map it in File Explorer first "
                "(it asks for credentials there), or use a share that needs no login, then try again."
            )

        drive = self._mapped_drive(result.stdout, unc)
        if drive:
            workspace = self._workspace.validate(drive + "\\")
            config = self._config.load()
            config["workspace_path"] = workspace
            self._config.save(config)
            return {
                "output": "SMB share mapped through Windows. The PeDitX-AI workspace now points to the mapped drive.",
                "workspace_path": workspace,
            }
        return {
            "output": "Windows connected to the SMB share, but no drive letter was mapped automatically. "
            "The share is ready; select its mapped location in File Explorer, then choose it as the "
            "PeDitX-AI workspace.",
            "unc": unc,
        }

    @staticmethod
    def _mapped_drive(net_use_output: str, unc: str) -> str:
        """Find the drive letter in the status table, where "OK" comes first and "Z:" second."""
        for line in net_use_output.splitlines():
            if unc.casefold() not in line.casefold():
                continue
            for token in line.split():
                if len(token) == 2 and token[1] == ":" and token[0].isalpha():
                    return token
        return ""
