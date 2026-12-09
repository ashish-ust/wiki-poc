# 0013. One AI assistant config for Claude Code and GitHub Copilot

- **Status:** Accepted
- **Date:** 2026-12-09

## Context

The repo is developed with both Claude Code and GitHub Copilot. Both need the same project instructions, workflows (skills), reviewer agents and guard rails. Two hand-maintained copies would drift apart. Copilot reads some Claude locations natively (`.claude/skills/`, `.claude/agents/`, `.claude/rules/`) but needs its own files for repo instructions, tool-restricted agents, hooks and terminal approvals.

## Decision

`CLAUDE.md` and `.claude/` are the single source. `scripts/sync_ai_config.py` (`make ai-sync`) generates the Copilot files from them: `.github/copilot-instructions.md`, `.github/agents/*.agent.md`, `.github/hooks/wiki.json`, and the `chat.tools.terminal.autoApprove` key of `.vscode/settings.json`. Skills, rules and hook scripts are shared as they are. The hook scripts accept both payload shapes. Copilot has no deny list, so its hooks also run `guard_denied.py`, which reads the `deny` rules from `.claude/settings.json` at run time. `make lint`, pre-commit and CI run `sync_ai_config.py --check`.

## Consequences

- A change made in either assistant reaches the other through one source; editing a generated file directly fails the check, and `make ai-sync` refuses to overwrite such an edit.
- `.vscode/settings.json` is now committed; personal VS Code settings belong in user settings.
- Copilot agents appear twice in VS Code (Claude format from `.claude/agents/` and the generated `.agent.md`). The generated ones carry Copilot's own tool names, so read-only agents stay read-only.
- Copilot's terminal auto-approve can only ask, not deny; the `guard_denied.py` hook is what blocks denied commands.
