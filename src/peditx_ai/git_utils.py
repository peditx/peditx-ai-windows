"""Safe wrappers around the system ``git`` client."""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from urllib.parse import urlparse

_SCP_STYLE_URL = re.compile(r"^[^/@:]+@[^/:]+:.+\.git$")
_FORBIDDEN_URL_CHARS = "\n\r\x00"


def safe_remote_url(url: object) -> str:
    """Accept only HTTPS/SSH Git URLs that carry no embedded credentials."""
    value = str(url).strip()
    if not (value.startswith(("https://", "ssh://")) or _SCP_STYLE_URL.match(value)):
        raise ValueError("Remote must be an HTTPS or SSH Git URL.")
    if any(char in value for char in _FORBIDDEN_URL_CHARS):
        raise ValueError("Invalid remote URL.")
    parsed = urlparse(value) if "://" in value else None
    if parsed and (parsed.username or parsed.password):
        raise ValueError(
            "Put credentials in your system Git credential helper or SSH agent, not in the URL."
        )
    return value


def git_call(args: list[str], cwd: Path | None = None, timeout: int = 180) -> str:
    """Run git and return stdout; a non-zero exit raises ValueError with git's message."""
    result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=timeout)
    if result.returncode:
        raise ValueError((result.stderr or result.stdout or "Git operation failed.")[-3000:])
    return result.stdout.strip()


def shallow_clone(url: str, destination: Path) -> None:
    git_call(["clone", "--depth", "1", url, str(destination)], timeout=240)


def ensure_no_symlinks(root: Path | str) -> None:
    """Refuse trees containing symbolic links, which could point outside the copy."""
    for current, dirs, files in os.walk(Path(root), followlinks=False):
        base = Path(current)
        for name in dirs + files:
            if (base / name).is_symlink():
                raise ValueError(
                    "This repository contains symbolic links; refusing to copy them for safety."
                )
