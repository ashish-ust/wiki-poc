"""``wiki-admin``: local administration commands.

wiki-admin create-user --email you@example.com --name "You" [--admin]
wiki-admin set-password --email you@example.com
wiki-admin export-openapi --out web/src/api/openapi.json
wiki-admin reindex
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
import tempfile
from pathlib import Path

from app.config import Settings, get_settings
from app.core.errors import WikiError
from app.ports import PasswordAuth


def _password(prompt: str) -> str:
    env = os.environ.get("WIKI_PASSWORD")
    if env:
        return env
    if not sys.stdin.isatty():
        return sys.stdin.readline().rstrip("\n")
    first = getpass.getpass(prompt)
    if first != getpass.getpass("Repeat: "):
        raise SystemExit("passwords do not match")
    return first


def _runtime(settings: Settings):  # type: ignore[no-untyped-def]
    from app.wiring import build_local

    if settings.runtime != "local":
        raise SystemExit(
            "wiki-admin user commands work on the local runtime; on AWS use Cognito (docs/DEPLOYMENT.md)"
        )
    return build_local(settings, inline_queue=True)


def create_user(args: argparse.Namespace) -> None:
    runtime = _runtime(get_settings())
    user = runtime.services.users.create(args.email, args.name, is_admin=args.admin)
    assert isinstance(runtime.auth, PasswordAuth)  # noqa: S101
    runtime.auth.set_password(user.id, _password(f"Password for {user.email} (10+ chars): "))
    print(f"created {'admin ' if user.is_admin else ''}user {user.email} ({user.id})")


def set_password(args: argparse.Namespace) -> None:
    runtime = _runtime(get_settings())
    user = runtime.services.deps.store.get_user_by_email(args.email.lower())
    if user is None:
        raise SystemExit(f"no user {args.email}")
    assert isinstance(runtime.auth, PasswordAuth)  # noqa: S101
    runtime.auth.set_password(user.id, _password(f"New password for {user.email}: "))
    print("password updated")


def export_openapi(args: argparse.Namespace) -> None:
    from app.main import create_app
    from app.wiring import build_local

    settings = get_settings().model_copy(
        update={
            "data_dir": Path(tempfile.mkdtemp(prefix="wiki-openapi-")),
            "embedder": "hash",
            "run_indexer": False,
        }
    )
    app = create_app(settings, runtime=build_local(settings, inline_queue=True))
    spec = json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n"
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(spec, encoding="utf-8")
    print(f"wrote {args.out}")


def reindex(_: argparse.Namespace) -> None:
    settings = get_settings()
    runtime = _runtime(settings)
    count = 0
    for space in runtime.services.deps.store.list_spaces():
        for page in runtime.services.deps.store.list_pages(space.id):
            runtime.services.deps.index.delete(page.id)
            runtime.services.indexing.handle(_job(page.id, page.version))
            count += 1
    print(f"re-indexed {count} pages")


def _job(page_id: str, version: int):  # type: ignore[no-untyped-def]
    from app.core.models import IndexJob

    return IndexJob(page_id=page_id, version=version, force=True)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="wiki-admin")
    sub = parser.add_subparsers(required=True)
    p = sub.add_parser(
        "create-user", help="create a local user (password from prompt, stdin or WIKI_PASSWORD)"
    )
    p.add_argument("--email", required=True)
    p.add_argument("--name", default="")
    p.add_argument("--admin", action="store_true")
    p.set_defaults(fn=create_user)
    p = sub.add_parser("set-password")
    p.add_argument("--email", required=True)
    p.set_defaults(fn=set_password)
    p = sub.add_parser("export-openapi")
    p.add_argument("--out", default="web/src/api/openapi.json")
    p.set_defaults(fn=export_openapi)
    p = sub.add_parser("reindex", help="rebuild the local search index from Markdown")
    p.set_defaults(fn=reindex)
    args = parser.parse_args(argv)
    try:
        args.fn(args)
    except (WikiError, ValueError) as exc:
        raise SystemExit(f"error: {getattr(exc, 'message', exc)}") from exc


if __name__ == "__main__":
    main()
