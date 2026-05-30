import sys
import asyncio
sys.path.insert(0, r"c:\Users\imfurkaann\Documents\projects\hotel_ai")

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

from backend.agents.db_agent import DatabaseAgent
from backend.services.openai_service import openai_manager

async def main():
    agent = DatabaseAgent(openai_manager)
    
    queries = [
        "ana resturantta ne tur yemekler yapiliyo?",
        "benim odam 204, rezervasyonuma bakabilir misiniz johnson soyadim?",
        "315 nolu odadayim, mueller soyadim, rezervasyon notumda ne yaziyor?",
        "odam 512, soyadım chen, rezervasyon detaylarım nedir?"
    ]
    for q in queries:
        print(f"=== Running: {q} ===")
        result = await agent.execute(q)
        print("SQL:", result.get("sql"))
        print("Data:", result.get("data"))
        print("Answer:", result.get("answer"))
        print("-" * 60)

if __name__ == "__main__":
    asyncio.run(main())
