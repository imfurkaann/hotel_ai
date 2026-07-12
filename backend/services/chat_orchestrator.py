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
        "restaurant_query",  # Menus, soup of the day, and meal listings change daily
        "bar_query",         # Special menus/hours can change
        "room_query",        # Room availability and pricing are dynamic
        "facility_query",    # Spa/gym hours or occupancy can change
        "kids_club_query",   # Daily kids activities change
        "event_query",       # Daily event list changes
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
            chat_session = await SessionService.get_session(db, session_id)
            if chat_session:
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
            "intent": None,
            "route_to": [],
            "confidence": 0.0,
            "router_result": None,
            "agent_responses": {},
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

        # Semantic cache — keyed on the standalone query so follow-ups
        # ("peki fiyatı?") never collide, and scoped to the guest's language
        cached = await SemanticCacheService.find_similar_cached_query(
            db=db,
            query=standalone_query,
            language=language
        )
        if cached:
            prep["cached"] = cached
            return prep

        # Router intent classification (on the standalone query)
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

        await SessionService.log_agent_execution(
            db=db,
            message_id=user_msg.id,
            agent_name="RouterAgent",
            execution_time_ms=router_result["metadata"]["execution_time_ms"],
            tokens_used=router_result["metadata"]["tokens_used"],
            success=True
        )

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
    ) -> Dict[str, Any]:
        """Execute routed agents in parallel; normalize errors and log runs."""
        agent_tasks = []

        if "db" in route_to:
            logger.info("Preparing Database Agent...")
            agent_tasks.append(("database", self.db_agent.execute(
                user_message=standalone_query,
                conversation_history=context,
                intent=intent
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
                        success=True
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
                    tokens_used=0,
                    model_used="cache",
                    latency_ms=int((time.time() - start_time) * 1000),
                    cost_usd=0.0,
                    metadata={"cache_hit": True, "hit_count": hit_count}
                )
                logger.info(f"Response from cache (hit #{hit_count})")
                return {
                    "session_id": str(session_id),
                    "message_id": str(assistant_msg.id),
                    "content": response_text,
                    "tokens_used": 0,
                    "cost_usd": 0.0,
                    "latency_ms": int((time.time() - start_time) * 1000),
                    "cache_hit": True,
                    "suggestions": [],
                }

            intent = prep["intent"]
            route_to = prep["route_to"]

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

            # Determine if GRM is needed
            needs_grm = (
                len(agent_responses) > 1 or  # Multiple agents need synthesis
                not agent_responses or  # No specialized agent
                "web" in agent_responses or  # Web results need interpretation
                "database" in agent_responses or  # Database results need formatting/synthesis
                "document" in agent_responses or  # Document results need formatting/synthesis
                intent in ["complaint", "general_question", "contact_info"]  # Direct GRM intents
            )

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
                    success=True
                )
            else:
                logger.info("Skipping GRM - using direct agent response (TOKEN SAVED!)")
                if "database" in agent_responses:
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

            # --- Cache hit ---
            if prep["cached"]:
                response_text, hit_count = prep["cached"]
                assistant_msg = await SessionService.add_message(
                    db=db,
                    session_id=session_id,
                    role="assistant",
                    content=response_text,
                    tokens_used=0,
                    model_used="cache",
                    latency_ms=int((time.time() - start_time) * 1000),
                    cost_usd=0.0,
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
                    "tokens_used": 0,
                    "cost_usd": 0.0,
                    "latency_ms": int((time.time() - start_time) * 1000),
                    "cache_hit": True,
                    "suggestions": []
                }, ensure_ascii=False) + "\n"
                return

            intent = prep["intent"]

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
                success=True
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
