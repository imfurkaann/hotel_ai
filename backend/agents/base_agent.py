"""
Base agent class for all agents.
"""
from typing import Dict, Any, Optional, List
from abc import ABC, abstractmethod
from contextvars import ContextVar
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
        # Agent instances are shared by the API. Context-local counters prevent
        # concurrent requests from contaminating each other's usage metadata.
        suffix = f"{name}_{id(self)}"
        self._execution_time_ms = ContextVar(f"execution_time_ms_{suffix}", default=0)
        self._tokens_used = ContextVar(f"tokens_used_{suffix}", default=0)
        self._cost = ContextVar(f"cost_{suffix}", default=0.0)

    @property
    def execution_time_ms(self) -> int:
        return self._execution_time_ms.get()

    @execution_time_ms.setter
    def execution_time_ms(self, value: int) -> None:
        self._execution_time_ms.set(value)

    @property
    def tokens_used(self) -> int:
        return self._tokens_used.get()

    @tokens_used.setter
    def tokens_used(self, value: int) -> None:
        self._tokens_used.set(value)

    @property
    def cost(self) -> float:
        return self._cost.get()

    @cost.setter
    def cost(self, value: float) -> None:
        self._cost.set(value)
    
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
        self.execution_time_ms = 0
        self.tokens_used = 0
        self.cost = 0.0
        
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
        max_tokens: int = 500,
        **kwargs,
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
            max_tokens=max_tokens,
            **kwargs,
        )
        
        self.tokens_used += response["total_tokens"]
        self.cost += response["cost"]
        
        return response
