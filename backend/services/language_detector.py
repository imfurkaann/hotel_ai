"""
Language Detection Service
Detects user's language and manages multilingual responses.
Supports: Turkish (tr), English (en), German (de), Russian (ru)
"""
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
        "ru": {"name": "Russian", "native": "Русский"}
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
            system_prompt = """You are a language detector for a hotel AI system.
Detect the language of the user's message and return ONLY the language code.

Supported languages:
- tr: Turkish (Türkçe)
- en: English
- de: German (Deutsch)
- ru: Russian (Русский)

Return only the 2-letter code (tr, en, de, or ru). Nothing else."""

            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"Detect language: {text}"}
            ]
            
            response = await self.openai_manager.chat_completion(
                messages=messages,
                model="gpt-4o-mini",
                temperature=0.0,
                max_tokens=5
            )
            
            detected_lang = response["content"].strip().lower()
            
            # Validate detected language
            if detected_lang not in self.SUPPORTED_LANGUAGES:
                logger.warning(f"Invalid language detected '{detected_lang}', defaulting to English")
                detected_lang = "en"
            
            logger.info(f"Detected language: {detected_lang} ({self.SUPPORTED_LANGUAGES[detected_lang]['name']})")
            return detected_lang
            
        except Exception as e:
            logger.error(f"Language detection error: {str(e)}", exc_info=True)
            return "en"  # Default to English
    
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
                model="gpt-4o-mini",
                temperature=0.3,
                max_tokens=1000
            )
            
            return response["content"].strip()
            
        except Exception as e:
            logger.error(f"Translation error: {str(e)}", exc_info=True)
            return text  # Return original on error
