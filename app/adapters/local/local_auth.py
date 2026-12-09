"""Auth port for the local runtime: argon2 password hashes and opaque session cookies.

The session cookie holds a random secret; only its SHA-256 hash is stored.
"""

from __future__ import annotations

import secrets
from datetime import UTC, datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.adapters.local.sqlite_db import Database
from app.core.ids import sha256_hex
from app.core.models import Principal, PrincipalKind, Scope
from app.ports import Credentials, Store

SESSION_COOKIE = "wiki_session"
SESSION_TTL = timedelta(days=14)

SCHEMA = """
CREATE TABLE IF NOT EXISTS credentials(user_id TEXT PRIMARY KEY, password_hash TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sessions(hash TEXT PRIMARY KEY, user_id TEXT NOT NULL, expires_at TEXT NOT NULL);
"""


class LocalAuth:
    def __init__(self, db: Database, store: Store) -> None:
        self.db = db
        self.store = store
        self.hasher = PasswordHasher()
        db.conn().executescript(SCHEMA)
        # A dummy hash so failed lookups take as long as real verifications.
        self._dummy = self.hasher.hash(secrets.token_hex(8))

    def set_password(self, user_id: str, password: str) -> None:
        if len(password) < 10:
            raise ValueError("passwords must be at least 10 characters")
        self.db.execute(
            "INSERT INTO credentials(user_id, password_hash) VALUES (?, ?)"
            " ON CONFLICT(user_id) DO UPDATE SET password_hash = excluded.password_hash",
            (user_id, self.hasher.hash(password)),
        )

    def login(self, email: str, password: str) -> str | None:
        """Return a new session secret, or None for bad credentials."""
        user = self.store.get_user_by_email(email.strip().lower())
        row = self.db.execute(
            "SELECT password_hash FROM credentials WHERE user_id = ?", (user.id if user else "",)
        )
        stored = row.fetchone()
        try:
            self.hasher.verify(stored[0] if stored else self._dummy, password)
        except (VerificationError, InvalidHashError):
            return None
        if user is None or stored is None:
            return None
        secret = secrets.token_urlsafe(32)
        expires = datetime.now(UTC) + SESSION_TTL
        self.db.execute(
            "INSERT INTO sessions(hash, user_id, expires_at) VALUES (?,?,?)",
            (sha256_hex(secret), user.id, expires.isoformat()),
        )
        return secret

    def logout(self, secret: str) -> None:
        self.db.execute("DELETE FROM sessions WHERE hash = ?", (sha256_hex(secret),))

    def verify(self, credentials: Credentials) -> Principal | None:
        secret = credentials.cookies.get(SESSION_COOKIE)
        if not secret:
            return None
        row = self.db.execute(
            "SELECT user_id, expires_at FROM sessions WHERE hash = ?", (sha256_hex(secret),)
        ).fetchone()
        if row is None or datetime.fromisoformat(row[1]) <= datetime.now(UTC):
            return None
        user = self.store.get_user(row[0])
        if user is None:
            return None
        return Principal(
            user_id=user.id,
            kind=PrincipalKind.USER,
            scopes=frozenset({Scope.READ, Scope.WRITE}),
            is_admin=user.is_admin,
            display_name=user.name,
        )
