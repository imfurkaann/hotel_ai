"""
Redis connection and caching utilities.
"""
import json
from typing import Optional, Any
from redis.asyncio import Redis
from backend.config import settings, logger


class RedisClient:
    """Redis client wrapper with caching utilities."""
    
    def __init__(self):
        self.redis: Optional[Redis] = None
    
    async def connect(self):
        """Connect to Redis."""
        try:
            self.redis = Redis.from_url(
                settings.redis_url,
                encoding="utf-8",
                decode_responses=True,
                socket_connect_timeout=1.0, # Fast connect timeout
                socket_timeout=1.0          # Fast socket timeout
            )
            await self.redis.ping()
            logger.info("Redis connected successfully")
        except Exception as e:
            self.redis = None
            raise e
    
    async def disconnect(self):
        """Disconnect from Redis."""
        if self.redis:
            await self.redis.close()
            self.redis = None
            logger.info("Redis disconnected")
    
    async def get(self, key: str) -> Optional[Any]:
        """Get value from cache."""
        if not self.redis:
            return None
        try:
            value = await self.redis.get(key)
            if value:
                return json.loads(value)
            return None
        except Exception as e:
            logger.error(f"Redis get error: {e}")
            return None
    
    async def set(
        self,
        key: str,
        value: Any,
        ttl: int = None
    ) -> bool:
        """Set value in cache with optional TTL."""
        if not self.redis:
            return False
        try:
            ttl = ttl or settings.CACHE_TTL_SECONDS
            serialized = json.dumps(value)
            await self.redis.setex(key, ttl, serialized)
            return True
        except Exception as e:
            logger.error(f"Redis set error: {e}")
            return False
    
    async def delete(self, key: str) -> bool:
        """Delete key from cache."""
        if not self.redis:
            return False
        try:
            await self.redis.delete(key)
            return True
        except Exception as e:
            logger.error(f"Redis delete error: {e}")
            return False
    
    async def exists(self, key: str) -> bool:
        """Check if key exists."""
        if not self.redis:
            return False
        try:
            return await self.redis.exists(key) > 0
        except Exception as e:
            logger.error(f"Redis exists error: {e}")
            return False
    
    async def increment(self, key: str, amount: int = 1) -> int:
        """Increment counter."""
        if not self.redis:
            return 0
        try:
            return await self.redis.incrby(key, amount)
        except Exception as e:
            logger.error(f"Redis increment error: {e}")
            return 0
    
    async def get_hash(self, key: str, field: str) -> Optional[str]:
        """Get hash field value."""
        if not self.redis:
            return None
        try:
            return await self.redis.hget(key, field)
        except Exception as e:
            logger.error(f"Redis hget error: {e}")
            return None
    
    async def set_hash(self, key: str, field: str, value: str) -> bool:
        """Set hash field value."""
        if not self.redis:
            return False
        try:
            await self.redis.hset(key, field, value)
            return True
        except Exception as e:
            logger.error(f"Redis hset error: {e}")
            return False


# Global Redis client instance
redis_client = RedisClient()
