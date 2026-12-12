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
        # Old deployments still set keys of the removed agent system.
        extra="ignore",
    )
    
    # Application
    APP_NAME: str = "Hotel AI Assistant"
    APP_VERSION: str = "1.0.0"
    # "production" hides the API docs.
    ENVIRONMENT: str = "development"
    # True logs every SQL statement, guest messages included. Keep False in production.
    DEBUG: bool = False
    API_HOST: str = "0.0.0.0"
    API_PORT: int = 8000
    
    # Database
    DATABASE_URL: str
    # Read-only user for hotel data and reservations; empty uses DATABASE_URL.
    SOURCE_DATABASE_URL: str = ""
    DATABASE_POOL_SIZE: int = 20
    DATABASE_MAX_OVERFLOW: int = 10
    
    # External API Keys & Secrets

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
    OPENAI_MODEL_EMBEDDING: str = "text-embedding-3-small"
    # Sent to gpt-5* models: none | minimal | low | medium | high | xhigh
    OPENAI_REASONING_EFFORT: str = "none"
    
    # The guest assistant
    ASSISTANT_MODEL: str = "gpt-6-luna"
    # Reasoning effort for turns the model itself marks as complex. Empty: never.
    COMPLEX_REASONING_EFFORT: str = "low"
    
    # Cache Settings
    CACHE_TTL_SECONDS: int = 300
    
    # Session Management
    SESSION_TIMEOUT_MINUTES: int = 30
    MAX_HISTORY_MESSAGES: int = 8  # Earlier turns sent to the model; follow-ups need them

    # Hotel Localization
    HOTEL_TIMEZONE: str = "Europe/Istanbul"
    HOTEL_CITY: str = "Kemer"
    HOTEL_LATITUDE: float = 36.6000
    HOTEL_LONGITUDE: float = 30.5600
    # The hotel's own e-mail or web address; MET Norway requires it. Empty: no weather.
    WEATHER_CONTACT: str = ""

    # Web search (paid per call). Domains are comma separated; empty allows every site.
    WEB_SEARCH_ENABLED: bool = True
    WEB_SEARCH_DOMAINS: str = ""
    WEB_SEARCH_DAILY_LIMIT: int = 5
    
    # Logging
    LOG_LEVEL: str = "INFO"
    LOG_FILE: str = "logs/hotel_ai.log"
    
    # Security
    SECRET_KEY: str
    # Needed to read or delete conversations (X-Admin-Key header). Empty: nobody can.
    ADMIN_API_KEY: str = ""
    # POSTs per minute per address on /api. 0 disables. Hotel Wi-Fi puts every
    # guest behind one address, so this is a flood stop, not a per-guest quota.
    RATE_LIMIT_PER_MINUTE: int = 120
    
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
