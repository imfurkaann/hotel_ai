"""
OpenAI client wrapper with cost tracking and streaming support.
"""
from typing import Optional, Dict, Any, AsyncIterator, List
from openai import AsyncOpenAI
from backend.config import settings, logger
from backend.utils.cost_tracker import calculate_cost


class OpenAIManager:
    """Manage OpenAI API calls with cost tracking and optimization."""
    
    def __init__(self):
        self.client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
        self._model_cache: Dict[str, str] = {}

    @staticmethod
    def _completion_parameters(
        model: str,
        messages: List[Dict[str, str]],
        temperature: float,
        max_tokens: int,
        stream: bool = False,
        extra: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Build parameters compatible with both GPT-4 and GPT-5 families."""
        params: Dict[str, Any] = {"model": model, "messages": messages, **(extra or {})}
        if model.startswith("gpt-5"):
            params["max_completion_tokens"] = max_tokens
            effort = settings.OPENAI_REASONING_EFFORT
            # "gpt-5", "gpt-5-nano"... predate "none"; "gpt-5.x" accept it.
            if effort == "none" and (model == "gpt-5" or model.startswith("gpt-5-")):
                effort = "minimal"
            params.setdefault("reasoning_effort", effort)
        else:
            params.update(temperature=temperature, max_tokens=max_tokens)
        if stream:
            params["stream"] = True
        return params

    def get_model(self, task: str = "primary") -> str:
        """
        Get appropriate model for task.
        
        Args:
            task: Task type - 'primary', 'advanced', 'embedding', 'vision'
        
        Returns:
            Model name
        """
        model_map = {
            "primary": settings.OPENAI_MODEL_PRIMARY,
            "advanced": settings.OPENAI_MODEL_ADVANCED,
            "embedding": settings.OPENAI_MODEL_EMBEDDING,
            "vision": settings.OPENAI_MODEL_ADVANCED,  # GPT-4o for vision
            "router": settings.ROUTER_AGENT_MODEL,
            "db": settings.DB_AGENT_MODEL,
            "web": settings.WEB_AGENT_MODEL,
            "document": settings.DOCUMENT_AGENT_MODEL,
            "grm": settings.GRM_AGENT_MODEL,
        }
        return model_map.get(task, settings.OPENAI_MODEL_PRIMARY)
    
    async def chat_completion(
        self,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        stream: bool = False,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Create chat completion with cost tracking.
        
        Args:
            messages: Chat messages
            model: Model name (defaults to primary)
            temperature: Sampling temperature
            max_tokens: Max tokens to generate
            stream: Enable streaming
            **kwargs: Additional OpenAI parameters
        
        Returns:
            Response dict with content, tokens, cost
        """
        model = model or self.get_model("primary")
        temperature = temperature if temperature is not None else settings.OPENAI_TEMPERATURE
        max_tokens = max_tokens or settings.OPENAI_MAX_TOKENS
        
        try:
            if stream:
                return self._stream_completion(
                    messages=messages,
                    model=model,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    **kwargs
                )
            
            request_params = self._completion_parameters(
                model, messages, temperature, max_tokens, extra=kwargs
            )
            response = await self.client.chat.completions.create(**request_params)
            
            content = response.choices[0].message.content
            input_tokens = response.usage.prompt_tokens
            output_tokens = response.usage.completion_tokens
            total_tokens = response.usage.total_tokens
            
            cost = calculate_cost(
                model=model,
                input_tokens=input_tokens,
                output_tokens=output_tokens
            )
            
            logger.info(
                f"Chat completion: model={model}, tokens={total_tokens}, cost=${cost:.6f}"
            )
            
            return {
                "content": content,
                "model": model,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "total_tokens": total_tokens,
                "cost": cost,
                "finish_reason": response.choices[0].finish_reason,
            }
            
        except Exception as e:
            logger.error(f"OpenAI API error: {e}")
            raise
    
    async def _stream_completion(
        self,
        messages: List[Dict[str, str]],
        model: str,
        temperature: float,
        max_tokens: int,
        **kwargs
    ) -> AsyncIterator[str]:
        """Stream chat completion tokens."""
        try:
            request_params = self._completion_parameters(
                model, messages, temperature, max_tokens, stream=True, extra=kwargs
            )
            stream = await self.client.chat.completions.create(**request_params)
            
            full_content = ""
            async for chunk in stream:
                if chunk.choices[0].delta.content:
                    content = chunk.choices[0].delta.content
                    full_content += content
                    yield content
            
            # Note: Streaming doesn't provide token counts directly
            # We'll need to estimate or count manually
            logger.info(f"Stream completion: model={model}, length={len(full_content)}")
            
        except Exception as e:
            logger.error(f"OpenAI streaming error: {e}")
            raise
    
    async def create_embedding(
        self,
        text: str,
        model: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Create text embedding.
        
        Args:
            text: Input text
            model: Embedding model
        
        Returns:
            Embedding vector and metadata
        """
        model = model or self.get_model("embedding")
        
        try:
            response = await self.client.embeddings.create(
                model=model,
                input=text
            )
            
            embedding = response.data[0].embedding
            tokens = response.usage.total_tokens
            
            cost = calculate_cost(
                model=model,
                input_tokens=tokens
            )
            
            logger.debug(f"Embedding created: model={model}, tokens={tokens}, cost=${cost:.6f}")
            
            return {
                "embedding": embedding,
                "model": model,
                "tokens": tokens,
                "cost": cost,
            }
            
        except Exception as e:
            logger.error(f"Embedding error: {e}")
            raise
    
    async def batch_embeddings(
        self,
        texts: List[str],
        model: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Create embeddings for multiple texts (batch processing).
        
        Args:
            texts: List of input texts
            model: Embedding model
        
        Returns:
            List of embedding dicts
        """
        model = model or self.get_model("embedding")
        
        try:
            response = await self.client.embeddings.create(
                model=model,
                input=texts
            )
            
            embeddings = []
            for i, data in enumerate(response.data):
                embeddings.append({
                    "embedding": data.embedding,
                    "text": texts[i],
                    "model": model,
                })
            
            tokens = response.usage.total_tokens
            cost = calculate_cost(model=model, input_tokens=tokens)
            
            logger.info(
                f"Batch embeddings: count={len(texts)}, tokens={tokens}, cost=${cost:.6f}"
            )
            
            return embeddings
            
        except Exception as e:
            logger.error(f"Batch embedding error: {e}")
            raise
    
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
        model = model or self.get_model("embedding")
        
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
    
    async def vision_analysis(
        self,
        image_url: str,
        prompt: str,
        model: Optional[str] = None,
        max_tokens: int = 500
    ) -> Dict[str, Any]:
        """
        Analyze image with vision model.
        
        Args:
            image_url: URL of image to analyze
            prompt: Analysis prompt
            model: Vision model (defaults to GPT-4o)
            max_tokens: Max tokens
        
        Returns:
            Analysis result with cost
        """
        model = model or self.get_model("vision")
        
        try:
            messages = [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {
                            "type": "image_url",
                            "image_url": {"url": image_url}
                        }
                    ]
                }
            ]
            
            response = await self.client.chat.completions.create(
                model=model,
                messages=messages,
                max_tokens=max_tokens
            )
            
            content = response.choices[0].message.content
            input_tokens = response.usage.prompt_tokens
            output_tokens = response.usage.completion_tokens
            
            cost = calculate_cost(
                model=model,
                input_tokens=input_tokens,
                output_tokens=output_tokens
            )
            
            logger.info(f"Vision analysis: model={model}, cost=${cost:.6f}")
            
            return {
                "content": content,
                "model": model,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "cost": cost,
            }
            
        except Exception as e:
            logger.error(f"Vision analysis error: {e}")
            raise
    
    def estimate_tokens(self, text: str) -> int:
        """
        Estimate token count for text.
        Rough estimation: ~4 characters per token.
        
        Args:
            text: Input text
        
        Returns:
            Estimated token count
        """
        return len(text) // 4
    
    async def moderate_content(self, text: str) -> Dict[str, Any]:
        """
        Check content for policy violations.
        
        Args:
            text: Text to moderate
        
        Returns:
            Moderation result
        """
        try:
            response = await self.client.moderations.create(input=text)
            result = response.results[0]
            
            return {
                "flagged": result.flagged,
                "categories": result.categories.model_dump() if hasattr(result.categories, 'model_dump') else dict(result.categories),
                "category_scores": result.category_scores.model_dump() if hasattr(result.category_scores, 'model_dump') else dict(result.category_scores),
            }
            
        except Exception as e:
            logger.error(f"Moderation error: {e}")
            return {"flagged": False, "categories": {}, "category_scores": {}}
    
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
