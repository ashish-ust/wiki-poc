"""Create a personal access token (PAT) for an agent or script. ``make token`` calls this.

    python scripts/create_token.py --env local --user you@example.com --scopes read,write \\
        --name claude-code [--spaces ENG,OPS] [--days 90]

The secret (``wiki_pat_...``) is printed once; only its SHA-256 hash is stored. On AWS the
user must have signed in once (Cognito users are created on first login).
"""

from __future__ import annotations

import argparse

import _aws

from app.core.errors import WikiError
from app.core.models import Principal, PrincipalKind, Scope


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="create_token.py")
    parser.add_argument("--env", choices=_aws.ENVS, default="local")
    parser.add_argument("--user", required=True, help="email of the token owner")
    parser.add_argument("--scopes", default="read", help="read, write or read,write")
    parser.add_argument("--name", required=True)
    parser.add_argument("--spaces", default="", help="comma-separated space keys (default: all)")
    parser.add_argument("--days", type=int, default=90, help="expiry in days (0 = never)")
    args = parser.parse_args(argv)
    if not args.user or "@" not in args.user:
        _aws.fail("--user must be the owner's email (make token USER=you@example.com)")
    try:
        scopes = [Scope(s.strip()) for s in args.scopes.split(",") if s.strip()]
    except ValueError:
        _aws.fail("--scopes takes read and/or write")
    runtime = _aws.runtime_for(args.env)
    user = runtime.services.deps.store.get_user_by_email(args.user.strip().lower())
    if user is None:
        hint = "make user" if args.env == "local" else "sign in to the web app once"
        _aws.fail(f"no user {args.user} in {args.env} ({hint} first)")
    owner = Principal(user_id=user.id, kind=PrincipalKind.USER, is_admin=user.is_admin)
    spaces = [s.strip().upper() for s in args.spaces.split(",") if s.strip()] or None
    try:
        created = runtime.services.tokens.create(
            owner, args.name, scopes, space_keys=spaces, expires_in_days=args.days or None
        )
    except WikiError as exc:
        _aws.fail(exc.message)
    print(
        f"token {created.name!r} for {user.email} ({args.env}), scopes {','.join(created.scopes)}"
    )
    if created.expires_at:
        print(f"expires {created.expires_at:%Y-%m-%d}")
    print("\nSecret (shown once, store it in your password manager):\n")
    print(created.secret)


if __name__ == "__main__":
    main()
