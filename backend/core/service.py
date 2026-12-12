"""Sessions, history and storage around the assistant; the API talks to this."""
from __future__ import annotations

import hashlib
import json
import re
import time
from datetime import datetime
from typing import Any, AsyncIterator, Callable, Dict, Optional
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.config import logger, settings
from backend.core.assistant import Assistant, AssistantReply, Status
from backend.core.knowledge import KnowledgeBase
from backend.core.weather import Weather
from backend.core.web_search import WebSearch
from backend.models.redis_client import redis_client
from backend.models.database import AsyncSessionLocal
from backend.services.openai_service import openai_manager
from backend.services.session_service import SessionService
from backend.utils.temporal_context import hotel_now

_ERRORS = {
    "tr": "Şu anda yanıt veremiyorum. Lütfen biraz sonra tekrar deneyin veya resepsiyona başvurun.",
    "en": "I cannot answer right now. Please try again shortly or contact reception.",
    "ru": "Сейчас я не могу ответить. Попробуйте чуть позже или обратитесь на ресепшен.",
    "ar": "لا يمكنني الرد الآن. يرجى المحاولة بعد قليل أو التواصل مع الاستقبال.",
}


_STATUSES = {
    "reservation": {"tr": "Rezervasyonunuz kontrol ediliyor…", "en": "Checking your reservation…",
                    "ru": "Проверяю вашу бронь…", "ar": "جارٍ التحقق من حجزك…"},
    "web": {"tr": "İnternette aranıyor…", "en": "Searching the web…",
            "ru": "Ищу в интернете…", "ar": "جارٍ البحث على الإنترنت…"},
    "thinking": {"tr": "Daha ayrıntılı düşünülüyor…", "en": "Thinking it through…",
                 "ru": "Обдумываю подробнее…", "ar": "أفكر بتفصيل أكثر…"},
}


def _language(message: str) -> str:
    """Rough script check for the fixed texts, which must not cost a model call."""
    if re.search(r"[Ѐ-ӿ]", message):
        return "ru"
    if re.search(r"[؀-ۿ]", message):
        return "ar"
    if re.search(r"[çğışİ]|\b(var|mı|mi|ne|saat|nerede)\b", message):
        return "tr"
    return "en"


def error_message(message: str) -> str:
    """Fallback text chosen without a model call, for when the model is down."""
    return _ERRORS[_language(message)]


async def find_reservation(code: str, surname: str) -> Optional[Dict[str, Any]]:
    """The only live lookup: needs both values and returns no contact details."""
    if not code or not surname:
        return None
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            text(
                "SELECT reservation_code, guest_name, surname, room_number, room_type, "
                "board_type, status, check_in, check_out, adults, children, floor, view, "
                "bed_type FROM reservations "
                "WHERE lower(reservation_code) = lower(:code) AND lower(surname) = lower(:surname)"
            ),
            {"code": code, "surname": surname},
        )
        row = result.first()
    return dict(row._mapping) if row else None


def build_assistant(model: Optional[str] = None) -> Assistant:
    return Assistant(
        openai_manager.client,
        model=model or settings.ASSISTANT_MODEL,
        knowledge=KnowledgeBase(AsyncSessionLocal, ttl_seconds=settings.CACHE_TTL_SECONDS),
        find_reservation=find_reservation,
        reasoning_effort=settings.OPENAI_REASONING_EFFORT,
        weather=Weather(settings.WEATHER_CONTACT, settings.HOTEL_LATITUDE,
                        settings.HOTEL_LONGITUDE),
        web_search=WebSearch(
            openai_manager.client, settings.ASSISTANT_MODEL, city=settings.HOTEL_CITY,
            domains=[d.strip() for d in settings.WEB_SEARCH_DOMAINS.split(",") if d.strip()],
            daily_limit=settings.WEB_SEARCH_DAILY_LIMIT, cache=redis_client,
        ) if settings.WEB_SEARCH_ENABLED else None,
        # An explicit model (evals) is measured on its own, without handing over.
        complex_model="" if model else settings.COMPLEX_MODEL,
    )


async def _replay(reply: AssistantReply):
    yield reply.answer
    yield reply


class ChatService:
    def __init__(
        self, assistant: Optional[Assistant] = None,
        clock: Callable[[], datetime] = hotel_now,
        cache: Any = None,
    ):
        self.assistant = assistant or build_assistant()
        self.clock = clock
        # Answers to frequent first questions; None (evals, tests) disables it.
        self.cache = cache

    async def _cache_key(self, message: str, history: list, image_url: Optional[str]) -> str:
        """Key for a standalone question, or "" when the answer may not be reused."""
        if self.cache is None or history or image_url:
            return ""
        now = self.clock()
        knowledge, _ = await self.assistant.knowledge(now)
        # Changed hotel data or a new day gives a new key.
        parts = [self.assistant.model, knowledge, now.date().isoformat(),
                 " ".join(message.casefold().split())]
        return "answer:" + hashlib.sha256("\n".join(parts).encode()).hexdigest()

    async def _cached(self, key: str) -> Optional[AssistantReply]:
        hit = await self.cache.get(key) if key else None
        return AssistantReply(**hit) if hit else None

    async def _remember(self, key: str, reply: AssistantReply) -> None:
        if (key and reply.cacheable and not reply.needs_clarification
                and not reply.used_reservation and not reply.used_web):
            await self.cache.set(
                key, {"answer": reply.answer, "intent": reply.intent}, ttl=3600)

    async def warm_up(self) -> None:
        """Load the hotel data before the first guest message."""
        await self.assistant.knowledge(self.clock())

    async def _begin(
        self, db: AsyncSession, session_id: Optional[UUID], message: str, channel: str,
        has_image: bool, image_url: Optional[str], image_base64: Optional[str],
    ):
        if image_base64 and not image_url:
            image_url = (
                image_base64 if image_base64.startswith("data:")
                else f"data:image/jpeg;base64,{image_base64}"
            )
        if not message.strip():
            if not (has_image and image_url):
                raise ValueError("Message cannot be empty")
            message = "(The guest sent a photo without text.)"

        # One read before the model call; all writes wait until after the answer.
        history = await SessionService.get_context_messages(db, session_id) if session_id else []
        if not history and not (session_id and await SessionService.session_exists(db, session_id)):
            session_id = (await SessionService.create_session(db=db, channel=channel)).id
        return session_id, message, history, image_url

    @staticmethod
    async def _store_question(db: AsyncSession, session_id: UUID, message: str) -> None:
        await SessionService.add_message(db=db, session_id=session_id, role="user", content=message)

    async def _store(
        self, db: AsyncSession, session_id: UUID, message: str,
        reply: AssistantReply, started: float
    ) -> Dict[str, Any]:
        latency_ms = int((time.time() - started) * 1000)
        await self._store_question(db, session_id, message)
        tokens = reply.input_tokens + reply.output_tokens
        stored = await SessionService.add_message(
            db=db, session_id=session_id, role="assistant", content=reply.answer,
            tokens_used=tokens, model_used=reply.model or getattr(self.assistant, "model", None),
            latency_ms=latency_ms, cost_usd=reply.cost_usd,
            metadata={
                "intent": reply.intent,
                "llm_calls": reply.llm_calls,
                "cached_tokens": reply.cached_tokens,
            },
        )
        logger.info(
            f"Answered: intent={reply.intent} calls={reply.llm_calls} tokens={tokens} "
            f"cached={reply.cached_tokens} cost=${reply.cost_usd:.6f} latency={latency_ms}ms"
        )
        return {
            "session_id": str(session_id),
            "message_id": str(stored.id),
            "content": reply.answer,
            "tokens_used": tokens,
            "cost_usd": round(reply.cost_usd, 6),
            "latency_ms": latency_ms,
            "intent": reply.intent,
            "needs_clarification": reply.needs_clarification,
            "missing_information": reply.missing_information,
            "suggestions": [],
            "router_info": {
                "intent": reply.intent,
                "route_to": ["knowledge", *(["reservation"] if reply.used_reservation else []),
                             *(["web"] if reply.used_web else [])],
            },
        }

    async def process_message(
        self, db: AsyncSession, session_id: Optional[UUID], message: str,
        channel: str = "chat", has_image: bool = False,
        image_url: Optional[str] = None, image_base64: Optional[str] = None,
    ) -> Dict[str, Any]:
        started = time.time()
        session_id, message, history, image_url = await self._begin(
            db, session_id, message, channel, has_image, image_url, image_base64
        )
        try:
            key = await self._cache_key(message, history, image_url)
            reply = await self._cached(key)
            if reply is None:
                reply = await self.assistant.answer(
                    message, history, self.clock(), image_url=image_url,
                    session_id=str(session_id))
                await self._remember(key, reply)
        except Exception as error:
            logger.opt(exception=True).error("Assistant failed: {}", error)
            await self._store_question(db, session_id, message)
            return {
                "session_id": str(session_id), "message_id": None,
                "content": error_message(message), "tokens_used": 0, "cost_usd": 0.0,
                "latency_ms": int((time.time() - started) * 1000), "error": True,
            }
        return await self._store(db, session_id, message, reply, started)

    async def process_message_stream(
        self, db: AsyncSession, session_id: Optional[UUID], message: str,
        channel: str = "chat", has_image: bool = False,
        image_url: Optional[str] = None, image_base64: Optional[str] = None,
    ) -> AsyncIterator[str]:
        """NDJSON events: metadata, token..., then final (or error)."""
        def event(kind: str, **fields: Any) -> str:
            return json.dumps({"type": kind, **fields}, ensure_ascii=False) + "\n"

        started = time.time()
        try:
            session_id, message, history, image_url = await self._begin(
                db, session_id, message, channel, has_image, image_url, image_base64
            )
            yield event("metadata", session_id=str(session_id))
            key = await self._cache_key(message, history, image_url)
            cached = await self._cached(key)
            async for item in (_replay(cached) if cached else self.assistant.stream(
                message, history, self.clock(), image_url=image_url, session_id=str(session_id)
            )):
                if isinstance(item, str):
                    yield event("token", content=item)
                    continue
                if isinstance(item, Status):
                    yield event("status", code=item.code,
                                content=_STATUSES[item.code][_language(message)])
                    continue
                if not cached:
                    await self._remember(key, item)
                result = await self._store(db, session_id, message, item, started)
                result.pop("content")
                yield event("final", **result)
        except Exception as error:
            logger.opt(exception=True).error("Assistant stream failed: {}", error)
            yield event("error", content=error_message(message))
