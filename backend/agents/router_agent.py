"""
Router Agent - Intent classification and routing.
"""
from typing import Dict, Any, List
from difflib import SequenceMatcher
from backend.agents.base_agent import BaseAgent
from backend.services.openai_service import openai_manager
from backend.utils.temporal_context import hotel_now_line
from backend.config import logger
import json
import re
import unicodedata


class RouterAgent(BaseAgent):
    """Route user queries to appropriate specialized agents."""
    
    INTENTS = {
        # Greeting & Social
        "simple_greeting": "Basit selamlaşma, teşekkür veya veda (merhaba, teşekkürler, güle güle)",
        
        # Database Queries (Structured Data)
        "restaurant_query": "Restoran bilgisi (isim, konum, saat, mutfak tipi)",
        "bar_query": "Bar bilgisi (isim, konum, saat, bar tipi)",
        "catalog_query": "Cross-domain lookup by product/service name or description",
        "room_query": "Oda bilgisi (tip, fiyat, özellikler)",
        "facility_query": "Tesis bilgisi (havuz, spa, gym, konum, saat)",
        "kids_club_query": "Çocuk kulübü bilgisi (saat, aktiviteler, yaş grubu)",
        "event_query": "Etkinlik bilgisi (isim, saat, konum)",
        "recommendation_query": "Kişiye uygun etkinlik, yeme-içme veya wellness önerisi",
        "service_query": "Hizmet bilgisi (masaj, transfer, çamaşır, room service)",
        "reservation_query": "Rezervasyon sorgusu, kontrol veya oda durumu",
        
        # Document Queries (Unstructured Data - Policies)
        "policy_question": "Otel politikaları (check-in/out, iptal, evcil hayvan, ödeme, yaş sınırı)",
        "package_info": "Paket bilgileri (all inclusive, yarım pansiyon, dahil olanlar)",
        
        # Hybrid Queries
        "hybrid_query": "Hem yapısal veri hem de politika gerektiren sorular",
        
        # Other
        "general_question": "Genel soru veya otel hakkında bilgi",
        "contact_info": "İletişim bilgileri (telefon, email, adres)",
        "web_search": "Güncel bilgi (yol tarifi, ulaşım, hava durumu, gezilecek yerler)",
        "food_image": "Yemek görseli kalori analizi",
        "complaint": "Şikayet veya sorun bildirimi",
    }
    
    _FAST_RESTAURANT_TERMS = (
        "restaurant", "restoran", "restourant", "restraunt", "restorant",
        "a la carte", "alacarte", "snack restaurant",
    )

    @staticmethod
    def _fold(text: str) -> str:
        normalized = unicodedata.normalize("NFKD", (text or "").casefold())
        return "".join(ch for ch in normalized if not unicodedata.combining(ch)).replace("\u0131", "i")

    @classmethod
    def _contains_approx(cls, text: str, targets: tuple[str, ...], threshold: float = 0.78) -> bool:
        folded = cls._fold(text)
        words = re.findall(r"[a-z0-9]+", folded)
        return any(
            target in folded
            or any(SequenceMatcher(None, word, target).ratio() >= threshold for word in words)
            for target in targets
        )

    @staticmethod
    def _fast_result(intent: str, route_to: List[str], reasoning: str) -> Dict[str, Any]:
        return {
            "intent": intent, "confidence": 0.99, "route_to": route_to,
            "reasoning": reasoning, "tokens_saved": True,
            "needs_clarification": False, "clarification_question": "",
            "missing_information": [],
        }

    @classmethod
    def _is_answerable_discovery(cls, message: str) -> bool:
        """Return true when the missing detail is naturally part of the answer."""
        folded = cls._fold(message)
        discovery_markers = (
            "oner", "recommend", "suggest", "nerede", "where", "var mi",
            "hangi", "what", "goster", "show", "bul", "find",
        )
        transaction_markers = (
            "siparis", "order", "rezerv", "book", "ayir", "satin al",
            "purchase", "gonder", "send",
        )
        return (
            any(marker in folded for marker in discovery_markers)
            and not any(marker in folded for marker in transaction_markers)
        )

    @classmethod
    def _is_catalog_lookup(cls, message: str) -> bool:
        """Recognize generic existence lookups without knowing the entity name."""
        folded = cls._fold(message)

        if any(term in folded for term in (
            "rezerv", "reservation", "booking", "siparis", "order",
            "satin al", "purchase",
        )):
            return False

        lookup_markers = (
            r"\bvar mi\b",
            r"\bmevcut mu\b",
            r"\bbulunuyor mu\b",
            r"\bdo you have\b",
            r"\bis there\b",
            r"\bare there\b",
            r"\bavailable\b",
            r"\bne iceriyor\b",
            r"\bicerigi ne\b",
            r"\bicinde ne var\b",
            r"\bhakkinda (?:bilgi|detay)\b",
            r"\bwhat does .+ contain\b",
            r"\b(?:ingredient|ingredients|tell me about)\b",
            r"\b(?:hangi|hangileri|neler)\b",
            r"\b(?:listele|say|isimleri|adlari)\b",
            r"\b(?:cesit|cesitler|cesitleri)\b",
            r"\bnerede\b",
            r"\bwhere (?:can|could|do|is|are|to)\b",
        )
        if not any(re.search(pattern, folded) for pattern in lookup_markers):
            return False

        ignored = {
            "var", "mi", "mu", "mevcut", "bulunuyor", "do", "you", "have",
            "is", "there", "are", "available", "otel", "otelde", "bizde",
            "sizde", "bir", "urun", "urunu", "hizmet", "sey", "menu",
            "menude", "bar", "barda", "pub", "restoran", "restoranda",
            "oda", "servisi", "servisinde", "spa", "aktivite", "etkinlik",
            "ne", "iceriyor", "icerigi", "icinde", "hakkinda", "bilgi",
            "detay", "what", "does", "contain", "contains", "ingredient",
            "ingredients", "tell", "me", "about",
            "hangi", "hangileri", "neler", "listele", "say", "isimleri",
            "adlari", "marka", "markalar", "markalari", "cesit", "cesitler",
            "cesitleri", "adet", "tane", "secenek", "secenekler",
            "nerede", "where", "can", "could", "to", "get", "find",
            "icebilirim", "icilir", "bulabilirim", "bulunur",
        }
        candidates = [
            word for word in re.findall(r"[a-z0-9&]+", folded)
            if (
                word not in ignored
                and not re.fullmatch(
                    r"[a-z0-9]+bar(?:daki|deki|taki|teki|da|de|dan|den)",
                    word,
                )
                and (len(word) >= 2 or "&" in word)
            )
        ]
        return bool(candidates)

    @classmethod
    def is_catalog_lookup(cls, message: str) -> bool:
        """Public predicate shared by orchestration and deterministic routing."""
        return cls._is_catalog_lookup(message)

    @classmethod
    def _deterministic_route(cls, normalized_message: str) -> Dict[str, Any] | None:
        """Route only unmistakable domains; ambiguous text still uses the LLM."""
        folded = cls._fold(normalized_message)

        issue_markers = (
            "sikayet", "sorun", "problem", "ariza", "bozuk", "calismiyor",
            "rahatsiz", "gurultu", "yuksek ses", "ses geliyor", "ses var",
            "siziyor", "akiyor", "koku", "kirli", "complaint", "broken",
            "not working", "noise", "too loud", "leaking", "dirty",
        )
        if any(marker in folded for marker in issue_markers):
            return cls._fast_result(
                "complaint", [], "guest problem requiring reception guidance"
            )

        # Explainable everyday questions are complete even with typos.
        has_how = cls._contains_approx(folded, ("nasil", "how"))
        has_action = cls._contains_approx(
            folded, ("oynanir", "yapilir", "calisir", "play", "work")
        )
        if has_how and has_action:
            return cls._fast_result("general_question", ["grm"], "general how-to question")
        if cls._contains_approx(folded, ("dart",)):
            return cls._fast_result("facility_query", ["db"], "hotel activity lookup")

        if any(term in folded for term in (
            "cocuk kulubu", "kids club", "kid club", "mini club",
        )):
            return cls._fast_result(
                "kids_club_query", ["db"], "explicit kids-club lookup"
            )

        if any(term in folded for term in (
            "havuz", "pool", "plaj", "beach", "sauna", "hamam",
            "steam room", "buhar odasi", "spa",
        )):
            return cls._fast_result(
                "facility_query", ["db"], "explicit hotel-facility lookup"
            )

        if any(term in folded for term in (
            "yakinda", "yakinlarda", "en yakin", "merkez", "avm",
            "mall", "nearby", "downtown", "nasil gider", "how to get",
        )):
            return cls._fast_result(
                "facility_query", ["db"], "nearby guide lookup"
            )
        if any(term in folded for term in (
            "oda servisi", "odama", "odaya", "odana", "room service", "to my room",
        )):
            return cls._fast_result("service_query", ["db"], "room-service request")

        # An explicitly named restaurant/meal is the requested scope. Keep it
        # ahead of the generic product-existence route so empty results can be
        # explained in the correct menu context.
        if any(term in folded for term in cls._FAST_RESTAURANT_TERMS):
            return cls._fast_result(
                "restaurant_query", ["db"], "explicit restaurant scope"
            )
        # In discovery requests the item/venue is the answer, not required input.
        # Known domains take precedence over the generic cross-domain catalog.
        if cls._contains_approx(folded, ("kokteyl", "cocktail")):
            return cls._fast_result("bar_query", ["db"], "cocktail discovery")
        if cls._contains_approx(folded, ("hamburger", "burger")):
            return cls._fast_result("restaurant_query", ["db"], "food venue discovery")
        if cls._contains_approx(folded, ("etkinlik", "aktivite", "event")):
            return cls._fast_result("event_query", ["db"], "event discovery")

        if cls._is_catalog_lookup(folded):
            return cls._fast_result(
                "catalog_query", ["db"], "generic hotel catalog lookup"
            )
        if re.search(r"\b(?:bar|pub)(?:da|de|dan|den)?\b", folded):
            return cls._fast_result("bar_query", ["db"], "bar discovery")

        if any(term in normalized_message for term in cls._FAST_RESTAURANT_TERMS):
            return {
                "intent": "restaurant_query",
                "confidence": 0.99,
                "route_to": ["db"],
                "reasoning": "high-precision restaurant keyword route",
                "tokens_saved": True,
                "needs_clarification": False,
                "clarification_question": "",
                "missing_information": [],
            }
        return None

    def __init__(self):
        super().__init__(
            name="RouterAgent",
            model=openai_manager.get_model("router")
        )
    
    def _create_system_prompt(self) -> str:
        """Create ULTRA-SHORT router system prompt (TOKEN OPTIMIZATION!)."""
        return """Otel soru sınıflandırıcısı. En spesifik intent'i seç:

INTENTS:
- simple_greeting: Sadece selam/teşekkür
- restaurant_query: Restoran (isim, saat, mutfak)
- bar_query: Bar (isim, saat, tip)
- room_query: Oda (tip, fiyat, özellik)
- facility_query: Tesis (havuz, spa, gym, hamam, sauna, plaj, havlu alma saatleri/konumları, saat/ücret bilgileri)
- catalog_query: Cross-domain lookup for any hotel product, service, ingredient, feature, or description
- kids_club_query: Çocuk kulübü (kids club, çocuk aquaparkı, oyun odası, spray action su oyunları saat ve kuralları)
- event_query: Etkinlik (canlı müzik, show vb.)
- recommendation_query: Misafire özel etkinlik/yeme-içme/wellness önerisi
- service_query: Hizmet (oda servisi yemek/içecekleri, odaya bebek yatağı, ekstra havlu/yastık, çamaşır yıkama, ütü, ayakkabı boyama, uyandırma servisi vb. tüm servisler)
- reservation_query: Rezervasyon kontrol veya detayları (oda no, giriş/çıkış tarihleri, soyadı sorguları)
- policy_question: Politika (check-in/out genel saatleri, iptal politikası, evcil hayvan kuralları)
- package_info: Paket (all inclusive kuralları, nelerin dahil olduğu)
- hybrid_query: Yapısal veri + politika (örn: hem fiyat hem iptal kuralı)
- contact_info: Otel genel iletişim bilgisi (telefon, email, whatsapp, adres, wifi adı/şifresi/ücreti)
- web_search: Güncel bilgi (yol tarifi, hava durumu — otel rehberinde olmayan dış konular)
- food_image: Yemek görseli kalori analizi
- complaint: Şikayet veya arıza bildirimi
- general_question: Genel sorular veya otel hakkında bilgi (otelin vizyonu/misyonu/hakkında metni)

KURALLAR:
- En spesifik intent'i seç.
- Wi-Fi adı, şifresi, Wi-Fi ücretsiz mi gibi soruları `contact_info` veya `general_question` olarak sınıflandır ve `db` agent'ına yönlendir (çünkü hotel_info tablosunda wifi bilgileri mevcuttur).
- Hamam, sauna, buhar odası, masaj, plaj havlusu alma yeri veya su sporları kiralama gibi soruları `facility_query` veya `service_query` olarak sınıflandır ve `db` agent'ına yönlendir.
- Odaya bebek yatağı, ekstra yastık, ütü, çamaşır yıkama gibi servis sorularını `service_query` olarak sınıflandır ve `db` agent'ına yönlendir.
- En yakın eczane, market, taksi, ATM, otobüs durağı, hastane veya çevredeki gezilecek yerler (Kemer Marina, Phaselis vb.) sorularını `facility_query` olarak sınıflandır (otel yakın çevre rehberi veritabanındadır); `web_search` SEÇME.
- PRIORITY: Discovery questions are answerable without a chosen venue/item. For requests like "where can I eat a burger", "recommend a cocktail", or "any event now", query DB and present verified options. The venue/item is OUTPUT, never a required user input.
- PRIORITY: Explicit indifference ("herhangi", "fark etmez", "anything") completes the preference; never ask it again.
- PRIORITY: General how-to questions ("dart nasil oynanir") are general_question and need a direct explanation, not hotel location/time clarification.
- Tolerate spelling mistakes and conversational fragments. Ask only when a safe answer or action is genuinely impossible.
- Belirsiz bir isteği tahmin ederek cevaplama. Şu durumlarda needs_clarification=true yap ve tam olarak misafirin SON mesajının dilinde TEK, kısa, hedefli soru yaz:
  * Menü kapsamı belli değilse hangi restoran/bar/oda servisi ve gerekiyorsa hangi öğün olduğunu sor.
  * Kişisel öneride grup/çocuk yaşı, zaman veya ilgi alanı eksikse yalnız eksik tercihleri sor.
  * Rezervasyon sorgusunda rezervasyon kodu ve soyadı birlikte yoksa ikisini iste; telefon/e-posta isteme.
- Saat, fiyat, konum, belirli ürün veya adı verilmiş tesis gibi net sorularda gereksiz netleştirme isteme.
- YALNIZCA JSON döndür: {{"intent":"x","confidence":0.95,"reasoning":"...","needs_clarification":false,"clarification_question":"","missing_information":[]}}"""
    
    async def execute(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Classify intent and route to agents.
        
        Args:
            input_data: {"message": str, "has_image": bool}
        
        Returns:
            {"intent": str, "confidence": float, "route_to": List[str]}
        """
        message = input_data.get("message", "")
        has_image = input_data.get("has_image", False)
        
        message_lower = message.replace('İ', 'i').replace('I', 'ı').lower().strip()
        
        # OPTIMIZED: Exact match greetings (ZERO-COST, NO LLM, NO GRM)
        exact_greetings = {
            "merhaba", "selam", "hello", "hi", "hey",
            "günaydın", "iyi günler", "iyi akşamlar", "iyi geceler",
            "teşekkürler", "teşekkür ederim", "teşekkür", "sağol", "sağolun",
            "thank you", "thanks", "thx",
            "hoşça kal", "görüşürüz", "bye", "goodbye", "güle güle"
        }
        
        # Exact match for ultra-fast zero-cost path
        if message_lower in exact_greetings:
            return {
                "intent": "simple_greeting",
                "confidence": 1.0,
                "route_to": [],  # EMPTY - Direkt orchestrator fast path!
                "message": message,
                "tokens_saved": True,
                "reasoning": "Exact greeting match - zero-cost path"
            }
        
        # Quick rules for simple cases with question words (needs LLM)
        simple_greetings = [
            "merhaba", "selam", "günaydın", "iyi günler", "iyi akşamlar",
            "teşekkür", "teşekkürler", "sağol", "sağolun", "eyvallah",
            "hello", "hi", "thank", "thanks", "bye", "hoşça kal", "görüşürüz"
        ]
        
        # Check simple greetings - must be short AND only greeting words
        is_short = len(message) < 30
        has_greeting = any(greeting in message_lower for greeting in simple_greetings)
        
        # Additional check: if message has question words, it's likely NOT just a greeting
        question_indicators = [
            "nedir", "nasıl", "ne zaman", "kaç", "kaça", "hangi", 
            "var mı", "var mi", "nerede", "ne", "kim", "niçin", "niye"
        ]
        has_question = any(q in message_lower for q in question_indicators)
        
        if has_greeting and is_short and not has_question:
            return {
                "intent": "simple_greeting",
                "confidence": 0.95,
                "route_to": [],  # EMPTY - Fast path!
                "message": message,
                "tokens_saved": True,
                "reasoning": "Short greeting without questions"
            }
        
        # If has image, likely food analysis
        if has_image:
            if any(word in message_lower for word in ["kalori", "yemek", "food", "meal", "analiz"]):
                return {
                    "intent": "food_image",
                    "confidence": 0.95,
                    "route_to": ["vision"],  # Vision agent yeterli, GRM gereksiz
                    "message": message,
                }
        
        fast_route = self._deterministic_route(message_lower)
        if fast_route is not None:
            return {**fast_route, "message": message}

        # For other cases, use LLM classification
        messages = [
            {"role": "system", "content": self._create_system_prompt()},
            {"role": "user", "content": f"{hotel_now_line()}\nMesaj: {message}\nGörsel var mı: {has_image}"}
        ]
        
        response = await self._call_llm(
            messages=messages,
            temperature=0.3,  # Lower temperature for consistent classification
            max_tokens=220,
            response_format={"type": "json_object"},
        )
        
        content = response["content"].strip()
        
        # Parse JSON response
        try:
            # Remove markdown code blocks if present
            if "```json" in content:
                content = content.split("```json")[1].split("```")[0].strip()
            elif "```" in content:
                content = content.split("```")[1].split("```")[0].strip()
            
            result = json.loads(content)
            intent = result.get("intent", "general_question")
            confidence = result.get("confidence", 0.8)
            reasoning = result.get("reasoning", "No reasoning provided")
            needs_clarification = bool(result.get("needs_clarification", False))
            clarification_question = str(result.get("clarification_question") or "").strip()
            missing_information = result.get("missing_information") or []
            if not isinstance(missing_information, list):
                missing_information = []
            if needs_clarification and not clarification_question:
                needs_clarification = False
            if needs_clarification and self._is_answerable_discovery(message):
                logger.info(
                    "Suppressing unnecessary clarification for answerable discovery request"
                )
                needs_clarification = False
                clarification_question = ""
                missing_information = []

            
            # Map intent to agents (ONLY the necessary agents, no extra GRM)
            route_map = {
                # Greetings - Only GRM
                "simple_greeting": ["grm"],
                
                # Database Queries - Only DB (GRM added by orchestrator if needed)
                "restaurant_query": ["db"],
                "bar_query": ["db"],
                "catalog_query": ["db"],
                # No guest-facing room inventory table exists in the live schema.
                # Route to verified policy documents instead of encouraging SQL
                # generation against a table that does not exist.
                "room_query": ["doc"],
                "facility_query": ["db"],
                "kids_club_query": ["db"],
                "event_query": ["db"],
                "recommendation_query": ["db"],
                "service_query": ["db"],
                "reservation_query": ["db"],
                
                # Document Queries - Only DOC
                "policy_question": ["db", "doc"],
                "package_info": ["doc"],
                
                # Hybrid Queries - Both DB and DOC
                "hybrid_query": ["db", "doc"],
                
                # Other Intents
                "general_question": ["db", "doc"],
                "contact_info": ["db"],
                "web_search": ["web"],
                "food_image": ["vision"],
                "complaint": ["grm"],
            }
            
            route_to = [] if needs_clarification else route_map.get(intent, ["grm"])
            
            return {
                "intent": intent,
                "confidence": confidence,
                "route_to": route_to,
                "message": message,
                "reasoning": reasoning,
                "needs_clarification": needs_clarification,
                "clarification_question": clarification_question,
                "missing_information": missing_information,
            }
            
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse router response: {content}")
            
            # Fallback to general question
            return {
                "intent": "general_question",
                "confidence": 0.5,
                "route_to": ["grm"],
                "message": message,
                "error": "Parse error, using fallback",
            }
