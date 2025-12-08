"""
Semantic cache service for similar query detection.
"""
from typing import Optional, List, Tuple
from datetime import datetime, timedelta
from uuid import UUID
import numpy as np
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession
from backend.models.schema import SemanticCache
from backend.services.openai_service import openai_manager
from backend.config import settings, logger


class SemanticCacheService:
    """Manage semantic caching for similar queries."""
    
    @staticmethod
    async def find_similar_cached_query(
        db: AsyncSession,
        query: str,
        threshold: float = None
    ) -> Optional[Tuple[str, int]]:
        """
        Find cached response for similar query.
        
        Args:
            db: Database session
            query: User query
            threshold: Similarity threshold (0-1)
        
        Returns:
            Tuple of (cached_response, hit_count) or None
        """
        if not settings.ENABLE_SEMANTIC_CACHE:
            return None
        
        threshold = threshold or settings.SEMANTIC_CACHE_SIMILARITY_THRESHOLD
        
        try:
            # Create embedding for query
            embedding_result = await openai_manager.create_embedding(query)
            query_embedding = embedding_result["embedding"]
            
            # Find similar cached queries using cosine similarity
            # Note: pgvector uses <=> operator for cosine distance (0 = identical, 2 = opposite)
            # similarity = 1 - (distance / 2)
            
            result = await db.execute(
                select(
                    SemanticCache.response,
                    SemanticCache.hit_count,
                    SemanticCache.id,
                    SemanticCache.query_embedding.cosine_distance(query_embedding).label("distance")
                )
                .where(SemanticCache.expires_at > datetime.utcnow())
                .order_by("distance")
                .limit(1)
            )
            
            row = result.first()
            
            if row:
                distance = row.distance
                similarity = 1 - (distance / 2)
                
                if similarity >= threshold:
                    # Update hit count
                    cache_result = await db.execute(
                        select(SemanticCache).where(SemanticCache.id == row.id)
                    )
                    cache_entry = cache_result.scalar_one()
                    cache_entry.hit_count += 1
                    await db.commit()
                    
                    logger.info(
                        f"Cache HIT: similarity={similarity:.3f}, hits={row.hit_count + 1}"
                    )
                    
                    return (row.response, row.hit_count + 1)
            
            logger.debug("Cache MISS: No similar query found")
            return None
            
        except Exception as e:
            logger.error(f"Semantic cache lookup error: {e}")
            return None
    
    @staticmethod
    async def cache_query_response(
        db: AsyncSession,
        query: str,
        response: str,
        ttl_hours: int = 1
    ) -> bool:
        """
        Cache query and response.
        
        Args:
            db: Database session
            query: User query
            response: Assistant response
            ttl_hours: Time to live in hours
        
        Returns:
            Success status
        """
        if not settings.ENABLE_SEMANTIC_CACHE:
            return False
        
        try:
            # Create embedding
            embedding_result = await openai_manager.create_embedding(query)
            query_embedding = embedding_result["embedding"]
            
            # Create cache entry
            cache_entry = SemanticCache(
                query_embedding=query_embedding,
                query_text=query,
                response=response,
                hit_count=0,
                expires_at=datetime.utcnow() + timedelta(hours=ttl_hours)
            )
            
            db.add(cache_entry)
            await db.commit()
            
            logger.debug(f"Cached query response (TTL: {ttl_hours}h)")
            return True
            
        except Exception as e:
            logger.error(f"Cache save error: {e}")
            return False
    
    @staticmethod
    async def clear_expired_cache(db: AsyncSession) -> int:
        """
        Clear expired cache entries.
        
        Args:
            db: Database session
        
        Returns:
            Number of entries deleted
        """
        try:
            result = await db.execute(
                select(SemanticCache).where(
                    SemanticCache.expires_at <= datetime.utcnow()
                )
            )
            
            entries = result.scalars().all()
            count = len(entries)
            
            for entry in entries:
                await db.delete(entry)
            
            await db.commit()
            
            if count > 0:
                logger.info(f"Cleared {count} expired cache entries")
            
            return count
            
        except Exception as e:
            logger.error(f"Cache cleanup error: {e}")
            return 0
    
    @staticmethod
    async def get_cache_stats(db: AsyncSession) -> dict:
        """
        Get cache statistics.
        
        Args:
            db: Database session
        
        Returns:
            Stats dictionary
        """
        try:
            from sqlalchemy import func
            
            # Total entries
            total_result = await db.execute(
                select(func.count(SemanticCache.id))
            )
            total = total_result.scalar()
            
            # Active entries
            active_result = await db.execute(
                select(func.count(SemanticCache.id))
                .where(SemanticCache.expires_at > datetime.utcnow())
            )
            active = active_result.scalar()
            
            # Total hits
            hits_result = await db.execute(
                select(func.sum(SemanticCache.hit_count))
            )
            total_hits = hits_result.scalar() or 0
            
            # Top queries
            top_result = await db.execute(
                select(SemanticCache.query_text, SemanticCache.hit_count)
                .where(SemanticCache.expires_at > datetime.utcnow())
                .order_by(SemanticCache.hit_count.desc())
                .limit(5)
            )
            top_queries = [
                {"query": row.query_text[:50], "hits": row.hit_count}
                for row in top_result.all()
            ]
            
            return {
                "total_entries": total,
                "active_entries": active,
                "expired_entries": total - active,
                "total_hits": total_hits,
                "top_queries": top_queries,
            }
            
        except Exception as e:
            logger.error(f"Cache stats error: {e}")
            return {}
