"""
Web Agent - Real-time web search and information retrieval.
"""
from typing import Dict, Any, List, Optional
import asyncio
import aiohttp
import json
from datetime import datetime
from backend.agents.base_agent import BaseAgent
from backend.services.openai_service import openai_manager
from backend.config import logger, settings


class WebAgent(BaseAgent):
    """
    Web search agent for real-time information.
    Uses Tavily API for web search with query expansion and parallel execution.
    """
    
    def __init__(self, openai_manager_instance):
        super().__init__(
            name="WebAgent",
            model=openai_manager_instance.get_model("web")
        )
        self.openai_manager = openai_manager_instance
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
            
            # Perform query expansion
            queries = await self._expand_queries(user_message, conversation_history)
            logger.info(f"WebAgent expanded queries: {queries}")
            
            # Perform web search in parallel
            search_results = await self._search_web(queries)
            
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
            
    async def _expand_queries(
        self,
        user_message: str,
        conversation_history: List[Dict] = None
    ) -> List[str]:
        """
        Generate 2 targeted web search queries from user message.
        """
        system_prompt = """Sen bir otel asistanısın. Kullanıcı sorusuna internette arama yaparak en spesifik, doğru ve pratik bilgileri bulmak istiyorsun.
Kullanıcının sorusunu analiz et ve bu soruya yanıt bulmak için kullanılacak en iyi 2 farklı arama motoru sorgusu üret (Türkçe).

Sorgular:
- Kısa ve arama motorlarının (Google, Tavily vb.) anlayacağı anahtar kelimelerden oluşmalıdır.
- Soru eki, selamlaşma veya gereksiz bağlaçlar İÇERMEMELİDİR.
- Spesifik detayları (ulaşım hatları, duraklar, güncel saatler, fiyatlar, lokasyonlar) hedeflemelidir.

Örnek Kullanıcı Sorusu: "Antalya'dan Kemer'e nasıl gidebilirim?"
Sorgu listesi formatında dön:
["antalya kemer otobüs dolmuş durakları nereden kalkıyor", "antalya kemer deniz otobüsü saatleri güzergahı"]

JSON formatında yanıt ver:
{
  "queries": ["sorgu 1", "sorgu 2"]
}"""
        
        user_prompt = f"Kullanıcı Sorusu: {user_message}"
        if conversation_history:
            recent_history = conversation_history[-2:]
            user_prompt = f"Bağlam: {recent_history}\nKullanıcı Sorusu: {user_message}"
            
        try:
            response = await self.openai_manager.chat_completion(
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                model=self.model,  # Central model profile; measured by golden evals
                temperature=0.2,
                max_tokens=150,
                response_format={"type": "json_object"}
            )
            
            result = json.loads(response["content"].strip())
            queries = result.get("queries", [])
            
            if not queries:
                return [user_message]
            return queries[:2]
            
        except Exception as e:
            logger.error(f"Query expansion error: {e}")
            return [user_message]
            
    async def _search_web(self, queries: List[str]) -> List[Dict[str, Any]]:
        """
        Search the web using Tavily API in parallel for multiple queries.
        """
        tasks = []
        for q in queries:
            tasks.append(self._single_search(q))
            
        results_list = await asyncio.gather(*tasks)
        
        # Merge results and de-duplicate by URL
        seen_urls = set()
        merged_results = []
        
        for search_results in results_list:
            for r in search_results:
                url = r.get("url", "").lower()
                if url not in seen_urls:
                    seen_urls.add(url)
                    merged_results.append(r)
                    
        # Sort by quality score
        merged_results.sort(key=lambda x: x.get('quality_score', 0), reverse=True)
        
        logger.info(f"Tavily search returned {len(merged_results)} merged results from parallel queries.")
        return merged_results[:8]  # Take top 8 results

    async def _single_search(self, query: str) -> List[Dict[str, Any]]:
        """Perform a single Tavily search and return scored results."""
        try:
            url = "https://api.tavily.com/search"
            headers = {
                "Content-Type": "application/json"
            }
            payload = {
                "api_key": self.tavily_api_key,
                "query": query,
                "search_depth": "advanced",
                "include_answer": True,
                "include_raw_content": False,
                "max_results": 6,
                "include_domains": [],
                "exclude_domains": []
            }
            
            async with aiohttp.ClientSession() as session:
                async with session.post(url, json=payload, headers=headers, timeout=10) as response:
                    if response.status == 200:
                        data = await response.json()
                        raw_results = data.get("results", [])
                        
                        scored_results = []
                        for result in raw_results:
                            title = result.get("title", "").lower()
                            content = result.get("content", "")
                            res_url = result.get("url", "").lower()
                            base_score = result.get("score", 0)
                            
                            quality_score = base_score
                            
                            # Boost recent content
                            if any(word in title or word in content[:200] for word in ['2024', '2025', '2026', 'güncel', 'yeni']):
                                quality_score += 0.20
                            
                            # Boost official sources
                            if any(domain in res_url for domain in ['gov.tr', 'bel.tr', 'belediye', 'resmi']):
                                quality_score += 0.25
                            
                            # Boost guides
                            if any(word in title for word in ['nasıl', 'rehber', 'guide', 'ipucu', 'tavsiye']):
                                quality_score += 0.10
                            
                            # Penalize outdated
                            if any(word in content[:200] for word in ['2020', '2019', '2018', 'eski']):
                                quality_score -= 0.20
                            
                            scored_results.append({
                                "title": result.get("title", ""),
                                "url": result.get("url", ""),
                                "content": content[:1200],  # More context
                                "score": base_score,
                                "quality_score": quality_score
                            })
                        return scored_results
                    else:
                        logger.error(f"Tavily API error for query '{query}': {response.status}")
                        return []
                        
        except Exception as e:
            logger.error(f"Single web search error for query '{query}': {str(e)}")
            return []
            
    async def _generate_response(
        self,
        query: str,
        search_results: List[Dict[str, Any]],
        conversation_history: List[Dict] = None
    ) -> Dict[str, Any]:
        """
        Generate response from search results using advanced LLM.
        """
        context = "\n\n".join([
            f"Kaynak {i+1} (Skor: {r.get('quality_score', r.get('score', 0)):.2f}): {r['title']}\n{r['content']}"
            for i, r in enumerate(search_results)
        ])
        
        system_prompt = """Sen otel misafirleri için internetten güncel araştırma yapan profesyonel bir yapay zeka asistanısın.
Misafirler sana yerel ulaşım, turistik mekanlar, restoran önerileri, etkinlikler, hava durumu veya genel güncel konular hakkında her türlü soruyu sorabilir.

Web araması sonuçlarını analiz et ve kullanıcının sorusuna TÜRKÇE olarak, son derece SPESİFİK, DOĞRU ve DETAYLI bir yanıt hazırla.

TEMEL YÖNERGELER:
1. 🎯 GENEL CÜMLELERDEN KAÇIN: "Fiyatlar değişebilir", "saatler siteden kontrol edilmelidir" gibi misafire faydası olmayan yuvarlak cümleler kurmak yerine, kaynaklarda bulduğun net hat kodlarını, durak isimlerini, adresleri, açılış-kapanış saatlerini, bilet ücretlerini ve güncel tarihleri ver.
2. 🗂️ DİNAMİK YAPILANDIRMA: Yanıtını sorunun türüne uygun başlıklar ve ilgili emojiler (Örn: 📍, ⏱️, 💰, 🏛️, 🌤️, 🍽️) kullanarak düzenle. Sabit tek bir şablon kullanma, sorunun türüne göre en anlamlı başlıkları kendin seç.
   * Ulaşım için: Kalkış noktası/durağı, hat numarası, sefer sıklığı, yolculuk süresi ve tahmini ücretler.
   * Müze/Mekan için: Giriş ücretleri, ziyaret saatleri, konum, adres ve öne çıkan özellikler.
   * Hava durumu/Etkinlik için: Tarih, saat, hava derecesi, hava durumu koşulları veya etkinlik konumu, bilet fiyatı/durumu.
   * Öneriler için: Mekan isimleri, neyiyle ünlü olduğu, ortalama fiyat veya lokasyon bilgisi.
3. ❌ URL/LİNK VERME: Misafir açıkça istemedikçe yanıtlarda internet linki veya web adresi paylaşma.
4. ⏱️ GÜNCELLİK: Arama sonuçlarında 2024-2026 yıllarına ait en güncel verileri tercih et. Eski tarihli (2023 öncesi) verileri dikkate alma.
5. 🤝 ÜSLUP: Resmi, kibar ve konuksever bir dil kullan. Net ve okuması kolay bir düzen (bullet points) tercih et."""

        user_prompt = f"Soru: {query}\n\nWeb Araması Sonuçları:\n{context}\n\nCevap:"
        
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ]
        
        response = await self.openai_manager.chat_completion(
            messages=messages,
            model=self.model,  # Uses get_model("web") configured to gpt-4o
            temperature=0.2,
            max_tokens=600  # Increased for detailed responses
        )
        
        return {
            "answer": response["content"].strip(),
            "tokens_used": response["total_tokens"],
            "cost": response["cost"]
        }
        
    async def _generate_fallback_response(self, query: str) -> Dict[str, Any]:
        """
        Generate fallback response when web search is not available.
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
            model=self.model,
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
