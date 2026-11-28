"""Structured SSH operations through the system OpenSSH client."""
from __future__ import annotations

import re
import shlex
import shutil
import subprocess
from typing import Any

from ..constants import READ_ONLY_MODES
from .policy import validate_remote_path

_TARGET = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.@:%+-]*")
_READ_ONLY_OPERATIONS = frozenset({"system_info", "list_dir", "read_file"})
_MAX_TARGET_CHARS = 255
_MAX_REMOTE_FILE_BYTES = 1_000_000
_MAX_REMOTE_COMMAND_CHARS = 5000
_OUTPUT_LIMIT = 30_000
_SSH_OPTIONS = (
    "-T",
    "-oBatchMode=yes",
    "-oStrictHostKeyChecking=yes",
    "-oConnectTimeout=12",
    "-oPasswordAuthentication=no",
    "-oKbdInteractiveAuthentication=no",
    "-oForwardAgent=no",
    "-oClearAllForwardings=yes",
)
# Writes go through a temp file next to the destination, keeping a ".peditx-ai-backup" copy.
_WRITE_SCRIPT = (
    'set -eu; dest={path}; if [ -e "$dest" ]; then cp -p "$dest" "${{dest}}.peditx-ai-backup"; fi'
    '; tmp="${{dest}}.peditx-ai.tmp"; trap \'rm -f "$tmp"\' EXIT; umask 077; cat > "$tmp"; '
    'mv -f "$tmp" "$dest"; trap - EXIT'
)


class SshTool:
    def run(self, args: dict, mode: str) -> dict[str, Any]:
        target = self._validate_target(args.get("target", ""))
        operation = str(args.get("operation", ""))
        if operation not in _READ_ONLY_OPERATIONS | {"write_file", "run_command"}:
            raise ValueError("Unknown SSH operation.")
        if mode in READ_ONLY_MODES and operation not in _READ_ONLY_OPERATIONS:
            raise PermissionError(
                "Limited and Plan modes allow only read-only SSH system_info, list_dir, and read_file operations."
            )
        ssh = shutil.which("ssh")
        if not ssh:
            raise RuntimeError(
                "OpenSSH client is not installed. Install the OpenSSH Client optional feature "
                "in Windows Settings to use SSH connections."
            )

        remote_command, stdin = self._build_remote_command(operation, args)
        result = subprocess.run(
            [ssh, *_SSH_OPTIONS, "--", target, remote_command],
            input=stdin,
            capture_output=True,
            timeout=60,
        )
        output = (result.stdout + result.stderr).decode("utf-8", errors="replace")[-_OUTPUT_LIMIT:]
        fallback = "Remote command completed." if result.returncode == 0 else "Remote command failed."
        return {
            "output": output or fallback,
            "returncode": result.returncode,
            "target": target,
            "operation": operation,
        }

    @staticmethod
    def _validate_target(raw: object) -> str:
        target = str(raw)
        if len(target) > _MAX_TARGET_CHARS or not _TARGET.fullmatch(target):
            raise ValueError(
                "Use a host name, IP, user@host, or configured SSH alias without command-line options."
            )
        return target

    @staticmethod
    def _build_remote_command(operation: str, args: dict) -> tuple[str, bytes | None]:
        """Return the shell command to run remotely and the optional stdin payload."""
        if operation == "system_info":
            return "uname -a; if test -r /etc/os-release; then cat /etc/os-release; fi", None
        if operation == "list_dir":
            return "ls -la -- " + shlex.quote(validate_remote_path(args.get("path", "/"))), None
        if operation == "read_file":
            return "cat -- " + shlex.quote(validate_remote_path(args.get("path", ""))), None
        if operation == "write_file":
            path = validate_remote_path(args.get("path", ""))
            content = str(args.get("content", ""))
            if len(content.encode("utf-8")) > _MAX_REMOTE_FILE_BYTES:
                raise ValueError("Remote file content exceeds the 1 MB limit.")
            return _WRITE_SCRIPT.format(path=shlex.quote(path)), content.encode("utf-8")
        command = str(args.get("command", ""))
        if not command.strip() or len(command) > _MAX_REMOTE_COMMAND_CHARS or "\x00" in command:
            raise ValueError("The remote command is empty or too long.")
        return command, None
