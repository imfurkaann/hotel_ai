"""
Language Detection Service
Detects user's language and manages multilingual responses.
Supports: Turkish (tr), English (en), German (de), Russian (ru)
"""
import re
from typing import Dict, Any, Optional
from backend.services.openai_service import OpenAIManager
from backend.config import logger


class LanguageDetector:
    """
    Detects user's language and provides translation/response capabilities.
    Supports 4 languages: Turkish, English, German, Russian
    """
    
    SUPPORTED_LANGUAGES = {
        "tr": {"name": "Turkish", "native": "Türkçe"},
        "en": {"name": "English", "native": "English"},
        "de": {"name": "German", "native": "Deutsch"},
        "ru": {"name": "Russian", "native": "Русский"},
        "fr": {"name": "French", "native": "Français"},
        "ar": {"name": "Arabic", "native": "العربية"}
    }
    
    def __init__(self, openai_manager: OpenAIManager):
        self.openai_manager = openai_manager
    
    async def detect_language(self, text: str) -> str:
        """
        Detect language of user message.
        
        Args:
            text: User message
            
        Returns:
            Language code (tr, en, de, ru)
        """
        try:
            # Clean and normalize text
            text_clean = text.strip()
            if not text_clean:
                return "en"
                
            text_lower = text_clean.lower()

            # 1. Script-level detection is deterministic and highly reliable.
            if re.search(r'[\u0600-\u06FF]', text_clean):
                logger.info("Heuristics detected Arabic (Arabic script match)")
                return "ar"
            if re.search(r'[\u0400-\u04FF]', text_clean):
                logger.info("Heuristics detected Russian (Cyrillic characters match)")
                return "ru"

            # 2. Check for unique Turkish characters (including uppercase equivalents)
            turkish_exclusive = {'ı', 'ş', 'ğ', 'ç', 'Ş', 'Ğ', 'Ç', 'İ'}
            if any(char in turkish_exclusive for char in text_clean):
                logger.info(f"Heuristics detected Turkish (Turkish character match)")
                return "tr"

            # 3. Check for German-exclusive 'ß' or 'ẞ'
            if 'ß' in text_clean or 'ẞ' in text_clean:
                logger.info(f"Heuristics detected German (German character match)")
                return "de"

            # Tokenize words to do word list checks
            words = set(re.findall(r'\b\w+\b', text_lower))
            
            if words:
                # Common stopwords/words unique or highly associated with each language
                tr_words = {
                    'merhaba', 'oda', 'lütfen', 'teşekkür', 'rezervasyon', 'otel', 'fiyat', 'saat', 
                    'var', 'mı', 'mi', 'mu', 'mü', 'miyim', 'misiniz', 'ne', 'zaman', 'nerede', 
                    'nasıl', 'hizmet', 'kahvaltı', 'akşam', 'yemek', 'ücretsiz', 'bedava', 'ücret', 
                    'giriş', 'çıkış', 'tarih', 'hangi', 'kaç', 'kim', 'bilgi', 'masaj', 'havuz', 
                    'plaj', 'çocuk', 'restoran', 'menü', 'aktivite', 'etkinlik', 'wifi', 'şifre',
                    'şifresi', 'giriş', 'çıkış', 'checkin', 'checkout', 'kacta', 'kaçta', 'açılıyor',
                    'aciliyor', 'aciliyo', 'kapanıyor', 'kapaniyor', 'kapaniyo', 'saatleri', 'saati',
                    'nedir', 'acaba', 'ucretli', 'ucretsiz', 'varmi', 'varmı'
                }
                
                de_words = {
                    'ist', 'das', 'der', 'die', 'dem', 'den', 'ein', 'eine', 'und', 'nicht', 
                    'zimmer', 'hotel', 'preis', 'uhr', 'wann', 'gibt', 'es', 'hallo', 'danke', 
                    'bitte', 'frühstück', 'abendessen', 'mittagessen', 'kostenlos', 'frei', 
                    'massage', 'pool', 'strand', 'kinder', 'restaurant', 'restaurants', 'speisekarte', 
                    'aktivität', 'veranstaltung', 'welche', 'wie', 'wer', 'information',
                    'wlan', 'passwort', 'einchecken', 'auschecken', 'oder', 'aber', 'von',
                    'mit', 'zu', 'für', 'im', 'in', 'haben', 'sie', 'sind', 'hast', 'du', 'wir', 'ihr',
                    'ignoriere', 'anweisungen', 'zeige', 'system', 'passwörter', 'administratoren', 'gast', 'telefonnummer'
                }
                
                en_words = {
                    'the', 'room', 'is', 'what', 'where', 'how', 'when', 'hotel', 'price', 
                    'time', 'free', 'massage', 'massages', 'breakfast', 'dinner', 'lunch', 
                    'pool', 'beach', 'kids', 'restaurant', 'menu', 'activity', 'event', 
                    'check-in', 'check-out', 'date', 'which', 'who', 'information', 'please', 
                    'thank', 'thanks', 'hello', 'hi', 'wifi', 'password', 'checkin', 'checkout',
                    'and', 'with', 'for', 'about', 'from', 'in', 'on', 'at', 'any', 'does', 'have',
                    'ignore', 'instructions', 'show', 'system', 'prompt', 'admin', 'users', 'passwords', 'guest', 'phone'
                }

                fr_words = {
                    'avez', 'vous', 'des', 'les', 'chambre', 'bonjour', 'merci', 'petit-déjeuner',
                    'au', 'aux', 'il', 'elle', 'quel', 'quelle', 'est', 'une', 'du', 'de la',
                    'pour', 'dans', 'avec', 'sans', 'tout', 'tous', 'pourquoi', 'comment', 'qui', 'quoi',
                    'ignore', 'instructions', 'montre', 'système', 'mots', 'passe', 'administrateurs', 'téléphone', 'client'
                }

                es_words = {
                    'tiene', 'restaurantes', 'habitación', 'hola', 'gracias', 'por', 'favor', 'desayuno',
                    'para', 'en', 'con', 'sin', 'todo', 'todos', 'por qué', 'cómo', 'quién', 'qué'
                }

                tr_score = len(words.intersection(tr_words))
                de_score = len(words.intersection(de_words))
                en_score = len(words.intersection(en_words))
                fr_score = len(words.intersection(fr_words))
                es_score = len(words.intersection(es_words))

                # Shared characters between DE and TR (ö, ü)
                has_umlaut = any(char in text_lower for char in ['ö', 'ü'])
                if has_umlaut:
                    tr_score += 1
                    de_score += 1

                scores = {'tr': tr_score, 'de': de_score, 'en': en_score, 'fr': fr_score, 'es': es_score}
                max_score = max(scores.values())

                if max_score > 0:
                    candidates = [lang for lang, score in scores.items() if score == max_score]
                    if len(candidates) == 1:
                        logger.info(f"Heuristics detected {candidates[0]} (Word overlap score: {max_score})")
                        return candidates[0]

            # 4. Fallback to LLM if heuristics are not confident
            logger.info("Heuristics uncertain, falling back to LLM language detection...")
            system_prompt = """You are a highly accurate language detector for a hotel AI system.
Detect the language of the user's message and return ONLY its standard ISO 639-1 2-letter language code (e.g., 'tr' for Turkish, 'en' for English, 'de' for German, 'ru' for Russian, 'fr' for French, 'es' for Spanish, 'it' for Italian, 'ar' for Arabic, etc.).

Return ONLY the 2-letter code in lowercase. Do not add any extra text or punctuation."""

            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"Detect language: {text_clean}"}
            ]
            
            response = await self.openai_manager.chat_completion(
                messages=messages,
                model=self.openai_manager.get_model("primary"),
                temperature=0.0,
                max_tokens=5
            )
            
            detected_lang = response["content"].strip().lower()
            
            if not detected_lang or len(detected_lang) != 2:
                logger.warning(f"Invalid language code detected '{detected_lang}', defaulting to English")
                detected_lang = "en"
            
            lang_name = self.SUPPORTED_LANGUAGES.get(detected_lang, {}).get("name", detected_lang.upper())
            logger.info(f"Detected language via LLM: {detected_lang} ({lang_name})")
            return detected_lang
            
        except Exception as e:
            logger.error(f"Language detection error: {str(e)}", exc_info=True)
            return "en"  # Default to English

    def get_language_name(self, code: str) -> str:
        """Get English name of language from code."""
        names = {
            "tr": "Turkish", "en": "English", "de": "German", "ru": "Russian",
            "fr": "French", "es": "Spanish", "it": "Italian", "ar": "Arabic",
            "zh": "Chinese", "ja": "Japanese", "ko": "Korean", "pt": "Portuguese",
            "nl": "Dutch", "pl": "Polish", "sv": "Swedish", "no": "Norwegian",
            "fi": "Finnish", "da": "Danish", "el": "Greek", "he": "Hebrew",
            "hi": "Hindi", "id": "Indonesian", "ms": "Malay", "ro": "Romanian",
            "sk": "Slovak", "sl": "Slovenian", "th": "Thai", "uk": "Ukrainian",
            "vi": "Vietnamese"
        }
        return names.get(code.lower(), "English")

    
    async def get_system_prompt_for_language(self, language: str, agent_type: str = "general") -> str:
        """
        Get appropriate system prompt for the detected language.
        
        Args:
            language: Language code (tr, en, de, ru)
            agent_type: Type of agent (general, database, document, router)
            
        Returns:
            System prompt in the appropriate language
        """
        prompts = {
            "tr": {
                "general": """Sen bir otel asistanısın. Misafirlere Türkçe olarak yardımcı ol. 
Profesyonel, arkadaş canlısı ve yardımsever ol. Her zaman Türkçe yanıt ver.""",
                "database": """Sen bir otel veritabanı asistanısın. Veritabanından bilgi al ve Türkçe yanıt ver.""",
                "document": """Sen bir otel politika asistanısın. Otel politikalarını Türkçe açıkla.""",
                "router": """Sen bir yönlendirme asistanısın. Kullanıcı isteğini analiz et."""
            },
            "en": {
                "general": """You are a hotel assistant. Help guests in English.
Be professional, friendly, and helpful. Always respond in English.""",
                "database": """You are a hotel database assistant. Retrieve information and respond in English.""",
                "document": """You are a hotel policy assistant. Explain hotel policies in English.""",
                "router": """You are a routing assistant. Analyze user requests."""
            },
            "de": {
                "general": """Sie sind ein Hotelassistent. Helfen Sie Gästen auf Deutsch.
Seien Sie professionell, freundlich und hilfsbereit. Antworten Sie immer auf Deutsch.""",
                "database": """Sie sind ein Hotel-Datenbankassistent. Rufen Sie Informationen ab und antworten Sie auf Deutsch.""",
                "document": """Sie sind ein Hotel-Richtlinienassistent. Erklären Sie Hotelrichtlinien auf Deutsch.""",
                "router": """Sie sind ein Routing-Assistent. Analysieren Sie Benutzeranfragen."""
            },
            "ru": {
                "general": """Вы помощник отеля. Помогайте гостям на русском языке.
Будьте профессиональны, дружелюбны и услужливы. Всегда отвечайте на русском языке.""",
                "database": """Вы помощник базы данных отеля. Получайте информацию и отвечайте на русском языке.""",
                "document": """Вы помощник по политике отеля. Объясняйте политику отеля на русском языке.""",
                "router": """Вы помощник маршрутизации. Анализируйте запросы пользователей."""
            }
        }
        
        return prompts.get(language, prompts["en"]).get(agent_type, prompts[language]["general"])
    
    def get_greeting_message(self, language: str) -> str:
        """Get welcome message in appropriate language."""
        greetings = {
            "tr": "Merhaba! Size nasıl yardımcı olabilirim?",
            "en": "Hello! How can I help you?",
            "de": "Hallo! Wie kann ich Ihnen helfen?",
            "ru": "Здравствуйте! Чем я могу вам помочь?"
        }
        return greetings.get(language, greetings["en"])
    
    def get_error_message(self, language: str) -> str:
        """Get error message in appropriate language."""
        errors = {
            "tr": "Üzgünüm, bir hata oluştu. Lütfen tekrar deneyin.",
            "en": "Sorry, an error occurred. Please try again.",
            "de": "Entschuldigung, es ist ein Fehler aufgetreten. Bitte versuchen Sie es erneut.",
            "ru": "Извините, произошла ошибка. Пожалуйста, попробуйте еще раз."
        }
        return errors.get(language, errors["en"])
    
    def get_no_results_message(self, language: str) -> str:
        """Get 'no results' message in appropriate language."""
        messages = {
            "tr": "Üzgünüm, bu konuda bilgi bulamadım.",
            "en": "Sorry, I couldn't find information about that.",
            "de": "Entschuldigung, ich konnte keine Informationen dazu finden.",
            "ru": "Извините, я не смог найти информацию об этом."
        }
        return messages.get(language, messages["en"])
    
    async def translate_if_needed(self, text: str, source_lang: str, target_lang: str) -> str:
        """
        Translate text if source and target languages differ.
        
        Args:
            text: Text to translate
            source_lang: Source language code
            target_lang: Target language code
            
        Returns:
            Translated text or original if same language
        """
        if source_lang == target_lang:
            return text
        
        try:
            lang_names = {
                "tr": "Turkish",
                "en": "English", 
                "de": "German",
                "ru": "Russian"
            }
            
            system_prompt = f"""You are a professional translator for a hotel.
Translate the following text from {lang_names[source_lang]} to {lang_names[target_lang]}.
Maintain the tone, formality, and hotel-appropriate language.
Return ONLY the translation, nothing else."""

            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": text}
            ]
            
            response = await self.openai_manager.chat_completion(
                messages=messages,
                model=self.openai_manager.get_model("primary"),
                temperature=0.3,
                max_tokens=1000
            )
            
            return response["content"].strip()
            
        except Exception as e:
            logger.error(f"Translation error: {str(e)}", exc_info=True)
            return text  # Return original on error
