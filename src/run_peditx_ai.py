"""Launcher used by the installers and the PyInstaller build."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from peditx_ai.main import main  # noqa: E402

if __name__ == "__main__":
    main()
