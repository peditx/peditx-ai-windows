"""Dispatches model tool calls to their implementations."""
from __future__ import annotations

import subprocess
from collections.abc import Callable
from typing import Any

from .local import FileTools, MemoryTool, SkillTools, SystemTools
from .smb import SmbTool
from .ssh import SshTool

ToolHandler = Callable[[dict, str], dict[str, Any]]


class ToolRunner:
    """Runs a named tool and reports failures as ``{"error": ...}`` results.

    Each handler enforces its own access-mode rules; unknown tools fail closed.
    """

    def __init__(
        self,
        files: FileTools,
        memory: MemoryTool,
        skills: SkillTools,
        system: SystemTools,
        ssh: SshTool,
        smb: SmbTool,
    ) -> None:
        self._handlers: dict[str, ToolHandler] = {
            "system_info": system.system_info,
            "run_command": system.run_command,
            "list_dir": files.list_dir,
            "read_file": files.read_file,
            "write_file": files.write_file,
            "update_memory": memory.update_memory,
            "read_skill": skills.read_skill,
            "read_skill_file": skills.read_skill_file,
            "ssh_command": ssh.run,
            "smb_connect": smb.connect,
        }

    def run(self, name: str, args: dict, mode: str) -> dict[str, Any]:
        try:
            handler = self._handlers.get(name)
            if handler is None:
                raise ValueError("Unknown tool.")
            return handler(args, mode)
        except subprocess.TimeoutExpired:
            return {"error": "Command timed out after 60 seconds."}
        except Exception as exc:
            return {"error": str(exc)}
