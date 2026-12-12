"""
Session management API endpoints.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from uuid import UUID
from typing import List
from backend.models.database import get_db
from backend.models.schema import ChatSession
from backend.models.schemas import (
    SessionCreate,
    SessionResponse,
    SessionList,
    MessageResponse
)
from backend.services import SessionService
from backend.api.guards import require_admin
from backend.config import logger

router = APIRouter()


@router.post("/", response_model=SessionResponse)
async def create_session(
    request: SessionCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create a new chat session."""
    try:
        session = await SessionService.create_session(
            db=db,
            channel=request.channel,
            guest_id=request.guest_id,
            metadata=request.metadata
        )
        
        stats = await SessionService.get_session_stats(db, session.id)
        
        return SessionResponse(
            id=session.id,
            guest_id=session.guest_id,
            channel=session.channel,
            started_at=session.started_at,
            ended_at=session.ended_at,
            message_count=stats["message_count"],
            total_tokens=stats["total_tokens"],
            total_cost_usd=stats["total_cost_usd"]
        )
        
    except Exception as e:
        logger.error(f"Create session error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create session"
        )


@router.get("/{session_id}", response_model=SessionResponse, dependencies=[Depends(require_admin)])
async def get_session(
    session_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get session details."""
    session = await SessionService.get_session(db, session_id)
    
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found"
        )
    
    stats = await SessionService.get_session_stats(db, session_id)
    
    return SessionResponse(
        id=session.id,
        guest_id=session.guest_id,
        channel=session.channel,
        started_at=session.started_at,
        ended_at=session.ended_at,
        message_count=stats["message_count"],
        total_tokens=stats["total_tokens"],
        total_cost_usd=stats["total_cost_usd"]
    )


@router.get("/{session_id}/messages", response_model=List[MessageResponse], dependencies=[Depends(require_admin)])
async def get_session_messages(
    session_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get all messages in a session."""
    messages = await SessionService.get_session_history(
        db=db,
        session_id=session_id,
        limit=100  # Get more messages for full history
    )
    
    return [
        MessageResponse(
            id=msg.id,
            role=msg.role,
            content=msg.content,
            tokens_used=msg.tokens_used,
            model_used=msg.model_used,
            cost_usd=msg.cost_usd,
            created_at=msg.created_at
        )
        for msg in messages
    ]


@router.delete("/{session_id}", dependencies=[Depends(require_admin)])
async def end_session(
    session_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """End a chat session."""
    success = await SessionService.end_session(db, session_id)
    
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found"
        )
    
    return {"status": "success", "message": "Session ended"}


@router.get("/", response_model=SessionList, dependencies=[Depends(require_admin)])
async def list_sessions(
    limit: int = 20,
    offset: int = 0,
    db: AsyncSession = Depends(get_db)
):
    """List all chat sessions."""
    # Get total count
    count_result = await db.execute(
        select(func.count(ChatSession.id))
    )
    total = count_result.scalar()
    
    # Get sessions
    result = await db.execute(
        select(ChatSession)
        .order_by(ChatSession.started_at.desc())
        .limit(limit)
        .offset(offset)
    )
    sessions = result.scalars().all()
    
    # Build response with stats
    session_list = []
    for session in sessions:
        stats = await SessionService.get_session_stats(db, session.id)
        session_list.append(
            SessionResponse(
                id=session.id,
                guest_id=session.guest_id,
                channel=session.channel,
                started_at=session.started_at,
                ended_at=session.ended_at,
                message_count=stats["message_count"],
                total_tokens=stats["total_tokens"],
                total_cost_usd=stats["total_cost_usd"]
            )
        )
    
    return SessionList(
        sessions=session_list,
        total=total
    )
