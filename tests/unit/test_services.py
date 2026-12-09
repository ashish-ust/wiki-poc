"""Core services end to end on the local adapters (inline queue, hash embedder)."""

from __future__ import annotations

import dataclasses
import io
import zipfile

import pytest

from app.core.errors import (
    AlreadyExistsError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    PayloadTooLargeError,
    QuotaExceededError,
    ValidationError,
)
from app.core.models import Message, Principal, Role, Scope
from app.core.prompts import NOT_IN_DOCS
from app.core.services import Services
from tests.conftest import FakeClock, as_agent
from tests.unit.test_pure import MODEL


def _space(services: Services, owner: Principal, key: str = "ENG") -> str:
    services.spaces.create(owner, key, "Engineering", "Team docs")
    return key


def _page(services: Services, who: Principal, key: str, title: str, md: str, **kw: object) -> str:
    result = services.pages.create(who, key, title, md, **kw)  # type: ignore[arg-type]
    assert result.page is not None
    return result.page.id


# ---------------------------------------------------------------- spaces


def test_space_lifecycle_and_members(services: Services, alice: Principal, bob: Principal) -> None:
    space = services.spaces.create(alice, "eng", "Engineering")
    assert space.key == "ENG" and space.role is Role.ADMIN and space.home_page_id
    with pytest.raises(AlreadyExistsError):
        services.spaces.create(alice, "ENG", "Again")
    with pytest.raises(ValidationError):
        services.spaces.create(alice, "1bad", "Bad")
    assert services.spaces.list_spaces(bob) == []
    with pytest.raises(NotFoundError):
        services.spaces.get(bob, "ENG")
    services.spaces.set_member(alice, "ENG", "bob@example.com", Role.VIEWER)
    assert services.spaces.get(bob, "ENG").role is Role.VIEWER
    with pytest.raises(ForbiddenError):
        services.spaces.update(bob, "ENG", name="Hijack")
    with pytest.raises(ValidationError, match="at least one admin"):
        services.spaces.remove_member(alice, "ENG", alice.user_id)
    services.spaces.update(alice, "ENG", archived=True, name="Eng (old)")
    with pytest.raises(ForbiddenError, match="archived"):
        services.pages.create(alice, "ENG", "New", "x")
    assert services.spaces.update(alice, "ENG", archived=False).archived is False
    services.spaces.put_template(alice, "ENG", "ADR", "# ADR\n")
    assert [t.name for t in services.spaces.templates(bob, "ENG")] == ["ADR"]


# ---------------------------------------------------------------- pages


def test_create_update_conflict_and_modes(services: Services, alice: Principal) -> None:
    key = _space(services, alice)
    pid = _page(
        services, alice, key, "Runbook", "# Runbook\n\n## Deploy\n\nold\n\n## Other\n\nkeep\n"
    )
    page = services.pages.get(alice, pid)
    assert page.version == 1 and page.breadcrumbs[0].title == "Engineering"
    assert page.path == "ENG/Engineering/Runbook"
    services.pages.update(alice, pid, "new", 1, mode="section", section_heading="Deploy")
    updated = services.pages.get(alice, pid)
    assert updated.version == 2 and "new" in updated.markdown and "keep" in updated.markdown
    with pytest.raises(ConflictError) as err:
        services.pages.update(alice, pid, "stale", 1)
    assert err.value.details["current_version"] == 2
    assert err.value.details["your_markdown"] == "stale"
    services.pages.update(alice, pid, "appended", 2, mode="append")
    assert services.pages.get(alice, pid).markdown.rstrip().endswith("appended")
    with pytest.raises(AlreadyExistsError):
        services.pages.create(alice, key, "runbook", "dup")
    assert services.pages.get_by_path(alice, "ENG/Runbook").id == pid


def test_tree_move_copy_delete(services: Services, alice: Principal) -> None:
    key = _space(services, alice)
    a = _page(services, alice, key, "A", "a")
    b = _page(services, alice, key, "B", "b")
    child = _page(services, alice, key, "Child", "c", parent_id=a)
    home = services.spaces.get(alice, key).home_page_id
    tree = services.pages.tree(alice, key, depth=3)
    assert [n.title for n in tree] == ["Engineering"]
    assert [n.title for n in tree[0].children or []] == ["A", "B"]
    services.pages.move(alice, b, parent_id=home, before_id=a)
    assert [n.title for n in services.pages.tree(alice, key, home)] == ["B", "A"]
    with pytest.raises(ValidationError):
        services.pages.move(alice, a, parent_id=child)
    with pytest.raises(ValidationError):
        services.pages.delete(alice, a)
    copied = services.pages.copy(alice, a)
    assert copied.page and copied.page.title == "Copy of A"
    services.pages.delete(alice, child)
    with pytest.raises(NotFoundError):
        services.pages.get(alice, child)


def test_versions_restore_and_drafts(
    services: Services, alice: Principal, clock: FakeClock
) -> None:
    key = _space(services, alice)
    pid = _page(services, alice, key, "Doc", "v1")
    services.pages.update(alice, pid, "v2", 1, message="second")
    assert [v.version for v in services.versions.history(alice, pid)] == [2, 1]
    assert services.versions.get(alice, pid, 1).markdown == "v1"
    restored = services.versions.restore(alice, pid, 1)
    assert restored.version == 3 and restored.markdown == "v1"
    assert services.versions.history(alice, pid)[0].restored_from == 1
    draft = services.drafts.save(alice, pid, "Doc", "draft text", 3)
    assert services.drafts.get(alice, pid) == draft
    published = services.drafts.publish(alice, pid, "from draft")
    assert published.version == 4 and published.markdown == "draft text"
    assert services.drafts.get(alice, pid) is None


def test_locks_expire(
    services: Services, alice: Principal, bob: Principal, clock: FakeClock
) -> None:
    key = _space(services, alice)
    services.spaces.set_member(alice, key, "bob@example.com", Role.EDITOR)
    pid = _page(services, alice, key, "Doc", "x")
    assert services.locks.heartbeat(alice, pid).held_by_me
    held = services.locks.heartbeat(bob, pid)
    assert not held.held_by_me and held.holder_id == alice.user_id
    clock.advance(seconds=61)
    assert services.locks.heartbeat(bob, pid).held_by_me


def test_agent_review_mode(services: Services, alice: Principal) -> None:
    key = _space(services, alice)
    pid = _page(services, alice, key, "Doc", "human")
    services.spaces.update(alice, key, agent_edits_require_review=True)
    agent = as_agent(alice, name="ci-bot")
    result = services.pages.update(agent, pid, "agent text", 1)
    assert (
        result.status == "pending_review" and result.draft and result.draft.owner == "agent:ci-bot"
    )
    assert services.pages.get(alice, pid).markdown == "human"
    drafts = services.drafts.list_drafts(alice, pid)
    assert [d.owner for d in drafts] == ["agent:ci-bot"]
    approved = services.drafts.publish(alice, pid, owner="agent:ci-bot")
    assert approved.markdown == "agent text"
    created = services.pages.create(agent, key, "Agent page", "body")
    assert created.status == "pending_review"


def test_read_only_token_cannot_write(services: Services, alice: Principal) -> None:
    key = _space(services, alice)
    pid = _page(services, alice, key, "Doc", "x")
    reader = as_agent(alice, write=False)
    assert services.pages.get(reader, pid).can_edit is False
    with pytest.raises(ForbiddenError):
        services.pages.update(reader, pid, "y", 1)


# ---------------------------------------------------------------- attachments, comments, links


def test_attachments_and_diagrams(services: Services, alice: Principal) -> None:
    key = _space(services, alice)
    pid = _page(services, alice, key, "Arch", "::drawio[arch.drawio]\n")
    services.attachments.upload(
        alice, pid, "arch.drawio", f"<mxfile><diagram name='P'>{MODEL}</diagram></mxfile>".encode()
    )
    diagram = services.attachments.get_diagram(alice, pid, "arch.drawio")
    assert "API → Queue (jobs)" in diagram.text and diagram.version == 1
    services.attachments.put_diagram(alice, pid, "arch.drawio", MODEL, svg="<svg/>")
    names = [a.name for a in services.attachments.list_attachments(alice, pid)]
    assert names == ["arch.drawio"]  # the snapshot is hidden
    assert services.attachments.get_diagram(alice, pid, "arch.drawio").version == 2
    with pytest.raises(ValidationError):
        services.attachments.upload(alice, pid, "bad.drawio", b"<nope/>")
    with pytest.raises(ValidationError):
        services.attachments.upload(alice, pid, "a<b>.txt", b"x")
    big = b"x" * (services.deps.settings.max_attachment_bytes + 1)
    with pytest.raises(PayloadTooLargeError):
        services.attachments.upload(alice, pid, "big.bin", big)
    dl = services.attachments.download(alice, pid, "arch.drawio")
    assert dl.data and dl.redirect_url is None and not dl.inline
    hits = services.search.search(alice, "queue jobs", mode="keyword")
    assert any(h.title == "Arch" for h in hits)


def test_comments_and_backlinks(services: Services, alice: Principal, bob: Principal) -> None:
    key = _space(services, alice)
    services.spaces.set_member(alice, key, "bob@example.com", Role.VIEWER)
    target = _page(services, alice, key, "Target", "t")
    source = _page(services, alice, key, "Source", "see [[Target]]")
    assert [p.title for p in services.pages.backlinks(bob, target)] == ["Source"]
    comment = services.comments.add(bob, source, "nice", anchor_text="see")
    with pytest.raises(ForbiddenError):
        services.comments.delete(as_agent(bob, write=False), source, comment.id)
    assert services.comments.set_resolved(alice, source, comment.id, True).resolved
    services.comments.delete(bob, source, comment.id)
    assert services.comments.list_comments(alice, source) == []


# ---------------------------------------------------------------- search and ask


def test_search_is_filtered_by_space(services: Services, alice: Principal, bob: Principal) -> None:
    _space(services, alice, "SECRET")
    _page(services, alice, "SECRET", "Keys", "the launch code is swordfish")
    _space(services, bob, "PUB")
    _page(services, bob, "PUB", "Hello", "public swordfish facts", labels=["fish"])
    for mode in ("keyword", "semantic", "hybrid"):
        titles = {h.title for h in services.search.search(bob, "swordfish", mode=mode)}  # type: ignore[arg-type]
        assert "Keys" not in titles, mode
    keyword = services.search.search(bob, "swordfish", mode="keyword")
    assert keyword[0].title == "Hello" and "«swordfish»" in keyword[0].snippet
    assert services.search.search(bob, "swordfish", label="nolabel") == []
    assert services.search.search(bob, "swordfish", label="fish")[0].title == "Hello"
    answer = services.ask.ask(bob, "what is the launch code?")
    assert all(c.title != "Keys" for c in answer.citations)


def test_ask_cites_and_enforces_quota(services: Services, alice: Principal) -> None:
    key = _space(services, alice)
    _page(
        services,
        alice,
        key,
        "Deploy guide",
        "# Deploy\n\nRun make deploy ENV=dev to deploy the stack.\n",
    )
    result = services.ask.ask(alice, "how do I deploy the stack?", model="extractive")
    assert result.covered and result.citations and result.citations[0].title == "Deploy guide"
    assert result.citations[0].url.startswith("/pages/")
    follow = services.ask.ask(
        alice, "and for prod?", history=[Message(role="user", content="how do I deploy the stack?")]
    )
    assert follow.citations
    empty = services.ask.ask(alice, "zzzz qqqq")
    assert empty.answer == NOT_IN_DOCS or empty.citations
    with pytest.raises(ValidationError):
        services.ask.ask(alice, "x", model="gpt-unknown")
    services.ask.settings = dataclasses.replace(services.ask.settings, daily_question_quota=4)
    services.ask.ask(alice, "deploy?")
    with pytest.raises(QuotaExceededError):
        services.ask.ask(alice, "deploy again?")


# ---------------------------------------------------------------- tokens and export/import


def test_tokens_verify_scope_and_expiry(
    services: Services, alice: Principal, clock: FakeClock
) -> None:
    key = _space(services, alice)
    created = services.tokens.create(alice, "ci", [Scope.READ], space_keys=[key], expires_in_days=1)
    assert created.secret.startswith("wiki_pat_") and created.space_keys == [key]
    principal = services.tokens.verify(created.secret)
    assert (
        principal
        and principal.kind.value == "agent"
        and principal.scopes == frozenset({Scope.READ})
    )
    assert services.tokens.verify("wiki_pat_wrong") is None
    with pytest.raises(ForbiddenError):
        services.tokens.create(principal, "nested", [Scope.READ])
    clock.advance(days=2)
    assert services.tokens.verify(created.secret) is None
    services.tokens.revoke(alice, created.id)
    assert services.tokens.list_tokens(alice) == []


def test_export_import_round_trip(services: Services, alice: Principal) -> None:
    key = _space(services, alice)
    parent = _page(services, alice, key, "Parent", "# Parent\n\nP")
    _page(services, alice, key, "Child", "# Child\n\nC", parent_id=parent)
    data = services.portability.export_space(alice, key)
    names = zipfile.ZipFile(io.BytesIO(data)).namelist()
    assert "ENG/Engineering/Parent/Child/index.md" in names
    services.spaces.create(alice, "COPY", "Copy")
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        files = {
            n.removeprefix("ENG/Engineering/"): zf.read(n)
            for n in zf.namelist()
            if n.endswith(".md")
        }
    files = {k: v for k, v in files.items() if k != "index.md"}
    report = services.portability.import_markdown(alice, "COPY", files)
    assert report.created == 2, report.skipped
    tree = services.pages.tree(alice, "COPY", depth=4)
    assert [n.title for n in tree[0].children or []] == ["Parent"]
    assert services.labels.labels(alice) == []
