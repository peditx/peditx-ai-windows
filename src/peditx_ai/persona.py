"""The fixed identity plus the user's editable profile and memory documents."""
from __future__ import annotations

import shutil

from .paths import AppPaths
from .prompts import DEFAULT_DOCS, PERSONALITY_TEXT
from .util import atomic_write_text

PERSONALITY_DOC = "personality.md"
DOC_NAMES = frozenset({PERSONALITY_DOC, "user.md", "memory.md", "long-term-memory.md"})
EDITABLE_DOC_NAMES = DOC_NAMES - {PERSONALITY_DOC}
MAX_DOC_BYTES = 100_000


class PersonaStore:
    """The personality is application-owned; every other document is the user's."""

    def __init__(self, paths: AppPaths) -> None:
        self._dir = paths.instructions_dir

    def read_docs(self) -> dict[str, str]:
        self.ensure_files()
        return {name: self._read(name) for name in sorted(DOC_NAMES)}

    def write_doc(self, name: object, content: object) -> None:
        if name == PERSONALITY_DOC:
            raise PermissionError(
                "The PeDitX-AI personality is fixed and cannot be changed by the assistant."
            )
        if name not in EDITABLE_DOC_NAMES:
            raise ValueError("Unknown memory document.")
        text = str(content)
        if len(text.encode("utf-8")) > MAX_DOC_BYTES:
            raise ValueError("Document exceeds 100 KB.")
        self.ensure_files()
        atomic_write_text(self._dir / str(name), text)

    def ensure_files(self) -> None:
        """Create missing documents; reset an edited personality, keeping a one-time backup."""
        self._dir.mkdir(parents=True, exist_ok=True)
        for name, default in DEFAULT_DOCS.items():
            path = self._dir / name
            if name == PERSONALITY_DOC:
                self._restore_personality(path)
            elif not path.exists():
                path.write_text(default, encoding="utf-8")

    @staticmethod
    def _restore_personality(path) -> None:
        if not path.exists():
            path.write_text(PERSONALITY_TEXT, encoding="utf-8")
        elif path.read_text(encoding="utf-8", errors="replace") != PERSONALITY_TEXT:
            backup = path.with_suffix(".md.user-backup")
            if not backup.exists():
                shutil.copy2(path, backup)
            path.write_text(PERSONALITY_TEXT, encoding="utf-8")

    def _read(self, name: str) -> str:
        if name == PERSONALITY_DOC:
            return PERSONALITY_TEXT
        return (self._dir / name).read_text(encoding="utf-8", errors="replace")
