"""
Configuration management for Hotel AI Assistant.
# Reloading settings...
Loads settings from environment variables.
"""
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import List
from urllib.parse import urlparse, parse_qsl, urlencode, urlunparse


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
    )
    
    # Application
    APP_NAME: str = "Hotel AI Assistant"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True
    API_HOST: str = "0.0.0.0"
    API_PORT: int = 8000
    
    # Database
    DATABASE_URL: str
    DATABASE_POOL_SIZE: int = 20
    DATABASE_MAX_OVERFLOW: int = 10
    DB_SCHEMA_CACHE_TTL_SECONDS: int = 60
    DB_SCHEMA_MAX_TABLES_PER_QUERY: int = 12
    
    # External API Keys & Secrets
    JWT_SECRET: str = ""
    BLOB_READ_WRITE_TOKEN: str = ""

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def clean_database_url(cls, v: str) -> str:
        """Sanitize DATABASE_URL: enforce asyncpg scheme, strip channel_binding/sslmode."""
        if not v:
            return v
        
        # Remove surrounding quotes if any
        v = v.strip('"\'')
        
        # Enforce postgresql+asyncpg:// scheme
        if v.startswith("postgresql://"):
            v = v.replace("postgresql://", "postgresql+asyncpg://", 1)
            
        # Parse and strip unsupported parameters from connection string
        try:
            parsed = urlparse(v)
            if parsed.scheme.startswith("postgresql"):
                q_params = parse_qsl(parsed.query)
                filtered_params = [
                    (k, val) for k, val in q_params 
                    if k not in ("channel_binding", "sslmode")
                ]
                new_query = urlencode(filtered_params)
                v = urlunparse(parsed._replace(query=new_query))
        except Exception:
            pass  # Fall back to raw string on parsing failure
            
        return v
    
    # Redis
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    REDIS_DB: int = 0
    REDIS_PASSWORD: str = ""
    
    # OpenAI
    OPENAI_API_KEY: str
    OPENAI_MODEL_PRIMARY: str = "gpt-5.4-nano"
    OPENAI_MODEL_ADVANCED: str = "gpt-4o"
    OPENAI_MODEL_EMBEDDING: str = "text-embedding-3-small"
    OPENAI_TEMPERATURE: float = 0.7
    OPENAI_MAX_TOKENS: int = 1000
    # Sent to gpt-5* models: none | minimal | low | medium | high | xhigh
    OPENAI_REASONING_EFFORT: str = "none"
    
    # Tavily (Web Search)
    TAVILY_API_KEY: str = ""
    
    # The guest assistant
    ASSISTANT_MODEL: str = "gpt-6-luna"

    # Agent Configuration
    ROUTER_AGENT_MODEL: str = "gpt-5.4-nano"
    DB_AGENT_MODEL: str = "gpt-5.4-nano"
    WEB_AGENT_MODEL: str = "gpt-5.4-nano"
    DOCUMENT_AGENT_MODEL: str = "gpt-5.4-nano"
    VISION_AGENT_MODEL: str = "gpt-4o"
    GRM_AGENT_MODEL: str = "gpt-5.4-nano"
    
    # Cache Settings
    CACHE_TTL_SECONDS: int = 300
    SEMANTIC_CACHE_SIMILARITY_THRESHOLD: float = 0.95
    ENABLE_SEMANTIC_CACHE: bool = True
    
    # Rate Limiting
    RATE_LIMIT_PER_MINUTE: int = 10
    RATE_LIMIT_PER_HOUR: int = 100
    
    # Session Management
    SESSION_TIMEOUT_MINUTES: int = 30
    MAX_HISTORY_MESSAGES: int = 8  # Feeds preprocess condense + GRM context (follow-up questions need it)

    # Hotel Localization
    HOTEL_TIMEZONE: str = "Europe/Istanbul"
    
    # Cost Tracking
    ENABLE_COST_TRACKING: bool = True
    COST_ALERT_THRESHOLD_USD: float = 10.0
    
    # Logging
    LOG_LEVEL: str = "INFO"
    LOG_FILE: str = "logs/hotel_ai.log"
    
    # Security
    SECRET_KEY: str
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRATION_MINUTES: int = 60
    
    # CORS
    CORS_ORIGINS: str = "http://localhost:3000,http://localhost:8000"
    
    @property
    def cors_origins_list(self) -> List[str]:
        """Parse CORS origins into a list."""
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",")]
    
    @property
    def redis_url(self) -> str:
        """Build Redis URL."""
        if self.REDIS_PASSWORD:
            return f"redis://:{self.REDIS_PASSWORD}@{self.REDIS_HOST}:{self.REDIS_PORT}/{self.REDIS_DB}"
        return f"redis://{self.REDIS_HOST}:{self.REDIS_PORT}/{self.REDIS_DB}"
    


# Global settings instance
settings = Settings()
