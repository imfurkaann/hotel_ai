"""
Pydantic schemas for API request/response validation.
"""
from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, UUID4


# Chat Schemas
class ChatMessageRequest(BaseModel):
    """Request schema for chat message."""
    session_id: Optional[UUID4] = None
    message: str = Field(default="", min_length=0, max_length=5000)  # Allow empty if has_image=True
    metadata: Optional[Dict[str, Any]] = {}
    image_url: Optional[str] = Field(default=None, max_length=2048)
    # About 5 MB of image; larger uploads only cost more tokens.
    image_base64: Optional[str] = Field(default=None, max_length=7_000_000)
    has_image: Optional[bool] = False


class ChatMessageResponse(BaseModel):
    """Response schema for chat message."""
    session_id: UUID4
    # Error responses can occur before an assistant message is persisted.
    # Optional avoids fabricating an invalid all-zero UUID.
    message_id: Optional[UUID4] = None
    content: str
    tokens_used: int
    cost_usd: float
    latency_ms: int
    created_at: datetime
    router_info: Optional[Dict[str, Any]] = None
    # True when the assistant failed and content is the fallback message.
    error: bool = False
    needs_clarification: bool = False
    missing_information: List[str] = Field(default_factory=list)
    suggestions: List[str] = Field(default_factory=list)


# Session Schemas
class SessionCreate(BaseModel):
    """Schema for creating a new session."""
    channel: str = Field(..., pattern="^(chat|voice)$")
    guest_id: Optional[UUID4] = None
    metadata: Optional[Dict[str, Any]] = {}


class SessionResponse(BaseModel):
    """Response schema for session."""
    id: UUID4
    guest_id: Optional[UUID4]
    channel: str
    started_at: datetime
    ended_at: Optional[datetime]
    message_count: int
    total_tokens: int
    total_cost_usd: float


class SessionList(BaseModel):
    """Schema for session list."""
    sessions: List[SessionResponse]
    total: int


# Message Schemas
class MessageResponse(BaseModel):
    """Response schema for message."""
    id: UUID4
    role: str
    content: str
    tokens_used: int
    model_used: Optional[str]
    cost_usd: float
    created_at: datetime


# Voice Schemas
class VoiceMessageRequest(BaseModel):
    """Request schema for voice message."""
    session_id: Optional[UUID4] = None
    audio_format: str = Field(default="mp3", pattern="^(mp3|wav|ogg)$")
    metadata: Optional[Dict[str, Any]] = {}


class VoiceMessageResponse(BaseModel):
    """Response schema for voice message."""
    session_id: UUID4
    message_id: UUID4
    transcript: str
    response_text: str
    response_audio_url: Optional[str]
    tokens_used: int
    cost_usd: float
    latency_ms: int


# Agent Schemas
class AgentLogResponse(BaseModel):
    """Response schema for agent log."""
    agent_name: str
    execution_time_ms: int
    tokens_used: int
    success: bool
    tool_calls: List[Dict[str, Any]]
    error_message: Optional[str]


# Health Check
class HealthResponse(BaseModel):
    """Health check response."""
    status: str
    version: str
    timestamp: datetime
    database: bool
    redis: bool


# Metrics
class MetricsResponse(BaseModel):
    """Metrics response."""
    total_sessions: int
    total_messages: int
    total_tokens_used: int
    total_cost_usd: float
    avg_latency_ms: float
    cache_hit_rate: float
