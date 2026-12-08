from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import RATE_BUCKETS, app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("APP_SECRET_KEY", "test-only-signing-key-for-cehpoint-tests-123456")
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "test-helpdesk.sqlite3"))
    monkeypatch.setenv("DEMO_ADMIN_USERNAME", "admin")
    monkeypatch.setenv("DEMO_ADMIN_PASSWORD", "test-admin-password-123")
    monkeypatch.setenv("DEMO_AGENT_USERNAME", "agent")
    monkeypatch.setenv("DEMO_AGENT_PASSWORD", "test-agent-password-123")
    monkeypatch.setenv("COOKIE_SECURE", "false")
    RATE_BUCKETS.clear()
    with TestClient(app) as test_client:
        yield test_client


def sign_in(client, username="agent", password="test-agent-password-123"):
    response = client.post("/login", data={"username": username, "password": password}, follow_redirects=False)
    assert response.status_code == 303
    return response

