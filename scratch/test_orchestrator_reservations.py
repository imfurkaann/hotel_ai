import asyncio
import sys
sys.path.insert(0, r"c:\Users\imfurkaann\Documents\projects\hotel_ai")

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

from backend.services.chat_orchestrator import ChatOrchestrator
from backend.models.database import AsyncSessionLocal

async def main():
    orchestrator = ChatOrchestrator()
    queries = [
        "ana resturantta ne tur yemekler yapiliyo?",
        "benim odam 204, rezervasyonuma bakabilir misiniz johnson soyadim?",
        "315 nolu odadayim, mueller soyadim, rezervasyon notumda ne yaziyor?",
        "odam 512, soyadım chen, rezervasyon detaylarım nedir?"
    ]
    async with AsyncSessionLocal() as db:
        for q in queries:
            print(f"=== Query: {q} ===")
            res = await orchestrator.process_message(db, None, q)
            print("Answer:", res.get("content"))
            print("-" * 60)

if __name__ == "__main__":
    asyncio.run(main())
