"""
Document Agent - RAG system for policy queries.
Uses semantic search to find relevant information from hotel documents.
"""
from typing import Dict, Any, List, Optional
from datetime import datetime
from pathlib import Path
import json
import numpy as np
from sqlalchemy import select, func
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
            start_time = datetime.utcnow()
            
            # Generate query embedding
            query_embedding = await self._generate_embedding(user_message)
            
            # Search relevant documents
            relevant_docs = await self._semantic_search(query_embedding, top_k=3)
            
            if not relevant_docs:
                return {
                    "agent": self.agent_name,
                    "documents_found": 0,
                    "answer": "Üzgünüm, bu konuda dokümanlarımızda bilgi bulamadım. Daha spesifik bir soru sorabilir misiniz?",
                    "execution_time": (datetime.utcnow() - start_time).total_seconds(),
                    "tokens_used": 0,
                    "cost": 0.0
                }
            
            # Generate answer using retrieved documents
            answer_result = await self._generate_answer(user_message, relevant_docs)
            
            execution_time = (datetime.utcnow() - start_time).total_seconds()
            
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
                "answer": answer_result["answer"],
                "execution_time": execution_time,
                "tokens_used": answer_result.get("tokens_used", 0),
                "cost": answer_result.get("cost", 0.0),
                "top_similarity": relevant_docs[0]["similarity"] if relevant_docs else 0.0,
                "total_chunks_searched": answer_result.get("total_chunks", 0)
            }
            
            logger.info(f"DocumentAgent completed in {execution_time:.2f}s, found {len(relevant_docs)} docs")
            return response
            
        except Exception as e:
            logger.error(f"DocumentAgent error: {str(e)}", exc_info=True)
            return {
                "agent": self.agent_name,
                "error": str(e),
                "documents_found": 0,
                "answer": f"Üzgünüm, doküman araması sırasında bir hata oluştu: {str(e)}"
            }
    
    async def _generate_embedding(self, text: str) -> List[float]:
        """Generate embedding for text query."""
        response = await self.openai_manager.generate_embeddings([text])
        return response["embeddings"][0]
    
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
            model="gpt-4o-mini",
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
        chunk_overlap: int = 150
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
        
        # Store chunks in database
        async with AsyncSessionLocal() as db:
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
