"""
OpenAI client shared by the assistant, document ingestion and voice.
"""
from typing import Optional, Dict, Any, List
from openai import AsyncOpenAI
from backend.config import settings, logger
from backend.utils.cost_tracker import calculate_cost


class OpenAIManager:
    """Manage OpenAI API calls with cost tracking and optimization."""
    
    def __init__(self):
        self.client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)

    async def generate_embeddings(
        self,
        texts: List[str],
        model: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Generate embeddings for multiple texts (wrapper for consistency).
        
        Args:
            texts: List of input texts
            model: Embedding model
        
        Returns:
            Dict with embeddings list, tokens, cost
        """
        model = model or settings.OPENAI_MODEL_EMBEDDING
        
        try:
            response = await self.client.embeddings.create(
                model=model,
                input=texts
            )
            
            embeddings = [data.embedding for data in response.data]
            tokens = response.usage.total_tokens
            cost = calculate_cost(model=model, input_tokens=tokens)
            
            logger.info(
                f"Generated embeddings: count={len(texts)}, tokens={tokens}, cost=${cost:.6f}"
            )
            
            return {
                "embeddings": embeddings,
                "model": model,
                "tokens": tokens,
                "cost": cost,
            }
            
        except Exception as e:
            logger.error(f"Generate embeddings error: {e}")
            raise
    
    async def speech_to_text(
        self,
        audio_file,
        language: str = "tr",
        model: str = "whisper-1"
    ) -> Dict[str, Any]:
        """
        Convert speech to text using Whisper API.
        
        Args:
            audio_file: Audio file object (file-like or path)
            language: Language code (tr, en, etc.)
            model: Whisper model to use
        
        Returns:
            Transcription result with text and metadata
        """
        try:
            # Call Whisper API
            response = await self.client.audio.transcriptions.create(
                model=model,
                file=audio_file,
                language=language,
                response_format="json"
            )
            
            # Whisper pricing: $0.006 per minute
            # Estimate duration from text length (rough: 150 words/min)
            text = response.text
            estimated_minutes = max(0.1, len(text.split()) / 150)
            cost = estimated_minutes * 0.006
            
            logger.info(f"Whisper transcription: {len(text)} chars, ${cost:.6f}")
            
            return {
                "text": text,
                "language": language,
                "duration": estimated_minutes * 60,  # seconds
                "cost": cost,
                "model": model
            }
            
        except Exception as e:
            logger.error(f"Speech-to-text error: {e}")
            raise
    
    async def text_to_speech(
        self,
        text: str,
        voice: str = "nova",
        speed: float = 1.0,
        model: str = "tts-1"
    ) -> Dict[str, Any]:
        """
        Convert text to speech using OpenAI TTS API.
        
        Args:
            text: Text to convert to speech
            voice: Voice model (alloy, echo, fable, onyx, nova, shimmer)
            speed: Speech speed (0.25 to 4.0)
            model: TTS model (tts-1 or tts-1-hd)
        
        Returns:
            Audio data and metadata
        """
        try:
            # Call TTS API
            response = await self.client.audio.speech.create(
                model=model,
                voice=voice,
                input=text,
                speed=speed,
                response_format="mp3"
            )
            
            # Get audio bytes
            audio_bytes = response.content
            
            # TTS pricing: $15 per 1M characters
            # tts-1-hd: $30 per 1M characters
            char_count = len(text)
            cost_per_char = 0.000030 if model == "tts-1-hd" else 0.000015
            cost = char_count * cost_per_char
            
            logger.info(f"TTS generation: {char_count} chars, voice={voice}, ${cost:.6f}")
            
            return {
                "audio": audio_bytes,
                "voice": voice,
                "speed": speed,
                "text_length": char_count,
                "cost": cost,
                "model": model
            }
            
        except Exception as e:
            logger.error(f"Text-to-speech error: {e}")
            raise


# Global OpenAI manager instance
openai_manager = OpenAIManager()
