"""scripts/sync_ai_config.py: the Copilot config generated from the Claude config."""

from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _load() -> ModuleType:
    path = ROOT / "scripts" / "sync_ai_config.py"
    spec = importlib.util.spec_from_file_location("sync_ai_config", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sync = _load()


def test_generated_files_are_in_sync() -> None:
    assert sync.check(sync.targets()) == 0, "run: make ai-sync"


@pytest.mark.parametrize(
    ("rule", "matches", "misses"),
    [
        ("make lint", "make lint", "make lint-all"),
        ("uv run pytest:*", "uv run pytest tests/unit", "uv run pytester"),
        ("aws s3 rm * --recursive*", "aws s3 rm s3://b --recursive", "aws s3 rm s3://b"),
        ("a.b:*", "a.b x", "axb x"),
    ],
)
def test_rule_regex(rule: str, matches: str, misses: str) -> None:
    pattern = re.compile(sync.rule_regex(rule)[1:-1])
    assert pattern.search(matches)
    assert not pattern.search(misses)


def test_agent_tools_are_mapped_and_unknown_tools_fail() -> None:
    assert sync.copilot_tools("Read, Grep, Glob") == ["read", "search"]
    assert sync.copilot_tools("Read, Edit, Write, Bash") == ["read", "edit", "execute"]
    with pytest.raises(ValueError, match="TOOL_MAP"):
        sync.copilot_tools("Read, Teleport")


def test_hooks_drop_project_dir_and_add_deny_guard() -> None:
    hooks = json.loads(sync.copilot_hooks())
    assert hooks["version"] == 1
    commands = [h["bash"] for entries in hooks["hooks"].values() for h in entries]
    assert all("CLAUDE_PROJECT_DIR" not in c and '"' not in c for c in commands)
    assert "python .claude/hooks/guard_denied.py" in commands


def test_instructions_rewrite_relative_links() -> None:
    text = sync.copilot_instructions()
    assert "](../docs/PROJECT_CONTEXT.md)" in text
    assert "](docs/" not in text


def test_vscode_settings_keep_other_keys() -> None:
    out = json.loads(sync.vscode_settings(json.dumps({"editor.tabSize": 4})))
    assert out["editor.tabSize"] == 4
    assert out[sync.AUTO_APPROVE_KEY]["/^aws\\b/"] is False
