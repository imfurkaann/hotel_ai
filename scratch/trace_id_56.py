import sys
import asyncio
from uuid import uuid4
sys.path.insert(0, r"c:\Users\imfurkaann\Documents\projects\hotel_ai")

from backend.models.database import AsyncSessionLocal
from backend.services.chat_orchestrator import ChatOrchestrator

async def main():
    orchestrator = ChatOrchestrator()
    session_id = uuid4()
    
    question = "masaj yaptirmak istiorum fiyati ne kadar?"
    print(f"Running question: {question}")
    
    async with AsyncSessionLocal() as db:
        response = await orchestrator.process_message(
            db=db,
            session_id=session_id,
            message=question
        )
        print("Response:")
        print(response.get("content"))
        print("Agents Used:", response.get("metadata", {}).get("agents_used"))
        print("SQL Generated:", response.get("sql"))

if __name__ == "__main__":
    asyncio.run(main())
