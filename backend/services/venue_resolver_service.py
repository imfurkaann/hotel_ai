"""Resolve guest-supplied dining venue names against the live hotel database."""

from __future__ import annotations

from dataclasses import dataclass
import re
import time
import unicodedata
from typing import Iterable, Optional

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.config import logger


@dataclass(frozen=True)
class VenueMatch:
    id: str
    name: str
    kind: str

    def as_dict(self) -> dict[str, str]:
        return {"id": self.id, "name": self.name, "kind": self.kind}


class VenueResolverService:
    """Small TTL-cached catalog used before clarification and routing."""

    CACHE_TTL_SECONDS = 300
    _GENERIC_TOKENS = {
        "a", "la", "carte", "alacarte", "restaurant", "restoran", "menu",
        "bar", "pub", "the", "corner",
    }

    def __init__(self) -> None:
        self._catalog: list[VenueMatch] = []
        self._loaded_at = 0.0

    @staticmethod
    def normalize(value: str) -> str:
        value = unicodedata.normalize("NFKD", (value or "").casefold())
        value = "".join(ch for ch in value if not unicodedata.combining(ch)).replace("\u0131", "i")
        # Meal aliases preserve the requested scope while venue records still
        # come entirely from the live restaurant catalog.
        value = re.sub(r"\bkahvalti(?:si|da|de)?\b", " breakfast ", value)
        value = re.sub(r"\bogle(?:\s+yemegi|n|de|si)?\b", " lunch ", value)
        value = re.sub(r"\baksam(?:\s+yemegi|da|ki)?\b", " dinner ", value)
        value = re.sub(r"\ba\s*[- ]?\s*la\s*[- ]?\s*carte\b", " alacarte ", value)
        value = re.sub(r"\b(?:ala\s*carte|alacart(?:e)?|alakart)\b", " alacarte ", value)
        # Compact venue spellings such as "dbar" must resolve to the same live
        # catalog entry as "D Bar". The actual venue still comes from the DB.
        value = re.sub(r"\b([a-z0-9]+?)bar\b", r"\1 bar", value)
        # Turkish case suffixes are frequently attached to the venue type:
        # "D barda", "D Bar'da" and the common typo "dbarda" must all retain
        # the canonical "d bar" tokens used by the live venue catalog.
        value = re.sub(
            r"\b([a-z0-9]+?)\s*bar(?:['’]?\s*(?:daki|deki|taki|teki|da|de|dan|den))\b",
            r"\1 bar",
            value,
        )
        value = re.sub(
            r"\bbar(?:['’]?\s*(?:daki|deki|taki|teki|da|de|dan|den))\b",
            "bar",
            value,
        )
        value = re.sub(r"[^a-z0-9]+", " ", value)
        return re.sub(r"\s+", " ", value).strip()

    @classmethod
    def _aliases(cls, venue: VenueMatch) -> set[str]:
        aliases = {cls.normalize(venue.name), cls.normalize(venue.id)}
        for source in tuple(aliases):
            distinctive = [
                token for token in source.split()
                if token not in cls._GENERIC_TOKENS and len(token) >= 3
            ]
            aliases.update(distinctive)
            if distinctive:
                aliases.add(" ".join(distinctive))
        return {alias for alias in aliases if alias}

    @classmethod
    def resolve_from_catalog(
        cls, message: str, catalog: Iterable[VenueMatch]
    ) -> Optional[VenueMatch]:
        normalized = cls.normalize(message)
        if not normalized:
            return None

        scored: list[tuple[int, int, VenueMatch]] = []
        padded = f" {normalized} "
        for venue in catalog:
            matching = [
                alias for alias in cls._aliases(venue)
                if f" {alias} " in padded
            ]
            if matching:
                best = max(matching, key=lambda alias: (len(alias.split()), len(alias)))
                scored.append((len(best.split()), len(best), venue))

        if not scored:
            return None
        scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
        if len(scored) > 1 and scored[0][:2] == scored[1][:2]:
            return None
        return scored[0][2]

    async def _load_catalog(self, db: AsyncSession) -> list[VenueMatch]:
        now = time.monotonic()
        if self._catalog and now - self._loaded_at < self.CACHE_TTL_SECONDS:
            return self._catalog

        result = await db.execute(text("""
            SELECT id::text AS id, name, 'restaurant' AS kind FROM restaurants
            UNION ALL
            SELECT id::text AS id, name, 'bar' AS kind FROM bars
        """))
        self._catalog = [VenueMatch(**dict(row)) for row in result.mappings().all()]
        self._loaded_at = now
        logger.info(f"Dining venue catalog loaded: {len(self._catalog)} venues")
        return self._catalog

    async def resolve(self, db: AsyncSession, message: str) -> Optional[VenueMatch]:
        normalized = self.normalize(message)
        dining_hints = (
            "menu", "restoran", "restaurant", "bar", "pub", "alacarte",
            "snack", "kahvalt", "breakfast", "lunch", "dinner", "yemek",
        )
        if not any(hint in normalized for hint in dining_hints):
            return None
        try:
            return self.resolve_from_catalog(message, await self._load_catalog(db))
        except Exception as exc:
            logger.warning(f"Venue catalog resolution failed; continuing normally: {exc}")
            return None
