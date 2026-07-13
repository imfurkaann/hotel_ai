"""
Chat API endpoints.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from uuid import UUID
from backend.models.database import get_db
from backend.models.schemas import ChatMessageRequest, ChatMessageResponse
from backend.services.chat_orchestrator import ChatOrchestrator
from backend.config import logger
from datetime import datetime

router = APIRouter()
orchestrator = ChatOrchestrator()


@router.post("/", response_model=ChatMessageResponse)
async def send_message(
    request: ChatMessageRequest,
    db: AsyncSession = Depends(get_db)
):
    """
    Send a chat message and get AI response.
    
    Args:
        request: Chat message request
        db: Database session
    
    Returns:
        Chat response with AI-generated content
    """
    try:
        logger.info(f"Chat request: session={request.session_id}, message_len={len(request.message)}")
        
        result = await orchestrator.process_message(
            db=db,
            session_id=request.session_id,
            message=request.message,
            channel="chat",
            image_url=request.image_url,
            image_base64=request.image_base64,
            has_image=request.has_image
        )
        
        # Convert to response model
        return ChatMessageResponse(
            session_id=UUID(result["session_id"]),
            message_id=UUID(result["message_id"]) if result.get("message_id") else UUID("00000000-0000-0000-0000-000000000000"),
            content=result["content"],
            tokens_used=result["tokens_used"],
            cost_usd=result["cost_usd"],
            latency_ms=result["latency_ms"],
            created_at=datetime.utcnow(),
            router_info=result.get("router_info"),
            agent_responses=result.get("agent_responses"),
            needs_clarification=result.get("needs_clarification", False),
            missing_information=result.get("missing_information", []),
            suggestions=result.get("suggestions", [])
        )
        
    except Exception as e:
        logger.error(f"Chat endpoint error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to process message: {str(e)}"
        )


@router.post("/stream")
async def send_message_stream(
    request: ChatMessageRequest,
    db: AsyncSession = Depends(get_db)
):
    """
    Send a chat message and get AI response as a real-time stream.
    """
    try:
        logger.info(f"Chat stream request: session={request.session_id}, message_len={len(request.message)}")
        
        return StreamingResponse(
            orchestrator.process_message_stream(
                db=db,
                session_id=request.session_id,
                message=request.message,
                channel="chat",
                image_url=request.image_url,
                image_base64=request.image_base64,
                has_image=request.has_image
            ),
            media_type="application/x-ndjson"
        )
        
    except Exception as e:
        logger.error(f"Chat stream endpoint error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to start message stream: {str(e)}"
        )


@router.get("/test")
async def test_chat():
    """Test endpoint to verify chat router is working."""
    return {
        "status": "ok",
        "message": "Chat endpoint is working",
        "endpoints": {
            "send_message": "POST /api/chat/",
        }
    }
