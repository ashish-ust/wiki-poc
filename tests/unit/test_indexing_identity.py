"""Index job idempotency, JIT user provisioning, authentication and rate limiting."""

from __future__ import annotations

import dataclasses

import pytest

from app.core.errors import ForbiddenError, RateLimitedError, UnauthorizedError
from app.core.models import IndexJob, Principal, Scope
from app.core.services import Services
from app.ports import Credentials


def test_index_jobs_are_idempotent_per_version(services: Services, alice: Principal) -> None:
    services.spaces.create(alice, "ENG", "Eng")
    page = services.pages.create(alice, "ENG", "Doc", "alpha bravo").page
    assert page is not None
    index = services.deps.index
    assert index.indexed_version(page.id) == 1
    index.delete(page.id)  # simulate a lost index, then replay the same job
    services.indexing.handle(IndexJob(page_id=page.id, version=1))
    assert index.keyword("bravo", [page.space_id], 5)
    before = index.keyword("bravo", [page.space_id], 5)[0].chunk.id
    services.indexing.handle(IndexJob(page_id=page.id, version=1))  # no-op
    assert index.keyword("bravo", [page.space_id], 5)[0].chunk.id == before
    services.indexing.handle(IndexJob(op="delete", page_id=page.id))
    assert index.indexed_version(page.id) is None
    services.indexing.handle(
        IndexJob(page_id="missing", version=1)
    )  # unknown page: cleaned, no error


def test_reindex_all_requires_admin(services: Services, alice: Principal, admin: Principal) -> None:
    services.spaces.create(alice, "ENG", "Eng")
    with pytest.raises(ForbiddenError):
        services.indexing.reindex_all(alice)
    assert services.indexing.reindex_all(admin) == 1  # the home page


def test_ensure_user_provisions_and_promotes_admins(services: Services) -> None:
    user = services.users.ensure("sub-1", "New@Example.com", "")
    assert user.email == "new@example.com" and user.name == "new@example.com" and not user.is_admin
    again = services.users.ensure("sub-1", "new@example.com", "New")
    assert again.id == "sub-1"
    boss = services.users.ensure("sub-2", "admin@example.com", "Boss")
    assert boss.is_admin


def test_authenticator_pat_session_and_rate_limit(services: Services, alice: Principal) -> None:
    created = services.tokens.create(alice, "cli", [Scope.READ, Scope.WRITE])
    principal = services.auth.authenticate(Credentials(authorization=f"Bearer {created.secret}"))
    assert principal.token_name == "cli" and principal.actor == "agent:cli"
    with pytest.raises(UnauthorizedError):
        services.auth.authenticate(Credentials())
    services.auth.settings = dataclasses.replace(services.auth.settings, rate_limit_per_minute=2)
    creds = Credentials(authorization=f"Bearer {created.secret}")
    services.auth.authenticate(creds)
    services.auth.authenticate(creds)
    with pytest.raises(RateLimitedError):
        services.auth.authenticate(creds)
