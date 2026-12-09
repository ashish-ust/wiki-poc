"""REST API + MCP over HTTP against the local runtime."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.ports import PasswordAuth
from app.wiring import Runtime, build_local
from tests.conftest import make_settings

H = {"X-Requested-With": "wiki"}
PASSWORD = "correct horse battery"


@pytest.fixture
def rt(tmp_path: Path) -> Runtime:
    return build_local(make_settings(tmp_path), inline_queue=True)


@pytest.fixture
def client(rt: Runtime, tmp_path: Path) -> Iterator[TestClient]:
    app = create_app(make_settings(tmp_path), runtime=rt)
    with TestClient(app) as c:
        yield c


def add_user(rt: Runtime, email: str, *, admin: bool = False) -> None:
    user = rt.services.users.create(email, email.split("@")[0], is_admin=admin)
    assert isinstance(rt.auth, PasswordAuth)
    rt.auth.set_password(user.id, PASSWORD)


def login(client: TestClient, email: str) -> None:
    r = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200, r.text


def test_health_config_and_openapi(client: TestClient) -> None:
    assert client.get("/api/v1/health").json()["status"] == "ok"
    assert client.get("/api/v1/config").json()["auth"] == "local"
    spec = client.get("/api/v1/openapi.json").json()
    assert "/api/v1/pages/{page_id}" in spec["paths"]
    assert spec["paths"]["/api/v1/search"]["get"]["operationId"] == "search"


def test_auth_required_and_csrf(client: TestClient, rt: Runtime) -> None:
    assert client.get("/api/v1/spaces").status_code == 401
    add_user(rt, "a@example.com")
    assert (
        client.post(
            "/api/v1/auth/login", json={"email": "a@example.com", "password": "nope-nope-nope"}
        ).status_code
        == 401
    )
    login(client, "a@example.com")
    assert client.get("/api/v1/auth/me").json()["email"] == "a@example.com"
    r = client.post("/api/v1/spaces", json={"key": "ENG", "name": "Eng"})
    assert r.status_code == 403 and "X-Requested-With" in r.json()["error"]["message"]
    assert (
        client.post("/api/v1/spaces", json={"key": "ENG", "name": "Eng"}, headers=H).status_code
        == 201
    )
    client.post("/api/v1/auth/logout", headers=H)
    assert client.get("/api/v1/spaces").status_code == 401


def test_page_flow_conflict_attachments_search(client: TestClient, rt: Runtime) -> None:
    add_user(rt, "a@example.com")
    login(client, "a@example.com")
    client.post("/api/v1/spaces", json={"key": "ENG", "name": "Eng"}, headers=H)
    r = client.post(
        "/api/v1/pages",
        json={"space_key": "ENG", "title": "Guide", "markdown": "# Guide\n\nkubectl rollout"},
        headers=H,
    )
    assert r.status_code == 201
    page: dict[str, Any] = r.json()["page"]
    pid = page["id"]
    ok = client.put(
        f"/api/v1/pages/{pid}", json={"markdown": "v2 kubectl", "base_version": 1}, headers=H
    )
    assert ok.json()["page"]["version"] == 2
    conflict = client.put(
        f"/api/v1/pages/{pid}", json={"markdown": "stale", "base_version": 1}, headers=H
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["details"]["current_markdown"] == "v2 kubectl"
    up = client.post(
        f"/api/v1/pages/{pid}/attachments",
        files={"file": ("notes.txt", b"hello", "text/plain")},
        headers=H,
    )
    assert up.status_code == 201
    dl = client.get(f"/api/v1/pages/{pid}/attachments/notes.txt")
    assert dl.content == b"hello" and dl.headers["x-content-type-options"] == "nosniff"
    hits = client.get("/api/v1/search", params={"q": "kubectl", "mode": "keyword"}).json()
    assert hits[0]["page_id"] == pid
    ask = client.post(
        "/api/v1/ask", json={"question": "kubectl?", "model": "extractive"}, headers=H
    ).json()
    assert ask["citations"][0]["page_id"] == pid
    assert client.get(f"/api/v1/pages/{pid}/export").headers["content-type"] == "application/zip"
    assert client.get("/api/v1/pages/doesnotexist").status_code == 404


def test_tokens_and_mcp(client: TestClient, rt: Runtime) -> None:
    add_user(rt, "a@example.com")
    login(client, "a@example.com")
    client.post("/api/v1/spaces", json={"key": "ENG", "name": "Eng"}, headers=H)
    token = client.post(
        "/api/v1/tokens", json={"name": "agent", "scopes": ["read"]}, headers=H
    ).json()
    secret = token["secret"]
    client.cookies.clear()
    bearer = {"Authorization": f"Bearer {secret}"}
    assert client.get("/api/v1/spaces", headers=bearer).status_code == 200
    denied = client.post("/api/v1/pages", json={"space_key": "ENG", "title": "X"}, headers=bearer)
    assert denied.status_code == 403
    mcp_headers = {
        **bearer,
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }
    init = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "test", "version": "1"},
        },
    }
    r = client.post("/mcp", json=init, headers=mcp_headers)
    assert r.status_code == 200, r.text
    tools = client.post(
        "/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, headers=mcp_headers
    ).json()
    names = {t["name"] for t in tools["result"]["tools"]}
    assert {"search", "ask", "get_page", "create_page", "update_page", "put_diagram"} <= names
    call = {
        "jsonrpc": "2.0",
        "id": 3,
        "method": "tools/call",
        "params": {"name": "list_spaces", "arguments": {}},
    }
    result = client.post("/mcp", json=call, headers=mcp_headers).json()["result"]
    assert not result.get("isError") and "ENG" in str(result)
    write = {
        "jsonrpc": "2.0",
        "id": 4,
        "method": "tools/call",
        "params": {
            "name": "create_page",
            "arguments": {"space": "ENG", "title": "X", "markdown": "x"},
        },
    }
    denied_mcp = client.post("/mcp", json=write, headers=mcp_headers).json()["result"]
    assert denied_mcp["isError"] and "write" in str(denied_mcp)
    anon = client.post(
        "/mcp", json=call, headers={k: v for k, v in mcp_headers.items() if k != "Authorization"}
    )
    assert "authentication required" in anon.text
