"""
Chat orchestrator - Coordinates agents and manages conversation flow.

Shared pipeline (used by both the JSON and the streaming endpoint):
  1. Ensure session
  2. Fetch conversation context
  3. Preprocess: condense follow-ups into a standalone query + detect language
     (zero extra LLM cost on first messages)
  4. Semantic cache lookup (standalone query, language-scoped)
  5. Router intent classification (standalone query)
  6. Specialized agents fan-out in parallel
  7. GRM synthesis / direct answer
"""
from typing import Dict, Any, Optional, List
from uuid import UUID
import time
import json
import random
import asyncio
import re
import unicodedata
from sqlalchemy.ext.asyncio import AsyncSession
from backend.agents import (
    RouterAgent,
    GuestRelationshipManagerAgent,
    DatabaseAgent,
    DocumentAgent,
    VisionAgent,
    WebAgent
)
from backend.services import SessionService, SemanticCacheService
from backend.services.openai_service import openai_manager
from backend.services.language_detector import LanguageDetector
from backend.services.preprocess_service import PreprocessService
from backend.services.clarification_service import ClarificationService
from backend.services.venue_resolver_service import VenueResolverService
from backend.services.evidence_response_formatter import EvidenceResponseFormatter
from backend.services.safety_guard_service import SafetyGuardService
from backend.config import logger


# Zero-cost canned greetings for the router's exact-match fast path
FAST_GREETINGS = {
    "tr": [
        "Merhaba! Size nasıl yardımcı olabilirim?",
        "Hoş geldiniz! Ne öğrenmek istersiniz?",
        "Merhaba! Otelimiz hakkında size nasıl bilgi verebilirim?",
    ],
    "en": [
        "Hello! How can I help you?",
        "Welcome! What would you like to know?",
        "Hi! How can I assist you with our hotel?",
    ],
    "de": [
        "Hallo! Wie kann ich Ihnen helfen?",
        "Willkommen! Was möchten Sie wissen?",
        "Guten Tag! Wie kann ich Ihnen mit unserem Hotel behilflich sein?",
    ],
    "ru": [
        "Здравствуйте! Чем могу помочь?",
        "Добро пожаловать! Что бы вы хотели узнать?",
        "Здравствуйте! Чем я могу помочь вам с нашим отелем?",
    ],
}


class ChatOrchestrator:
    """Orchestrate chat flow between agents."""

    # Intents containing dynamic or time-sensitive data that must NOT be cached in semantic cache
    DYNAMIC_INTENTS = {
        "catalog_query",     # Cross-domain product/service descriptions can change
        "restaurant_query",  # Menus, soup of the day, and meal listings change daily
        "bar_query",         # Special menus/hours can change
        "room_query",        # Room availability and pricing are dynamic
        "facility_query",    # Spa/gym hours or occupancy can change
        "kids_club_query",   # Daily kids activities change
        "event_query",       # Daily event list changes
        "recommendation_query", # Personalized and time-sensitive
        "service_query",     # Timings, prices, and room service menus change
        "reservation_query", # Guest specific booking details
        "hybrid_query",      # Contains database lookups which are dynamic
        "web_search",        # Always real-time external data (weather, news)
        "food_image",        # Personal food photo calorie analysis
        "complaint"          # Guest complaints (should never be cached/shared)
    }

    def __init__(self):
        self.router = RouterAgent()
        self.grm = GuestRelationshipManagerAgent()
        self.db_agent = DatabaseAgent(openai_manager)
        self.doc_agent = DocumentAgent(openai_manager)
        self.vision_agent = VisionAgent(openai_manager)
        self.web_agent = WebAgent(openai_manager)
        self.language_detector = LanguageDetector(openai_manager)
        self.preprocessor = PreprocessService(openai_manager)
        self.clarification = ClarificationService()
        self.venue_resolver = VenueResolverService()
        self.safety_guard = SafetyGuardService()

    @classmethod
    def _support_guidance(cls, message: str, language: str) -> Optional[str]:
        """Give honest, actionable guidance without claiming an external action."""
        if language not in {"tr", "en"}:
            return None
        normalized = unicodedata.normalize("NFKD", (message or "").casefold())
        folded = "".join(
            char for char in normalized if not unicodedata.combining(char)
        ).replace("\u0131", "i")

        urgent = any(term in folded for term in (
            "yangin", "duman", "gaz kokusu", "tehdit", "saldiri", "acil tehlike",
            "fire", "smoke", "gas smell", "threat", "attack", "immediate danger",
        ))
        noise = any(term in folded for term in (
            "gurultu", "yuksek ses", "ses geliyor", "ses var", "noise", "too loud",
        ))
        technical = any(term in folded for term in (
            "ariza", "bozuk", "calismiyor", "siziyor", "akiyor", "broken",
            "not working", "leaking",
        ))
        housekeeping = any(term in folded for term in (
            "kirli", "temizlik", "koku", "dirty", "cleaning", "smell",
        ))

        if language == "tr":
            if urgent:
                return (
                    "Önce güvenli bir alana geçin ve derhal resepsiyonla iletişime geçin. "
                    "Yakın ve ciddi bir tehlike varsa yerel acil yardım hizmetlerine başvurun. "
                    "Ben buradan doğrudan ekip gönderemiyorum."
                )
            if noise:
                return (
                    "Yaşadığınız rahatsızlık için üzgünüm. Yan odadan veya çevreden gelen "
                    "yüksek ses için lütfen resepsiyonu arayın; resepsiyon ilgili odayla ya da "
                    "güvenlik ekibiyle iletişime geçerek durumu değerlendirebilir. "
                    "Ben buradan doğrudan bildirim oluşturamıyorum."
                )
            if technical:
                return (
                    "Yaşadığınız sorun için üzgünüm. Lütfen resepsiyonla iletişime geçin; "
                    "resepsiyon teknik servisi odanıza yönlendirebilir. Ben buradan doğrudan "
                    "arıza kaydı oluşturamıyorum."
                )
            if housekeeping:
                return (
                    "Yaşadığınız durum için üzgünüm. Lütfen resepsiyonla iletişime geçin; "
                    "resepsiyon kat hizmetleri ekibini yönlendirebilir. Ben buradan doğrudan "
                    "hizmet talebi oluşturamıyorum."
                )
            return (
                "Yaşadığınız sorun için üzgünüm. En hızlı çözüm için lütfen resepsiyonla "
                "iletişime geçin; resepsiyon konuyu ilgili ekibe yönlendirebilir. "
                "Ben buradan doğrudan bildirim oluşturamıyorum."
            )

        if urgent:
            return (
                "Please move to a safe area and contact reception immediately. If there is "
                "an immediate and serious danger, contact local emergency services. I cannot "
                "dispatch a team directly from this chat."
            )
        if noise:
            return (
                "I'm sorry for the disturbance. Please call reception about the noise; they "
                "can contact the relevant room or security team. I cannot file the report "
                "directly from this chat."
            )
        if technical:
            return (
                "I'm sorry about the problem. Please contact reception so they can direct the "
                "technical team to your room. I cannot create a maintenance ticket directly."
            )
        if housekeeping:
            return (
                "I'm sorry about this. Please contact reception so they can direct the "
                "housekeeping team. I cannot create a service request directly."
            )
        return (
            "I'm sorry about the problem. Please contact reception for the quickest solution; "
            "they can direct the appropriate team. I cannot file a report directly from this chat."
        )

    # ------------------------------------------------------------------
    # Shared pipeline helpers
    # ------------------------------------------------------------------
    async def _ensure_session(
        self,
        db: AsyncSession,
        session_id: Optional[UUID],
        channel: str,
    ) -> UUID:
        """Create the session if missing, return a valid session id."""
        if session_id:
            if await SessionService.session_exists(db, session_id):
                return session_id
        chat_session = await SessionService.create_session(db=db, channel=channel)
        return chat_session.id

    async def _prepare_turn(
        self,
        db: AsyncSession,
        session_id: UUID,
        message: str,
        has_image: bool,
        image_url: Optional[str],
        image_base64: Optional[str],
    ) -> Dict[str, Any]:
        """
        Run the common pipeline steps (context → preprocess → cache → router →
        agents) and return everything the response generators need.
        """
        # Conversation context (also feeds the preprocess condense step)
        context = await SessionService.get_context_messages(db, session_id)

        # Preprocess: standalone query + language (single small LLM call,
        # and only when there IS history to resolve references against)
        pre = await self.preprocessor.preprocess(message, context)
        standalone_query = pre["standalone_query"]
        language = pre["language"]
        logger.info(f"Detected language: {language}")

        prep: Dict[str, Any] = {
            "context": context,
            "language": language,
            "standalone_query": standalone_query,
            "tokens": pre["tokens_used"],
            "cost": pre["cost"],
            "cached": None,
            "greeting_response": None,
            "clarification": None,
            "safety_response": None,
            "support_response": None,
            "intent": None,
            "route_to": [],
            "confidence": 0.0,
            "router_result": None,
            "agent_responses": {},
            "venue_match": None,
        }

        # Save user message (with language + condensed form for traceability)
        user_meta = {"language": language}
        if standalone_query != message:
            user_meta["standalone_query"] = standalone_query
        user_msg = await SessionService.add_message(
            db=db,
            session_id=session_id,
            role="user",
            content=message,
            tokens_used=0,
            cost_usd=0.0,
            metadata=user_meta
        )
        prep["user_msg"] = user_msg

        # Refuse prompt injection and private-data requests before routing.
        safety_response = self.safety_guard.evaluate(message, language)
        if safety_response:
            prep["intent"] = "general_question"
            prep["safety_response"] = safety_response
            logger.info("Safety gate: deterministic refusal")
            return prep

        # Resolve named restaurants/bars from the live DB before deciding that
        # a menu request is ambiguous. The small catalog is TTL-cached.
        venue = await self.venue_resolver.resolve(db, standalone_query)
        if venue:
            prep["venue_match"] = venue.as_dict()
            logger.info(f"Resolved dining venue: {venue.name} ({venue.id})")

        # Stop common high-ambiguity requests before cache/router/agent calls.
        clarification = self.clarification.evaluate(
            message,
            standalone_query,
            language,
            has_resolved_venue=venue is not None,
        )
        if clarification:
            prep["intent"] = clarification.intent
            prep["clarification"] = {
                "question": clarification.question,
                "missing_information": clarification.missing_fields,
                "suggestions": clarification.suggestions,
                "reason": clarification.reason,
                "source": "deterministic",
            }
            logger.info(f"Clarification gate: {clarification.reason}")
            return prep

        # A live catalog match is stronger and cheaper than probabilistic routing.
        if venue:
            if venue.kind == "bar" and self.router.is_catalog_lookup(standalone_query):
                resolved_intent = "catalog_query"
            else:
                resolved_intent = (
                    "restaurant_query" if venue.kind == "restaurant" else "bar_query"
                )
            router_result = {
                "success": True,
                "result": {
                    "intent": resolved_intent,
                    "route_to": ["db"],
                    "confidence": 1.0,
                    "needs_clarification": False,
                    "reasoning": "live dining venue catalog match",
                },
                "metadata": {"tokens_used": 0, "cost": 0.0, "execution_time_ms": 0},
            }
        else:
            router_result = await self.router.run({
                "message": standalone_query,
                "has_image": has_image,
            })
        if not router_result["success"]:
            raise Exception("Router failed")

        route_data = router_result["result"]
        prep["router_result"] = router_result
        prep["intent"] = route_data["intent"]
        prep["route_to"] = route_data["route_to"]
        prep["confidence"] = route_data.get("confidence", 0.0)
        prep["tokens"] += router_result["metadata"]["tokens_used"]
        prep["cost"] += router_result["metadata"]["cost"]

        if prep["intent"] == "complaint":
            support_response = self._support_guidance(standalone_query, language)
            if support_response:
                prep["support_response"] = support_response
                prep["route_to"] = []
                route_data["needs_clarification"] = False

        if route_data.get("needs_clarification"):
            prep["clarification"] = {
                "question": route_data["clarification_question"],
                "missing_information": route_data.get("missing_information", []),
                "suggestions": [],
                "reason": route_data.get("reasoning", "ambiguous request"),
                "source": "router",
            }

        await SessionService.log_agent_execution(
            db=db,
            message_id=user_msg.id,
            agent_name="RouterAgent",
            execution_time_ms=router_result["metadata"]["execution_time_ms"],
            tokens_used=router_result["metadata"]["tokens_used"],
            success=True,
            commit=False,
        )

        if prep["clarification"]:
            logger.info("Router requested clarification; specialized agents skipped")
            return prep
        if prep["support_response"]:
            logger.info("Complaint guidance fast path; specialized agents skipped")
            return prep
        # Cache lookup happens only after intent classification. Dynamic hotel
        # data never pays for a pointless embedding lookup and can never hit a
        # stale/static semantic answer.
        if prep["intent"] not in self.DYNAMIC_INTENTS and prep["intent"] != "simple_greeting":
            cached = await SemanticCacheService.find_similar_cached_query(
                db=db,
                query=standalone_query,
                language=language,
            )
            if cached:
                prep["cached"] = cached
                return prep

        # SUPER FAST PATH: simple greetings without any further LLM calls
        if prep["intent"] == "simple_greeting" and not prep["route_to"]:
            greetings = FAST_GREETINGS.get(language, FAST_GREETINGS["en"])
            prep["greeting_response"] = random.choice(greetings)
            logger.info("Fast path: Simple greeting (ZERO cost, ZERO tokens)")
            return prep

        logger.info(
            f"Intent: {prep['intent']}, confidence: {prep['confidence']:.2f}, "
            f"route_to: {prep['route_to']}"
        )

        # Specialized agents fan-out (in parallel)
        prep["agent_responses"] = await self._run_agents(
            db=db,
            user_msg=user_msg,
            standalone_query=standalone_query,
            message=message,
            context=context,
            intent=prep["intent"],
            route_to=prep["route_to"],
            has_image=has_image,
            image_url=image_url,
            image_base64=image_base64,
            venue_match=prep["venue_match"],
        )
        return prep

    async def _run_agents(
        self,
        db: AsyncSession,
        user_msg,
        standalone_query: str,
        message: str,
        context: List[Dict],
        intent: str,
        route_to: List[str],
        has_image: bool,
        image_url: Optional[str],
        image_base64: Optional[str],
        venue_match: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        """Execute routed agents in parallel; normalize errors and log runs."""
        agent_tasks = []

        if "db" in route_to:
            logger.info("Preparing Database Agent...")
            agent_tasks.append(("database", self.db_agent.execute(
                user_message=standalone_query,
                conversation_history=context,
                intent=intent,
                resolved_venue=venue_match,
            )))

        if "doc" in route_to:
            logger.info("Preparing Document Agent...")
            agent_tasks.append(("document", self.doc_agent.execute(
                user_message=standalone_query,
                conversation_history=context
            )))

        if "vision" in route_to and has_image:
            logger.info("Preparing Vision Agent...")
            agent_tasks.append(("vision", self.vision_agent.execute(
                user_message=message,  # original message: tone/details matter for image analysis
                image_url=image_url,
                image_base64=image_base64,
                conversation_history=context
            )))

        if "web" in route_to:
            logger.info("Preparing Web Agent...")
            agent_tasks.append(("web", self.web_agent.execute(
                user_message=standalone_query,
                conversation_history=context
            )))

        agent_responses: Dict[str, Any] = {}
        if not agent_tasks:
            return agent_responses

        logger.info(f"Executing {len(agent_tasks)} agents in parallel...")
        results = await asyncio.gather(*[task for _, task in agent_tasks], return_exceptions=True)

        for (agent_name, _), result in zip(agent_tasks, results):
            if isinstance(result, Exception):
                logger.error(f"{agent_name} Agent error: {result}")
                agent_responses[agent_name] = {
                    "error": str(result),
                    "data_summary": f"{agent_name.capitalize()} sorgusu başarısız oldu." if agent_name == "database" else None,
                    "answer": f"{agent_name.capitalize()} araması başarısız oldu." if agent_name == "document" else None
                }
            else:
                agent_responses[agent_name] = result
                try:
                    await SessionService.log_agent_execution(
                        db=db,
                        message_id=user_msg.id,
                        agent_name=f"{agent_name.capitalize()}Agent",
                        execution_time_ms=int(result.get("execution_time", 0) * 1000),
                        tokens_used=result.get("tokens_used", 0),
                        success=True,
                        commit=False,
                    )
                except Exception as log_error:
                    logger.warning(f"Failed to log {agent_name} execution: {log_error}")

        return agent_responses

    @staticmethod
    def _grm_message(message: str, standalone_query: str) -> str:
        """Original message for tone, plus the resolved query when they differ."""
        if standalone_query and standalone_query != message:
            return f'{message}\n[Bağlamdan çözümlenmiş soru: "{standalone_query}"]'
        return message

    @staticmethod
    def _requires_grm_synthesis(intent: str, standalone_query: str) -> bool:
        """Keep compositional recommendations out of the row formatter."""
        normalized = (standalone_query or "").casefold()
        normalized = (
            normalized.replace("ı", "i").replace("ş", "s").replace("ğ", "g")
            .replace("ç", "c").replace("ö", "o").replace("ü", "u")
        )
        markers = (
            "oner", "recommend", "suggest", "menu yap", "menu hazirla",
            "kombinasyon", "butce", "kisilik", "kisiyiz",
        )
        return intent == "recommendation_query" or any(
            marker in normalized for marker in markers
        )

    @staticmethod
    def _fold_empty_query(value: str) -> str:
        normalized = unicodedata.normalize("NFKD", (value or "").casefold())
        normalized = "".join(
            char for char in normalized if not unicodedata.combining(char)
        ).replace("\u0131", "i")
        return re.sub(r"[^a-z0-9]+", " ", normalized).strip()

    @staticmethod
    def _requested_subject(query: str, language: str) -> str:
        """Keep the guest's requested entity without knowing catalog values."""
        subject = re.sub(r"[?!.]+$", "", (query or "").strip()).strip()
        if not subject:
            return ""

        if language == "tr":
            existence = re.search(
                r"\s+(?:var\s*m[ıi]|mevcut\s*mu|bulunuyor\s*mu|"
                r"bulunur\s*mu|sunuluyor\s*mu)$",
                subject,
                flags=re.IGNORECASE,
            )
            if not existence:
                return ""
            subject = subject[:existence.start()].strip()
            subject = re.sub(
                r"^.*?(?:men[uü]s[uü]nde|servisinde|restoranda|"
                r"bar(?:['’]?d[ae])|otelde|otelimizde|program[ıi]nda)\s+",
                "",
                subject,
                flags=re.IGNORECASE,
            )
            subject = re.sub(
                r"^(?:acaba|peki|bug[uü]n|yar[ıi]n)\s+", "", subject,
                flags=re.IGNORECASE,
            )
        else:
            has_prefix = re.match(
                r"^(?:do you have|is there|are there|can i get)\s+",
                subject,
                flags=re.IGNORECASE,
            )
            has_suffix = re.search(
                r"\s+(?:available|on the menu|offered)$",
                subject,
                flags=re.IGNORECASE,
            )
            if has_prefix:
                subject = subject[has_prefix.end():].strip()
            elif has_suffix:
                subject = subject[:has_suffix.start()].strip()
            else:
                return ""
            subject = re.sub(
                r"^.*?(?:menu|room service|restaurant|bar|event schedule)\s+",
                "",
                subject,
                flags=re.IGNORECASE,
            )
            subject = re.sub(r"^(?:today|tomorrow)\s+", "", subject, flags=re.IGNORECASE)
        subject = re.sub(r"[*_`#\[\]]", "", subject).strip(" :-,;")
        words = re.findall(r"\w+", subject, flags=re.UNICODE)
        generic = {
            "ne", "neler", "hangi", "hangileri", "nedir", "menu", "menü",
            "what", "which", "anything", "something",
        }
        if not words or len(words) > 8 or all(word.casefold() in generic for word in words):
            return ""
        return subject

    @classmethod
    def _empty_answer_scope(
        cls, intent: str, language: str, standalone_query: str
    ) -> tuple[str, str]:
        folded = cls._fold_empty_query(standalone_query)
        is_tr = language == "tr"

        if intent == "event_query":
            if "yarin" in folded or "tomorrow" in folded:
                return "event", "Yarının etkinlik programında" if is_tr else "In tomorrow's event schedule"
            if "bugun" in folded or "today" in folded:
                return "event", "Bugünün etkinlik programında" if is_tr else "In today's event schedule"
            return "event", "Güncel etkinlik programında" if is_tr else "In the current event schedule"

        room_service = any(term in folded for term in (
            "oda servisi", "oda servisinde", "odama", "odaya", "room service",
        ))
        if room_service:
            return "menu", "Güncel oda servisi menüsünde" if is_tr else "In the current room-service menu"

        main_restaurant = any(term in folded for term in (
            "ana restoran", "ana restourant", "main restaurant",
        ))
        if main_restaurant:
            if "aksam" in folded or "dinner" in folded:
                scope = "ana restoran akşam yemeği menüsünde" if is_tr else "main-restaurant dinner menu"
            elif "ogle" in folded or "lunch" in folded:
                scope = "ana restoran öğle yemeği menüsünde" if is_tr else "main-restaurant lunch menu"
            elif "kahvalti" in folded or "breakfast" in folded:
                scope = "ana restoran kahvaltı menüsünde" if is_tr else "main-restaurant breakfast menu"
            else:
                scope = "ana restoran menüsünde" if is_tr else "main-restaurant menu"
            return "menu", f"Güncel {scope}" if is_tr else f"In the current {scope}"

        if any(term in folded for term in ("a la carte", "alacarte", "alakart")):
            return "menu", "Güncel a-la-carte menüsünde" if is_tr else "In the current à-la-carte menu"
        if re.search(r"\b(?:bar|pub)(?:da|de)?\b", folded) or intent == "bar_query":
            return "drink", "Güncel bar menülerinde" if is_tr else "In the current bar menus"
        if "restoran" in folded or "restaurant" in folded or intent == "restaurant_query":
            return "menu", "Güncel restoran menüsünde" if is_tr else "In the current restaurant menu"
        if intent == "kids_club_query":
            return "event", "Güncel çocuk etkinlikleri programında" if is_tr else "In the current kids' activity schedule"
        if intent == "facility_query":
            return "facility", "Güncel tesis kayıtlarımızda" if is_tr else "In the current facility records"
        if intent == "service_query":
            return "service", "Güncel hizmet kayıtlarımızda" if is_tr else "In the current service records"
        if intent == "reservation_query":
            return "reservation", "Mevcut rezervasyon kayıtlarımızda" if is_tr else "In the current reservation records"
        return "catalog", "Güncel otel kayıtlarımızda" if is_tr else "In the current hotel records"

    @classmethod
    def _empty_database_answer(
        cls,
        intent: str,
        language: str,
        agent_responses: Dict[str, Any],
        standalone_query: str = "",
    ) -> Optional[str]:
        """Answer empty DB evidence in the vocabulary and scope of the question."""
        if len(agent_responses) != 1 or "database" not in agent_responses:
            return None
        response = agent_responses["database"]
        if response.get("error") or response.get("data"):
            return None
        # Other languages are synthesized by the multilingual GRM so the empty
        # response never falls back to an unrelated English template.
        if language not in {"tr", "en"}:
            return None

        kind, scope = cls._empty_answer_scope(intent, language, standalone_query)
        subject = cls._requested_subject(standalone_query, language)
        highlighted = f"**{subject}**" if subject else ""

        if language == "tr":
            if kind == "reservation":
                return "Bu bilgilerle eşleşen bir rezervasyon kaydı bulunmuyor."
            if kind == "event":
                target = highlighted or "kayıtlı bir etkinlik"
                return f"{scope} {target} bulunmuyor."
            if kind in {"menu", "drink"}:
                fallback = "listelenmiş bir içecek" if kind == "drink" else "listelenmiş bir ürün"
                target = highlighted or fallback
                answer = f"{scope} {target} bulunmuyor."
                if subject:
                    answer += (
                        " Menü içeriği değişebildiği için isterseniz mevcut "
                        "seçenekleri listeleyebilirim."
                    )
                return answer
            labels = {
                "facility": "aradığınız tesis veya olanak",
                "service": "aradığınız hizmet",
                "catalog": "aradığınız ürün, hizmet veya özellik",
            }
            target = highlighted or labels.get(kind, "aradığınız kayıt")
            return f"{scope} {target} bulunmuyor."

        if kind == "reservation":
            return "I couldn't find a reservation matching those details."
        if kind == "event":
            target = highlighted or "the event you asked about"
            return f"{scope}, I couldn't find {target}."
        if kind in {"menu", "drink"}:
            fallback = "a listed drink" if kind == "drink" else "a listed item"
            target = highlighted or fallback
            answer = f"{scope}, I couldn't find {target}."
            if subject:
                answer += " Menus can change; I can list the current options if you like."
            return answer
        labels = {
            "facility": "the requested facility or amenity",
            "service": "the requested service",
            "catalog": "the requested product, service, or feature",
        }
        target = highlighted or labels.get(kind, "the requested record")
        return f"{scope}, I couldn't find {target}."

    def _should_cache(self, intent: str, agent_responses: Dict[str, Any]) -> bool:
        """
        Cache only static answers: never dynamic intents, never responses
        built from database rows (data may change under the cached answer even
        if the intent was misclassified as static), and never greetings
        (they are intentionally randomized).
        """
        return (
            intent not in self.DYNAMIC_INTENTS
            and intent != "simple_greeting"
            and "database" not in agent_responses
        )

    @staticmethod
    def _agent_totals(agent_responses: Dict[str, Any]) -> tuple:
        tokens = sum(r.get("tokens_used", 0) for r in agent_responses.values() if isinstance(r, dict))
        cost = sum(r.get("cost", 0.0) for r in agent_responses.values() if isinstance(r, dict))
        return tokens, cost

    # ------------------------------------------------------------------
    # JSON endpoint
    # ------------------------------------------------------------------
    async def process_message(
        self,
        db: AsyncSession,
        session_id: Optional[UUID],
        message: str,
        channel: str = "chat",
        has_image: bool = False,
        image_url: Optional[str] = None,
        image_base64: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Process user message through agent pipeline.

        Returns:
            Response dict with content and metadata
        """
        start_time = time.time()
        detected_language = "en"  # Fallback until detection runs (used by error handler)

        try:
            # If no message but has image, use default message
            if not message.strip() and has_image:
                message = "Bu resmi analiz et"

            # Validate that we have either message or image
            if not message.strip() and not has_image:
                raise ValueError("Message cannot be empty")

            session_id = await self._ensure_session(db, session_id, channel)

            prep = await self._prepare_turn(
                db, session_id, message, has_image, image_url, image_base64
            )
            detected_language = prep["language"]
            context = prep["context"]
            standalone_query = prep["standalone_query"]

            # --- Cache hit ---
            if prep["cached"]:
                response_text, hit_count = prep["cached"]
                assistant_msg = await SessionService.add_message(
                    db=db,
                    session_id=session_id,
                    role="assistant",
                    content=response_text,
                    tokens_used=prep["tokens"],
                    model_used="cache",
                    latency_ms=int((time.time() - start_time) * 1000),
                    cost_usd=prep["cost"],
                    metadata={"cache_hit": True, "hit_count": hit_count}
                )
                logger.info(f"Response from cache (hit #{hit_count})")
                return {
                    "session_id": str(session_id),
                    "message_id": str(assistant_msg.id),
                    "content": response_text,
                    "tokens_used": prep["tokens"],
                    "cost_usd": round(prep["cost"], 6),
                    "latency_ms": int((time.time() - start_time) * 1000),
                    "cache_hit": True,
                    "suggestions": [],
                }

            intent = prep["intent"]
            route_to = prep["route_to"]

            # --- Deterministic safety/support fast path (no specialized agent / GRM) ---
            if prep["safety_response"] or prep["support_response"]:
                response_text = prep["safety_response"] or prep["support_response"]
                latency_ms = int((time.time() - start_time) * 1000)
                assistant_msg = await SessionService.add_message(
                    db=db,
                    session_id=session_id,
                    role="assistant",
                    content=response_text,
                    tokens_used=0,
                    model_used="safety-gate" if prep["safety_response"] else "reception-guidance",
                    latency_ms=latency_ms,
                    cost_usd=0.0,
                    metadata={"fast_path": True, "intent": intent, "language": detected_language}
                )
                return {
                    "session_id": str(session_id),
                    "message_id": str(assistant_msg.id),
                    "content": response_text,
                    "tokens_used": prep["tokens"],
                    "cost_usd": round(prep["cost"], 6),
                    "latency_ms": latency_ms,
                    "cache_hit": False,
                    "fast_path": True,
                    "needs_clarification": False,
                    "missing_information": [],
                    "intent": intent,
                    "suggestions": [],
                }

            # --- Clarification fast path (no specialized agent / no GRM) ---
            if prep["clarification"]:
                clarification = prep["clarification"]
                response_text = clarification["question"]
                latency_ms = int((time.time() - start_time) * 1000)
                assistant_msg = await SessionService.add_message(
                    db=db,
                    session_id=session_id,
                    role="assistant",
                    content=response_text,
                    tokens_used=prep["tokens"],
                    model_used="clarification-gate",
                    latency_ms=latency_ms,
                    cost_usd=prep["cost"],
                    metadata={
                        "intent": intent,
                        "needs_clarification": True,
                        "missing_information": clarification["missing_information"],
                        "clarification_source": clarification["source"],
                        "language": detected_language,
                    }
                )
                return {
                    "session_id": str(session_id),
                    "message_id": str(assistant_msg.id),
                    "content": response_text,
                    "tokens_used": prep["tokens"],
                    "cost_usd": round(prep["cost"], 6),
                    "latency_ms": latency_ms,
                    "cache_hit": False,
                    "fast_path": True,
                    "needs_clarification": True,
                    "missing_information": clarification["missing_information"],
                    "intent": intent,
                    "suggestions": clarification["suggestions"],
                }
            # --- Greeting fast path ---
            if prep["greeting_response"]:
                response_text = prep["greeting_response"]
                assistant_msg = await SessionService.add_message(
                    db=db,
                    session_id=session_id,
                    role="assistant",
                    content=response_text,
                    tokens_used=0,
                    cost_usd=0.0,
                    metadata={"fast_path": True, "intent": "simple_greeting", "language": detected_language}
                )
                return {
                    "session_id": str(session_id),
                    "message_id": str(assistant_msg.id),
                    "content": response_text,
                    "tokens_used": prep["tokens"],
                    "cost_usd": round(prep["cost"], 6),
                    "latency_ms": int((time.time() - start_time) * 1000),
                    "fast_path": True,
                    "suggestions": self.grm._generate_suggestions("simple_greeting", detected_language),
                }

            agent_responses = prep["agent_responses"]
            agent_tokens, agent_cost = self._agent_totals(agent_responses)
            total_tokens = prep["tokens"] + agent_tokens
            total_cost = prep["cost"] + agent_cost

            # Small, single-source DB answers are rendered directly from verified
            # rows. This removes one model call and prevents synthesis drift.
            direct_db_response = None
            requires_synthesis = self._requires_grm_synthesis(intent, standalone_query)
            if (
                len(agent_responses) == 1
                and "database" in agent_responses
                and not requires_synthesis
            ):
                direct_db_response = EvidenceResponseFormatter.format_database(
                    agent_responses["database"], detected_language
                )
            if direct_db_response is None and not requires_synthesis:
                direct_db_response = self._empty_database_answer(
                    intent, detected_language, agent_responses, standalone_query
                )

            # If deterministic formatting cannot express the verified evidence,
            # synthesize it naturally instead of exposing the DB agent's raw
            # fallback summary. This also keeps JSON and streaming behavior equal.
            needs_grm = direct_db_response is None

            if needs_grm:
                logger.info(f"Generating response with GRM in {detected_language}...")
                grm_result = await self.grm.run({
                    "user_message": self._grm_message(message, standalone_query),
                    "intent": intent,
                    "context": context,
                    "agent_responses": agent_responses,
                    "language": detected_language,
                })
                if not grm_result["success"]:
                    raise Exception("GRM failed")

                response_data = grm_result["result"]
                response_text = response_data["response"]
                suggestions = response_data.get("suggestions", [])
                total_tokens += grm_result["metadata"]["tokens_used"]
                total_cost += grm_result["metadata"]["cost"]

                await SessionService.log_agent_execution(
                    db=db,
                    message_id=prep["user_msg"].id,
                    agent_name="GuestRelationshipManager",
                    execution_time_ms=grm_result["metadata"]["execution_time_ms"],
                    tokens_used=grm_result["metadata"]["tokens_used"],
                    success=True,
                    commit=False,
                )
            else:
                logger.info("Skipping GRM - using direct agent response (TOKEN SAVED!)")
                if direct_db_response is not None:
                    response_text = direct_db_response
                elif "database" in agent_responses:
                    response_text = agent_responses["database"].get("answer") or agent_responses["database"].get("data_summary", "")
                elif "document" in agent_responses:
                    response_text = agent_responses["document"].get("answer", "")
                elif "vision" in agent_responses:
                    response_text = agent_responses["vision"].get("answer") or agent_responses["vision"].get("response", "")
                else:
                    response_text = "Üzgünüm, cevap oluşturamadım."
                suggestions = []

            latency_ms = int((time.time() - start_time) * 1000)

            agents_used_list = ["router"]
            if needs_grm:
                agents_used_list.append("grm")
            for agent_name in agent_responses.keys():
                agents_used_list.append(agent_name)

            assistant_msg = await SessionService.add_message(
                db=db,
                session_id=session_id,
                role="assistant",
                content=response_text,
                tokens_used=total_tokens,
                model_used=self.grm.model,
                latency_ms=latency_ms,
                cost_usd=total_cost,
                metadata={
                    "intent": intent,
                    "confidence": prep["confidence"],
                    "agents_used": agents_used_list,
                }
            )

            # Cache only static, non-DB-backed answers (keyed on standalone query)
            if needs_grm and self._should_cache(intent, agent_responses):
                await SemanticCacheService.cache_query_response(
                    db=db,
                    query=standalone_query,
                    response=response_text,
                    ttl_hours=1,
                    language=detected_language
                )

            logger.info(
                f"Response generated: tokens={total_tokens}, "
                f"cost=${total_cost:.6f}, latency={latency_ms}ms"
            )

            router_result = prep["router_result"]
            return {
                "session_id": str(session_id),
                "message_id": str(assistant_msg.id),
                "content": response_text,
                "tokens_used": total_tokens,
                "cost_usd": round(total_cost, 6),
                "latency_ms": latency_ms,
                "cache_hit": False,
                "fast_path": False,
                "intent": intent,
                "suggestions": suggestions,
                "router_info": {
                    "intent": intent,
                    "confidence": prep["confidence"],
                    "route_to": route_to,
                    "execution_time": router_result["metadata"]["execution_time_ms"] / 1000,
                    "tokens_used": router_result["metadata"]["tokens_used"],
                    "cost": router_result["metadata"]["cost"]
                },
                "agent_responses": [
                    {**agent_data, "agent": agent_name.title() + "Agent"}
                    for agent_name, agent_data in agent_responses.items()
                ]
            }

        except Exception as e:
            logger.error(f"Chat orchestration error: {e}")

            # Return error response in the guest's language
            error_response = self.language_detector.get_error_message(detected_language)

            return {
                "session_id": str(session_id) if session_id else None,
                "message_id": None,
                "content": error_response,
                "tokens_used": 0,
                "cost_usd": 0.0,
                "latency_ms": int((time.time() - start_time) * 1000),
                "error": str(e),
                "suggestions": [],
            }

    # ------------------------------------------------------------------
    # Streaming endpoint (NDJSON)
    # ------------------------------------------------------------------
    async def process_message_stream(
        self,
        db: AsyncSession,
        session_id: Optional[UUID],
        message: str,
        channel: str = "chat",
        has_image: bool = False,
        image_url: Optional[str] = None,
        image_base64: Optional[str] = None,
    ):
        """
        Process user message and yield chunks in NDJSON format.
        """
        start_time = time.time()
        detected_language = "en"  # Fallback until detection runs (used by error handler)

        try:
            if not message.strip() and has_image:
                message = "Bu resmi analiz et"
            if not message.strip() and not has_image:
                raise ValueError("Message cannot be empty")

            session_id = await self._ensure_session(db, session_id, channel)

            # Yield session metadata immediately
            yield json.dumps({
                "type": "metadata",
                "session_id": str(session_id),
            }, ensure_ascii=False) + "\n"

            prep = await self._prepare_turn(
                db, session_id, message, has_image, image_url, image_base64
            )
            detected_language = prep["language"]

            # --- Deterministic safety/support fast path ---
            fast_response = prep["safety_response"] or prep["support_response"]
            if fast_response:
                intent = prep["intent"]
                latency_ms = int((time.time() - start_time) * 1000)
                assistant_msg = await SessionService.add_message(
                    db=db,
                    session_id=session_id,
                    role="assistant",
                    content=fast_response,
                    tokens_used=prep["tokens"],
                    model_used=(
                        "safety-gate" if prep["safety_response"]
                        else "reception-guidance"
                    ),
                    latency_ms=latency_ms,
                    cost_usd=prep["cost"],
                    metadata={
                        "fast_path": True,
                        "intent": intent,
                        "language": detected_language,
                    },
                )
                yield json.dumps({
                    "type": "metadata",
                    "intent": intent,
                    "language": detected_language,
                    "needs_clarification": False,
                }, ensure_ascii=False) + "\n"
                yield json.dumps(
                    {"type": "token", "content": fast_response},
                    ensure_ascii=False,
                ) + "\n"
                yield json.dumps({
                    "type": "final",
                    "session_id": str(session_id),
                    "message_id": str(assistant_msg.id),
                    "tokens_used": prep["tokens"],
                    "cost_usd": round(prep["cost"], 6),
                    "latency_ms": latency_ms,
                    "fast_path": True,
                    "needs_clarification": False,
                    "suggestions": [],
                }, ensure_ascii=False) + "\n"
                return

            # --- Cache hit ---
            if prep["cached"]:
                response_text, hit_count = prep["cached"]
                assistant_msg = await SessionService.add_message(
                    db=db,
                    session_id=session_id,
                    role="assistant",
                    content=response_text,
                    tokens_used=prep["tokens"],
                    model_used="cache",
                    latency_ms=int((time.time() - start_time) * 1000),
                    cost_usd=prep["cost"],
                    metadata={"cache_hit": True, "hit_count": hit_count}
                )

                # Stream the cached response with small delay
                words = response_text.split(" ")
                for i, word in enumerate(words):
                    chunk = word + (" " if i < len(words) - 1 else "")
                    yield json.dumps({
                        "type": "token",
                        "content": chunk
                    }, ensure_ascii=False) + "\n"
                    await asyncio.sleep(0.01)

                yield json.dumps({
                    "type": "final",
                    "session_id": str(session_id),
                    "message_id": str(assistant_msg.id),
                    "tokens_used": prep["tokens"],
                    "cost_usd": round(prep["cost"], 6),
                    "latency_ms": int((time.time() - start_time) * 1000),
                    "cache_hit": True,
                    "suggestions": []
                }, ensure_ascii=False) + "\n"
                return

            intent = prep["intent"]

            if prep["clarification"]:
                clarification = prep["clarification"]
                response_text = clarification["question"]
                latency_ms = int((time.time() - start_time) * 1000)
                assistant_msg = await SessionService.add_message(
                    db=db,
                    session_id=session_id,
                    role="assistant",
                    content=response_text,
                    tokens_used=prep["tokens"],
                    model_used="clarification-gate",
                    latency_ms=latency_ms,
                    cost_usd=prep["cost"],
                    metadata={
                        "intent": intent,
                        "needs_clarification": True,
                        "missing_information": clarification["missing_information"],
                        "clarification_source": clarification["source"],
                        "language": detected_language,
                    }
                )
                yield json.dumps({
                    "type": "metadata", "intent": intent,
                    "language": detected_language, "needs_clarification": True
                }, ensure_ascii=False) + "\n"
                yield json.dumps({"type": "token", "content": response_text}, ensure_ascii=False) + "\n"
                yield json.dumps({
                    "type": "final",
                    "session_id": str(session_id),
                    "message_id": str(assistant_msg.id),
                    "tokens_used": prep["tokens"],
                    "cost_usd": round(prep["cost"], 6),
                    "latency_ms": latency_ms,
                    "fast_path": True,
                    "needs_clarification": True,
                    "missing_information": clarification["missing_information"],
                    "suggestions": clarification["suggestions"],
                }, ensure_ascii=False) + "\n"
                return
            # Yield intent update
            yield json.dumps({
                "type": "metadata",
                "intent": intent,
                "language": detected_language
            }, ensure_ascii=False) + "\n"

            # --- Greeting fast path ---
            if prep["greeting_response"]:
                response_text = prep["greeting_response"]
                assistant_msg = await SessionService.add_message(
                    db=db,
                    session_id=session_id,
                    role="assistant",
                    content=response_text,
                    tokens_used=0,
                    cost_usd=0.0,
                    metadata={"fast_path": True, "intent": "simple_greeting", "language": detected_language}
                )

                for chunk in response_text.split(" "):
                    yield json.dumps({
                        "type": "token",
                        "content": chunk + " "
                    }, ensure_ascii=False) + "\n"
                    await asyncio.sleep(0.01)

                yield json.dumps({
                    "type": "final",
                    "session_id": str(session_id),
                    "message_id": str(assistant_msg.id),
                    "tokens_used": prep["tokens"],
                    "cost_usd": round(prep["cost"], 6),
                    "latency_ms": int((time.time() - start_time) * 1000),
                    "fast_path": True,
                    "suggestions": self.grm._generate_suggestions("simple_greeting", detected_language)
                }, ensure_ascii=False) + "\n"
                return

            agent_responses = prep["agent_responses"]

            direct_db_answer = None
            requires_synthesis = self._requires_grm_synthesis(
                intent, prep["standalone_query"]
            )
            if (
                len(agent_responses) == 1
                and "database" in agent_responses
                and not requires_synthesis
            ):
                db_response = agent_responses["database"]
                if not db_response.get("error"):
                    direct_db_answer = EvidenceResponseFormatter.format_database(
                        db_response, detected_language
                    )
            if direct_db_answer is not None:
                # Verified rows need no second model pass. Send content before
                # persistence so database logging cannot delay first paint.
                agent_tokens, agent_cost = self._agent_totals(agent_responses)
                total_tokens = prep["tokens"] + agent_tokens
                total_cost = prep["cost"] + agent_cost
                latency_ms = int((time.time() - start_time) * 1000)
                yield json.dumps(
                    {"type": "token", "content": direct_db_answer},
                    ensure_ascii=False,
                ) + "\n"

                assistant_msg = await SessionService.add_message(
                    db=db,
                    session_id=session_id,
                    role="assistant",
                    content=direct_db_answer,
                    tokens_used=total_tokens,
                    model_used="deterministic-db-evidence",
                    latency_ms=latency_ms,
                    cost_usd=total_cost,
                    metadata={
                        "intent": intent,
                        "confidence": prep["confidence"],
                        "agents_used": ["router", *agent_responses.keys()],
                    },
                )
                yield json.dumps({
                    "type": "final",
                    "session_id": str(session_id),
                    "message_id": str(assistant_msg.id),
                    "tokens_used": total_tokens,
                    "cost_usd": round(total_cost, 6),
                    "latency_ms": latency_ms,
                    "suggestions": self.grm._generate_suggestions(
                        intent, detected_language
                    ),
                    "intent": intent,
                    "fast_path": True,
                }, ensure_ascii=False) + "\n"
                return

            empty_answer = self._empty_database_answer(
                intent, detected_language, agent_responses, prep["standalone_query"]
            )
            if empty_answer is not None:
                # Never let temporal restaurant/bar windows replace an empty
                # event/menu lookup. Stream a grounded deterministic answer.
                agent_tokens, agent_cost = self._agent_totals(agent_responses)
                total_tokens = prep["tokens"] + agent_tokens
                total_cost = prep["cost"] + agent_cost
                latency_ms = int((time.time() - start_time) * 1000)
                agents_used_list = ["router", *agent_responses.keys()]

                assistant_msg = await SessionService.add_message(
                    db=db,
                    session_id=session_id,
                    role="assistant",
                    content=empty_answer,
                    tokens_used=total_tokens,
                    model_used="deterministic-db-empty",
                    latency_ms=latency_ms,
                    cost_usd=total_cost,
                    metadata={
                        "intent": intent,
                        "confidence": prep["confidence"],
                        "agents_used": agents_used_list,
                    },
                )
                yield json.dumps(
                    {"type": "token", "content": empty_answer}, ensure_ascii=False
                ) + "\n"
                yield json.dumps({
                    "type": "final",
                    "session_id": str(session_id),
                    "message_id": str(assistant_msg.id),
                    "tokens_used": total_tokens,
                    "cost_usd": round(total_cost, 6),
                    "latency_ms": latency_ms,
                    "suggestions": [],
                    "intent": intent,
                }, ensure_ascii=False) + "\n"
                return

            # Start streaming the final response (always using GRM for best quality)
            logger.info("Starting GRM streaming...")

            grm_stream = await self.grm.execute_stream({
                "user_message": self._grm_message(message, prep["standalone_query"]),
                "intent": intent,
                "context": prep["context"],
                "agent_responses": agent_responses,
                "language": detected_language
            })

            accumulated_response = ""
            async for token in grm_stream:
                accumulated_response += token
                yield json.dumps({
                    "type": "token",
                    "content": token
                }, ensure_ascii=False) + "\n"

            # Done streaming! Now save session and calculate usage/cost
            latency_ms = int((time.time() - start_time) * 1000)

            # Simple estimations (streaming API does not return usage)
            grm_tokens = len(accumulated_response) // 4
            agent_tokens, agent_cost = self._agent_totals(agent_responses)
            total_tokens = prep["tokens"] + agent_tokens + grm_tokens

            from backend.utils.cost_tracker import calculate_cost
            grm_cost = calculate_cost(model=self.grm.model, output_tokens=grm_tokens)
            total_cost = prep["cost"] + agent_cost + grm_cost

            agents_used_list = ["router", "grm"] + list(agent_responses.keys())

            assistant_msg = await SessionService.add_message(
                db=db,
                session_id=session_id,
                role="assistant",
                content=accumulated_response,
                tokens_used=total_tokens,
                model_used=self.grm.model,
                latency_ms=latency_ms,
                cost_usd=total_cost,
                metadata={
                    "intent": intent,
                    "confidence": prep["confidence"],
                    "agents_used": agents_used_list,
                }
            )

            # Cache only static, non-DB-backed answers (keyed on standalone query)
            if self._should_cache(intent, agent_responses):
                await SemanticCacheService.cache_query_response(
                    db=db,
                    query=prep["standalone_query"],
                    response=accumulated_response,
                    ttl_hours=1,
                    language=detected_language
                )

            await SessionService.log_agent_execution(
                db=db,
                message_id=prep["user_msg"].id,
                agent_name="GuestRelationshipManager",
                execution_time_ms=latency_ms,
                tokens_used=grm_tokens,
                success=True,
                commit=False,
            )

            suggestions = self.grm._generate_suggestions(intent, detected_language)

            yield json.dumps({
                "type": "final",
                "session_id": str(session_id),
                "message_id": str(assistant_msg.id),
                "tokens_used": total_tokens,
                "cost_usd": round(total_cost, 6),
                "latency_ms": latency_ms,
                "suggestions": suggestions,
                "router_info": {
                    "intent": intent,
                    "confidence": prep["confidence"],
                    "route_to": prep["route_to"],
                },
                "agent_responses": [
                    {**agent_data, "agent": agent_name.title() + "Agent"}
                    for agent_name, agent_data in agent_responses.items()
                ]
            }, ensure_ascii=False) + "\n"

        except Exception as e:
            logger.error(f"Streaming orchestration error: {e}", exc_info=True)
            yield json.dumps({
                "type": "error",
                "content": self.language_detector.get_error_message(detected_language)
            }, ensure_ascii=False) + "\n"
