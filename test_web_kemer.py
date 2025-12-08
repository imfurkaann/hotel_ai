"""
Test Web Agent - Antalya to Kemer transportation
"""
import asyncio
from backend.agents.web_agent import WebAgent
from backend.services.openai_service import openai_manager
from colorama import init, Fore

init(autoreset=True)


async def test_kemer_route():
    """Test Antalya to Kemer route."""
    
    print(f"\n{Fore.CYAN}{'='*70}")
    print(f"{Fore.CYAN}WEB AGENT TEST - ANTALYA TO KEMER")
    print(f"{Fore.CYAN}{'='*70}\n")
    
    web_agent = WebAgent(openai_manager)
    
    queries = [
        "Antalya'dan Kemer'e nasıl gidilir?",
        "Antalya Kemer arası ulaşım seçenekleri neler?",
        "Antalyadan Kemere otobüs var mı?",
    ]
    
    for i, query in enumerate(queries, 1):
        print(f"{Fore.YELLOW}Test {i}/{len(queries)}")
        print(f"{Fore.WHITE}Query: {query}")
        print(f"{Fore.WHITE}{'-'*70}\n")
        
        try:
            result = await web_agent.execute(
                user_message=query,
                conversation_history=[]
            )
            
            if "error" not in result:
                print(f"{Fore.GREEN}✓ Response:\n")
                print(f"{Fore.WHITE}{result['response']}\n")
                
                # Check if Kemertur is mentioned
                response_lower = result['response'].lower()
                if 'kemertur' in response_lower:
                    print(f"{Fore.GREEN}✓✓ Kemertur mentioned!")
                else:
                    print(f"{Fore.YELLOW}⚠️  Kemertur NOT mentioned")
                
                # Check if URLs/links included (should NOT be)
                if 'http' in result['response'] or 'www.' in result['response']:
                    print(f"{Fore.RED}✗ URLs found in response (should be removed)")
                else:
                    print(f"{Fore.GREEN}✓ No URLs in response (correct)")
                
                print(f"\n{Fore.CYAN}Sources found: {len(result.get('sources', []))}")
                if result.get('sources'):
                    print(f"{Fore.MAGENTA}Source titles:")
                    for j, source in enumerate(result['sources'], 1):
                        print(f"  {j}. {source['title'][:60]}")
                
                print(f"\n{Fore.CYAN}Tokens: {result.get('tokens_used', 0)}")
                print(f"{Fore.CYAN}Cost: ${result.get('cost', 0):.6f}")
                
            else:
                print(f"{Fore.RED}✗ Error: {result['error']}")
            
        except Exception as e:
            print(f"{Fore.RED}✗ Exception: {str(e)}")
        
        print(f"\n{Fore.WHITE}{'='*70}\n")
        await asyncio.sleep(1)
    
    print(f"{Fore.CYAN}Test completed!\n")


if __name__ == "__main__":
    asyncio.run(test_kemer_route())
