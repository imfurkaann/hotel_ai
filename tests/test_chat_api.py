"""The chat endpoint tells the frontend whether the reply is a real answer."""

from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

import backend.api.routes.chat as chat_route
from backend.models.database import get_db


def _client(monkeypatch, result):
    async def process_message(**kwargs):
        return result

    monkeypatch.setattr(chat_route.chat_service, "process_message", process_message)
    app = FastAPI()
    app.include_router(chat_route.router, prefix="/api/chat")
    app.dependency_overrides[get_db] = lambda: None
    return TestClient(app)


def _result(**extra):
    return {"session_id": str(uuid4()), "message_id": None, "content": "x",
            "tokens_used": 0, "cost_usd": 0.0, "latency_ms": 1, **extra}


def test_fallback_reply_is_flagged_as_error(monkeypatch):
    body = _client(monkeypatch, _result(error=True)).post(
        "/api/chat/", json={"message": "hi"}).json()
    assert body["error"] is True


def test_normal_reply_is_not_an_error(monkeypatch):
    body = _client(monkeypatch, _result()).post(
        "/api/chat/", json={"message": "hi"}).json()
    assert body["error"] is False
