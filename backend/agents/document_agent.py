"""
Document Agent - RAG system for policy queries.
Uses semantic search to find relevant information from hotel documents.
"""
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone
from pathlib import Path
import json
import numpy as np
from sqlalchemy import delete, select, func
from sqlalchemy.ext.asyncio import AsyncSession

from backend.agents.base_agent import BaseAgent
from backend.models.database import AsyncSessionLocal
from backend.models.schema import Document
from backend.config import logger, settings


class DocumentAgent(BaseAgent):
    """
    Document agent for RAG (Retrieval-Augmented Generation).
    Searches hotel policy documents using semantic search.
    """
    
    _LOCAL_DOCUMENTS = {
        "cancellation_policy": "cancellation_policy.txt",
        "checkin_policy": "checkin_checkout_policy.txt",
        "package_info": "all_inclusive_package.txt",
    }
    _LOCAL_TRIGGERS = {
        "cancellation_policy": (
            "cancel", "cancellation", "iptal", "storn", "annulation",
            "отмен", "إلغاء",
        ),
        "checkin_policy": (
            "check-in", "check in", "checkout", "check-out", "check out",
            "giris", "cikis", "giriş", "çıkış", "anreise", "abreise",
            "заезд", "выезд", "الوصول", "المغادرة",
            "arrivee", "depart", "arrivée", "départ",
        ),
        "package_info": (
            "all inclusive", "all-inclusive", "her sey dahil", "her şey dahil",
            "paket", "package", "included", "inclusive", "premium", "room service",
            "alles inklusive", "enthalten", "пакет", "включ",
            "شامل", "مشمول", "tout compris", "inclus",
        ),
    }

    def __init__(self, openai_manager_instance):
        super().__init__(name="DocumentAgent", model=None)
        self.openai_manager = openai_manager_instance
        self.agent_name = "document_agent"
    
    async def execute(self, user_message: str, conversation_history: List[Dict] = None) -> Dict[str, Any]:
        """
        Execute document search and generate response.
        
        Args:
            user_message: User's query
            conversation_history: Previous conversation context
            
        Returns:
            Dictionary with search results and answer
        """
        try:
            logger.info(f"DocumentAgent executing query: {user_message[:100]}")
            start_time = datetime.now(timezone.utc)
            
            # High-confidence policy/package queries use version-controlled local
            # documents first. This is faster, costs nothing and remains correct
            # when the embedding table is empty, stale or temporarily unavailable.
            relevant_docs = self._local_search(user_message)
            if relevant_docs:
                embedding_result = {"tokens": 0, "cost": 0.0}
            else:
                embedding_result = await self._generate_embedding(user_message)
                query_embedding = embedding_result["embedding"]
                relevant_docs = await self._semantic_search(query_embedding, top_k=3)
            
            if not relevant_docs:
                return {
                    "agent": self.agent_name,
                    "documents_found": 0,
                    "answer": "\u00dczg\u00fcn\u00fcm, bu konuda do\u011frulanm\u0131\u015f bir dok\u00fcman bulamad\u0131m. L\u00fctfen resepsiyondan teyit edin.",
                    "execution_time": (datetime.now(timezone.utc) - start_time).total_seconds(),
                    "tokens_used": embedding_result.get("tokens", 0),
                    "cost": embedding_result.get("cost", 0.0)
                }
            
            # Return raw source excerpts; the GRM performs the only answer-generation call.
            
            execution_time = (datetime.now(timezone.utc) - start_time).total_seconds()
            
            response = {
                "agent": self.agent_name,
                "documents_found": len(relevant_docs),
                "relevant_docs": [
                    {
                        "category": doc["category"],
                        "similarity": doc["similarity"],
                        "content_preview": doc["content"][:200] + "..."
                    }
                    for doc in relevant_docs
                ],
                "answer": "Relevant hotel document excerpts retrieved.",
                "documents": [
                    {
                        "category": doc["category"],
                        "content": doc["content"][:1200],
                        "similarity": doc["similarity"],
                        "metadata": doc.get("metadata") or {},
                    }
                    for doc in relevant_docs[:3]
                ],
                "execution_time": execution_time,
                "tokens_used": embedding_result.get("tokens", 0),
                "cost": embedding_result.get("cost", 0.0),
                "top_similarity": relevant_docs[0]["similarity"] if relevant_docs else 0.0,
                "total_chunks_searched": len(relevant_docs)
            }
            
            logger.info(f"DocumentAgent completed in {execution_time:.2f}s, found {len(relevant_docs)} docs")
            return response
            
        except Exception as e:
            logger.error(f"DocumentAgent error: {str(e)}", exc_info=True)
            return {
                "agent": self.agent_name,
                "error": str(e),
                "documents_found": 0,
                "answer": "\u00dczg\u00fcn\u00fcm, dok\u00fcman aramas\u0131na \u015fu anda eri\u015filemiyor. L\u00fctfen resepsiyondan teyit edin."
            }
    
    @staticmethod
    def _normalize_query(text: str) -> str:
        import unicodedata
        normalized = unicodedata.normalize("NFKD", (text or "").casefold())
        return "".join(char for char in normalized if not unicodedata.combining(char))

    def _local_search(self, user_message: str) -> List[Dict[str, Any]]:
        """Return a focused excerpt from a checked-in hotel source document."""
        normalized = self._normalize_query(user_message)
        category = next(
            (
                name for name, triggers in self._LOCAL_TRIGGERS.items()
                if any(self._normalize_query(trigger) in normalized for trigger in triggers)
            ),
            None,
        )
        if category is None:
            return []

        source_path = Path(__file__).resolve().parents[2] / "data" / "documents" / self._LOCAL_DOCUMENTS[category]
        if not source_path.exists():
            logger.error("Verified local document is missing: %s", source_path)
            return []

        content = source_path.read_text(encoding="utf-8")
        markers = []
        if category == "package_info":
            subtopics = (
                (("premium", "import", "ithal", "importiert", "импорт", "مستورد"), "Dahil OLMAYAN"),
                (("room service", "oda servisi", "zimmerservice", "обслуживание"), "Oda servisi"),
                (("motor", "jet ski", "parasailing"), "Motorlu"),
                (("breakfast", "kahvalti", "kahvaltı", "fruhstuck", "frühstück", "завтрак", "فطور"), "Kahvaltı"),
                (("aquapark", "water slide", "su kaydirak", "su kaydırak"), "Çocuk aquaparkı"),
            )
            for triggers, marker in subtopics:
                if any(self._normalize_query(trigger) in normalized for trigger in triggers):
                    markers.append(marker)
                    break
        elif category == "checkin_policy":
            checkout_terms = (
                "checkout", "check out", "check-out", "cikis", "abreise",
                "выезд", "المغادرة", "depart",
            )
            if any(self._normalize_query(term) in normalized for term in checkout_terms):
                markers.append("## Check-Out")

        marker_index = next((content.find(marker) for marker in markers if content.find(marker) >= 0), 0)
        start = max(0, marker_index - 250)
        excerpt = content[start:start + 1400].strip()
        return [{
            "id": f"local:{category}",
            "content": excerpt,
            "category": category,
            "metadata": {"source": "version_controlled_local", "verified": True},
            "similarity": 1.0,
        }]

    async def _generate_embedding(self, text: str) -> Dict[str, Any]:
        """Generate a query embedding and retain its usage metadata."""
        response = await self.openai_manager.generate_embeddings([text])
        return {
            "embedding": response["embeddings"][0],
            "tokens": response.get("tokens", 0),
            "cost": response.get("cost", 0.0),
        }

    async def _semantic_search(
        self,
        query_embedding: List[float],
        top_k: int = 5,  # OPTIMIZATION: Reduced from 5 to 3 (faster processing)
        similarity_threshold: float = 0.35  # OPTIMIZATION: Increased from 0.35 to 0.40 (better matches)
    ) -> List[Dict[str, Any]]:
        """
        Search documents using cosine similarity.
        
        Args:
            query_embedding: Query vector
            top_k: Number of results to return
            similarity_threshold: Minimum similarity score
            
        Returns:
            List of relevant documents with similarity scores
        """
        async with AsyncSessionLocal() as db:
            # Get all documents
            result = await db.execute(select(Document))
            documents = result.scalars().all()
            
            if not documents:
                logger.warning("No documents found in database")
                return []
            
            logger.info(f"Searching through {len(documents)} document chunks")
            
            # Calculate cosine similarity for each document
            all_scores = []
            similarities = []
            for doc in documents:
                # Parse embedding from JSON/string format
                if isinstance(doc.embedding, str):
                    doc_embedding = json.loads(doc.embedding)
                else:
                    doc_embedding = doc.embedding
                
                # Calculate cosine similarity
                similarity = self._cosine_similarity(query_embedding, doc_embedding)
                all_scores.append((doc.category, similarity))
                
                if similarity >= similarity_threshold:
                    similarities.append({
                        "id": str(doc.id),
                        "content": doc.content,
                        "category": doc.category,
                        "metadata": doc.meta_data,
                        "similarity": float(similarity)
                    })
            
            # Log top 5 scores for debugging
            all_scores.sort(key=lambda x: x[1], reverse=True)
            logger.info(f"Top 5 similarity scores: {[(cat, f'{score:.3f}') for cat, score in all_scores[:5]]}")
            
            # Sort by similarity and return top_k
            similarities.sort(key=lambda x: x["similarity"], reverse=True)
            logger.info(f"Found {len(similarities)} docs above threshold {similarity_threshold}, returning top {top_k}")
            if similarities:
                logger.info(f"Top match: category={similarities[0]['category']}, similarity={similarities[0]['similarity']:.3f}")
            return similarities[:top_k]
    
    def _cosine_similarity(self, vec1: List[float], vec2: List[float]) -> float:
        """Calculate cosine similarity between two vectors."""
        vec1_np = np.array(vec1)
        vec2_np = np.array(vec2)
        
        dot_product = np.dot(vec1_np, vec2_np)
        norm1 = np.linalg.norm(vec1_np)
        norm2 = np.linalg.norm(vec2_np)
        
        if norm1 == 0 or norm2 == 0:
            return 0.0
        
        return dot_product / (norm1 * norm2)
    
    async def _generate_answer(
        self,
        user_query: str,
        relevant_docs: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        Generate answer using retrieved documents.
        
        Args:
            user_query: User's question
            relevant_docs: List of relevant document chunks
            
        Returns:
            Generated answer with metadata
        """
        # OPTIMIZATION: Use top 2 docs, shorter content (500 chars)
        top_docs = relevant_docs[:2]
        context = "\n\n".join([
            f"[{doc['category']}]\n{doc['content'][:500]}"
            for doc in top_docs
        ])
        
        # OPTIMIZATION: Shorter, more direct prompt
        system_prompt = """Otel dokümanı kullanarak KISA cevap ver.

- SADECE verilen bilgiyi kullan
- 2-3 cümle max
- Net ve doğru"""

        user_prompt = f"Soru: {user_query}\n\nDok:\n{context}\n\nCevap:"

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ]
        
        response = await self.openai_manager.chat_completion(
            messages=messages,
            model=self.model,
            temperature=0.1,  # OPTIMIZATION: 0.3 -> 0.1 (faster)
            max_tokens=400  # OPTIMIZATION: 800 -> 400 (shorter responses)
        )
        
        return {
            "answer": response["content"],
            "tokens_used": response["total_tokens"],
            "cost": response["cost"],
            "total_chunks": len(relevant_docs)
        }
    
    async def ingest_document(
        self,
        content: str,
        category: str,
        metadata: Optional[Dict[str, Any]] = None,
        chunk_size: int = 800,
        chunk_overlap: int = 150,
        replace_existing: bool = True,
    ) -> int:
        """
        Ingest a document into the database.
        
        Args:
            content: Document text content
            category: Document category (policy, faq, menu, etc.)
            metadata: Additional metadata
            chunk_size: Size of text chunks
            chunk_overlap: Overlap between chunks
            
        Returns:
            Number of chunks created
        """
        # Split document into chunks
        chunks = self._split_text(content, chunk_size, chunk_overlap)
        
        # Generate embeddings for all chunks
        embeddings_response = await self.openai_manager.generate_embeddings(chunks)
        embeddings = embeddings_response["embeddings"]
        
        # Store chunks atomically. Re-ingestion replaces the category instead of
        # silently duplicating chunks and degrading retrieval quality.
        async with AsyncSessionLocal() as db:
            if replace_existing:
                await db.execute(delete(Document).where(Document.category == category))
            for i, (chunk, embedding) in enumerate(zip(chunks, embeddings)):
                # Convert embedding list to JSON string for database storage
                embedding_data = json.dumps(embedding)
                
                doc = Document(
                    content=chunk,
                    embedding=embedding_data,
                    category=category,
                    meta_data=metadata or {}
                )
                db.add(doc)
            
            await db.commit()
        
        logger.info(f"Ingested {len(chunks)} chunks from category '{category}'")
        return len(chunks)
    
    def _split_text(
        self,
        text: str,
        chunk_size: int = 1000,
        chunk_overlap: int = 200
    ) -> List[str]:
        """
        Split text into overlapping chunks.
        
        Args:
            text: Text to split
            chunk_size: Target size of each chunk
            chunk_overlap: Overlap between chunks
            
        Returns:
            List of text chunks
        """
        # Split by paragraphs first
        paragraphs = text.split('\n\n')
        
        chunks = []
        current_chunk = ""
        
        for para in paragraphs:
            # If adding this paragraph exceeds chunk_size, save current and start new
            if len(current_chunk) + len(para) > chunk_size and current_chunk:
                chunks.append(current_chunk.strip())
                # Keep overlap from the end
                current_chunk = current_chunk[-chunk_overlap:] + "\n\n" + para
            else:
                current_chunk += "\n\n" + para if current_chunk else para
        
        # Add the last chunk
        if current_chunk:
            chunks.append(current_chunk.strip())
        
        return chunks
