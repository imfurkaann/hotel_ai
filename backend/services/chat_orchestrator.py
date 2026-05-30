"""
Chat orchestrator - Coordinates agents and manages conversation flow.
"""
from typing import Dict, Any, Optional, List
from uuid import UUID
import time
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
from backend.config import logger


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
        
        Args:
            db: Database session
            session_id: Chat session ID (creates new if None)
            message: User message
            channel: 'chat' or 'voice'
            has_image: Whether message includes image
            image_url: URL of image if present
            image_base64: Base64 encoded image data if present
        
        Returns:
            Response dict with content and metadata
        """
        start_time = time.time()
        
        try:
            # If no message but has image, use default message
            if not message.strip() and has_image:
                message = "Bu resmi analiz et"
            
            # Validate that we have either message or image
            if not message.strip() and not has_image:
                raise ValueError("Message cannot be empty")
            
            # Create or get session
            if not session_id:
                chat_session = await SessionService.create_session(
                    db=db,
                    channel=channel
                )
                session_id = chat_session.id
            else:
                chat_session = await SessionService.get_session(db, session_id)
                if not chat_session:
                    # Session not found, create new
                    chat_session = await SessionService.create_session(
                        db=db,
                        channel=channel
                    )
                    session_id = chat_session.id
            
            # Check semantic cache
            cached = await SemanticCacheService.find_similar_cached_query(
                db=db,
                query=message
            )
            
            if cached:
                response_text, hit_count = cached
                
                # Save user message
                user_msg = await SessionService.add_message(
                    db=db,
                    session_id=session_id,
                    role="user",
                    content=message,
                    tokens_used=0,
                    cost_usd=0.0
                )
                
                # Save cached response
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
            
            # OPTIMIZATION: Run language detection, router, and context fetch IN PARALLEL
            logger.info(f"Running parallel operations: language detection, routing, context fetch...")
            
            lang_task = self.language_detector.detect_language(message)
            router_task = self.router.run({
                "message": message,
                "has_image": has_image,
            })
            context_task = SessionService.get_context_messages(db, session_id)
            
            # Execute all in parallel
            detected_language, router_result, context = await asyncio.gather(
                lang_task,
                router_task,
                context_task
            )
            
            logger.info(f"Detected language: {detected_language}")
            
            # Save user message with language metadata
            user_msg = await SessionService.add_message(
                db=db,
                session_id=session_id,
                role="user",
                content=message,
                tokens_used=0,
                cost_usd=0.0,
                metadata={"language": detected_language}
            )
            
            if not router_result["success"]:
                raise Exception("Router failed")
            
            route_data = router_result["result"]
            intent = route_data["intent"]
            route_to = route_data["route_to"]
            
            # SUPER FAST PATH: Simple greetings without any agent calls (OPTIMIZED)
            if intent == "simple_greeting" and not route_to:
                import random
                greetings = {
                    "tr": [
                        "Merhaba! Size nasıl yardımcı olabilirim?",
                        "Hoş geldiniz! Ne öğrenmek istersiniz?",
                        "Merhaba! Otelimiz hakkında size nasıl bilgi verebilirim?",
                    ],
                    "en": [
                        "Hello! How can I help you?",
                        "Welcome! What would you like to know?",
                        "Hi! How can I assist you with our hotel?",
                    ]
                }
                lang_greetings = greetings.get(detected_language, greetings["tr"])
                response_text = random.choice(lang_greetings)
                
                assistant_msg = await SessionService.add_message(
                    db=db,
                    session_id=session_id,
                    role="assistant",
                    content=response_text,
                    tokens_used=0,
                    cost_usd=0.0,
                    metadata={"fast_path": True, "intent": "simple_greeting", "language": detected_language}
                )
                
                logger.info("Fast path: Simple greeting (ZERO cost, ZERO tokens)")
                
                return {
                    "session_id": str(session_id),
                    "message_id": str(assistant_msg.id),
                    "content": response_text,
                    "tokens_used": 0,
                    "cost_usd": 0.0,
                    "latency_ms": int((time.time() - start_time) * 1000),
                    "fast_path": True,
                    "suggestions": [
                        "Restoranlar saat kaçta açılıyor?",
                        "Havuzda bar var mı?",
                        "Çocuk kulübü aktiviteleri neler?",
                    ],
                }
            
            logger.info(
                f"Intent: {intent}, confidence: {route_data['confidence']:.2f}, "
                f"route_to: {route_to}"
            )
            
            # Log router execution
            await SessionService.log_agent_execution(
                db=db,
                message_id=user_msg.id,
                agent_name="RouterAgent",
                execution_time_ms=router_result["metadata"]["execution_time_ms"],
                tokens_used=router_result["metadata"]["tokens_used"],
                success=True
            )
            
            # Step 2: Execute specialized agents IN PARALLEL (SPEED OPTIMIZATION)
            agent_responses = {}
            agent_tasks = []
            
            # Prepare agent tasks for parallel execution
            if "db" in route_to:
                logger.info("Preparing Database Agent...")
                agent_tasks.append(("database", self.db_agent.execute(
                    user_message=message,
                    conversation_history=context,
                    intent=intent
                )))
            
            if "doc" in route_to:
                logger.info("Preparing Document Agent...")
                agent_tasks.append(("document", self.doc_agent.execute(
                    user_message=message,
                    conversation_history=context
                )))
            
            if "vision" in route_to and has_image:
                logger.info("Preparing Vision Agent...")
                agent_tasks.append(("vision", self.vision_agent.execute(
                    user_message=message,
                    image_url=image_url,
                    image_base64=image_base64,
                    conversation_history=context
                )))
            
            if "web" in route_to:
                logger.info("Preparing Web Agent...")
                agent_tasks.append(("web", self.web_agent.execute(
                    user_message=message,
                    conversation_history=context
                )))
            
            # Execute all agents in parallel
            if agent_tasks:
                logger.info(f"Executing {len(agent_tasks)} agents in parallel...")
                results = await asyncio.gather(*[task for _, task in agent_tasks], return_exceptions=True)
                
                # Process results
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
                        
                        # Log agent execution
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
            
            # Step 3: Determine if GRM is needed (OPTIMIZATION)
            # GRM only needed if:
            # 1. Multiple agents executed (need synthesis)
            # 2. No specialized agent (greeting, complaint, general)
            # 3. Web agent used (needs interpretation)
            needs_grm = (
                len(agent_responses) > 1 or  # Multiple agents need synthesis
                not agent_responses or  # No specialized agent
                "web" in agent_responses or  # Web results need interpretation
                "database" in agent_responses or  # Database results need formatting/synthesis
                "document" in agent_responses or  # Document results need formatting/synthesis
                intent in ["complaint", "general_question", "contact_info"]  # Direct GRM intents
            )
            
            if needs_grm:
                # Generate final response with GRM (in detected language)
                logger.info(f"Generating response with GRM in {detected_language}...")
                
                grm_result = await self.grm.run({
                    "user_message": message,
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
                
                # Add GRM tokens and cost
                total_tokens = (
                    router_result["metadata"]["tokens_used"] +
                    grm_result["metadata"]["tokens_used"]
                )
                total_cost = (
                    router_result["metadata"]["cost"] +
                    grm_result["metadata"]["cost"]
                )
                
                # Log GRM execution
                await SessionService.log_agent_execution(
                    db=db,
                    message_id=user_msg.id,
                    agent_name="GuestRelationshipManager",
                    execution_time_ms=grm_result["metadata"]["execution_time_ms"],
                    tokens_used=grm_result["metadata"]["tokens_used"],
                    success=True
                )
            else:
                # Use direct agent response (NO GRM - OPTIMIZATION!)
                logger.info("Skipping GRM - using direct agent response (TOKEN SAVED!)")
                
                # Get response from the single agent
                if "database" in agent_responses:
                    response_text = agent_responses["database"].get("answer") or agent_responses["database"].get("data_summary", "")
                elif "document" in agent_responses:
                    response_text = agent_responses["document"].get("answer", "")
                elif "vision" in agent_responses:
                    response_text = agent_responses["vision"].get("answer") or agent_responses["vision"].get("response", "")
                else:
                    response_text = "Üzgünüm, cevap oluşturamadım."
                
                suggestions = []
                
                # Only router tokens (NO GRM!)
                total_tokens = router_result["metadata"]["tokens_used"]
                total_cost = router_result["metadata"]["cost"]
            
            # Calculate latency
            latency_ms = int((time.time() - start_time) * 1000)
            
            # Save assistant message
            agents_used_list = ["router"]
            if needs_grm:
                agents_used_list.append("grm")
            else:
                # Add the actual agent used
                if "database" in agent_responses:
                    agents_used_list.append("database")
                elif "document" in agent_responses:
                    agents_used_list.append("document")
                elif "vision" in agent_responses:
                    agents_used_list.append("vision")
            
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
                    "confidence": route_data["confidence"],
                    "agents_used": agents_used_list,
                }
            )
            

            # Cache the response (only if GRM was used and intent is not dynamic/time-sensitive)
            if needs_grm and intent not in self.DYNAMIC_INTENTS:
                await SemanticCacheService.cache_query_response(
                    db=db,
                    query=message,
                    response=response_text,
                    ttl_hours=1
                )
            
            logger.info(
                f"Response generated: tokens={total_tokens}, "
                f"cost=${total_cost:.6f}, latency={latency_ms}ms"
            )
            
            return {
                "session_id": str(session_id),
                "message_id": str(assistant_msg.id),
                "content": response_text,
                "tokens_used": total_tokens,
                "cost_usd": round(total_cost, 6),
                "latency_ms": latency_ms,
                "cache_hit": False,
                "fast_path": (intent == "simple_greeting" and not route_to),
                "intent": intent,
                "suggestions": suggestions,
                "router_info": {
                    "intent": intent,
                    "confidence": route_data["confidence"],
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
            
            # Return error response
            error_response = (
                "Üzgünüm, şu anda bir sorun yaşıyorum. "
                "Lütfen daha sonra tekrar deneyin veya resepsiyonumuzla iletişime geçin."
            )
            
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
        import json
        start_time = time.time()
        
        try:
            # 1. Create or get session
            if not session_id:
                chat_session = await SessionService.create_session(db=db, channel=channel)
                session_id = chat_session.id
            else:
                chat_session = await SessionService.get_session(db, session_id)
                if not chat_session:
                    chat_session = await SessionService.create_session(db=db, channel=channel)
                    session_id = chat_session.id
            
            # Yield session metadata immediately
            yield json.dumps({
                "type": "metadata",
                "session_id": str(session_id),
            }, ensure_ascii=False) + "\n"
            
            # 2. Check semantic cache
            cached = await SemanticCacheService.find_similar_cached_query(db=db, query=message)
            if cached:
                response_text, hit_count = cached
                
                # Save user and assistant messages
                user_msg = await SessionService.add_message(
                    db=db, session_id=session_id, role="user", content=message, tokens_used=0, cost_usd=0.0
                )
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
                
                # Yield final stats
                yield json.dumps({
                    "type": "final",
                    "session_id": str(session_id),
                    "message_id": str(assistant_msg.id),
                    "tokens_used": 0,
                    "cost_usd": 0.0,
                    "latency_ms": int((time.time() - start_time) * 1000),
                    "cache_hit": True,
                    "suggestions": [
                        "Rezervasyonumu kontrol edebilir misiniz?",
                        "Check-in saati nedir?",
                        "Restoran menüsünü görebilir miyim?",
                    ]
                }, ensure_ascii=False) + "\n"
                return
                
            # 3. Parallel routing, language detection, and history fetching
            lang_task = self.language_detector.detect_language(message)
            router_task = self.router.run({
                "message": message,
                "has_image": has_image,
            })
            context_task = SessionService.get_context_messages(db, session_id)
            
            detected_language, router_result, context = await asyncio.gather(
                lang_task, router_task, context_task
            )
            
            user_msg = await SessionService.add_message(
                db=db,
                session_id=session_id,
                role="user",
                content=message,
                tokens_used=0,
                cost_usd=0.0,
                metadata={"language": detected_language}
            )
            
            if not router_result["success"]:
                raise Exception("Router failed")
                
            route_data = router_result["result"]
            intent = route_data["intent"]
            route_to = route_data["route_to"]
            
            # Yield intent update
            yield json.dumps({
                "type": "metadata",
                "intent": intent,
                "language": detected_language
            }, ensure_ascii=False) + "\n"
            
            # Simple greeting fast-path (no LLM call)
            if intent == "simple_greeting" and not route_to:
                import random
                greetings = {
                    "tr": [
                        "Merhaba! Size nasıl yardımcı olabilirim?",
                        "Hoş geldiniz! Ne öğrenmek istersiniz?",
                        "Merhaba! Otelimiz hakkında size nasıl bilgi verebilirim?",
                    ],
                    "en": [
                        "Hello! How can I help you?",
                        "Welcome! What would you like to know?",
                        "Hi! How can I assist you with our hotel?",
                    ]
                }
                lang_greetings = greetings.get(detected_language, greetings["tr"])
                response_text = random.choice(lang_greetings)
                
                assistant_msg = await SessionService.add_message(
                    db=db,
                    session_id=session_id,
                    role="assistant",
                    content=response_text,
                    tokens_used=0,
                    cost_usd=0.0,
                    metadata={"fast_path": True, "intent": "simple_greeting", "language": detected_language}
                )
                
                # Stream it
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
                    "tokens_used": 0,
                    "cost_usd": 0.0,
                    "latency_ms": int((time.time() - start_time) * 1000),
                    "fast_path": True,
                    "suggestions": [
                        "Restoranlar saat kaçta açılıyor?",
                        "Havuzda bar var mı?",
                        "Çocuk kulübü aktiviteleri neler?",
                    ]
                }, ensure_ascii=False) + "\n"
                return
                
            # Log router execution
            await SessionService.log_agent_execution(
                db=db,
                message_id=user_msg.id,
                agent_name="RouterAgent",
                execution_time_ms=router_result["metadata"]["execution_time_ms"],
                tokens_used=router_result["metadata"]["tokens_used"],
                success=True
            )
            
            # Execute agents in parallel
            agent_responses = {}
            agent_tasks = []
            
            if "db" in route_to:
                agent_tasks.append(("database", self.db_agent.execute(
                    user_message=message,
                    conversation_history=context,
                    intent=intent
                )))
            if "doc" in route_to:
                agent_tasks.append(("document", self.doc_agent.execute(
                    user_message=message,
                    conversation_history=context
                )))
            if "vision" in route_to and has_image:
                agent_tasks.append(("vision", self.vision_agent.execute(
                    user_message=message,
                    image_url=image_url,
                    image_base64=image_base64,
                    conversation_history=context
                )))
            if "web" in route_to:
                agent_tasks.append(("web", self.web_agent.execute(
                    user_message=message,
                    conversation_history=context
                )))
                
            if agent_tasks:
                results = await asyncio.gather(*[task for _, task in agent_tasks], return_exceptions=True)
                for (agent_name, _), result in zip(agent_tasks, results):
                    if isinstance(result, Exception):
                        agent_responses[agent_name] = {"error": str(result)}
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

            # Start streaming the final response (always using GRM for best quality)
            logger.info("Starting GRM streaming...")
            
            grm_stream = await self.grm.execute_stream({
                "user_message": message,
                "intent": intent,
                "context": context,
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
            
            # Simple estimations
            grm_tokens = len(accumulated_response) // 4
            router_tokens = router_result["metadata"]["tokens_used"]
            agent_tokens = sum(r.get("tokens_used", 0) for r in agent_responses.values())
            total_tokens = router_tokens + agent_tokens + grm_tokens
            
            # Estimate costs
            from backend.utils.cost_tracker import calculate_cost
            grm_cost = calculate_cost(model=self.grm.model, output_tokens=grm_tokens)
            router_cost = router_result["metadata"]["cost"]
            agent_cost = sum(r.get("cost", 0.0) for r in agent_responses.values())
            total_cost = router_cost + agent_cost + grm_cost
            
            # Save assistant message in DB
            agents_used_list = ["router", "grm"]
            for a in agent_responses.keys():
                agents_used_list.append(a)
                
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
                    "confidence": route_data["confidence"],
                    "agents_used": agents_used_list,
                }
            )
            
            # Cache the response if intent is not dynamic
            if intent not in self.DYNAMIC_INTENTS:
                await SemanticCacheService.cache_query_response(
                    db=db,
                    query=message,
                    response=accumulated_response,
                    ttl_hours=1
                )
                
            # Log final execution details
            await SessionService.log_agent_execution(
                db=db,
                message_id=user_msg.id,
                agent_name="GuestRelationshipManager",
                execution_time_ms=latency_ms,
                tokens_used=grm_tokens,
                success=True
            )
            
            # Yield final packet containing stats and suggestions
            suggestions = self.grm._generate_suggestions(intent)
            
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
                    "confidence": route_data["confidence"],
                    "route_to": route_to,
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
                "content": "Üzgünüm, şu anda bir sorun yaşıyorum. Lütfen tekrar deneyin."
            }, ensure_ascii=False) + "\n"
