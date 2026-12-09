"""Import a folder, a zip or a single file of Markdown into a space: ``make import``.

    python scripts/import.py --env local --space ENG --src ~/notes [--user you@example.com]

``A/B.md`` becomes page "B" under page "A"; titles come from the first ``# heading`` or the
file name. Pages are attributed to ``--user`` (default: the script's system identity).
"""

from __future__ import annotations

import argparse
import io
import zipfile
from pathlib import Path

import _aws

from app.core.errors import WikiError
from app.core.models import Principal

MAX_BYTES = 200 * 1024 * 1024


def read_source(src: Path) -> dict[str, bytes]:
    if src.is_dir():
        return {
            p.relative_to(src).as_posix(): p.read_bytes()
            for p in sorted(src.rglob("*.md"))
            if p.is_file() and not any(part.startswith(".") for part in p.parts)
        }
    if src.suffix.lower() == ".zip":
        files: dict[str, bytes] = {}
        total = 0
        with zipfile.ZipFile(io.BytesIO(src.read_bytes())) as z:
            for info in z.infolist():
                if info.is_dir() or not info.filename.lower().endswith(".md"):
                    continue
                total += info.file_size
                if total > MAX_BYTES:
                    _aws.fail("the zip expands to more than 200 MB")
                files[info.filename] = z.read(info)
        return files
    if src.suffix.lower() == ".md":
        return {src.name: src.read_bytes()}
    _aws.fail(f"{src}: expected a folder, a .zip or a .md file")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="import.py")
    parser.add_argument("--env", choices=_aws.ENVS, default="local")
    parser.add_argument("--space", required=True)
    parser.add_argument("--src", required=True)
    parser.add_argument("--user", default="", help="attribute pages to this user (email)")
    parser.add_argument("--yes", action="store_true")
    args = parser.parse_args(argv)
    src = Path(args.src).expanduser()
    if not src.exists():
        _aws.fail(f"{src} does not exist")
    files = read_source(src)
    if not files:
        _aws.fail(f"no .md files found in {src}")
    runtime = _aws.runtime_for(args.env)
    actor = _aws.SYSTEM
    if args.user:
        user = runtime.services.deps.store.get_user_by_email(args.user.strip().lower())
        if user is None:
            _aws.fail(f"no user {args.user}")
        actor = Principal(user_id=user.id, is_admin=True, display_name=user.name)
    if args.env != "local":
        _aws.confirm(
            f"About to import {len(files)} Markdown files into {args.space} on {args.env}.",
            env=args.env,
            yes=args.yes,
        )
    try:
        report = runtime.services.portability.import_markdown(actor, args.space, files)
    except WikiError as exc:
        _aws.fail(exc.message)
    print(f"created {report.created} pages in {args.space.upper()}")
    for line in report.skipped:
        print(f"  skipped {line}")


if __name__ == "__main__":
    main()
