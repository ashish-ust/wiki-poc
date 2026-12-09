"""PreToolUse hook for Bash: block any AWS profile other than the personal one.

Claude Code sends the tool call as JSON on stdin. Exit code 2 blocks the call and the
message on stderr is shown to Claude. The allowed profile is ``wiki-personal`` unless
``WIKI_AWS_PROFILE`` overrides it.

Blocked examples (profile != allowed):
    aws s3 ls --profile work
    aws s3 ls --profile=work
    AWS_PROFILE=work make deploy
    export AWS_PROFILE=work
    $env:AWS_PROFILE = "work"
    set AWS_DEFAULT_PROFILE=work
"""

from __future__ import annotations

import json
import os
import re
import sys

DEFAULT_PROFILE = "wiki-personal"

_VALUE = r"""(?P<q>["']?)(?P<value>[^\s"';&|)]*)(?P=q)"""
PATTERNS = [
    # --profile X / --profile=X (aws, sam, cdk ...)
    re.compile(r"--profile(?:\s+|=)" + _VALUE),
    # AWS_PROFILE=X, AWS_DEFAULT_PROFILE=X, export/set ..., PowerShell $env:AWS_PROFILE = X
    re.compile(r"(?:\$env:)?\bAWS_(?:DEFAULT_)?PROFILE\s*=\s*" + _VALUE, re.IGNORECASE),
]


def allowed_profile() -> str:
    return os.environ.get("WIKI_AWS_PROFILE", "").strip() or DEFAULT_PROFILE


def violations(command: str, allowed: str) -> list[str]:
    """Every profile named in ``command`` that is not ``allowed``."""
    found: list[str] = []
    for pattern in PATTERNS:
        for match in pattern.finditer(command):
            value = match.group("value")
            # Make variables like $(AWS_PROFILE) or ${AWS_PROFILE} resolve elsewhere.
            if value.startswith("$"):
                continue
            if value != allowed:
                found.append(value or "<empty>")
    return found


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return 0  # not our business: let Claude Code handle malformed input
    if payload.get("tool_name") != "Bash":
        return 0
    command = str((payload.get("tool_input") or {}).get("command", ""))
    allowed = allowed_profile()
    bad = violations(command, allowed)
    if bad:
        print(
            f"Blocked: this repo only uses the AWS profile '{allowed}'. "
            f"The command names {', '.join(sorted(set(bad)))}. "
            "Never touch work AWS profiles (see CLAUDE.md).",
            file=sys.stderr,
        )
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
