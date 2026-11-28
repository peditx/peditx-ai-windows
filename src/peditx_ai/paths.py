"""Where PeDitX-AI keeps its data and where it finds its bundled resources."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class AppPaths:
    """Per-user data locations plus the bundled web and asset resources.

    Config and state live under the per-user AppData ACLs, which already scope
    these files to the logged-in account; no explicit chmod is applied.
    """

    home: Path
    config_home: Path
    state_home: Path
    package_root: Path
    project_root: Path

    @classmethod
    def discover(cls) -> AppPaths:
        home = Path.home()
        config_home = Path(os.environ.get("APPDATA", home / "AppData" / "Roaming")).expanduser()
        state_home = Path(os.environ.get("LOCALAPPDATA", home / "AppData" / "Local")).expanduser()
        # The package sits in "src" (from source) or next to web/ and assets/ (installed).
        package_root = Path(__file__).resolve().parent.parent
        project_root = package_root.parent if package_root.name == "src" else package_root
        return cls(home, config_home, state_home, package_root, project_root)

    # --- per-user data ---------------------------------------------------
    @property
    def app_dir(self) -> Path:
        return self.config_home / "peditx-ai"

    @property
    def config_file(self) -> Path:
        return self.app_dir / "config.json"

    @property
    def instructions_dir(self) -> Path:
        return self.app_dir / "instructions"

    @property
    def state_dir(self) -> Path:
        return self.state_home / "peditx-ai"

    @property
    def sessions_file(self) -> Path:
        return self.state_dir / "sessions.json"

    @property
    def attachments_dir(self) -> Path:
        return self.state_dir / "attachments"

    @property
    def skills_dir(self) -> Path:
        return self.home / ".claude/skills"

    @property
    def default_workspace(self) -> Path:
        return self.home / "PeDitX-AI-Workspace"

    # --- bundled resources -----------------------------------------------
    @property
    def html_page(self) -> Path:
        return self._first_existing(
            self.package_root / "index.html", self.project_root / "web" / "index.html"
        )

    @property
    def web_dir(self) -> Path:
        return self._first_existing(self.package_root / "web", self.project_root / "web")

    @property
    def pwa_icon_dir(self) -> Path:
        return self._first_existing(
            self.package_root / "assets" / "pwa-icons", self.project_root / "assets" / "pwa-icons"
        )

    @property
    def logo(self) -> Path:
        return self._first_existing(
            self.package_root / "assets" / "peditx-ai.png",
            self.project_root / "assets" / "peditx-ai.png",
        )

    @staticmethod
    def _first_existing(preferred: Path, fallback: Path) -> Path:
        return preferred if preferred.exists() else fallback
