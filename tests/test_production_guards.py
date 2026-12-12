"""What must hold before the API faces the internet."""

from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

import backend.api.routes.sessions as sessions_route
from backend.api.guards import RateLimit
from backend.config import settings
from backend.models.database import get_db


def _sessions_client():
    app = FastAPI()
    app.include_router(sessions_route.router, prefix="/api/sessions")
    app.dependency_overrides[get_db] = lambda: None
    return TestClient(app)


def test_reading_conversations_needs_the_admin_key(monkeypatch):
    client = _sessions_client()
    paths = ["/api/sessions/", f"/api/sessions/{uuid4()}", f"/api/sessions/{uuid4()}/messages"]

    monkeypatch.setattr(settings, "ADMIN_API_KEY", "")
    assert [client.get(path).status_code for path in paths] == [404, 404, 404]

    monkeypatch.setattr(settings, "ADMIN_API_KEY", "right")
    assert client.get(paths[0], headers={"X-Admin-Key": "wrong"}).status_code == 404
    assert client.delete(paths[1]).status_code == 404


def test_one_address_cannot_send_unlimited_messages():
    app = FastAPI()
    app.add_middleware(RateLimit, per_minute=2)

    @app.post("/api/chat/")
    def chat():
        return {}

    @app.get("/health")
    def health():
        return {}

    client = TestClient(app)
    codes = [client.post("/api/chat/").status_code for _ in range(3)]

    assert codes == [200, 200, 429]
    assert client.get("/health").status_code == 200
    # A forged first entry must not buy a fresh allowance.
    assert client.post("/api/chat/", headers={"X-Forwarded-For": "1.2.3.4, testclient"}
                       ).status_code == 429


def test_voice_is_not_exposed():
    from backend.api.main import app

    assert not [route.path for route in app.routes if "/voice" in route.path]
