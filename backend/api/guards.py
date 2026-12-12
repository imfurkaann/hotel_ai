"""Access and abuse limits for the public API."""
from __future__ import annotations

import secrets
import time
from collections import deque
from typing import Deque, Dict, Optional

from fastapi import Header, HTTPException
from fastapi.responses import JSONResponse

from backend.config import settings


def require_admin(x_admin_key: Optional[str] = Header(default=None)) -> None:
    """Conversations are private: without the configured key they do not exist."""
    key = settings.ADMIN_API_KEY
    if not key or not secrets.compare_digest((x_admin_key or "").encode(), key.encode()):
        raise HTTPException(status_code=404, detail="Not found")


class RateLimit:
    """At most `per_minute` POSTs to /api per client address (each one costs money)."""

    def __init__(self, app, per_minute: int):
        self.app = app
        self.per_minute = per_minute
        self._seen: Dict[str, Deque[float]] = {}

    async def __call__(self, scope, receive, send):
        limited = (scope["type"] == "http" and scope["method"] == "POST"
                   and scope["path"].startswith("/api/") and self.per_minute > 0)
        if limited and not self._allow(self._address(scope)):
            response = JSONResponse({"detail": "Too many requests"}, status_code=429,
                                    headers={"Retry-After": "60"})
            return await response(scope, receive, send)
        await self.app(scope, receive, send)

    @staticmethod
    def _address(scope) -> str:
        # Behind a proxy the last X-Forwarded-For entry is the one the proxy saw.
        forwarded = dict(scope["headers"]).get(b"x-forwarded-for", b"").decode("latin-1")
        if forwarded:
            return forwarded.rsplit(",", 1)[-1].strip()
        return (scope.get("client") or ("unknown",))[0]

    def _allow(self, address: str) -> bool:
        # shortcut: counted per process; move to Redis when more than one instance runs
        now = time.monotonic()
        if len(self._seen) > 10_000:
            self._seen.clear()
        stamps = self._seen.setdefault(address, deque())
        while stamps and now - stamps[0] > 60:
            stamps.popleft()
        if len(stamps) >= self.per_minute:
            return False
        stamps.append(now)
        return True
