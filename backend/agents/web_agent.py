"""
Web Agent - Real-time web search and information retrieval.
"""
from typing import Dict, Any, List, Optional
from backend.agents.base_agent import BaseAgent
from backend.services.openai_service import openai_manager
from backend.config import logger, settings
import aiohttp
import json


class WebAgent(BaseAgent):
    """
    Web search agent for real-time information.
    Uses Tavily API for web search.
    """
    
    def __init__(self, openai_manager):
        super().__init__(
            name="WebAgent",
            model=openai_manager.get_model("web")
        )
        self.openai_manager = openai_manager
        self.tavily_api_key = settings.TAVILY_API_KEY
        
    async def execute(
        self,
        user_message: str,
        conversation_history: List[Dict] = None
    ) -> Dict[str, Any]:
        """
        Execute web search and generate response.
        
        Args:
            user_message: User query
            conversation_history: Conversation context
            
        Returns:
            Response with search results
        """
        try:
            # Check if Tavily API key is available
            if not self.tavily_api_key:
                logger.warning("Tavily API key not configured, using fallback")
                return await self._generate_fallback_response(user_message)
            
            # Perform web search
            search_results = await self._search_web(user_message)
            
            if not search_results:
                return await self._generate_fallback_response(user_message)
            
            # Generate response from search results
            response = await self._generate_response(
                user_message,
                search_results,
                conversation_history
            )
            
            return {
                "agent": self.name,
                "response": response["answer"],
                "sources": search_results,
                "tokens_used": response["tokens_used"],
                "cost": response["cost"],
                "search_query": user_message
            }
            
        except Exception as e:
            logger.error(f"WebAgent error: {str(e)}", exc_info=True)
            return {
                "agent": self.name,
                "error": str(e),
                "response": "Üzgünüm, web araması sırasında bir hata oluştu. Lütfen daha sonra tekrar deneyin."
            }
    
    async def _search_web(self, query: str) -> List[Dict[str, Any]]:
        """
        Search the web using Tavily API with intelligent filtering.
        
        Args:
            query: Search query
            
        Returns:
            List of filtered and ranked search results
        """
        try:
            # Tavily API endpoint
            url = "https://api.tavily.com/search"
            
            headers = {
                "Content-Type": "application/json"
            }
            
            payload = {
                "api_key": self.tavily_api_key,
                "query": query,
                "search_depth": "advanced",  # Advanced search for comprehensive results
                "include_answer": True,
                "include_raw_content": False,
                "max_results": 10,  # Get more results for better filtering
                "include_domains": [],
                "exclude_domains": []
            }
            
            async with aiohttp.ClientSession() as session:
                async with session.post(url, json=payload, headers=headers, timeout=10) as response:
                    if response.status == 200:
                        data = await response.json()
                        
                        # Extract and rank results intelligently
                        raw_results = data.get("results", [])
                        
                        # Filter and score results
                        scored_results = []
                        for result in raw_results:
                            title = result.get("title", "").lower()
                            content = result.get("content", "")
                            url = result.get("url", "").lower()
                            base_score = result.get("score", 0)
                            
                            # Boost score for quality indicators
                            quality_score = base_score
                            
                            # Boost recent/updated content
                            if any(word in title or word in content[:200] for word in ['2024', '2025', 'güncel', 'yeni']):
                                quality_score += 0.15
                            
                            # Boost official/trusted sources
                            if any(domain in url for domain in ['gov.tr', 'bel.tr', 'belediye', 'resmi']):
                                quality_score += 0.2
                            
                            # Boost practical/guide content
                            if any(word in title for word in ['nasıl', 'rehber', 'guide', 'ipucu', 'tavsiye']):
                                quality_score += 0.1
                            
                            # Penalize old/outdated indicators
                            if any(word in content[:200] for word in ['2020', '2019', '2018', 'eski']):
                                quality_score -= 0.15
                            
                            scored_results.append({
                                "title": result.get("title", ""),
                                "url": result.get("url", ""),
                                "content": content[:1000],  # More content for better context
                                "score": result.get("score", 0),
                                "quality_score": quality_score
                            })
                        
                        # Sort by quality score and take top 6
                        scored_results.sort(key=lambda x: x['quality_score'], reverse=True)
                        results = scored_results[:6]
                        
                        logger.info(f"Tavily search returned {len(results)} filtered results (from {len(raw_results)})")
                        return results
                    else:
                        logger.error(f"Tavily API error: {response.status}")
                        return []
                        
        except Exception as e:
            logger.error(f"Web search error: {str(e)}")
            return []
    
    async def _generate_response(
        self,
        query: str,
        search_results: List[Dict[str, Any]],
        conversation_history: List[Dict] = None
    ) -> Dict[str, Any]:
        """
        Generate response from search results using LLM.
        
        Args:
            query: User query
            search_results: Search results from Tavily
            conversation_history: Conversation context
            
        Returns:
            Generated response
        """
        # Format search results with quality scores for context
        context = "\n\n".join([
            f"Kaynak {i+1} (Skor: {r.get('quality_score', r.get('score', 0)):.2f}): {r['title']}\n{r['content']}"
            for i, r in enumerate(search_results)
        ])
        
        system_prompt = """Sen bir otel asistanısın ve misafirlere GÜNCEL, POPÜLER ve DOĞRULANMIŞ bilgiler sağlıyorsun.

Web araması sonuçlarını AKILLI bir şekilde analiz et ve kullanıcının sorusuna TÜRKÇE cevap ver.

KRİTİK KURALLAR:
1. ❌ URL/Link BELİRTME (kullanıcı açıkça istemedikçe)
2. ✅ EN POPÜLER ve EN ÇOK KULLANILAN çözümü ÖNCELİKLE ver
3. ✅ GÜNCEL bilgileri eskiye tercih et (2024-2025)
4. ✅ ÇOĞUNLUĞUN kullandığı yöntem/firma/hizmeti belirt
5. ✅ Fiyat, süre, kalkış yeri gibi PRATİK detayları mutlaka ekle
6. ✅ Birden fazla kaynakta GEÇİYORSA o bilgi daha güvenilir
7. ❌ Tek kaynakta geçen nadir/eski bilgileri verme
8. ✅ Kısa ve net ol (max 100 kelime)

ANALİZ YAKLAŞIMI:
- Kaynaklarda EN ÇOK TEKRAR EDEN bilgiyi bul
- Yüksek skorlu kaynaklara öncelik ver
- Çelişkili bilgiler varsa, çoğunluğun söylediğini seç
- Eski (2023 öncesi) bilgileri görmezden gel

CEVAP FORMATI:
📍 Ana çözüm (en popüler/yaygın yöntem, 1-2 cümle)
⏱️ Pratik bilgiler (süre, fiyat, sıklık, nereden)
💡 Ek seçenek (varsa, kısa)

❌ ASLA YAPMA:
- Link ekleme
- Eski/nadir yöntemler önerme  
- Belirsiz ifadeler kullanma
- Tek kaynağa güvenme"""

        user_prompt = f"Soru: {query}\n\nWeb Araması Sonuçları:\n{context}\n\nCevap:"
        
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ]
        
        response = await self.openai_manager.chat_completion(
            messages=messages,
            model="gpt-4o-mini",
            temperature=0.2,  # Lower temp for more consistent, factual responses
            max_tokens=400  # Shorter, more focused responses
        )
        
        return {
            "answer": response["content"].strip(),
            "tokens_used": response["total_tokens"],
            "cost": response["cost"]
        }
    
    async def _generate_fallback_response(self, query: str) -> Dict[str, Any]:
        """
        Generate fallback response when web search is not available.
        
        Args:
            query: User query
            
        Returns:
            Fallback response
        """
        system_prompt = """Sen bir otel asistanısın. Web araması yapamıyorsun ama genel bilgilerle yardımcı olabilirsin.

TÜRKÇE cevap ver ve şunları söyle:
1. Web araması şu an kullanılamıyor
2. Resepsiyonla iletişime geçmelerini öner
3. Genel tavsiyelerde bulun (varsa)

Kısa ve nazik ol."""

        user_prompt = f"Kullanıcı sorusu: {query}"
        
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ]
        
        response = await self.openai_manager.chat_completion(
            messages=messages,
            model="gpt-4o-mini",
            temperature=0.5,
            max_tokens=200
        )
        
        return {
            "agent": self.name,
            "response": response["content"].strip(),
            "sources": [],
            "tokens_used": response["total_tokens"],
            "cost": response["cost"],
            "fallback": True
        }
