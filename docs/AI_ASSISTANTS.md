# AI assistants: Claude Code and GitHub Copilot

This repo is set up for both Claude Code and GitHub Copilot (VS Code Chat in agent mode, Copilot CLI and the Copilot coding agent). Both share one configuration: **`CLAUDE.md` and `.claude/` are the source**, and the Copilot files are generated from them. The reasons are in [ADR 0013](adr/0013-one-ai-config-for-claude-and-copilot.md).

## What each assistant reads

| Capability | Source (edit this) | Claude Code reads | Copilot reads |
|---|---|---|---|
| Project instructions | `CLAUDE.md` | `CLAUDE.md` | `.github/copilot-instructions.md` (generated) |
| Path-specific rules | `.claude/rules/*.md` (`paths:` frontmatter) | same | same (VS Code `chat.instructionsFilesLocations` default) |
| Skills (`/commit`, `/review`, `/deploy dev` ...) | `.claude/skills/*/SKILL.md` | same | same (native Copilot skills location) |
| Agents (`code-reviewer`, `test-writer` ...) | `.claude/agents/*.md` | same | `.github/agents/*.agent.md` (generated, Copilot tool names) |
| Hooks (AWS profile guard, format on edit) | `.claude/settings.json` → `hooks`, scripts in `.claude/hooks/` | same | `.github/hooks/wiki.json` (generated, runs the same scripts) |
| Allowed / ask commands | `.claude/settings.json` → `permissions.allow`, `ask` | same | `.vscode/settings.json` → `chat.tools.terminal.autoApprove` (generated) |
| Denied commands and files | `.claude/settings.json` → `permissions.deny` | same | `.claude/hooks/guard_denied.py`, which reads the same list at run time |

Generated files start with a `GENERATED` comment (JSON files cannot carry one). **Never edit them by hand.**

## Making a change

1. Edit the source: `CLAUDE.md`, a skill, an agent, `.claude/settings.json` or a hook script. Use whichever assistant you like for this.
2. Run `make ai-sync`. It rewrites the Copilot files and removes agents whose source is gone.
3. Commit the source and the generated files together.

Drift is caught three ways: `make lint` runs `make ai-check`, a pre-commit hook runs on any AI config file, and CI runs the check. If someone edits a generated file directly, the check fails. `make ai-sync` also refuses to overwrite a generated file that differs from its committed copy, so the edit is not lost: move it into the source, then run `uv run python scripts/sync_ai_config.py --force`.

Adding things:

- **A new skill:** create `.claude/skills/<name>/SKILL.md`. Both assistants pick it up; no sync is needed, but list it in `.claude/skills/README.md`.
- **A new agent:** create `.claude/agents/<name>.md` and run `make ai-sync`. If it uses a Claude tool that `TOOL_MAP` in `scripts/sync_ai_config.py` does not know, the sync fails and tells you to add the mapping.
- **A new hook:** add it to `.claude/settings.json` and run `make ai-sync`. Copilot hooks have no tool matcher, so the script must check the tool itself and read the payload through `.claude/hooks/_payload.py`, which understands both payload shapes. Add a test to `.claude/hooks/test_hooks.py`.
- **A new MCP server:** Claude and Copilot keep these in different files (`.mcp.json` and `.vscode/mcp.json`); add it to both.

## Using Copilot in this repo

- Open the folder in VS Code and trust the workspace. Repo hooks only run in trusted folders.
- Use Copilot Chat in **Agent** mode. Type `/` to see the skills, and pick an agent such as `code-reviewer` from the agent picker. VS Code lists each agent twice, once from `.claude/agents/` and once from `.github/agents/`. Prefer the `.github/agents/` one, because its tool list is enforced.
- Commands on Claude's allow list run without a prompt. Deploys, commits, pushes and `aws` commands always ask. Deleting stacks or buckets, other AWS profiles, and reading `.env` or `*.pem` files are blocked by the hooks.

## Known differences

- Copilot hooks are in preview and tool names differ by Copilot version. The hook scripts classify tools by name (for example `run_in_terminal`, `editFiles`, `read_file`). If a guard stops firing after a Copilot update, check the hook output in the Copilot Chat debug log and extend the name lists in `_payload.py`.
- VS Code's docs say Copilot also reads hooks from `.claude/settings.json`, so in VS Code a guard may run twice, which is harmless. Those commands use `$CLAUDE_PROJECT_DIR`, which only Claude Code sets. If Copilot reports that it cannot find a `/.claude/hooks/...` script, that is the cause. The `.github/hooks` copies still guard Copilot, and the fix belongs in `.claude/settings.json`.
- Patch-style edits (`apply_patch`) carry no single file path, so format-on-edit skips them; `make format` or the pre-commit hook catches them.
