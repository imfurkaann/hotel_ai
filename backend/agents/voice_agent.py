"""
Voice Agent - Speech-to-Text and Text-to-Speech capabilities.
Handles voice input/output for hands-free hotel assistant interaction.
"""
from typing import Dict, Any, List, Optional
from datetime import datetime
import base64
import io

from backend.agents.base_agent import BaseAgent
from backend.config import logger


class VoiceAgent(BaseAgent):
    """
    Voice agent for speech processing.
    - Speech-to-Text: Convert voice input to text
    - Text-to-Speech: Convert text responses to voice
    """
    
    def __init__(self, openai_manager_instance):
        super().__init__(name="VoiceAgent", model=None)
        self.openai_manager = openai_manager_instance
        self.agent_name = "voice_agent"
        
        # Supported voices for TTS
        self.available_voices = {
            "alloy": "Neutral, balanced voice",
            "echo": "Male, clear voice",
            "fable": "British accent, expressive",
            "onyx": "Deep male voice",
            "nova": "Female, warm voice",
            "shimmer": "Soft female voice"
        }
        
        # Default settings
        self.default_voice = "nova"  # Warm female voice for hotel assistant
        self.default_speed = 1.0  # Normal speed
    
    async def execute(
        self,
        operation: str,
        audio_data: Optional[str] = None,  # Base64 encoded audio for STT
        text: Optional[str] = None,  # Text for TTS
        voice: Optional[str] = None,
        speed: Optional[float] = None,
        language: Optional[str] = "tr",  # Turkish by default
        conversation_history: List[Dict] = None
    ) -> Dict[str, Any]:
        """
        Execute voice operation.
        
        Args:
            operation: "speech_to_text" or "text_to_speech"
            audio_data: Base64 encoded audio data (for STT)
            text: Text to convert to speech (for TTS)
            voice: Voice model to use (for TTS)
            speed: Speech speed 0.25-4.0 (for TTS)
            language: Language code for transcription
            conversation_history: Previous conversation context
            
        Returns:
            Dictionary with operation results
        """
        try:
            logger.info(f"VoiceAgent executing: {operation}")
            start_time = datetime.utcnow()
            
            if operation == "speech_to_text":
                if not audio_data:
                    return {
                        "agent": self.name,
                        "error": "No audio data provided",
                        "transcription": None
                    }
                
                result = await self._speech_to_text(audio_data, language)
                
            elif operation == "text_to_speech":
                if not text:
                    return {
                        "agent": self.name,
                        "error": "No text provided",
                        "audio": None
                    }
                
                result = await self._text_to_speech(
                    text,
                    voice or self.default_voice,
                    speed or self.default_speed
                )
                
            else:
                return {
                    "agent": self.name,
                    "error": f"Unknown operation: {operation}",
                }
            
            execution_time = (datetime.utcnow() - start_time).total_seconds()
            result["execution_time"] = execution_time
            result["agent"] = self.name
            
            logger.info(f"VoiceAgent completed in {execution_time:.2f}s")
            return result
            
        except Exception as e:
            logger.error(f"VoiceAgent error: {str(e)}", exc_info=True)
            return {
                "agent": self.name,
                "error": str(e),
                "operation": operation
            }
    
    async def _speech_to_text(self, audio_base64: str, language: str = "tr") -> Dict[str, Any]:
        """
        Convert speech to text using OpenAI Whisper.
        
        Args:
            audio_base64: Base64 encoded audio data
            language: Language code (tr, en, etc.)
            
        Returns:
            Dictionary with transcription and metadata
        """
        try:
            # Decode base64 audio
            audio_bytes = base64.b64decode(audio_base64)
            
            # Create file-like object
            audio_file = io.BytesIO(audio_bytes)
            audio_file.name = "audio.webm"  # Or audio.mp3, audio.wav
            
            # Call OpenAI Whisper API
            response = await self.openai_manager.speech_to_text(
                audio_file=audio_file,
                language=language
            )
            
            transcription = response.get("text", "")
            
            # Detect if transcription is empty or unclear
            if not transcription or len(transcription.strip()) < 3:
                return {
                    "transcription": None,
                    "text": "",
                    "language": language,
                    "duration": response.get("duration", 0),
                    "error": "Could not transcribe audio - unclear or too short",
                    "tokens_used": 0,
                    "cost": 0.0
                }
            
            logger.info(f"Transcribed audio ({language}): {transcription[:100]}...")
            
            return {
                "transcription": transcription,
                "text": transcription,  # Alias for compatibility
                "language": language,
                "duration": response.get("duration", 0),
                "tokens_used": 0,  # Whisper doesn't use tokens
                "cost": response.get("cost", 0.0)
            }
            
        except Exception as e:
            logger.error(f"Speech-to-text error: {str(e)}")
            return {
                "transcription": None,
                "text": "",
                "error": f"Transcription failed: {str(e)}",
                "tokens_used": 0,
                "cost": 0.0
            }
    
    async def _text_to_speech(
        self,
        text: str,
        voice: str = "nova",
        speed: float = 1.0
    ) -> Dict[str, Any]:
        """
        Convert text to speech using OpenAI TTS.
        
        Args:
            text: Text to convert to speech
            voice: Voice model (alloy, echo, fable, onyx, nova, shimmer)
            speed: Speech speed (0.25 to 4.0)
            
        Returns:
            Dictionary with audio data and metadata
        """
        try:
            # Validate voice
            if voice not in self.available_voices:
                logger.warning(f"Invalid voice '{voice}', using default '{self.default_voice}'")
                voice = self.default_voice
            
            # Validate speed
            speed = max(0.25, min(4.0, speed))
            
            # Limit text length (TTS has limits)
            max_chars = 4096
            if len(text) > max_chars:
                logger.warning(f"Text too long ({len(text)} chars), truncating to {max_chars}")
                text = text[:max_chars] + "..."
            
            # Call OpenAI TTS API
            response = await self.openai_manager.text_to_speech(
                text=text,
                voice=voice,
                speed=speed
            )
            
            audio_bytes = response.get("audio", b"")
            
            if not audio_bytes:
                return {
                    "audio": None,
                    "audio_base64": None,
                    "error": "TTS generation failed - no audio data",
                    "tokens_used": 0,
                    "cost": 0.0
                }
            
            # Encode to base64 for transmission
            audio_base64 = base64.b64encode(audio_bytes).decode('utf-8')
            
            logger.info(f"Generated TTS audio: {len(audio_bytes)} bytes, voice={voice}, speed={speed}")
            
            return {
                "audio": audio_bytes,  # Raw bytes
                "audio_base64": audio_base64,  # Base64 for JSON/API
                "voice": voice,
                "speed": speed,
                "text_length": len(text),
                "audio_size": len(audio_bytes),
                "tokens_used": 0,  # TTS doesn't use tokens
                "cost": response.get("cost", 0.0)
            }
            
        except Exception as e:
            logger.error(f"Text-to-speech error: {str(e)}")
            return {
                "audio": None,
                "audio_base64": None,
                "error": f"TTS generation failed: {str(e)}",
                "tokens_used": 0,
                "cost": 0.0
            }
    
    def get_available_voices(self) -> Dict[str, str]:
        """Get list of available TTS voices with descriptions."""
        return self.available_voices.copy()
    
    def set_default_voice(self, voice: str) -> bool:
        """Set default TTS voice."""
        if voice in self.available_voices:
            self.default_voice = voice
            logger.info(f"Default voice set to: {voice}")
            return True
        else:
            logger.warning(f"Invalid voice: {voice}")
            return False
