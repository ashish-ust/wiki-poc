"""PostToolUse hook for Edit/Write/MultiEdit: format the file that was touched.

* ``*.py`` -> ``uv run ruff format`` + ``uv run ruff check --fix``
* files under ``web/`` that Prettier understands -> ``npx --prefix web prettier --write``

The hook never fails the tool call: formatter problems are reported on stdout and the
exit code is always 0.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

PRETTIER_SUFFIXES = {
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".mjs",
    ".cjs",
    ".json",
    ".css",
    ".scss",
    ".html",
    ".md",
    ".yaml",
    ".yml",
}
SKIP_PARTS = {"node_modules", "dist", ".venv", "public"}
TIMEOUT = 60


def project_dir() -> Path:
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path.cwd()).resolve()


def touched_path(payload: dict[str, object]) -> Path | None:
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        return None
    raw = tool_input.get("file_path") or tool_input.get("path")
    return Path(str(raw)).resolve() if raw else None


def commands_for(path: Path, root: Path) -> list[list[str]]:
    """The formatter commands to run for ``path`` (empty when none apply)."""
    try:
        rel = path.relative_to(root)
    except ValueError:
        return []  # outside the repo
    if SKIP_PARTS & set(rel.parts):
        return []
    if path.suffix == ".py":
        return [
            ["uv", "run", "--quiet", "ruff", "format", str(path)],
            ["uv", "run", "--quiet", "ruff", "check", "--fix", "--quiet", str(path)],
        ]
    if rel.parts and rel.parts[0] == "web" and path.suffix in PRETTIER_SUFFIXES:
        return [["npx", "--prefix", "web", "prettier", "--write", "--log-level", "warn", str(path)]]
    return []


def run(cmd: list[str], cwd: Path) -> str | None:
    """Run one formatter; return an error message or None."""
    exe = shutil.which(cmd[0])
    if exe is None:
        return f"{cmd[0]} not found on PATH; skipped"
    try:
        result = subprocess.run(  # noqa: S603 - fixed argv, no shell
            [exe, *cmd[1:]], cwd=cwd, capture_output=True, text=True, timeout=TIMEOUT, check=False
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"{' '.join(cmd[:4])} failed: {exc}"
    if result.returncode != 0:
        detail = (result.stdout + result.stderr).strip().splitlines()[-5:]
        return f"{' '.join(cmd[:4])} exited {result.returncode}: " + " | ".join(detail)
    return None


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return 0
    path = touched_path(payload)
    if path is None or not path.is_file():
        return 0
    root = project_dir()
    problems = [msg for cmd in commands_for(path, root) if (msg := run(cmd, root))]
    if problems:
        print("format_on_edit: " + "; ".join(problems))
    return 0


if __name__ == "__main__":
    sys.exit(main())
