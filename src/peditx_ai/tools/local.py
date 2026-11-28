"""Tools that act on this computer: files, memory, skills, system info, and commands."""
from __future__ import annotations

import os
import platform
import shlex
import shutil
import subprocess
from pathlib import Path
from typing import Any

from ..constants import MAX_FILE_READ_BYTES, MAX_FILE_WRITE_CHARS, READ_ONLY_MODES
from ..paths import AppPaths
from ..persona import EDITABLE_DOC_NAMES, PERSONALITY_DOC, PersonaStore
from ..skills import SkillLibrary
from .policy import PathPolicy

ToolResult = dict[str, Any]

_LIST_LIMIT = 300
_OUTPUT_LIMIT = 30_000
_MAX_COMMAND_CHARS = 5000
_COMMAND_TIMEOUT = 60
# Commands Ask mode may run; anything compound is refused, see _check_ask_mode_command.
_ASK_MODE_COMMANDS = frozenset(
    {
        "git", "ssh", "ping", "ipconfig", "systeminfo", "hostname", "whoami", "where", "dir",
        "echo", "type", "find", "findstr", "powershell", "winget", "python", "py", "node",
        "tasklist", "taskkill", "net", "netstat", "nslookup", "tracert", "curl", "tar", "ver",
        "date", "time",
    }
)
_SHELL_METACHARACTERS = (";", "&", "|", ">", "<", "`", "$(", "\n", "\r")


def _require_writable(mode: str, message: str) -> None:
    if mode in READ_ONLY_MODES:
        raise PermissionError(message)


class FileTools:
    def __init__(self, paths: AppPaths, policy: PathPolicy) -> None:
        self._paths = paths
        self._policy = policy

    def list_dir(self, args: dict, mode: str) -> ToolResult:
        directory = self._policy.resolve(args.get("path", "~"), mode)
        entries = sorted(directory.iterdir(), key=lambda entry: entry.name.casefold())[:_LIST_LIMIT]
        return {"output": "\n".join(f"{'d' if e.is_dir() else 'f'} {e.name}" for e in entries)}

    def read_file(self, args: dict, mode: str) -> ToolResult:
        data = self._policy.resolve(args["path"], mode).read_bytes()
        if len(data) > MAX_FILE_READ_BYTES:
            raise ValueError("The file is larger than the 256 KB limit.")
        return {"output": data.decode("utf-8", errors="replace")}

    def write_file(self, args: dict, mode: str) -> ToolResult:
        _require_writable(mode, "Read-only modes do not allow file changes.")
        self._reject_personality(args["path"])
        path = self._policy.resolve(args["path"], mode)
        content = str(args["content"])
        if len(content) > MAX_FILE_WRITE_CHARS:
            raise ValueError("Content exceeds the 1 MB limit.")
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            path.with_name(path.name + ".peditx-ai-backup").write_bytes(path.read_bytes())
        path.write_text(content, encoding="utf-8")
        return {"output": f"Wrote: {path}"}

    def _reject_personality(self, raw_path: object) -> None:
        requested = Path(os.path.expandvars(os.path.expanduser(str(raw_path))))
        personality = self._paths.instructions_dir / PERSONALITY_DOC
        if requested.absolute() == personality.absolute() or requested.resolve() == personality.resolve():
            raise PermissionError(
                "The PeDitX-AI personality is fixed and cannot be changed by the assistant."
            )


class MemoryTool:
    def __init__(self, persona: PersonaStore) -> None:
        self._persona = persona

    def update_memory(self, args: dict, mode: str) -> ToolResult:
        _require_writable(mode, "Read-only modes do not allow memory changes.")
        document = str(args.get("name", ""))
        if document not in EDITABLE_DOC_NAMES:
            raise ValueError(
                "Only user memory documents can be updated by the assistant; "
                "the PeDitX-AI personality is fixed."
            )
        self._persona.write_doc(document, args.get("content", ""))
        return {"output": f"Updated {document}. The change will be included in the next request."}


class SkillTools:
    def __init__(self, skills: SkillLibrary) -> None:
        self._skills = skills

    def read_skill(self, args: dict, mode: str) -> ToolResult:
        return {"output": self._skills.read_instructions(args.get("name", ""))}

    def read_skill_file(self, args: dict, mode: str) -> ToolResult:
        return {"output": self._skills.read_resource(args.get("name", ""), args.get("path", ""))}


class SystemTools:
    def system_info(self, args: dict, mode: str) -> ToolResult:
        chunks = [
            platform.platform(),
            f"Host: {platform.node()}",
            f"User: {os.environ.get('USERNAME', 'user')}",
        ]
        try:
            anchor = Path.home().anchor or "C:\\"
            usage = shutil.disk_usage(anchor)
            chunks.append(
                f"Disk {Path.home().anchor or 'C:'}: {usage.free // 2**30} GB free "
                f"of {usage.total // 2**30} GB"
            )
        except OSError:
            pass
        return {"output": "\n".join(chunks)}

    def run_command(self, args: dict, mode: str) -> ToolResult:
        _require_writable(mode, "Read-only modes do not allow commands.")
        command = str(args.get("command", ""))
        if not command.strip() or len(command) > _MAX_COMMAND_CHARS:
            raise ValueError("The command is empty or too long.")
        if mode != "full":
            self._check_ask_mode_command(command)
        # Locale decoding with replacement: localized cmd output must never raise
        # UnicodeDecodeError. Decode via GetOEMCP() instead when exact
        # codepage-faithful localized output becomes a real need.
        process = subprocess.run(
            command,
            shell=True,
            cwd=Path.home(),
            capture_output=True,
            text=True,
            errors="replace",
            timeout=_COMMAND_TIMEOUT,
        )
        return {"output": (process.stdout + process.stderr)[-_OUTPUT_LIMIT:], "returncode": process.returncode}

    @staticmethod
    def _check_ask_mode_command(command: str) -> None:
        argv = shlex.split(command, posix=False)
        first = Path(str(argv[0]).strip("\"'")).name.casefold() if argv else ""
        if not argv or first not in _ASK_MODE_COMMANDS or any(m in command for m in _SHELL_METACHARACTERS):
            raise PermissionError("Ask mode blocks compound commands. Choose full access deliberately to run them.")
