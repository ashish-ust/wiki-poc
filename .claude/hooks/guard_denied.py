"""PreToolUse hook for GitHub Copilot: enforce the ``deny`` rules of .claude/settings.json.

Claude Code enforces ``permissions.deny`` itself. Copilot has no deny list, so
``.github/hooks/wiki.json`` runs this hook, which reads the same rules at run time (one
source of truth) and blocks:

* shell commands matching ``Bash(<pattern>)`` rules (``prefix:*`` or ``*`` globs), checked
  for every part of a chained command (``&&``, ``||``, ``;``, ``|``);
* file reads matching ``Read(<glob>)`` rules (``./x`` is relative to the repo root,
  ``**/`` matches any folder).

Exit code 2 blocks the call; the reason goes to stderr and as JSON to stdout.
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _payload import is_shell_tool, read_path, read_payload, shell_command

RULE = re.compile(r"^(?P<tool>\w+)\((?P<pattern>.*)\)$")
CHAIN = re.compile(r"&&|\|\||;|\|")


def project_dir() -> Path:
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path.cwd()).resolve()


def deny_rules(root: Path) -> list[tuple[str, str]]:
    """``(tool, pattern)`` for each deny rule in .claude/settings.json."""
    try:
        settings = json.loads((root / ".claude" / "settings.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    rules = []
    for rule in settings.get("permissions", {}).get("deny", []):
        if match := RULE.match(str(rule)):
            rules.append((match["tool"], match["pattern"]))
    return rules


def command_regex(pattern: str) -> re.Pattern[str]:
    """Claude Bash rule -> regex: ``x:*`` is a prefix match, ``*`` matches anything."""
    if pattern.endswith(":*"):
        pattern = pattern[:-2] + "*"
    return re.compile("^" + ".*".join(re.escape(p) for p in pattern.split("*")) + "$")


def path_regex(pattern: str) -> re.Pattern[str]:
    """Claude Read glob -> regex over a POSIX path relative to the repo root."""
    pattern = pattern.removeprefix("./")
    out = ""
    for part in re.split(r"(\*\*/|\*)", pattern):
        out += {"**/": "(?:.*/)?", "*": "[^/]*"}.get(part, re.escape(part))
    return re.compile("^" + out + "$")


def blocked_command(command: str, rules: list[tuple[str, str]]) -> str | None:
    for part in (p.strip() for p in CHAIN.split(command)):
        for tool, pattern in rules:
            if tool == "Bash" and command_regex(pattern).match(part):
                return f"Bash({pattern})"
    return None


def blocked_path(raw: str, root: Path, rules: list[tuple[str, str]]) -> str | None:
    path = Path(raw) if Path(raw).is_absolute() else root / raw
    try:
        rel = path.resolve().relative_to(root).as_posix()
    except ValueError:
        rel = path.name  # outside the repo: still match name globs such as **/*.pem
    for tool, pattern in rules:
        if tool == "Read" and path_regex(pattern).match(rel):
            return f"Read({pattern})"
    return None


def main() -> int:
    payload = read_payload(sys.stdin.read())
    if payload is None:
        return 0
    root = project_dir()
    rules = deny_rules(root)
    hit = None
    if is_shell_tool(payload):
        hit = blocked_command(shell_command(payload), rules)
    elif (raw := read_path(payload)) is not None:
        hit = blocked_path(raw, root, rules)
    if hit is None:
        return 0
    reason = f"Blocked by the deny rule {hit} in .claude/settings.json (see CLAUDE.md)."
    print(json.dumps({"permissionDecision": "deny", "permissionDecisionReason": reason}))
    print(reason, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
