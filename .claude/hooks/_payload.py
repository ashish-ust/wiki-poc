"""Read hook payloads from Claude Code and GitHub Copilot in one way.

Claude Code (and Copilot hooks with PascalCase event names) send
``{"tool_name": ..., "tool_input": {...}}``. Copilot's camelCase events send
``{"toolName": ..., "toolArgs": ...}`` where ``toolArgs`` may be an object or a JSON
string. Tool names differ too (Claude ``Bash``/``Edit``; Copilot ``run_in_terminal``,
``editFiles``, ``create_file`` ...), so tools are classified by name fragments.
"""

from __future__ import annotations

import json
from typing import Any

SHELL_HINTS = ("bash", "shell", "terminal", "powershell", "execute", "command")
EDIT_HINTS = ("edit", "write", "create", "replace", "insert", "patch")
READ_HINTS = ("read", "view", "open", "get_file")
PATH_KEYS = ("file_path", "filePath", "path", "notebook_path")


def read_payload(raw: str) -> dict[str, Any] | None:
    """The payload as a dict, or None when stdin is not a JSON object."""
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def tool_name(payload: dict[str, Any]) -> str:
    return str(payload.get("tool_name") or payload.get("toolName") or "")


def tool_input(payload: dict[str, Any]) -> dict[str, Any]:
    raw = payload.get("tool_input", payload.get("toolArgs"))
    if isinstance(raw, str):
        raw = read_payload(raw)
    return raw if isinstance(raw, dict) else {}


def _has_hint(name: str, hints: tuple[str, ...]) -> bool:
    lowered = name.lower()
    return any(hint in lowered for hint in hints)


def is_shell_tool(payload: dict[str, Any]) -> bool:
    return _has_hint(tool_name(payload), SHELL_HINTS) and bool(shell_command(payload))


def shell_command(payload: dict[str, Any]) -> str:
    args = tool_input(payload)
    return str(args.get("command") or args.get("commandLine") or "")


def _file_path(payload: dict[str, Any]) -> str | None:
    args = tool_input(payload)
    for key in PATH_KEYS:
        if args.get(key):
            return str(args[key])
    return None


def edited_path(payload: dict[str, Any]) -> str | None:
    """The file an edit tool wrote, or None for any other tool."""
    if not _has_hint(tool_name(payload), EDIT_HINTS):
        return None
    return _file_path(payload)


def read_path(payload: dict[str, Any]) -> str | None:
    """The file a read tool opened, or None for any other tool."""
    name = tool_name(payload)
    if _has_hint(name, EDIT_HINTS) or not _has_hint(name, READ_HINTS):
        return None
    return _file_path(payload)
