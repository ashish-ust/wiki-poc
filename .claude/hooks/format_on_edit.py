"""PostToolUse hook for file edits: format the file that was touched.

Shared by Claude Code (``.claude/settings.json``) and GitHub Copilot (``.github/hooks``);
``_payload`` reads either payload shape and ignores tools that do not edit files.

* ``*.py`` -> ``uv run ruff format`` + ``uv run ruff check --fix``
* files under ``web/`` that Prettier understands -> ``npx --prefix web prettier --write``

The hook never fails the tool call: formatter problems are reported on stderr and the
exit code is always 0.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _payload import edited_path, read_payload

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
    payload = read_payload(sys.stdin.read())
    raw = edited_path(payload) if payload else None
    if raw is None:
        return 0
    root = project_dir()
    path = Path(raw) if Path(raw).is_absolute() else root / raw
    path = path.resolve()
    if not path.is_file():
        return 0
    problems = [msg for cmd in commands_for(path, root) if (msg := run(cmd, root))]
    if problems:
        print("format_on_edit: " + "; ".join(problems), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
