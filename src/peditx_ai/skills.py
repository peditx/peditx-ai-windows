"""Claude-compatible skills: discovery, installation, removal, and reading."""
from __future__ import annotations

import re
import shutil
import tempfile
from pathlib import Path

from .constants import MAX_FILE_READ_BYTES, SKILL_NAME
from .git_utils import ensure_no_symlinks, safe_remote_url, shallow_clone
from .paths import AppPaths

_FRONTMATTER = re.compile(r"(?s)^---\s*\n(.*?)\n---(?:\s*\n|$)")
_FIELD = re.compile(r"^(name|description):\s*(.+?)\s*$")
_IGNORE_GIT = shutil.ignore_patterns(".git")
MAX_DESCRIPTION_CHARS = 1024
MAX_NAME_CHARS = 64


def parse_frontmatter(text: str) -> dict[str, str] | None:
    """Return the ``name``/``description`` fields, or None when there is no frontmatter."""
    match = _FRONTMATTER.match(text)
    if not match:
        return None
    fields = {}
    for line in match.group(1).splitlines():
        field = _FIELD.match(line)
        if field:
            fields[field.group(1)] = field.group(2).strip().strip("\"'")
    return fields


def _is_valid(name: str, description: str) -> bool:
    return bool(SKILL_NAME.fullmatch(name)) and bool(description)


def validate_skill_name(name: object) -> str:
    value = str(name)
    if not SKILL_NAME.fullmatch(value):
        raise ValueError("Invalid skill name.")
    return value


class SkillLibrary:
    """The user's skills folder (``~/.claude/skills``)."""

    def __init__(self, paths: AppPaths) -> None:
        self._dir = paths.skills_dir

    # --- local skills ----------------------------------------------------
    def catalog(self) -> list[dict[str, str]]:
        self._dir.mkdir(parents=True, exist_ok=True)
        found = []
        for path in sorted(self._dir.glob("*/SKILL.md")):
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            meta = parse_frontmatter(text) or {}
            name = meta.get("name", path.parent.name)
            description = meta.get("description", "")
            if _is_valid(name, description):
                found.append(
                    {"name": name, "description": description[:MAX_DESCRIPTION_CHARS], "path": str(path)}
                )
        return found

    def read_instructions(self, name: object) -> str:
        path = self._dir / validate_skill_name(name) / "SKILL.md"
        if not path.is_file():
            raise ValueError("Skill instruction file was not found.")
        return self._read_limited(path, "The skill file is larger than the 256 KB limit.")

    def read_resource(self, name: object, relative: object) -> str:
        skill_name = str(name)
        rel = Path(str(relative))
        if not SKILL_NAME.fullmatch(skill_name) or rel.is_absolute() or ".." in rel.parts:
            raise ValueError("Invalid skill resource path.")
        path = self._dir / skill_name / rel
        if not path.is_file():
            raise ValueError("Skill resource was not found.")
        return self._read_limited(path, "Skill resource is larger than the 256 KB limit.")

    def remove(self, name: object) -> None:
        value = validate_skill_name(name)
        entry = self._dir / value
        if entry.is_symlink():
            entry.unlink()
            return
        path = entry.resolve()
        if self._dir.resolve() not in path.parents:
            raise ValueError("Invalid skill path.")
        if path.exists():
            shutil.rmtree(path)

    def installed_folders(self) -> list[Path]:
        """Skill folders that contain a SKILL.md."""
        return [c for c in self._dir.iterdir() if c.is_dir() and (c / "SKILL.md").is_file()]

    def replace_from(self, source: Path) -> None:
        """Copy ``source`` over the installed skill of the same folder name (remote pull)."""
        destination = self._dir / source.name
        if destination.is_symlink():
            raise ValueError(
                f"Cannot replace linked local skill '{source.name}' during remote pull; "
                "remove the link or rename the remote skill first."
            )
        if destination.exists():
            shutil.rmtree(destination)
        shutil.copytree(source, destination, symlinks=False, ignore=_IGNORE_GIT)

    # --- git repositories ------------------------------------------------
    def discover_in_git(self, repo_url: object) -> list[dict[str, str]]:
        url = safe_remote_url(repo_url)
        with tempfile.TemporaryDirectory(prefix="peditx-skill-list-") as temp:
            checkout = Path(temp) / "repo"
            shallow_clone(url, checkout)
            ensure_no_symlinks(checkout)
            skills = []
            for skill_file in sorted(checkout.rglob("SKILL.md")):
                if ".git" in skill_file.parts:
                    continue
                meta = parse_frontmatter(skill_file.read_text(encoding="utf-8", errors="replace"))
                if meta is None:
                    continue
                name, description = meta.get("name", ""), meta.get("description", "")
                if _is_valid(name, description):
                    skills.append(
                        {
                            "name": name,
                            "description": description[:MAX_DESCRIPTION_CHARS],
                            "subdir": skill_file.parent.relative_to(checkout).as_posix(),
                        }
                    )
            return skills

    def install_from_git(self, repo_url: object, subdir: object = "") -> dict[str, str]:
        url = safe_remote_url(repo_url)
        folder = str(subdir).strip().strip("/")
        if folder and (".." in Path(folder).parts or folder.startswith("/")):
            raise ValueError("Invalid skill folder path.")
        self._dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="peditx-skill-") as temp:
            checkout = Path(temp) / "repo"
            shallow_clone(url, checkout)
            ensure_no_symlinks(checkout)
            candidate = self._locate_skill(checkout, folder)
            meta = parse_frontmatter((candidate / "SKILL.md").read_text(encoding="utf-8", errors="replace"))
            if meta is None:
                raise ValueError("SKILL.md must start with YAML frontmatter.")
            name, description = meta.get("name", ""), meta.get("description", "")
            if not _is_valid(name, description) or len(name) > MAX_NAME_CHARS or len(description) > MAX_DESCRIPTION_CHARS:
                raise ValueError(
                    "Skill frontmatter needs a valid name (lowercase letters, numbers, hyphens) and description."
                )
            target = self._dir / name
            if target.exists():
                raise ValueError(f"Skill '{name}' is already installed. Remove it first to replace it.")
            ensure_no_symlinks(candidate)
            shutil.copytree(candidate, target, symlinks=False, ignore=_IGNORE_GIT)
            return {"name": name, "description": description}

    # --- helpers ---------------------------------------------------------
    @staticmethod
    def _locate_skill(checkout: Path, folder: str) -> Path:
        candidate = checkout / folder if folder else checkout
        if (candidate / "SKILL.md").is_file():
            return candidate
        matches = list(checkout.glob("*/SKILL.md"))
        if len(matches) == 1:
            return matches[0].parent
        raise ValueError("Could not find SKILL.md. Enter the skill folder inside the repository.")

    @staticmethod
    def _read_limited(path: Path, too_large_message: str) -> str:
        data = path.read_bytes()
        if len(data) > MAX_FILE_READ_BYTES:
            raise ValueError(too_large_message)
        return data.decode("utf-8", errors="replace")
