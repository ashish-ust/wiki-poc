"""Store port on SQLite (data/wiki.db, WAL).

Each entity is stored as its Pydantic JSON in ``data`` plus the columns needed for lookups.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import TypeVar

from pydantic import BaseModel

from app.adapters.local.sqlite_db import Database
from app.core.errors import AlreadyExistsError, ConflictError
from app.core.models import (
    Attachment,
    Comment,
    Draft,
    Lock,
    Member,
    Page,
    PageVersion,
    Role,
    Space,
    Template,
    Token,
    User,
)

M = TypeVar("M", bound=BaseModel)

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY, email TEXT UNIQUE NOT NULL, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS spaces(id TEXT PRIMARY KEY, key TEXT UNIQUE NOT NULL, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS members(
  space_id TEXT NOT NULL, user_id TEXT NOT NULL, role TEXT NOT NULL, PRIMARY KEY(space_id, user_id));
CREATE INDEX IF NOT EXISTS members_user ON members(user_id);
CREATE TABLE IF NOT EXISTS pages(
  id TEXT PRIMARY KEY, space_id TEXT NOT NULL, parent_id TEXT, position TEXT NOT NULL,
  version INTEGER NOT NULL, updated_at TEXT NOT NULL, labels TEXT NOT NULL, data TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS pages_space ON pages(space_id, parent_id, position);
CREATE INDEX IF NOT EXISTS pages_updated ON pages(updated_at);
CREATE TABLE IF NOT EXISTS versions(
  page_id TEXT NOT NULL, version INTEGER NOT NULL, data TEXT NOT NULL, PRIMARY KEY(page_id, version));
CREATE TABLE IF NOT EXISTS drafts(
  page_id TEXT NOT NULL, owner TEXT NOT NULL, data TEXT NOT NULL, PRIMARY KEY(page_id, owner));
CREATE TABLE IF NOT EXISTS comments(
  page_id TEXT NOT NULL, id TEXT NOT NULL, created_at TEXT NOT NULL, data TEXT NOT NULL, PRIMARY KEY(page_id, id));
CREATE TABLE IF NOT EXISTS attachments(
  page_id TEXT NOT NULL, name TEXT NOT NULL, data TEXT NOT NULL, PRIMARY KEY(page_id, name));
CREATE TABLE IF NOT EXISTS locks(page_id TEXT PRIMARY KEY, user_id TEXT NOT NULL, expires_at TEXT NOT NULL, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS links(source TEXT NOT NULL, target TEXT NOT NULL, PRIMARY KEY(source, target));
CREATE INDEX IF NOT EXISTS links_target ON links(target);
CREATE TABLE IF NOT EXISTS tokens(hash TEXT PRIMARY KEY, user_id TEXT NOT NULL, data TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS tokens_user ON tokens(user_id);
CREATE TABLE IF NOT EXISTS templates(
  space_id TEXT NOT NULL, name TEXT NOT NULL, data TEXT NOT NULL, PRIMARY KEY(space_id, name));
CREATE TABLE IF NOT EXISTS counters(key TEXT PRIMARY KEY, value INTEGER NOT NULL, expires_at TEXT NOT NULL);
"""


def _dump(model: BaseModel) -> str:
    return model.model_dump_json()


def _load[M: BaseModel](
    cls: type[M], row: sqlite3.Row | tuple[object, ...] | None, col: int = 0
) -> M | None:
    return cls.model_validate_json(str(row[col])) if row else None


def _ts(value: datetime) -> str:
    return value.isoformat()


class SqliteStore:
    def __init__(self, db: Database) -> None:
        self.db = db
        db.conn().executescript(SCHEMA)

    def _all(self, cls: type[M], sql: str, params: Sequence[object] = ()) -> list[M]:
        return [
            cls.model_validate_json(r[0]) for r in self.db.execute(sql, list(params)).fetchall()
        ]

    def _one(self, cls: type[M], sql: str, params: Sequence[object] = ()) -> M | None:
        return _load(cls, self.db.execute(sql, list(params)).fetchone())

    # ---------------------------------------------------------------- spaces
    def create_space(self, space: Space) -> None:
        try:
            self.db.execute(
                "INSERT INTO spaces(id, key, data) VALUES (?,?,?)",
                (space.id, space.key, _dump(space)),
            )
        except sqlite3.IntegrityError as exc:
            raise AlreadyExistsError(f"space {space.key} already exists") from exc

    def get_space(self, space_id: str) -> Space | None:
        return self._one(Space, "SELECT data FROM spaces WHERE id = ?", [space_id])

    def get_space_by_key(self, key: str) -> Space | None:
        return self._one(Space, "SELECT data FROM spaces WHERE key = ?", [key])

    def list_spaces(self) -> list[Space]:
        return self._all(Space, "SELECT data FROM spaces ORDER BY key")

    def update_space(self, space: Space) -> None:
        self.db.execute(
            "UPDATE spaces SET key = ?, data = ? WHERE id = ?", (space.key, _dump(space), space.id)
        )

    # ---------------------------------------------------------------- members
    def put_member(self, member: Member) -> None:
        self.db.execute(
            "INSERT INTO members(space_id, user_id, role) VALUES (?,?,?)"
            " ON CONFLICT(space_id, user_id) DO UPDATE SET role = excluded.role",
            (member.space_id, member.user_id, member.role.value),
        )

    def get_member(self, space_id: str, user_id: str) -> Member | None:
        row = self.db.execute(
            "SELECT role FROM members WHERE space_id = ? AND user_id = ?", (space_id, user_id)
        ).fetchone()
        return Member(space_id=space_id, user_id=user_id, role=Role(row[0])) if row else None

    def remove_member(self, space_id: str, user_id: str) -> None:
        self.db.execute(
            "DELETE FROM members WHERE space_id = ? AND user_id = ?", (space_id, user_id)
        )

    def list_members(self, space_id: str) -> list[Member]:
        rows = self.db.execute(
            "SELECT user_id, role FROM members WHERE space_id = ?", (space_id,)
        ).fetchall()
        return [Member(space_id=space_id, user_id=r[0], role=Role(r[1])) for r in rows]

    def list_memberships(self, user_id: str) -> list[Member]:
        rows = self.db.execute(
            "SELECT space_id, role FROM members WHERE user_id = ?", (user_id,)
        ).fetchall()
        return [Member(space_id=r[0], user_id=user_id, role=Role(r[1])) for r in rows]

    # ---------------------------------------------------------------- users
    def put_user(self, user: User) -> None:
        self.db.execute(
            "INSERT INTO users(id, email, data) VALUES (?,?,?)"
            " ON CONFLICT(id) DO UPDATE SET email = excluded.email, data = excluded.data",
            (user.id, user.email, _dump(user)),
        )

    def get_user(self, user_id: str) -> User | None:
        return self._one(User, "SELECT data FROM users WHERE id = ?", [user_id])

    def get_user_by_email(self, email: str) -> User | None:
        return self._one(User, "SELECT data FROM users WHERE email = ?", [email.lower()])

    def list_users(self) -> list[User]:
        return self._all(User, "SELECT data FROM users ORDER BY email")

    # ---------------------------------------------------------------- pages
    def _page_row(self, page: Page) -> tuple[object, ...]:
        return (
            page.space_id,
            page.parent_id,
            page.position,
            page.version,
            _ts(page.updated_at),
            json.dumps(page.labels),
            _dump(page),
            page.id,
        )

    def create_page(self, page: Page, version: PageVersion) -> None:
        try:
            with self.db.transaction() as conn:
                conn.execute(
                    "INSERT INTO pages(space_id, parent_id, position, version, updated_at, labels, data, id)"
                    " VALUES (?,?,?,?,?,?,?,?)",
                    self._page_row(page),
                )
                conn.execute(
                    "INSERT INTO versions(page_id, version, data) VALUES (?,?,?)",
                    (page.id, version.version, _dump(version)),
                )
        except sqlite3.IntegrityError as exc:
            raise AlreadyExistsError("page already exists") from exc

    def get_page(self, page_id: str) -> Page | None:
        return self._one(Page, "SELECT data FROM pages WHERE id = ?", [page_id])

    def commit_version(self, page: Page, version: PageVersion, *, expected_version: int) -> None:
        with self.db.transaction() as conn:
            stored = _load(
                Page, conn.execute("SELECT data FROM pages WHERE id = ?", (page.id,)).fetchone()
            )
            if stored is None or stored.version != expected_version:
                raise ConflictError(
                    "the page changed since base_version",
                    details={
                        "base_version": expected_version,
                        "current_version": stored.version if stored else None,
                    },
                )
            stored.version = page.version
            stored.title = page.title
            stored.updated_at = page.updated_at
            stored.updated_by = page.updated_by
            conn.execute(
                "UPDATE pages SET space_id=?, parent_id=?, position=?, version=?, updated_at=?, labels=?, data=?"
                " WHERE id=?",
                self._page_row(stored),
            )
            conn.execute(
                "INSERT INTO versions(page_id, version, data) VALUES (?,?,?)",
                (page.id, version.version, _dump(version)),
            )

    def update_page_meta(self, page: Page) -> None:
        with self.db.transaction() as conn:
            stored = _load(
                Page, conn.execute("SELECT data FROM pages WHERE id = ?", (page.id,)).fetchone()
            )
            if stored is None:
                return
            stored.parent_id = page.parent_id
            stored.position = page.position
            stored.labels = page.labels
            conn.execute(
                "UPDATE pages SET space_id=?, parent_id=?, position=?, version=?, updated_at=?, labels=?, data=?"
                " WHERE id=?",
                self._page_row(stored),
            )

    def delete_page(self, page_id: str) -> None:
        with self.db.transaction() as conn:
            for table in ("versions", "drafts", "comments", "attachments", "locks"):
                conn.execute(f"DELETE FROM {table} WHERE page_id = ?", (page_id,))
            conn.execute("DELETE FROM links WHERE source = ? OR target = ?", (page_id, page_id))
            conn.execute("DELETE FROM pages WHERE id = ?", (page_id,))

    def list_pages(self, space_id: str) -> list[Page]:
        return self._all(
            Page, "SELECT data FROM pages WHERE space_id = ? ORDER BY position", [space_id]
        )

    def list_children(self, space_id: str, parent_id: str | None) -> list[Page]:
        if parent_id is None:
            sql = (
                "SELECT data FROM pages WHERE space_id = ? AND parent_id IS NULL ORDER BY position"
            )
            return self._all(Page, sql, [space_id])
        sql = "SELECT data FROM pages WHERE space_id = ? AND parent_id = ? ORDER BY position"
        return self._all(Page, sql, [space_id, parent_id])

    def list_recent(
        self, space_ids: Sequence[str], since: datetime | None, limit: int
    ) -> list[Page]:
        if not space_ids:
            return []
        marks = ",".join("?" for _ in space_ids)
        params: list[object] = list(space_ids)
        sql = f"SELECT data FROM pages WHERE space_id IN ({marks})"
        if since is not None:
            sql += " AND updated_at >= ?"
            params.append(_ts(since))
        sql += " ORDER BY updated_at DESC LIMIT ?"
        params.append(limit)
        return self._all(Page, sql, params)

    def list_by_label(self, label: str, space_ids: Sequence[str]) -> list[Page]:
        if not space_ids:
            return []
        marks = ",".join("?" for _ in space_ids)
        sql = (
            f"SELECT data FROM pages WHERE space_id IN ({marks})"
            " AND EXISTS (SELECT 1 FROM json_each(pages.labels) WHERE value = ?)"
        )
        return self._all(Page, sql, [*space_ids, label])

    # ---------------------------------------------------------------- versions
    def get_version(self, page_id: str, version: int) -> PageVersion | None:
        return self._one(
            PageVersion,
            "SELECT data FROM versions WHERE page_id = ? AND version = ?",
            [page_id, version],
        )

    def list_versions(self, page_id: str) -> list[PageVersion]:
        return self._all(
            PageVersion,
            "SELECT data FROM versions WHERE page_id = ? ORDER BY version DESC",
            [page_id],
        )

    # ---------------------------------------------------------------- drafts
    def put_draft(self, draft: Draft) -> None:
        self.db.execute(
            "INSERT INTO drafts(page_id, owner, data) VALUES (?,?,?)"
            " ON CONFLICT(page_id, owner) DO UPDATE SET data = excluded.data",
            (draft.page_id, draft.owner, _dump(draft)),
        )

    def get_draft(self, page_id: str, owner: str) -> Draft | None:
        return self._one(
            Draft, "SELECT data FROM drafts WHERE page_id = ? AND owner = ?", [page_id, owner]
        )

    def delete_draft(self, page_id: str, owner: str) -> None:
        self.db.execute("DELETE FROM drafts WHERE page_id = ? AND owner = ?", (page_id, owner))

    def list_drafts(self, page_id: str) -> list[Draft]:
        return self._all(
            Draft, "SELECT data FROM drafts WHERE page_id = ? ORDER BY owner", [page_id]
        )

    # ---------------------------------------------------------------- comments
    def put_comment(self, comment: Comment) -> None:
        self.db.execute(
            "INSERT INTO comments(page_id, id, created_at, data) VALUES (?,?,?,?)"
            " ON CONFLICT(page_id, id) DO UPDATE SET data = excluded.data",
            (comment.page_id, comment.id, _ts(comment.created_at), _dump(comment)),
        )

    def get_comment(self, page_id: str, comment_id: str) -> Comment | None:
        return self._one(
            Comment, "SELECT data FROM comments WHERE page_id = ? AND id = ?", [page_id, comment_id]
        )

    def list_comments(self, page_id: str) -> list[Comment]:
        return self._all(
            Comment,
            "SELECT data FROM comments WHERE page_id = ? ORDER BY created_at, id",
            [page_id],
        )

    def delete_comment(self, page_id: str, comment_id: str) -> None:
        self.db.execute("DELETE FROM comments WHERE page_id = ? AND id = ?", (page_id, comment_id))

    # ---------------------------------------------------------------- attachments
    def put_attachment(self, attachment: Attachment) -> None:
        self.db.execute(
            "INSERT INTO attachments(page_id, name, data) VALUES (?,?,?)"
            " ON CONFLICT(page_id, name) DO UPDATE SET data = excluded.data",
            (attachment.page_id, attachment.name, _dump(attachment)),
        )

    def get_attachment(self, page_id: str, name: str) -> Attachment | None:
        return self._one(
            Attachment,
            "SELECT data FROM attachments WHERE page_id = ? AND name = ?",
            [page_id, name],
        )

    def list_attachments(self, page_id: str) -> list[Attachment]:
        return self._all(
            Attachment, "SELECT data FROM attachments WHERE page_id = ? ORDER BY name", [page_id]
        )

    def delete_attachment(self, page_id: str, name: str) -> None:
        self.db.execute("DELETE FROM attachments WHERE page_id = ? AND name = ?", (page_id, name))

    # ---------------------------------------------------------------- locks
    def acquire_lock(self, lock: Lock, now: datetime) -> Lock:
        with self.db.transaction() as conn:
            row = conn.execute(
                "SELECT data FROM locks WHERE page_id = ?", (lock.page_id,)
            ).fetchone()
            current = _load(Lock, row)
            if current and current.expires_at > now and current.user_id != lock.user_id:
                return current
            conn.execute(
                "INSERT INTO locks(page_id, user_id, expires_at, data) VALUES (?,?,?,?)"
                " ON CONFLICT(page_id) DO UPDATE SET user_id = excluded.user_id,"
                " expires_at = excluded.expires_at, data = excluded.data",
                (lock.page_id, lock.user_id, _ts(lock.expires_at), _dump(lock)),
            )
            return lock

    def get_lock(self, page_id: str, now: datetime) -> Lock | None:
        lock = self._one(Lock, "SELECT data FROM locks WHERE page_id = ?", [page_id])
        return lock if lock and lock.expires_at > now else None

    def release_lock(self, page_id: str, user_id: str) -> None:
        self.db.execute("DELETE FROM locks WHERE page_id = ? AND user_id = ?", (page_id, user_id))

    # ---------------------------------------------------------------- links
    def set_links(self, source_page_id: str, target_page_ids: Sequence[str]) -> None:
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM links WHERE source = ?", (source_page_id,))
            conn.executemany(
                "INSERT OR IGNORE INTO links(source, target) VALUES (?, ?)",
                [(source_page_id, t) for t in target_page_ids],
            )

    def list_backlinks(self, target_page_id: str) -> list[str]:
        rows = self.db.execute(
            "SELECT source FROM links WHERE target = ? ORDER BY source", (target_page_id,)
        )
        return [r[0] for r in rows.fetchall()]

    # ---------------------------------------------------------------- tokens
    def put_token(self, token: Token) -> None:
        self.db.execute(
            "INSERT INTO tokens(hash, user_id, data) VALUES (?,?,?)"
            " ON CONFLICT(hash) DO UPDATE SET data = excluded.data",
            (token.token_hash, token.user_id, _dump(token)),
        )

    def get_token(self, token_hash: str) -> Token | None:
        return self._one(Token, "SELECT data FROM tokens WHERE hash = ?", [token_hash])

    def list_tokens(self, user_id: str) -> list[Token]:
        return self._all(Token, "SELECT data FROM tokens WHERE user_id = ?", [user_id])

    def delete_token(self, user_id: str, token_hash: str) -> None:
        self.db.execute("DELETE FROM tokens WHERE user_id = ? AND hash = ?", (user_id, token_hash))

    # ---------------------------------------------------------------- templates
    def put_template(self, template: Template) -> None:
        self.db.execute(
            "INSERT INTO templates(space_id, name, data) VALUES (?,?,?)"
            " ON CONFLICT(space_id, name) DO UPDATE SET data = excluded.data",
            (template.space_id, template.name, _dump(template)),
        )

    def list_templates(self, space_id: str) -> list[Template]:
        return self._all(
            Template, "SELECT data FROM templates WHERE space_id = ? ORDER BY name", [space_id]
        )

    def delete_template(self, space_id: str, name: str) -> None:
        self.db.execute("DELETE FROM templates WHERE space_id = ? AND name = ?", (space_id, name))

    # ---------------------------------------------------------------- counters
    def incr_counter(self, key: str, *, ttl_seconds: int) -> int:
        now = datetime.now(UTC)
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM counters WHERE expires_at < ?", (_ts(now),))
            conn.execute(
                "INSERT INTO counters(key, value, expires_at) VALUES (?, 1, ?)"
                " ON CONFLICT(key) DO UPDATE SET value = value + 1",
                (key, _ts(now + timedelta(seconds=ttl_seconds))),
            )
            row = conn.execute("SELECT value FROM counters WHERE key = ?", (key,)).fetchone()
        return int(row[0])
