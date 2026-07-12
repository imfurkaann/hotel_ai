"""
Database schema models for Hotel AI Assistant.
"""
import uuid
from datetime import datetime
from sqlalchemy import Column, String, Integer, Float, Boolean, DateTime, Text, JSON, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
# Force using TEXT to store JSON array (avoids pgvector extension issues in pooled Postgres)
from sqlalchemy import Text
def Vector(length):
    return Text()
from backend.models.database import Base


class ChatSession(Base):
    """Chat session model."""
    __tablename__ = "chat_sessions"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    guest_id = Column(UUID(as_uuid=True), nullable=True)
    channel = Column(String(10), nullable=False)  # 'chat' or 'voice'
    started_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    ended_at = Column(DateTime, nullable=True)
    meta_data = Column(JSON, default={})
    
    # Relationships
    messages = relationship("Message", back_populates="session", cascade="all, delete-orphan")
    
    def __repr__(self):
        return f"<ChatSession {self.id} ({self.channel})>"


class Message(Base):
    """Message model for chat history."""
    __tablename__ = "messages"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    session_id = Column(UUID(as_uuid=True), ForeignKey("chat_sessions.id"), nullable=False)
    role = Column(String(20), nullable=False)  # 'user', 'assistant', 'system'
    content = Column(Text, nullable=False)
    tokens_used = Column(Integer, default=0)
    model_used = Column(String(50), nullable=True)
    latency_ms = Column(Integer, nullable=True)
    cost_usd = Column(Float, default=0.0)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    meta_data = Column(JSON, default={})
    
    # Relationships
    session = relationship("ChatSession", back_populates="messages")
    agent_logs = relationship("AgentLog", back_populates="message", cascade="all, delete-orphan")
    
    def __repr__(self):
        return f"<Message {self.id} ({self.role})>"


class AgentLog(Base):
    """Agent execution log model."""
    __tablename__ = "agent_logs"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    message_id = Column(UUID(as_uuid=True), ForeignKey("messages.id"), nullable=False)
    agent_name = Column(String(50), nullable=False)
    tool_calls = Column(JSON, default=[])
    execution_time_ms = Column(Integer, nullable=True)
    tokens_used = Column(Integer, default=0)
    success = Column(Boolean, default=True)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Relationships
    message = relationship("Message", back_populates="agent_logs")
    
    def __repr__(self):
        return f"<AgentLog {self.agent_name} - {self.success}>"


class SemanticCache(Base):
    """Semantic cache model for similar queries."""
    __tablename__ = "semantic_cache"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    query_embedding = Column(Vector(1536), nullable=False)
    query_text = Column(Text, nullable=False)
    response = Column(Text, nullable=False)
    language = Column(String(5), nullable=True)  # ISO 639-1; prevents cross-language cache hits
    hit_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    
    def __repr__(self):
        return f"<SemanticCache {self.id} (hits: {self.hit_count})>"


class Document(Base):
    """Document store for RAG system."""
    __tablename__ = "documents"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    content = Column(Text, nullable=False)
    embedding = Column(Vector(1536), nullable=False)
    category = Column(String(50), nullable=False)  # 'policy', 'menu', 'faq'
    meta_data = Column(JSON, default={})
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    def __repr__(self):
        return f"<Document {self.id} ({self.category})>"
