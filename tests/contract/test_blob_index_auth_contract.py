"""BlobStore, Index and Auth port contracts."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from app.adapters.common.embedders import HashEmbedder
from app.core.errors import NotFoundError, ValidationError
from app.core.models import Chunk, User
from app.ports import Credentials, PasswordAuth
from tests.contract.factories import BLOBS, INDEXES, local_auth


@pytest.fixture(params=sorted(BLOBS))
def blobs(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[Any]:
    with BLOBS[request.param](tmp_path) as adapter:
        yield adapter


@pytest.fixture(params=sorted(INDEXES))
def index(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[Any]:
    with INDEXES[request.param](tmp_path) as adapter:
        yield adapter


# ---------------------------------------------------------------- BlobStore


def test_blob_versions(blobs: Any) -> None:
    key = "content/s1/p1/page.md"
    first = blobs.put(key, b"one", "text/markdown")
    second = blobs.put(key, b"two", "text/markdown")
    assert first.ref != second.ref
    assert blobs.get(key) == b"two"
    assert blobs.get(key, first.ref) == b"one"
    versions = blobs.list_versions(key)
    assert [v.ref for v in versions] == [second.ref, first.ref]
    head = blobs.head(key)
    assert head and head.size == 3 and head.content_type == "text/markdown"
    blobs.delete(key)
    assert blobs.head(key) is None
    with pytest.raises(NotFoundError):
        blobs.get(key)


def test_blob_missing_and_presign_shape(blobs: Any) -> None:
    with pytest.raises(NotFoundError):
        blobs.get("files/p/none.txt")
    assert blobs.head("files/p/none.txt") is None
    upload = blobs.presign_put("files/p/a.png", "image/png", 10)
    assert upload is None or (upload.url.startswith("http") and upload.method in {"PUT", "POST"})


def test_local_blob_keys_cannot_escape(tmp_path: Path) -> None:
    from app.adapters.local.fs_blobs import FsBlobStore

    store = FsBlobStore(tmp_path)
    for bad in ("../x", "files/../../x", "files//x", "files/a\\b"):
        with pytest.raises(ValidationError):
            store.put(bad, b"x")


# ---------------------------------------------------------------- Index

EMBED = HashEmbedder(dims=64)


def chunks(
    page_id: str, space: str, version: int, texts: list[str], labels: list[str] | None = None
) -> list[Chunk]:
    return [
        Chunk(
            id=f"{page_id}:{version}:{n}",
            page_id=page_id,
            space_id=space,
            version=version,
            n=n,
            title=f"Title {page_id}",
            path=f"S › {page_id}",
            anchor=f"a{n}",
            text=t,
            labels=labels or [],
        )
        for n, t in enumerate(texts)
    ]


def _upsert(
    index: Any,
    page_id: str,
    space: str,
    version: int,
    texts: list[str],
    labels: list[str] | None = None,
) -> None:
    cs = chunks(page_id, space, version, texts, labels)
    index.upsert(page_id, version, cs, EMBED.embed([c.text for c in cs]))


def test_index_keyword_semantic_filters(index: Any) -> None:
    _upsert(index, "p1", "s1", 1, ["deploy the stack with make deploy", "rollback steps"], ["ops"])
    _upsert(index, "p2", "s2", 1, ["secret deploy notes"])
    kw = index.keyword("deploy", ["s1"], 10)
    assert [h.chunk.page_id for h in kw] == ["p1"] and "«deploy»" in kw[0].snippet
    assert index.keyword("deploy", ["s1", "s2"], 10)[0].chunk.page_id in {"p1", "p2"}
    assert {h.chunk.page_id for h in index.keyword("deploy", ["s1", "s2"], 10)} == {"p1", "p2"}
    sem = index.semantic(EMBED.embed(["rollback steps"])[0], ["s1"], 5)
    assert sem[0].chunk.id == "p1:1:1" and sem[0].score > 0.9
    assert all(
        h.chunk.space_id == "s1"
        for h in index.semantic(EMBED.embed(["secret deploy"])[0], ["s1"], 5)
    )
    assert index.keyword("deploy", ["s1"], 10, label="ops")[0].chunk.labels == ["ops"]
    assert index.keyword("deploy", ["s1"], 10, label="none") == []
    assert (
        index.keyword("deploy", [], 10) == [] and index.semantic(EMBED.embed(["x"])[0], [], 3) == []
    )


def test_index_replace_delete_and_versions(index: Any) -> None:
    _upsert(index, "p1", "s1", 1, ["alpha"])
    assert index.indexed_version("p1") == 1
    _upsert(index, "p1", "s1", 2, ["beta"])
    assert index.indexed_version("p1") == 2
    assert index.keyword("alpha", ["s1"], 5) == []
    assert index.keyword("beta", ["s1"], 5)[0].chunk.version == 2
    index.delete("p1")
    assert index.indexed_version("p1") is None and index.keyword("beta", ["s1"], 5) == []


def test_index_query_syntax_is_inert(index: Any) -> None:
    _upsert(index, "p1", "s1", 1, ["normal text"])
    for nasty in ['"unbalanced', "NEAR(a b)", "a OR", "*", "col:text", "' OR 1=1 --"]:
        index.keyword(nasty, ["s1"], 5)  # must not raise


# ---------------------------------------------------------------- Auth (password adapters)


def test_local_auth_sessions(tmp_path: Path) -> None:
    from datetime import UTC, datetime

    with local_auth(tmp_path) as (auth, store):
        assert isinstance(auth, PasswordAuth)
        store.put_user(User(id="u1", email="a@example.com", name="A", created_at=datetime.now(UTC)))
        with pytest.raises(ValueError, match="at least 10"):
            auth.set_password("u1", "short")
        auth.set_password("u1", "correct horse battery")
        assert auth.login("a@example.com", "wrong password!") is None
        assert auth.login("nobody@example.com", "correct horse battery") is None
        secret = auth.login("A@example.com ", "correct horse battery")
        assert secret
        principal = auth.verify(Credentials(cookies={"wiki_session": secret}))
        assert principal and principal.user_id == "u1"
        assert auth.verify(Credentials(cookies={"wiki_session": "forged"})) is None
        auth.logout(secret)
        assert auth.verify(Credentials(cookies={"wiki_session": secret})) is None
