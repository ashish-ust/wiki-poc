---
name: release
description: Use when the user asks to cut a release, bump the version or /release [major|minor|patch]. Bumps the version, updates CHANGELOG.md from Conventional Commits and creates a local git tag. Never pushes unless asked.
---

# Release

## Steps

1. **Clean tree:** `git status` must be clean and on `main` (ask if not).
2. **Green:** `make lint` and `make test`.
3. **Find the changes** since the last tag: `git describe --tags --abbrev=0` then `git log <tag>..HEAD --oneline` (all commits if there is no tag).
4. **Pick the bump** (or use the argument): any `!` / `BREAKING CHANGE` → major (minor while < 1.0), any `feat` → minor, otherwise patch. Confirm with the user.
5. **Bump the version** in all three places:
   - `pyproject.toml` → `[project] version`
   - `app/__init__.py` → `__version__`
   - `web/package.json` → `"version"`
   Then `uv lock` so `uv.lock` matches.
6. **CHANGELOG.md** (Keep a Changelog): move `Unreleased` entries under `## [X.Y.Z] - YYYY-MM-DD`, adding entries from the commit log grouped as Added (`feat`), Fixed (`fix`), Changed (`refactor`, `perf`, breaking), Security. Leave an empty `Unreleased` section.
7. **Commit** `chore(release): vX.Y.Z` (asks for permission) and **tag** `git tag -a vX.Y.Z -m "vX.Y.Z"`.
8. Do not push. Tell the user: `git push && git push --tags`, and that deploying the tag is `/deploy prod` (never automatic).

## Report

Old → new version, the changelog section, the commit hash and tag.
