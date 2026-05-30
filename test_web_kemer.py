"""
Test Web Agent - Antalya to Kemer Transport Quality Test
"""
import sys
import os
import asyncio

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

from backend.agents.web_agent import WebAgent
from backend.services.openai_service import openai_manager

async def main():
    print("=== WEB AGENT OPTIMIZATION VERIFICATION (ANTALYA TO KEMER) ===")
    web_agent = WebAgent(openai_manager)
    
    query = "antalyadan kemere nasıl gidebilirim"
    print(f"Query: '{query}'")
    print("Generating response (this uses gpt-4o and parallel search queries)...")
    
    try:
        result = await web_agent.execute(
            user_message=query,
            conversation_history=[]
        )
        
        print("\n--- RESPONSE FROM WEBAGENT ---")
        print(result.get("response"))
        print("\n------------------------------")
        
        if result.get("sources"):
            print(f"Sources used ({len(result['sources'])}):")
            for idx, source in enumerate(result["sources"][:3], 1):
                print(f"  {idx}. {source['title']} - {source['url']}")
        
        # Simple quality assertion
        response_text = result.get("response", "").lower()
        checks = ["migros", "otogar", "deniz", "dakika", "saat"]
        matches = [word for word in checks if word in response_text]
        
        print(f"\nKeyword quality checks: {matches} (Found {len(matches)}/{len(checks)})")
        
    except Exception as e:
        print(f"Error executing search test: {e}")

if __name__ == "__main__":
    asyncio.run(main())
