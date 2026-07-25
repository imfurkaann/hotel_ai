"""
Session management service for chat sessions and message history.
"""
from typing import Optional, List, Dict, Any
from datetime import datetime, timedelta
from uuid import UUID
from sqlalchemy import select, func, and_
from sqlalchemy.ext.asyncio import AsyncSession
from backend.models.schema import ChatSession, Message, AgentLog
from backend.models.redis_client import redis_client
from backend.config import settings, logger


class SessionService:
    """Manage chat sessions and message history."""
    
    @staticmethod
    async def create_session(
        db: AsyncSession,
        channel: str,
        guest_id: Optional[UUID] = None,
        metadata: Optional[Dict] = None
    ) -> ChatSession:
        """
        Create a new chat session.
        
        Args:
            db: Database session
            channel: 'chat' or 'voice'
            guest_id: Optional guest UUID
            metadata: Additional metadata
        
        Returns:
            Created session
        """
        session = ChatSession(
            channel=channel,
            guest_id=guest_id,
            meta_data=metadata or {}
        )
        
        db.add(session)
        await db.commit()
        
        logger.info(f"Created session: {session.id} ({channel})")
        
        # Cache session in Redis
        await redis_client.set(
            f"session:{session.id}",
            {
                "id": str(session.id),
                "channel": channel,
                "guest_id": str(guest_id) if guest_id else None,
                "started_at": session.started_at.isoformat(),
            },
            ttl=settings.SESSION_TIMEOUT_MINUTES * 60
        )
        
        return session
    
    @staticmethod
    async def get_session(
        db: AsyncSession,
        session_id: UUID
    ) -> Optional[ChatSession]:
        """
        Get session by ID.
        
        Args:
            db: Database session
            session_id: Session UUID
        
        Returns:
            Session or None
        """
        # Try Redis cache first
        cached = await redis_client.get(f"session:{session_id}")
        if cached:
            logger.debug(f"Session cache hit: {session_id}")
        
        result = await db.execute(
            select(ChatSession).where(ChatSession.id == session_id)
        )
        return result.scalar_one_or_none()
    
    @staticmethod
    async def session_exists(db: AsyncSession, session_id: UUID) -> bool:
        """Use the session cache to avoid a remote DB lookup on every turn."""
        if await redis_client.exists(f"session:{session_id}"):
            return True
        result = await db.execute(
            select(ChatSession.id).where(ChatSession.id == session_id)
        )
        return result.scalar_one_or_none() is not None


    @staticmethod
    async def end_session(
        db: AsyncSession,
        session_id: UUID
    ) -> bool:
        """
        End a chat session.
        
        Args:
            db: Database session
            session_id: Session UUID
        
        Returns:
            Success status
        """
        result = await db.execute(
            select(ChatSession).where(ChatSession.id == session_id)
        )
        session = result.scalar_one_or_none()
        
        if not session:
            return False
        
        session.ended_at = datetime.utcnow()
        await db.commit()
        
        logger.info(f"Ended session: {session_id}")
        
        # Remove from Redis
        await redis_client.delete(f"session:{session_id}")
        
        return True
    
    @staticmethod
    async def add_message(
        db: AsyncSession,
        session_id: UUID,
        role: str,
        content: str,
        tokens_used: int = 0,
        model_used: Optional[str] = None,
        latency_ms: Optional[int] = None,
        cost_usd: float = 0.0,
        metadata: Optional[Dict] = None
    ) -> Message:
        """
        Add message to session.
        
        Args:
            db: Database session
            session_id: Session UUID
            role: 'user', 'assistant', 'system'
            content: Message content
            tokens_used: Token count
            model_used: Model name
            latency_ms: Response latency
            cost_usd: API cost
            metadata: Additional metadata
        
        Returns:
            Created message
        """
        message = Message(
            session_id=session_id,
            role=role,
            content=content,
            tokens_used=tokens_used,
            model_used=model_used,
            latency_ms=latency_ms,
            cost_usd=cost_usd,
            meta_data=metadata or {}
        )
        
        db.add(message)
        await db.commit()
        
        logger.debug(f"Added message: {message.id} ({role})")
        
        return message
    
    @staticmethod
    async def get_session_history(
        db: AsyncSession,
        session_id: UUID,
        limit: Optional[int] = None
    ) -> List[Message]:
        """
        Get message history for session.
        
        Args:
            db: Database session
            session_id: Session UUID
            limit: Max messages to retrieve (defaults to MAX_HISTORY_MESSAGES)
        
        Returns:
            List of messages
        """
        limit = limit or settings.MAX_HISTORY_MESSAGES
        
        result = await db.execute(
            select(Message)
            .where(Message.session_id == session_id)
            .order_by(Message.created_at.desc())
            .limit(limit)
        )
        
        messages = result.scalars().all()
        return list(reversed(messages))  # Return chronological order
    
    @staticmethod
    async def get_context_messages(
        db: AsyncSession,
        session_id: UUID
    ) -> List[Dict[str, str]]:
        """
        Get formatted messages for LLM context.
        
        Args:
            db: Database session
            session_id: Session UUID
        
        Returns:
            List of message dicts for LLM
        """
        messages = await SessionService.get_session_history(db, session_id)
        
        return [
            {"role": msg.role, "content": msg.content}
            for msg in messages
            if msg.role in ["user", "assistant"]  # Exclude system messages
        ]
    
    @staticmethod
    async def log_agent_execution(
        db: AsyncSession,
        message_id: UUID,
        agent_name: str,
        tool_calls: List[Dict] = None,
        execution_time_ms: Optional[int] = None,
        tokens_used: int = 0,
        success: bool = True,
        error_message: Optional[str] = None,
        commit: bool = True,
    ) -> AgentLog:
        """
        Log agent execution details.
        
        Args:
            db: Database session
            message_id: Message UUID
            agent_name: Agent name
            tool_calls: List of tool calls made
            execution_time_ms: Execution time
            tokens_used: Tokens used
            success: Success status
            error_message: Error message if failed
        
        Returns:
            Created log entry
        """
        log = AgentLog(
            message_id=message_id,
            agent_name=agent_name,
            tool_calls=tool_calls or [],
            execution_time_ms=execution_time_ms,
            tokens_used=tokens_used,
            success=success,
            error_message=error_message
        )
        
        db.add(log)
        if commit:
            await db.commit()
        
        logger.debug(f"Logged agent execution: {agent_name} - {success}")
        
        return log
    
    @staticmethod
    async def get_session_stats(
        db: AsyncSession,
        session_id: UUID
    ) -> Dict[str, Any]:
        """
        Get statistics for a session.
        
        Args:
            db: Database session
            session_id: Session UUID
        
        Returns:
            Statistics dict
        """
        # Message count
        msg_count_result = await db.execute(
            select(func.count(Message.id))
            .where(Message.session_id == session_id)
        )
        message_count = msg_count_result.scalar()
        
        # Total tokens and cost
        stats_result = await db.execute(
            select(
                func.sum(Message.tokens_used),
                func.sum(Message.cost_usd)
            )
            .where(Message.session_id == session_id)
        )
        total_tokens, total_cost = stats_result.one()
        
        return {
            "message_count": message_count or 0,
            "total_tokens": total_tokens or 0,
            "total_cost_usd": float(total_cost or 0.0),
        }
