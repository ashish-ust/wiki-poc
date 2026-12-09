"""Shared fixtures: a fully wired local runtime on a temp directory with fast fakes."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.config import Settings
from app.core.models import Principal, PrincipalKind, Scope
from app.core.services import Services
from app.wiring import Runtime, build_local


class FakeClock:
    def __init__(self, start: datetime | None = None) -> None:
        self.current = start or datetime(2026, 1, 1, 12, 0, tzinfo=UTC)

    def now(self) -> datetime:
        return self.current

    def advance(self, **kwargs: float) -> None:
        self.current += timedelta(**kwargs)


def make_settings(tmp_path: Path, **overrides: object) -> Settings:
    values: dict[str, object] = {
        "runtime": "local",
        "data_dir": tmp_path,
        "embedder": "hash",
        "default_model": "extractive",
        "use_system_certs": False,
        "run_indexer": False,
        "log_json": False,
        "rate_limit_per_minute": 0,
        "admin_emails": "admin@example.com",
        "mcp_allowed_hosts": "testserver",
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def runtime(tmp_path: Path, clock: FakeClock) -> Iterator[Runtime]:
    rt = build_local(make_settings(tmp_path), inline_queue=True)
    rt.services.deps.clock = clock
    for name in vars(rt.services):
        service = getattr(rt.services, name)
        if hasattr(service, "clock"):
            service.clock = clock
    yield rt


@pytest.fixture
def services(runtime: Runtime) -> Services:
    return runtime.services


def make_user(services: Services, email: str, *, admin: bool = False) -> Principal:
    user = services.users.create(email, email.split("@")[0].title(), is_admin=admin)
    return Principal(user_id=user.id, is_admin=user.is_admin, display_name=user.name)


def as_agent(principal: Principal, *, write: bool = True, name: str = "bot") -> Principal:
    scopes = frozenset({Scope.READ, Scope.WRITE}) if write else frozenset({Scope.READ})
    return principal.model_copy(
        update={"kind": PrincipalKind.AGENT, "scopes": scopes, "token_name": name}
    )


@pytest.fixture
def alice(services: Services) -> Principal:
    return make_user(services, "alice@example.com")


@pytest.fixture
def bob(services: Services) -> Principal:
    return make_user(services, "bob@example.com")


@pytest.fixture
def admin(services: Services) -> Principal:
    return make_user(services, "admin@example.com", admin=True)
