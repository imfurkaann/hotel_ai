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
        threshold: float = None,
        language: Optional[str] = None
    ) -> Optional[Tuple[str, int]]:
        """
        Find cached response for similar query.

        Args:
            db: Database session
            query: User query
            threshold: Similarity threshold (0-1)
            language: If given, only match entries cached in this language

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

            # Fetch all active cache entries (matching language if specified)
            stmt = select(SemanticCache).where(SemanticCache.expires_at > datetime.utcnow())
            if language:
                stmt = stmt.where(SemanticCache.language == language)
            result = await db.execute(stmt)
            cache_entries = result.scalars().all()
            
            if not cache_entries:
                logger.debug("Cache MISS: No active cache entries in database")
                return None
                
            import json
            import numpy as np
            
            best_entry = None
            best_similarity = -1.0
            
            vec1 = np.array(query_embedding)
            norm1 = np.linalg.norm(vec1)
            
            for entry in cache_entries:
                try:
                    if isinstance(entry.query_embedding, str):
                        entry_emb = json.loads(entry.query_embedding)
                    else:
                        entry_emb = entry.query_embedding
                    
                    # Calculate cosine similarity
                    vec2 = np.array(entry_emb)
                    dot_product = np.dot(vec1, vec2)
                    norm2 = np.linalg.norm(vec2)
                    
                    similarity = dot_product / (norm1 * norm2) if (norm1 > 0 and norm2 > 0) else 0.0
                    
                    if similarity > best_similarity:
                        best_similarity = similarity
                        best_entry = entry
                except Exception as parse_err:
                    logger.error(f"Error parsing cache embedding: {parse_err}")
                    continue
            
            if best_entry and best_similarity >= threshold:
                # Update hit count
                best_entry.hit_count += 1
                await db.commit()
                
                logger.info(
                    f"Cache HIT: similarity={best_similarity:.3f}, hits={best_entry.hit_count}"
                )
                
                return (best_entry.response, best_entry.hit_count)
            
            logger.debug(f"Cache MISS: Best similarity was {best_similarity:.3f} (threshold: {threshold})")
            return None
            
        except Exception as e:
            logger.error(f"Semantic cache lookup error: {e}")
            return None
    
    @staticmethod
    async def cache_query_response(
        db: AsyncSession,
        query: str,
        response: str,
        ttl_hours: int = 1,
        language: Optional[str] = None
    ) -> bool:
        """
        Cache query and response.

        Args:
            db: Database session
            query: User query
            response: Assistant response
            ttl_hours: Time to live in hours
            language: ISO 639-1 language of the response

        Returns:
            Success status
        """
        if not settings.ENABLE_SEMANTIC_CACHE:
            return False

        try:
            # Create embedding
            embedding_result = await openai_manager.create_embedding(query)
            query_embedding = embedding_result["embedding"]

            import json
            # Store embedding list as a JSON string to match database TEXT column type
            embedding_str = json.dumps(query_embedding)

            # Create cache entry
            cache_entry = SemanticCache(
                query_embedding=embedding_str,
                query_text=query,
                response=response,
                language=language,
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
