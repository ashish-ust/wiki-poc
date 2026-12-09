"""Keep the GitHub Copilot configuration in step with the Claude Code configuration.

Sources (edit these):              Generated for Copilot (never edit by hand):
  CLAUDE.md                     -> .github/copilot-instructions.md
  .claude/agents/*.md           -> .github/agents/*.agent.md
  .claude/settings.json hooks   -> .github/hooks/wiki.json
  .claude/settings.json perms   -> .vscode/settings.json  (only chat.tools.terminal.autoApprove)

Shared as is (Copilot reads them natively): .claude/skills/, .claude/rules/, .claude/hooks/.

    uv run python scripts/sync_ai_config.py           # write the generated files
    uv run python scripts/sync_ai_config.py --check   # exit 1 when they are stale (CI, lint)

Writing refuses to overwrite a generated file that was edited by hand since the last commit
(the edit belongs in the source); pass --force to discard such edits.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = "scripts/sync_ai_config.py"
AUTO_APPROVE_KEY = "chat.tools.terminal.autoApprove"
# Claude tool -> Copilot tool alias (https://code.visualstudio.com/docs/copilot/customization/custom-agents)
TOOL_MAP = {
    "Read": "read",
    "Grep": "search",
    "Glob": "search",
    "Edit": "edit",
    "MultiEdit": "edit",
    "Write": "edit",
    "NotebookEdit": "edit",
    "Bash": "execute",
    "WebFetch": "web",
    "WebSearch": "web",
    "Task": "agent",
    "Agent": "agent",
    "TodoWrite": "todo",
}
# Copilot has no deny list: this hook enforces permissions.deny from .claude/settings.json.
COPILOT_ONLY_HOOKS = {"PreToolUse": [("python .claude/hooks/guard_denied.py", 10)]}
FRONTMATTER = re.compile(r"\A---\n(?P<meta>.*?)\n---\n(?P<body>.*)\Z", re.DOTALL)
LINK = re.compile(r"\]\((?!https?:|#|/)([^)]+)\)")


def banner(source: str) -> str:
    return (
        f"<!-- GENERATED from {source} by {SCRIPT}. Do not edit: change {source}, "
        "then run `make ai-sync`. -->\n"
    )


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


# ------------------------------------------------------------------ instructions
COPILOT_PREAMBLE = """# Copilot instructions

These are the same instructions Claude Code reads from `CLAUDE.md`; follow them exactly.
Copilot notes:

- **Skills** in `.claude/skills/*/SKILL.md` are loaded by Copilot too: type `/commit`,
  `/review`, `/deploy dev` ... in Copilot Chat, or describe the task and the matching skill
  loads. **Agents** are in `.github/agents/` (generated from `.claude/agents/`).
- **Guard rails** are the same hook scripts (`.github/hooks/wiki.json` runs
  `.claude/hooks/*.py`): other AWS profiles and the `deny` rules of `.claude/settings.json`
  are blocked; edited files are formatted. Terminal auto-approval mirrors Claude's
  allow/ask lists (`.vscode/settings.json`).
- **The AI tooling is shared and generated.** To change instructions, skills, agents,
  hooks or permissions edit `CLAUDE.md` or `.claude/`, never the generated Copilot files,
  then run `make ai-sync`. Path-specific instructions go in `.claude/rules/*.md`
  (`paths:` frontmatter); both assistants read them.

---

"""


def copilot_instructions() -> str:
    body = LINK.sub(lambda m: f"](../{m.group(1)})", read("CLAUDE.md"))
    body = re.sub(r"\A# CLAUDE\.md\n+", "", body)
    return banner("CLAUDE.md") + COPILOT_PREAMBLE + body


# ------------------------------------------------------------------ agents
def parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    match = FRONTMATTER.match(text.replace("\r\n", "\n"))
    if not match:
        raise ValueError("missing --- frontmatter ---")
    meta = {}
    for line in match["meta"].splitlines():
        key, _, value = line.partition(":")
        if value:
            meta[key.strip()] = value.strip()
    return meta, match["body"]


def copilot_tools(claude_tools: str) -> list[str]:
    tools: list[str] = []
    for name in (t.strip() for t in claude_tools.split(",") if t.strip()):
        mapped = TOOL_MAP.get(name)
        if mapped is None:
            raise ValueError(f"no Copilot tool for Claude tool {name!r}: add it to TOOL_MAP")
        if mapped not in tools:
            tools.append(mapped)
    return tools


def copilot_agent(source: Path) -> str:
    meta, body = parse_frontmatter(source.read_text(encoding="utf-8"))
    rel = source.relative_to(ROOT).as_posix()
    lines = ["---", f"name: {meta.get('name', source.stem)}"]
    lines.append(f"description: {json.dumps(meta['description'])}")
    if "tools" in meta:
        lines.append(f"tools: {json.dumps(copilot_tools(meta['tools']))}")
    lines.append("---")
    return "\n".join(lines) + "\n\n" + banner(rel) + "\n" + body.lstrip("\n")


# ------------------------------------------------------------------ hooks and permissions
def claude_settings() -> dict[str, Any]:
    data = json.loads(read(".claude/settings.json"))
    if not isinstance(data, dict):
        raise SystemExit(".claude/settings.json must hold a JSON object")
    return data


def copilot_hook(command: str, timeout: int) -> dict[str, object]:
    command = command.replace('"$CLAUDE_PROJECT_DIR/', '"').replace("$CLAUDE_PROJECT_DIR/", "")
    command = re.sub(r'"([^"\s]+)"', r"\1", command)  # cwd is the repo root: no quoting needed
    return {"type": "command", "bash": command, "powershell": command, "timeoutSec": timeout}


def copilot_hooks() -> str:
    """Claude hooks in Copilot's format. PascalCase event names give Claude-shaped payloads.

    Matchers are dropped because Copilot's tool names differ; the scripts filter by tool
    themselves (see .claude/hooks/_payload.py).
    """
    events: dict[str, list[dict[str, object]]] = {}
    hooks: dict[str, Any] = claude_settings().get("hooks", {})
    for event, groups in hooks.items():
        for group in groups:
            for hook in group.get("hooks", []):
                if hook.get("type") == "command":
                    entry = copilot_hook(hook["command"], int(hook.get("timeout", 30)))
                    events.setdefault(event, []).append(entry)
    for event, extra in COPILOT_ONLY_HOOKS.items():
        events.setdefault(event, []).extend(copilot_hook(c, t) for c, t in extra)
    return json.dumps({"version": 1, "hooks": events}, indent=2) + "\n"


def js_escape(text: str) -> str:
    """Escape regex metacharacters only (JavaScript rejects needless escapes such as a dash)."""
    return re.sub(r"([.^$*+?()\[\]{}|\\/])", lambda m: "\\" + m.group(1), text)


def rule_regex(pattern: str) -> str:
    """Claude Bash rule -> VS Code auto-approve regex key (``x:*`` is a prefix match)."""
    if pattern.endswith(":*"):
        return "/^" + js_escape(pattern[:-2]) + r"\b/"
    return "/^" + ".*".join(js_escape(p) for p in pattern.split("*")) + "$/"


def auto_approve() -> dict[str, bool]:
    """allow -> true (runs without asking); ask and deny -> false (always asks)."""
    perms: dict[str, Any] = claude_settings().get("permissions", {})
    result: dict[str, bool] = {}
    for kind, approved in (("allow", True), ("ask", False), ("deny", False)):
        for rule in perms.get(kind, []):
            if match := re.fullmatch(r"Bash\((.*)\)", rule):
                result[rule_regex(match.group(1))] = approved
    return result


def vscode_settings(current: str | None) -> str:
    try:
        data = json.loads(current) if current else {}
    except json.JSONDecodeError as exc:
        raise SystemExit(
            f".vscode/settings.json is not plain JSON ({exc}); remove comments"
        ) from exc
    data[AUTO_APPROVE_KEY] = auto_approve()
    return json.dumps(data, indent=2) + "\n"


# ------------------------------------------------------------------ driver
def targets() -> dict[str, str]:
    """Every generated file (repo-relative path) and the content it must have."""
    out = {".github/copilot-instructions.md": copilot_instructions()}
    for source in sorted((ROOT / ".claude" / "agents").glob("*.md")):
        out[f".github/agents/{source.stem}.agent.md"] = copilot_agent(source)
    out[".github/hooks/wiki.json"] = copilot_hooks()
    current = ROOT / ".vscode" / "settings.json"
    existing = current.read_text(encoding="utf-8") if current.exists() else None
    out[".vscode/settings.json"] = vscode_settings(existing)
    return out


def stale_agents(expected: dict[str, str]) -> list[str]:
    """Generated agents whose source was deleted."""
    found = (ROOT / ".github" / "agents").glob("*.agent.md")
    return [
        p.relative_to(ROOT).as_posix()
        for p in found
        if p.relative_to(ROOT).as_posix() not in expected
    ]


def committed(rel: str) -> str | None:
    result = subprocess.run(
        ["git", "show", f"HEAD:{rel}"], cwd=ROOT, capture_output=True, text=True, check=False
    )
    return result.stdout if result.returncode == 0 else None


def hand_edited(rel: str, current: str) -> bool:
    """True when a generated file differs from its committed copy (someone edited it)."""
    base = committed(rel)
    return base is not None and base.replace("\r\n", "\n") != current.replace("\r\n", "\n")


def check(expected: dict[str, str]) -> int:
    problems = stale_agents(expected)
    for rel, content in expected.items():
        path = ROOT / rel
        if not path.exists() or path.read_text(encoding="utf-8").replace("\r\n", "\n") != content:
            problems.append(rel)
    if problems:
        print("Copilot config is out of sync with the Claude config:", *problems, sep="\n  ")
        print("Edit CLAUDE.md / .claude/ (the sources), then run: make ai-sync")
        return 1
    print("Copilot config is in sync with the Claude config.")
    return 0


def write(expected: dict[str, str], force: bool) -> int:
    changed, refused = [], []
    for rel, content in expected.items():
        path = ROOT / rel
        current = path.read_text(encoding="utf-8") if path.exists() else None
        if current is not None and current.replace("\r\n", "\n") == content:
            continue
        if (
            current is not None
            and rel != ".vscode/settings.json"
            and not force
            and hand_edited(rel, current)
        ):
            refused.append(rel)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")
        changed.append(rel)
    for rel in stale_agents(expected):
        (ROOT / rel).unlink()
        changed.append(f"{rel} (removed)")
    print("Updated:", *changed, sep="\n  ") if changed else print("Nothing to update.")
    if refused:
        print(
            "Not overwritten (edited by hand; move the change into CLAUDE.md or .claude/, or --force):"
        )
        print(*refused, sep="\n  ")
        return 1
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="fail if generated files are stale")
    parser.add_argument(
        "--force", action="store_true", help="overwrite hand-edited generated files"
    )
    args = parser.parse_args()
    expected = targets()
    return check(expected) if args.check else write(expected, args.force)


if __name__ == "__main__":
    sys.exit(main())
