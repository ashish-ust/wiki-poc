# ruff: noqa: S101 - pytest assertions (tests/ has this ignore in pyproject; this file lives outside it)
"""Tests for the Claude Code hooks. Run with: uv run pytest .claude/hooks -q"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

HERE = Path(__file__).resolve().parent


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


guard = _load("guard_aws_profile")
fmt = _load("format_on_edit")


def _run_guard(command: str, env_profile: str | None = None) -> subprocess.CompletedProcess[str]:
    payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": command}})
    env = {k: v for k, v in os.environ.items() if k != "WIKI_AWS_PROFILE"}
    if env_profile:
        env["WIKI_AWS_PROFILE"] = env_profile
    return subprocess.run(  # noqa: S603
        [sys.executable, str(HERE / "guard_aws_profile.py")],
        input=payload,
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )


@pytest.mark.parametrize(
    "command",
    [
        "aws s3 ls --profile work",
        "aws s3 ls --profile=work",
        'aws sts get-caller-identity --profile "corp-admin"',
        "AWS_PROFILE=work make deploy ENV=dev",
        "export AWS_PROFILE=work",
        "AWS_DEFAULT_PROFILE=prod-shared aws s3 ls",
        '$env:AWS_PROFILE = "work"',
        "set AWS_PROFILE=work && aws s3 ls",
        "aws s3 ls --profile wiki-personal && aws s3 ls --profile work",
        "aws s3 ls --profile=",
    ],
)
def test_blocks_other_profiles(command: str) -> None:
    assert guard.violations(command, "wiki-personal")
    result = _run_guard(command)
    assert result.returncode == 2
    assert "wiki-personal" in result.stderr


@pytest.mark.parametrize(
    "command",
    [
        "aws s3 ls --profile wiki-personal",
        "aws s3 ls --profile=wiki-personal",
        "AWS_PROFILE=wiki-personal make deploy-app ENV=dev",
        "make lint",
        "sam validate --lint --template infra/app.yaml",
        "aws s3 ls --profile $(AWS_PROFILE)",
        "echo profile is fine",
    ],
)
def test_allows_personal_profile_and_unrelated_commands(command: str) -> None:
    assert guard.violations(command, "wiki-personal") == []
    assert _run_guard(command).returncode == 0


def test_profile_override_from_env() -> None:
    assert _run_guard("aws s3 ls --profile mine", env_profile="mine").returncode == 0
    assert _run_guard("aws s3 ls --profile wiki-personal", env_profile="mine").returncode == 2


def test_guard_ignores_other_tools_and_bad_json() -> None:
    other = json.dumps({"tool_name": "Read", "tool_input": {"command": "--profile work"}})
    for stdin in (other, "not json"):
        result = subprocess.run(  # noqa: S603
            [sys.executable, str(HERE / "guard_aws_profile.py")],
            input=stdin,
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0


def test_format_commands_by_file_type(tmp_path: Path) -> None:
    root = tmp_path
    (root / "app").mkdir()
    (root / "web" / "src").mkdir(parents=True)
    (root / "web" / "node_modules" / "x").mkdir(parents=True)
    py = fmt.commands_for(root / "app" / "x.py", root)
    assert [c[3] for c in py] == ["ruff", "ruff"] and py[1][4] == "check"
    tsx = fmt.commands_for(root / "web" / "src" / "App.tsx", root)
    assert tsx and tsx[0][:4] == ["npx", "--prefix", "web", "prettier"]
    assert fmt.commands_for(root / "web" / "node_modules" / "x" / "a.ts", root) == []
    assert fmt.commands_for(root / "docs" / "README.md", root) == []
    assert fmt.commands_for(tmp_path.parent / "elsewhere.py", root) == []


def test_format_hook_always_exits_zero(tmp_path: Path) -> None:
    target = tmp_path / "web" / "a.ts"
    target.parent.mkdir()
    target.write_text("const a=1\n", encoding="utf-8")
    payload = json.dumps({"tool_name": "Write", "tool_input": {"file_path": str(target)}})
    for stdin in (payload, "garbage", json.dumps({"tool_input": {}})):
        result = subprocess.run(  # noqa: S603
            [sys.executable, str(HERE / "format_on_edit.py")],
            input=stdin,
            capture_output=True,
            text=True,
            env={**os.environ, "CLAUDE_PROJECT_DIR": str(tmp_path), "PATH": ""},
            check=False,
        )
        assert result.returncode == 0
