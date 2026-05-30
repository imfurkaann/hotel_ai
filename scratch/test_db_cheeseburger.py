import asyncio
import sys
sys.path.insert(0, r"c:\Users\imfurkaann\Documents\projects\hotel_ai")

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

from backend.services.chat_orchestrator import ChatOrchestrator
from backend.models.database import AsyncSessionLocal

async def main():
    orchestrator = ChatOrchestrator()
    q = "classic cheeseburger fiyatı nedir?"
    async with AsyncSessionLocal() as db:
        res = await orchestrator.process_message(db, None, q)
        print("Answer:", res.get("content"))

if __name__ == "__main__":
    asyncio.run(main())
