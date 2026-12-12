"""
Voice API routes - Speech-to-Text and Text-to-Speech endpoints.
"""
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Optional
import base64

from backend.models.database import get_db
from backend.services.voice_service import VoiceAgent
from backend.services.openai_service import openai_manager
from backend.config import logger
from pydantic import BaseModel, Field


router = APIRouter(prefix="/voice", tags=["Voice"])

# Initialize Voice Agent
voice_agent = VoiceAgent(openai_manager)


class SpeechToTextRequest(BaseModel):
    """Speech-to-text request model."""
    audio_base64: str = Field(..., description="Base64 encoded audio data")
    language: str = Field(default="tr", description="Language code (tr, en, etc.)")


class TextToSpeechRequest(BaseModel):
    """Text-to-speech request model."""
    text: str = Field(..., description="Text to convert to speech", max_length=4096)
    voice: Optional[str] = Field(default="nova", description="Voice model to use")
    speed: Optional[float] = Field(default=1.0, ge=0.25, le=4.0, description="Speech speed")


class VoiceInfoResponse(BaseModel):
    """Voice agent information response."""
    available_voices: dict
    default_voice: str
    default_speed: float
    supported_languages: list


@router.get("/info", response_model=VoiceInfoResponse)
async def get_voice_info():
    """
    Get voice agent information.
    
    Returns available voices, default settings, and supported languages.
    """
    return {
        "available_voices": voice_agent.get_available_voices(),
        "default_voice": voice_agent.default_voice,
        "default_speed": voice_agent.default_speed,
        "supported_languages": [
            "tr", "en", "de", "fr", "es", "it", "ru", "ar", "zh", "ja", "ko"
        ]
    }


@router.post("/speech-to-text")
async def speech_to_text(
    request: SpeechToTextRequest,
    db: AsyncSession = Depends(get_db)
):
    """
    Convert speech to text using Whisper API.
    
    Accepts base64 encoded audio and returns transcription.
    
    **Request Body:**
    - audio_base64: Base64 encoded audio data (WebM, MP3, WAV, etc.)
    - language: Language code (default: "tr")
    
    **Response:**
    - transcription: Transcribed text
    - language: Detected/specified language
    - duration: Audio duration in seconds
    - cost: API cost in USD
    """
    try:
        result = await voice_agent.execute(
            operation="speech_to_text",
            audio_data=request.audio_base64,
            language=request.language
        )
        
        if result.get("error"):
            raise HTTPException(status_code=400, detail=result["error"])
        
        return {
            "success": True,
            "transcription": result.get("transcription"),
            "text": result.get("text"),
            "language": result.get("language"),
            "duration": result.get("duration", 0),
            "execution_time": result.get("execution_time", 0),
            "cost": result.get("cost", 0.0)
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Speech-to-text error: {e}")
        raise HTTPException(status_code=500, detail=f"Transcription failed: {str(e)}")


@router.post("/speech-to-text/file")
async def speech_to_text_file(
    audio_file: UploadFile = File(...),
    language: str = Form(default="tr"),
    db: AsyncSession = Depends(get_db)
):
    """
    Convert speech to text from uploaded audio file.
    
    Accepts audio file upload (WebM, MP3, WAV, M4A, etc.) and returns transcription.
    
    **Form Data:**
    - audio_file: Audio file (max 25MB)
    - language: Language code (default: "tr")
    
    **Response:**
    - transcription: Transcribed text
    - language: Detected/specified language
    - duration: Audio duration in seconds
    - cost: API cost in USD
    """
    try:
        # Read file content
        audio_content = await audio_file.read()
        
        # Check file size (max 25MB)
        if len(audio_content) > 25 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="Audio file too large (max 25MB)")
        
        # Encode to base64
        audio_base64 = base64.b64encode(audio_content).decode('utf-8')
        
        result = await voice_agent.execute(
            operation="speech_to_text",
            audio_data=audio_base64,
            language=language
        )
        
        if result.get("error"):
            raise HTTPException(status_code=400, detail=result["error"])
        
        return {
            "success": True,
            "transcription": result.get("transcription"),
            "text": result.get("text"),
            "language": result.get("language"),
            "duration": result.get("duration", 0),
            "execution_time": result.get("execution_time", 0),
            "cost": result.get("cost", 0.0),
            "filename": audio_file.filename
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Speech-to-text file error: {e}")
        raise HTTPException(status_code=500, detail=f"Transcription failed: {str(e)}")


@router.post("/text-to-speech")
async def text_to_speech(
    request: TextToSpeechRequest,
    db: AsyncSession = Depends(get_db)
):
    """
    Convert text to speech using OpenAI TTS API.
    
    Returns base64 encoded audio data.
    
    **Request Body:**
    - text: Text to convert to speech (max 4096 chars)
    - voice: Voice model (alloy, echo, fable, onyx, nova, shimmer)
    - speed: Speech speed (0.25 to 4.0, default: 1.0)
    
    **Response:**
    - audio_base64: Base64 encoded MP3 audio
    - voice: Voice model used
    - speed: Speech speed used
    - text_length: Number of characters
    - audio_size: Audio file size in bytes
    - cost: API cost in USD
    """
    try:
        result = await voice_agent.execute(
            operation="text_to_speech",
            text=request.text,
            voice=request.voice,
            speed=request.speed
        )
        
        if result.get("error"):
            raise HTTPException(status_code=400, detail=result["error"])
        
        return {
            "success": True,
            "audio_base64": result.get("audio_base64"),
            "voice": result.get("voice"),
            "speed": result.get("speed"),
            "text_length": result.get("text_length", 0),
            "audio_size": result.get("audio_size", 0),
            "execution_time": result.get("execution_time", 0),
            "cost": result.get("cost", 0.0)
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Text-to-speech error: {e}")
        raise HTTPException(status_code=500, detail=f"TTS generation failed: {str(e)}")


@router.post("/text-to-speech/audio")
async def text_to_speech_audio(
    request: TextToSpeechRequest,
    db: AsyncSession = Depends(get_db)
):
    """
    Convert text to speech and return MP3 audio file.
    
    Returns audio file directly (not base64) for immediate playback.
    
    **Request Body:**
    - text: Text to convert to speech (max 4096 chars)
    - voice: Voice model (alloy, echo, fable, onyx, nova, shimmer)
    - speed: Speech speed (0.25 to 4.0, default: 1.0)
    
    **Response:**
    - MP3 audio file (audio/mpeg)
    """
    try:
        result = await voice_agent.execute(
            operation="text_to_speech",
            text=request.text,
            voice=request.voice,
            speed=request.speed
        )
        
        if result.get("error"):
            raise HTTPException(status_code=400, detail=result["error"])
        
        audio_bytes = result.get("audio")
        
        if not audio_bytes:
            raise HTTPException(status_code=500, detail="Failed to generate audio")
        
        return Response(
            content=audio_bytes,
            media_type="audio/mpeg",
            headers={
                "Content-Disposition": 'inline; filename="speech.mp3"',
                "Cache-Control": "no-cache"
            }
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Text-to-speech audio error: {e}")
        raise HTTPException(status_code=500, detail=f"TTS generation failed: {str(e)}")
