"""
Base agent class for all agents.
"""
from typing import Dict, Any, Optional, List
from abc import ABC, abstractmethod
from backend.services.openai_service import openai_manager
from backend.config import logger
import time


class BaseAgent(ABC):
    """Base class for all agents."""
    
    def __init__(self, name: str, model: Optional[str] = None):
        """
        Initialize base agent.
        
        Args:
            name: Agent name
            model: Model to use (defaults to primary)
        """
        self.name = name
        self.model = model or openai_manager.get_model("primary")
        self.execution_time_ms: int = 0
        self.tokens_used: int = 0
        self.cost: float = 0.0
    
    @abstractmethod
    async def execute(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Execute agent logic.
        
        Args:
            input_data: Input data for agent
        
        Returns:
            Agent execution result
        """
        pass
    
    async def run(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Run agent with timing and logging.
        
        Args:
            input_data: Input data
        
        Returns:
            Execution result with metadata
        """
        start_time = time.time()
        
        try:
            logger.info(f"Agent {self.name} started")
            
            result = await self.execute(input_data)
            
            self.execution_time_ms = int((time.time() - start_time) * 1000)
            
            logger.info(
                f"Agent {self.name} completed: "
                f"time={self.execution_time_ms}ms, "
                f"tokens={self.tokens_used}, "
                f"cost=${self.cost:.6f}"
            )
            
            return {
                "success": True,
                "agent": self.name,
                "result": result,
                "metadata": {
                    "execution_time_ms": self.execution_time_ms,
                    "tokens_used": self.tokens_used,
                    "cost": self.cost,
                    "model": self.model,
                }
            }
            
        except Exception as e:
            self.execution_time_ms = int((time.time() - start_time) * 1000)
            logger.error(f"Agent {self.name} failed: {e}")
            
            return {
                "success": False,
                "agent": self.name,
                "error": str(e),
                "metadata": {
                    "execution_time_ms": self.execution_time_ms,
                }
            }
    
    def _create_system_prompt(self) -> str:
        """Create system prompt for agent. Override in subclasses."""
        return "You are a helpful AI assistant."
    
    async def _call_llm(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 500
    ) -> Dict[str, Any]:
        """
        Call LLM with tracking.
        
        Args:
            messages: Chat messages
            temperature: Sampling temperature
            max_tokens: Max tokens
        
        Returns:
            LLM response
        """
        response = await openai_manager.chat_completion(
            messages=messages,
            model=self.model,
            temperature=temperature,
            max_tokens=max_tokens
        )
        
        self.tokens_used += response["total_tokens"]
        self.cost += response["cost"]
        
        return response
