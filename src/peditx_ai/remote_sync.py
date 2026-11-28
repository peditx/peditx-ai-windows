"""Opt-in backup of identity, memory, and skills through a private Git repository."""
from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from .config import ConfigStore
from .git_utils import ensure_no_symlinks, git_call, safe_remote_url
from .paths import AppPaths
from .persona import DOC_NAMES, EDITABLE_DOC_NAMES, PersonaStore
from .skills import SkillLibrary

_BRANCH_NAME = re.compile(r"[A-Za-z0-9._/-]{1,100}")
_IGNORE_GIT = shutil.ignore_patterns(".git")
_DATA_FOLDER = "peditx-ai"


class RemoteSync:
    def __init__(
        self, paths: AppPaths, config: ConfigStore, persona: PersonaStore, skills: SkillLibrary
    ) -> None:
        self._paths = paths
        self._config = config
        self._persona = persona
        self._skills = skills

    def pull(self) -> str:
        return self._sync(self._pull)

    def push(self) -> str:
        return self._sync(self._push)

    # --- orchestration ---------------------------------------------------
    def _sync(self, action) -> str:
        config = self._config.load()
        url = safe_remote_url(config.get("remote_url", ""))
        branch = config.get("remote_branch", "main").strip()
        if not _BRANCH_NAME.fullmatch(branch) or ".." in branch.split("/"):
            raise ValueError("Invalid Git branch name.")

        self._paths.state_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="peditx-remote-", dir=self._paths.state_dir) as temp:
            repo = Path(temp) / "repo"
            self._checkout(url, branch, repo)
            self._persona.ensure_files()
            self._paths.skills_dir.mkdir(parents=True, exist_ok=True)
            return action(repo, branch)

    @staticmethod
    def _checkout(url: str, branch: str, repo: Path) -> None:
        clone = subprocess.run(["git", "clone", url, str(repo)], capture_output=True, text=True, timeout=240)
        if clone.returncode:
            raise ValueError((clone.stderr or "Could not clone the remote repository.")[-3000:])
        remote_ref = f"refs/remotes/origin/{branch}"
        has_branch = subprocess.run(["git", "show-ref", "--verify", "--quiet", remote_ref], cwd=repo).returncode == 0
        git_call(["checkout", "-B", branch, *([f"origin/{branch}"] if has_branch else [])], cwd=repo)

    # --- pull ------------------------------------------------------------
    def _pull(self, repo: Path, branch: str) -> str:
        docs = repo / _DATA_FOLDER / "instructions"
        skills = repo / _DATA_FOLDER / "skills"
        if not docs.exists() and not skills.exists():
            raise ValueError("The remote repository has no peditx-ai/instructions or skills folder.")
        for folder in (docs, skills):
            if folder.exists():
                ensure_no_symlinks(folder)

        for name in EDITABLE_DOC_NAMES:
            source = docs / name
            if source.is_file():
                self._persona.write_doc(name, source.read_text(encoding="utf-8", errors="replace"))
        if skills.exists():
            for child in skills.iterdir():
                if child.is_dir() and (child / "SKILL.md").is_file():
                    self._skills.replace_from(child)
        return "Pulled persona, memory, and skills from the remote Git repository."

    # --- push ------------------------------------------------------------
    def _push(self, repo: Path, branch: str) -> str:
        docs = repo / _DATA_FOLDER / "instructions"
        skills = repo / _DATA_FOLDER / "skills"
        docs.mkdir(parents=True, exist_ok=True)
        skills.mkdir(parents=True, exist_ok=True)

        documents = self._persona.read_docs()
        for name in DOC_NAMES:
            (docs / name).write_text(documents[name], encoding="utf-8")
        for folder in self._skills.installed_folders():
            source = folder.resolve()
            ensure_no_symlinks(source)
            destination = skills / folder.name
            if destination.exists():
                shutil.rmtree(destination)
            shutil.copytree(source, destination, symlinks=False, ignore=_IGNORE_GIT)

        git_call(["add", _DATA_FOLDER], cwd=repo)
        if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=repo).returncode == 0:
            return "Remote repository is already up to date."
        subprocess.run(["git", "config", "user.name", "PeDitX-AI"], cwd=repo, check=True)
        subprocess.run(["git", "config", "user.email", "peditx-ai@localhost"], cwd=repo, check=True)
        git_call(["commit", "-m", "Sync PeDitX-AI persona, memory, and skills"], cwd=repo)
        git_call(["push", "-u", "origin", branch], cwd=repo, timeout=240)
        return "Pushed persona, memory, and skills to the remote Git repository."
