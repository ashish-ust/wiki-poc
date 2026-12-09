"""Store port contract: every Store adapter must pass these."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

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
    Scope,
    Space,
    Template,
    Token,
    User,
)
from tests.contract.factories import STORES

NOW = datetime(2026, 3, 1, 10, 0, tzinfo=UTC)


@pytest.fixture(params=sorted(STORES))
def store(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[Any]:
    with STORES[request.param](tmp_path) as adapter:
        yield adapter


def space(i: str = "1", key: str = "ENG") -> Space:
    return Space(id=f"s{i}", key=key, name=f"Space {i}", created_at=NOW, created_by="u1")


def page(
    pid: str,
    *,
    parent: str | None = None,
    pos: str = "V",
    version: int = 1,
    sid: str = "s1",
    labels: list[str] | None = None,
    updated: datetime = NOW,
) -> Page:
    return Page(
        id=pid,
        space_id=sid,
        parent_id=parent,
        title=f"T {pid}",
        position=pos,
        version=version,
        labels=labels or [],
        created_at=NOW,
        created_by="user:u1",
        updated_at=updated,
        updated_by="user:u1",
    )


def ver(pid: str, n: int) -> PageVersion:
    return PageVersion(
        page_id=pid, version=n, title=f"T {pid}", author="user:u1", created_at=NOW, blob_ref=f"r{n}"
    )


def test_spaces(store: Any) -> None:
    store.create_space(space())
    with pytest.raises(AlreadyExistsError):
        store.create_space(space("2", "ENG"))
    s = store.get_space_by_key("ENG")
    assert s and s.id == "s1" and store.get_space("s1") == s
    s.name = "Renamed"
    s.archived = True
    store.update_space(s)
    assert store.get_space("s1").name == "Renamed" and store.get_space("s1").archived
    store.create_space(space("2", "OPS"))
    assert {x.key for x in store.list_spaces()} == {"ENG", "OPS"}
    assert store.get_space("nope") is None and store.get_space_by_key("NOPE") is None


def test_members_and_users(store: Any) -> None:
    store.put_member(Member(space_id="s1", user_id="u1", role=Role.VIEWER))
    store.put_member(Member(space_id="s1", user_id="u1", role=Role.ADMIN))
    store.put_member(Member(space_id="s2", user_id="u1", role=Role.EDITOR))
    assert store.get_member("s1", "u1").role is Role.ADMIN
    assert {m.space_id for m in store.list_memberships("u1")} == {"s1", "s2"}
    assert [m.user_id for m in store.list_members("s1")] == ["u1"]
    store.remove_member("s1", "u1")
    assert store.get_member("s1", "u1") is None
    user = User(id="u1", email="a@example.com", name="A", created_at=NOW)
    store.put_user(user)
    assert store.get_user_by_email("a@example.com") == user
    assert store.list_users() == [user]


def test_pages_versions_and_conflicts(store: Any) -> None:
    store.create_page(page("p1"), ver("p1", 1))
    with pytest.raises(AlreadyExistsError):
        store.create_page(page("p1"), ver("p1", 1))
    p2 = page("p1", version=2).model_copy(update={"title": "New", "parent_id": "ignored"})
    store.commit_version(p2, ver("p1", 2), expected_version=1)
    stored = store.get_page("p1")
    assert stored.version == 2 and stored.title == "New" and stored.parent_id is None
    with pytest.raises(ConflictError):
        store.commit_version(page("p1", version=3), ver("p1", 3), expected_version=1)
    assert [v.version for v in store.list_versions("p1")] == [2, 1]
    assert store.get_version("p1", 2).blob_ref == "r2" and store.get_version("p1", 9) is None
    moved = stored.model_copy(
        update={"parent_id": "p0", "position": "a", "labels": ["x"], "title": "ignored"}
    )
    store.update_page_meta(moved)
    after = store.get_page("p1")
    assert (after.parent_id, after.position, after.labels, after.title) == ("p0", "a", ["x"], "New")


def test_children_recent_labels_delete(store: Any) -> None:
    store.create_page(page("a", pos="b", labels=["ops"]), ver("a", 1))
    store.create_page(page("b", pos="a", updated=NOW + timedelta(hours=1)), ver("b", 1))
    store.create_page(page("c", parent="a", pos="V", labels=["ops", "db"]), ver("c", 1))
    store.create_page(page("z", sid="s2", labels=["ops"]), ver("z", 1))
    assert [p.id for p in store.list_children("s1", None)] == ["b", "a"]
    assert [p.id for p in store.list_children("s1", "a")] == ["c"]
    assert {p.id for p in store.list_pages("s1")} == {"a", "b", "c"}
    assert next(p.id for p in store.list_recent(["s1"], None, 2)) == "b"
    assert [p.id for p in store.list_recent(["s1"], NOW + timedelta(minutes=30), 10)] == ["b"]
    assert {p.id for p in store.list_by_label("ops", ["s1"])} == {"a", "c"}
    assert store.list_recent([], None, 5) == []
    store.set_links("c", ["a", "b"])
    store.put_draft(
        Draft(page_id="c", owner="user:u1", title="t", markdown="m", base_version=1, updated_at=NOW)
    )
    store.delete_page("c")
    assert store.get_page("c") is None and store.list_versions("c") == []
    assert store.list_backlinks("a") == [] and store.list_drafts("c") == []


def test_drafts_comments_attachments_templates(store: Any) -> None:
    d = Draft(
        page_id="p", owner="agent:bot", title="t", markdown="m", base_version=1, updated_at=NOW
    )
    store.put_draft(d)
    assert store.get_draft("p", "agent:bot") == d and store.list_drafts("p") == [d]
    store.delete_draft("p", "agent:bot")
    assert store.get_draft("p", "agent:bot") is None
    c1 = Comment(id="c1", page_id="p", author="user:u1", text="one", created_at=NOW, updated_at=NOW)
    c2 = c1.model_copy(update={"id": "c2", "text": "two", "created_at": NOW + timedelta(seconds=1)})
    store.put_comment(c2)
    store.put_comment(c1)
    assert [c.id for c in store.list_comments("p")] == ["c1", "c2"]
    c1.resolved = True
    store.put_comment(c1)
    assert store.get_comment("p", "c1").resolved
    store.delete_comment("p", "c1")
    assert store.get_comment("p", "c1") is None
    a = Attachment(
        page_id="p",
        name="x.png",
        size=3,
        content_type="image/png",
        blob_ref="r",
        created_at=NOW,
        created_by="u",
    )
    store.put_attachment(a)
    assert store.get_attachment("p", "x.png") == a and store.list_attachments("p") == [a]
    store.delete_attachment("p", "x.png")
    assert store.list_attachments("p") == []
    t = Template(space_id="s1", name="ADR", markdown="#", created_at=NOW)
    store.put_template(t)
    assert store.list_templates("s1") == [t]
    store.delete_template("s1", "ADR")
    assert store.list_templates("s1") == []


def test_locks(store: Any) -> None:
    mine = Lock(page_id="p", user_id="u1", user_name="A", expires_at=NOW + timedelta(seconds=60))
    theirs = Lock(page_id="p", user_id="u2", user_name="B", expires_at=NOW + timedelta(seconds=60))
    assert store.acquire_lock(mine, NOW).user_id == "u1"
    assert store.acquire_lock(theirs, NOW).user_id == "u1"
    assert store.get_lock("p", NOW).user_id == "u1"
    later = NOW + timedelta(seconds=61)
    assert store.get_lock("p", later) is None
    assert (
        store.acquire_lock(
            theirs.model_copy(update={"expires_at": later + timedelta(seconds=60)}), later
        ).user_id
        == "u2"
    )
    store.release_lock("p", "u1")  # not the holder: no effect
    assert store.get_lock("p", later).user_id == "u2"
    store.release_lock("p", "u2")
    assert store.get_lock("p", later) is None


def test_tokens_and_counters(store: Any) -> None:
    t = Token(
        token_hash="h1",
        user_id="u1",
        name="ci",
        scopes=frozenset({Scope.READ}),
        spaces=frozenset({"s1"}),
        created_at=NOW,
    )
    store.put_token(t)
    assert store.get_token("h1") == t and store.list_tokens("u1") == [t]
    store.delete_token("u1", "h1")
    assert store.get_token("h1") is None
    assert [store.incr_counter("k", ttl_seconds=60) for _ in range(3)] == [1, 2, 3]
    assert store.incr_counter("other", ttl_seconds=60) == 1
