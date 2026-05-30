import sys
import asyncio
sys.path.insert(0, r"c:\Users\imfurkaann\Documents\projects\hotel_ai")

from backend.agents.db_agent import DatabaseAgent
from backend.services.openai_service import openai_manager

async def main():
    agent = DatabaseAgent(openai_manager)
    result = await agent.execute("fitness salonu saat kacta aciliyo ve ucretli mi?")
    print("DatabaseAgent Result:")
    print(result)

if __name__ == "__main__":
    asyncio.run(main())
