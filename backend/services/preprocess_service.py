"""
Preprocess service — query condensation + language detection in ONE LLM call.

Cost design:
- No conversation history  → ZERO LLM calls: heuristic language detection
  (LanguageDetector) and the message passes through unchanged.
- History exists           → a single configured small-model call rewrites the message
  into a standalone query (resolving references like "bunlardan bir tabak
  hazırla") AND detects the language, replacing the separate language
  detection LLM fallback.

The standalone query feeds the router, DB/doc agents and the semantic cache;
the original message still goes to the GRM for tone/intent.
"""
import json
import re
from typing import Dict, List

from backend.services.language_detector import LanguageDetector
from backend.services.openai_service import OpenAIManager
from backend.config import logger


class PreprocessService:
    """Condense follow-up messages into standalone queries and detect language."""

    def __init__(self, openai_manager: OpenAIManager):
        self.openai_manager = openai_manager
        self.language_detector = LanguageDetector(openai_manager)

    async def preprocess(
        self,
        message: str,
        context: List[Dict[str, str]],
    ) -> Dict[str, any]:
        """
        Returns:
            {
                "standalone_query": str,  # self-contained version of the message
                "language": str,          # ISO 639-1 code
                "tokens_used": int,
                "cost": float,
            }
        """
        # Fast path: first message of the session — nothing to condense,
        # heuristic language detection (LLM only as last-resort fallback).
        if not context:
            language = await self.language_detector.detect_language(message)
            return {
                "standalone_query": message,
                "language": language,
                "tokens_used": 0,
                "cost": 0.0,
            }

        try:
            return await self._condense_with_llm(message, context)
        except Exception as e:
            # Degrade gracefully: behave exactly like today's pipeline
            logger.error(f"Preprocess failed, falling back to raw message: {e}")
            language = await self.language_detector.detect_language(message)
            return {
                "standalone_query": message,
                "language": language,
                "tokens_used": 0,
                "cost": 0.0,
            }

    async def _condense_with_llm(
        self,
        message: str,
        context: List[Dict[str, str]],
    ) -> Dict[str, any]:
        """Single small LLM call: standalone query + language code as JSON."""
        history_lines = []
        for msg in context[-6:]:
            role = "Misafir" if msg["role"] == "user" else "Asistan"
            content = msg["content"]
            # Assistant answers can be long (menus etc.) — keep enough to
            # resolve references without paying for the full text.
            if msg["role"] == "assistant" and len(content) > 600:
                content = content[:600] + "…"
            history_lines.append(f"{role}: {content}")
        history_str = "\n".join(history_lines)

        system_prompt = """Otel asistanı için ön-işlemcisin. İki görevin var:

1. standalone_query: Misafirin SON mesajını, konuşma geçmişindeki referansları ("bu", "bunlardan", "oradaki", "peki fiyatı" gibi) açıkça yazarak TEK BAŞINA anlaşılır bir soruya/talebe dönüştür.
   - Mesaj zaten tek başına anlaşılıyorsa HİÇ DEĞİŞTİRMEDEN aynen döndür.
   - Misafirin dilini ve niyetini koru; yeni bilgi ekleme, soruyu cevaplama.
   - Geçmişte geçen somut adları (yemek/menü/tesis adları) gerektiğinde sorguya taşı.
2. language: SON mesajın dili (ISO 639-1: tr, en, de, ru, fr, ...).
   - CRITICAL: If the assistant asked a choice and the guest replies with a short preference, convert it into a DECLARATIVE request. Never repeat or paraphrase the assistant's question.
   - Example: cocktail request -> assistant asks alcoholic? -> guest says "alkollu" => "Bana alkollu bir kokteyl oner" (not "Alkollu mu istersiniz?").
   - Accumulate prior guest constraints such as fruity, alcoholic, garden, now, or any/no-preference. Do not discard them.
   - A venue/item the guest wants to discover is not missing input; preserve the discovery request.

YALNIZCA şu JSON'u döndür: {"standalone_query": "...", "language": "xx"}"""

        user_prompt = f"GEÇMİŞ:\n{history_str}\n\nSON MESAJ: {message}"

        response = await self.openai_manager.chat_completion(
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            model=self.openai_manager.get_model("primary"),
            temperature=0.0,
            max_tokens=200,
            response_format={"type": "json_object"},
        )

        content = response["content"].strip()
        if "```" in content:
            content = content.split("```")[1].replace("json", "", 1).strip()

        result = json.loads(content)
        standalone = (result.get("standalone_query") or "").strip() or message
        language = (result.get("language") or "").strip().lower()
        # Guard against role/polarity leakage on terse follow-up answers. Small
        # models sometimes repeat the assistant's question instead of applying
        # the guest's selection (e.g. "alkollu" -> "alkollu mu istersiniz?").
        source_words = re.findall(r"\w+", message, flags=re.UNICODE)
        source_is_short_choice = len(source_words) <= 3 and "?" not in message
        leaked_question = (
            standalone.rstrip().endswith("?")
            or "ister misiniz" in standalone.casefold()
            or "istiyor musunuz" in standalone.casefold()
        )
        standalone_words = re.findall(r"\w+", standalone, flags=re.UNICODE)
        remained_fragment = len(standalone_words) <= 3 and standalone.casefold() == message.casefold()
        if source_is_short_choice and (leaked_question or remained_fragment):
            prior_user_turns = [
                msg["content"].strip() for msg in context[-8:]
                if msg.get("role") == "user" and msg.get("content", "").strip()
            ]
            standalone = " / ".join([*prior_user_turns[-4:], message])

        if len(language) != 2:
            language = await self.language_detector.detect_language(message)

        if standalone != message:
            logger.info(f"Preprocess condensed query: '{message[:60]}' -> '{standalone[:80]}'")

        return {
            "standalone_query": standalone,
            "language": language,
            "tokens_used": response.get("total_tokens", 0),
            "cost": response.get("cost", 0.0),
        }
