"""Shared limits, option sets, and patterns."""
from __future__ import annotations

import re

# History sent to the model is trimmed to this many characters; old turns are
# dropped (oldest first) and replaced by a one-line note.
MAX_CONTEXT_CHARS = 120_000

# Request timeout in seconds; overridable with the optional "timeout" config key.
DEFAULT_TIMEOUT = 300
MIN_TIMEOUT = 30
MAX_TIMEOUT = 900

TOOL_STEP_OPTIONS = (0, 16, 32, 64, 128, 256, 512)
DEFAULT_TOOL_STEPS = 128

ACCESS_MODES = frozenset({"observe", "plan", "ask", "full"})
READ_ONLY_MODES = frozenset({"observe", "plan"})
THINKING_EFFORTS = frozenset({"auto", "low", "medium", "high"})

# Tools that only read; the only ones Limited and Plan modes may run.
READ_ONLY_TOOLS = frozenset(
    {"system_info", "list_dir", "read_file", "read_skill", "read_skill_file", "ssh_command"}
)

DESKTOP_PORT = 8765

MAX_FILE_READ_BYTES = 262_144
MAX_FILE_WRITE_CHARS = 1_048_576
MAX_ATTACHMENT_BYTES = 8_000_000
MAX_SAVED_SESSIONS = 50

SKILL_NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
