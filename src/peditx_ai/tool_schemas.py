"""JSON schemas for the tools the model may call."""
from __future__ import annotations

from typing import Any


def _tool(name: str, description: str, properties: dict[str, Any] | None = None,
          required: list[str] | None = None) -> dict[str, Any]:
    parameters: dict[str, Any] = {"type": "object", "properties": properties or {}}
    if required:
        parameters["required"] = required
    function = {"name": name, "description": description, "parameters": parameters}
    return {"type": "function", "function": function}


TOOLS = [
    _tool(
        'system_info',
        (
            'Show operating system, session, kernel, disk and memory details.'
        ),
    ),
    _tool(
        'list_dir',
        (
            'List files in a directory. Limited and ask modes allow the home directory and the '
            'user-selected PeDitX-AI workspace.'
        ),
        {'path': {'type': 'string'}},
        required=['path'],
    ),
    _tool(
        'read_skill',
        (
            'Read an installed skill instruction file by its exact name when it applies to the '
            'current request.'
        ),
        {'name': {'type': 'string'}},
        required=['name'],
    ),
    _tool(
        'read_skill_file',
        (
            'Read a supporting file referenced by an installed skill, using a path relative to '
            "that skill's folder."
        ),
        {'name': {'type': 'string'}, 'path': {'type': 'string'}},
        required=['name', 'path'],
    ),
    _tool(
        'read_file',
        (
            'Read a text file up to 256 KB. Limited and ask modes allow the home directory and '
            'the user-selected PeDitX-AI workspace. Never use for credentials or browser '
            'profiles.'
        ),
        {'path': {'type': 'string'}},
        required=['path'],
    ),
    _tool(
        'update_memory',
        (
            'Save or edit user-approved information in the correct memory layer. Use only when '
            "the user's current message explicitly asks to remember, add, change, or forget "
            'information. Do not save one-off conversation details, secrets, or sensitive '
            'personal data. After success, tell the user what changed.'
        ),
        {'name': {'type': 'string', 'enum': ['user.md', 'memory.md', 'long-term-memory.md']},
         'content': {'type': 'string',
                     'description': 'The complete replacement contents for the selected file. '
                                    'Preserve other useful approved entries; do not add facts '
                                    'the user did not approve.'}},
        required=['name', 'content'],
    ),
    _tool(
        'write_file',
        (
            'Write or replace a text file. Ask mode requires confirmation; full mode runs '
            'automatically.'
        ),
        {'path': {'type': 'string'}, 'content': {'type': 'string'}},
        required=['path', 'content'],
    ),
    _tool(
        'run_command',
        (
            'Run a Windows command as the logged-in user. Ask mode requires confirmation; full '
            'mode permits arbitrary commands.'
        ),
        {'command': {'type': 'string'}},
        required=['command'],
    ),
    _tool(
        'ssh_command',
        (
            'Connect to a user-specified SSH host or configured alias using the operating system '
            'SSH client and existing SSH agent. Host keys must already be verified. Limited mode '
            'permits only structured read-only operations; write_file and run_command require Ask'
            ' or Full access. Never request credentials.'
        ),
        {'target': {'type': 'string',
                    'description': 'SSH host name, IP, user@host, or alias explicitly provided '
                                   'by the user.'},
         'operation': {'type': 'string',
                       'enum': ['system_info',
                                'list_dir',
                                'read_file',
                                'write_file',
                                'run_command']},
         'path': {'type': 'string',
                  'description': 'Absolute path on the remote host for '
                                 'list_dir/read_file/write_file.'},
         'content': {'type': 'string', 'description': 'New file contents for write_file.'},
         'command': {'type': 'string',
                     'description': 'Remote shell command for run_command; used only with Ask '
                                    'or Full access.'}},
        required=['target', 'operation'],
    ),
    _tool(
        'smb_connect',
        (
            'Connect a user-requested SMB server/share with the Windows network redirector (net '
            'use) and set the mapped drive as the PeDitX-AI workspace when available. Ask mode '
            'requires confirmation. Never include passwords in arguments; the share must already '
            'be mapped or have saved credentials.'
        ),
        {'server': {'type': 'string',
                    'description': 'SMB server hostname or IP, without smb:// or credentials.'},
         'share': {'type': 'string', 'description': 'Share name on the server.'}},
        required=['server', 'share'],
    ),
]
