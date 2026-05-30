"""
Test Web Agent - General and Dynamic Search Scenarios
"""
import sys
import os
import asyncio

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

from backend.agents.web_agent import WebAgent
from backend.services.openai_service import openai_manager

TEST_CASES = [
    {
        "category": "Mekan ve Müze (Attraction/Museum)",
        "query": "Side antik kenti giriş ücreti ne kadar ve hangi saatlerde ziyaret edilebilir"
    },
    {
        "category": "Hava Durumu (Weather)",
        "query": "Antalya'da yarın hava nasıl, yağmur bekliyor mu"
    },
    {
        "category": "Mekan/Restoran Önerisi (Recommendation)",
        "query": "Antalya Kaleiçi yakınlarında en popüler balık restoranları hangileri"
    }
]

async def main():
    print("=== STARTING DYNAMIC WEBAGENT MULTI-CATEGORY TESTS ===")
    web_agent = WebAgent(openai_manager)
    
    for idx, case in enumerate(TEST_CASES, 1):
        print(f"\n[Test {idx}] Kategori: {case['category']}")
        print(f"Query: '{case['query']}'")
        print("Generating response...")
        
        try:
            result = await web_agent.execute(
                user_message=case['query'],
                conversation_history=[]
            )
            
            print("\n--- RESPONSE ---")
            print(result.get("response"))
            print("----------------")
            
            if result.get("sources"):
                print(f"Sources used ({len(result['sources'])}):")
                for s_idx, source in enumerate(result["sources"][:2], 1):
                    print(f"  {s_idx}. {source['title']} - {source['url']}")
            
        except Exception as e:
            print(f"Error executing test case {idx}: {e}")
            
        print("-" * 70)
        # Sleep for a moment to prevent rate limit limits
        await asyncio.sleep(1)

if __name__ == "__main__":
    asyncio.run(main())
