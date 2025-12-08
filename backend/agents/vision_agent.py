"""
Vision Agent - Image analysis using GPT-4 Vision.
Analyzes food images for calorie estimation and nutritional information.
"""
from typing import Dict, Any, List, Optional
from datetime import datetime
import base64
import requests
from io import BytesIO

from backend.agents.base_agent import BaseAgent
from backend.config import logger


class VisionAgent(BaseAgent):
    """
    Vision agent for image analysis.
    Primary use case: Food calorie estimation from photos.
    """
    
    def __init__(self, openai_manager_instance):
        super().__init__(name="VisionAgent", model=None)
        self.openai_manager = openai_manager_instance
        self.agent_name = "vision_agent"
    
    async def execute(
        self,
        user_message: str,
        image_url: Optional[str] = None,
        image_base64: Optional[str] = None,
        conversation_history: List[Dict] = None
    ) -> Dict[str, Any]:
        """
        Analyze image using GPT-4 Vision.
        
        Args:
            user_message: User's question about the image
            image_url: URL to the image
            image_base64: Base64 encoded image data
            conversation_history: Previous conversation context
            
        Returns:
            Dictionary with analysis results
        """
        try:
            logger.info(f"VisionAgent executing: {user_message[:100]}")
            start_time = datetime.utcnow()
            
            if not image_url and not image_base64:
                return {
                    "agent": self.agent_name,
                    "error": "No image provided",
                    "analysis": "Lütfen analiz edilecek bir fotoğraf gönderin."
                }
            
            # Prepare image for vision API
            if image_url:
                image_content = {"type": "image_url", "image_url": {"url": image_url}}
            else:
                # Base64 image
                image_content = {
                    "type": "image_url",
                    "image_url": {"url": f"data:image/jpeg;base64,{image_base64}"}
                }
            
            # Detect intent - is this food analysis or general image question?
            is_food_analysis = self._is_food_query(user_message)
            
            if is_food_analysis:
                analysis_result = await self._analyze_food(user_message, image_content)
            else:
                analysis_result = await self._analyze_general(user_message, image_content)
            
            execution_time = (datetime.utcnow() - start_time).total_seconds()
            
            response = {
                "agent": self.agent_name,
                "analysis_type": "food" if is_food_analysis else "general",
                "answer": analysis_result["analysis"],  # STANDARDIZED field
                "analysis": analysis_result["analysis"],  # Keep for backwards compatibility
                "execution_time": execution_time,
                "tokens_used": analysis_result.get("tokens_used", 0),
                "cost": analysis_result.get("cost", 0.0)
            }
            
            logger.info(f"VisionAgent completed in {execution_time:.2f}s")
            return response
            
        except Exception as e:
            logger.error(f"VisionAgent error: {str(e)}", exc_info=True)
            error_msg = f"Üzgünüm, görsel analizi sırasında bir hata oluştu: {str(e)}"
            return {
                "agent": self.agent_name,
                "error": str(e),
                "answer": error_msg,  # STANDARDIZED
                "analysis": error_msg  # Backwards compatibility
            }
    
    def _is_food_query(self, message: str) -> bool:
        """Check if query is about food/calories."""
        food_keywords = [
            "kalori", "calorie", "besin", "nutrition",
            "yemek", "food", "meal", "dish",
            "protein", "karbonhidrat", "carb", "yağ", "fat",
            "sağlıklı", "healthy", "diyet", "diet"
        ]
        
        msg_lower = message.lower()
        return any(keyword in msg_lower for keyword in food_keywords)
    
    async def _analyze_food(self, user_message: str, image_content: Dict) -> Dict[str, Any]:
        """
        Analyze food image for nutritional information.
        
        Args:
            user_message: User's question
            image_content: Image data for vision API
            
        Returns:
            Analysis result with nutritional info
        """
        system_prompt = """Sen bir beslenme uzmanısın ve yemek fotoğraflarından kalori ve besin değerleri tahmin ediyorsun.

GÖREV:
1. Fotoğraftaki yemeği/yemekleri tanımla
2. Porsiyon boyutunu tahmin et
3. Toplam kalori tahmini yap
4. Ana besin değerlerini (protein, karbonhidrat, yağ) tahmin et
5. Sağlık açısından yorumla

FORMAT:
🍽️ **Yemek:** [isim]
📊 **Porsiyon:** [boyut tahmini]
🔥 **Kalori:** ~[X] kcal
📈 **Besin Değerleri:**
  • Protein: ~[X]g
  • Karbonhidrat: ~[X]g
  • Yağ: ~[X]g

💡 **Not:** [kısa sağlık yorumu]

⚠️ **DİKKAT:** Bu bir tahmindir. Kesin değerler için ölçüm gerekir.

Eğer fotoğrafta yemek yoksa, bunun yemek analizi için uygun olmadığını söyle."""

        user_prompt = f"{user_message}\n\nLütfen bu yemeğin kalori ve besin değerlerini analiz et."

        messages = [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": user_prompt},
                    image_content
                ]
            }
        ]
        
        response = await self.openai_manager.chat_completion(
            messages=messages,
            model="gpt-4o",  # GPT-4 Vision model
            temperature=0.3,
            max_tokens=800
        )
        
        return {
            "analysis": response["content"],
            "tokens_used": response.get("usage", {}).get("total_tokens", 0),
            "cost": response.get("cost", 0.0)
        }
    
    async def _analyze_general(self, user_message: str, image_content: Dict) -> Dict[str, Any]:
        """
        Analyze image for general questions.
        
        Args:
            user_message: User's question
            image_content: Image data for vision API
            
        Returns:
            Analysis result
        """
        system_prompt = """Sen bir otel asistanısın ve misafirlerin fotoğrafları hakkında sorularını yanıtlıyorsun.

Göreli hakkında:
- Detaylı ve açıklayıcı ol
- Otel bağlamında yorumla (eğer ilgiliyse)
- Kısa ve net cevap ver"""

        messages = [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": user_message},
                    image_content
                ]
            }
        ]
        
        response = await self.openai_manager.chat_completion(
            messages=messages,
            model="gpt-4o",  # GPT-4 Vision model
            temperature=0.3,
            max_tokens=500
        )
        
        return {
            "analysis": response["content"],
            "tokens_used": response.get("usage", {}).get("total_tokens", 0),
            "cost": response.get("cost", 0.0)
        }
    
    @staticmethod
    def encode_image_from_url(image_url: str) -> str:
        """
        Download and encode image from URL to base64.
        
        Args:
            image_url: URL of the image
            
        Returns:
            Base64 encoded image string
        """
        try:
            response = requests.get(image_url, timeout=10)
            response.raise_for_status()
            
            image_data = BytesIO(response.content)
            encoded = base64.b64encode(image_data.getvalue()).decode('utf-8')
            
            return encoded
        except Exception as e:
            logger.error(f"Failed to encode image from URL: {e}")
            raise
    
    @staticmethod
    def encode_image_from_file(file_path: str) -> str:
        """
        Encode image file to base64.
        
        Args:
            file_path: Path to image file
            
        Returns:
            Base64 encoded image string
        """
        try:
            with open(file_path, "rb") as image_file:
                encoded = base64.b64encode(image_file.read()).decode('utf-8')
            return encoded
        except Exception as e:
            logger.error(f"Failed to encode image from file: {e}")
            raise
