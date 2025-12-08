"""
Test Web Agent - Real-time web search functionality
"""
import asyncio
from backend.agents.web_agent import WebAgent
from backend.services.openai_service import openai_manager
from colorama import init, Fore

init(autoreset=True)


async def test_web_agent():
    """Test web agent with various queries."""
    
    print(f"\n{Fore.CYAN}{'='*70}")
    print(f"{Fore.CYAN}WEB AGENT TEST SUITE")
    print(f"{Fore.CYAN}{'='*70}\n")
    
    web_agent = WebAgent(openai_manager)
    
    test_queries = [
        {
            "query": "Otele en yakın eczane nerede?",
            "description": "Nearby pharmacy location"
        },
        {
            "query": "Antalya'da bugün hava nasıl?",
            "description": "Current weather information"
        },
        {
            "query": "Otelden havalimanına nasıl gidilir?",
            "description": "Airport directions"
        },
        {
            "query": "Side antik kenti ziyaret saatleri",
            "description": "Tourist attraction hours"
        },
        {
            "query": "Yakınlarda iyi bir restoran öner",
            "description": "Restaurant recommendation"
        }
    ]
    
    results = []
    total_tokens = 0
    total_cost = 0
    
    for i, test in enumerate(test_queries, 1):
        print(f"{Fore.YELLOW}Test {i}/{len(test_queries)}: {test['description']}")
        print(f"{Fore.WHITE}Query: {test['query']}")
        print(f"{Fore.WHITE}{'-'*70}")
        
        try:
            result = await web_agent.execute(
                user_message=test['query'],
                conversation_history=[]
            )
            
            if "error" not in result:
                print(f"{Fore.GREEN}✓ Success!")
                print(f"\n{Fore.CYAN}Response:")
                print(f"{Fore.WHITE}{result['response']}\n")
                
                if result.get('sources'):
                    print(f"{Fore.MAGENTA}Sources ({len(result['sources'])}):")
                    for j, source in enumerate(result['sources'][:2], 1):
                        print(f"  {j}. {source['title']}")
                        print(f"     {source['url'][:60]}...")
                    print()
                
                print(f"{Fore.CYAN}Metrics:")
                print(f"  Tokens: {result.get('tokens_used', 0)}")
                print(f"  Cost: ${result.get('cost', 0):.6f}")
                
                if result.get('fallback'):
                    print(f"{Fore.YELLOW}  ⚠️ Fallback mode (no web search)")
                
                total_tokens += result.get('tokens_used', 0)
                total_cost += result.get('cost', 0)
                
                results.append({
                    'query': test['query'],
                    'success': True,
                    'has_sources': len(result.get('sources', [])) > 0,
                    'fallback': result.get('fallback', False)
                })
            else:
                print(f"{Fore.RED}✗ Error: {result['error']}")
                results.append({
                    'query': test['query'],
                    'success': False,
                    'error': result['error']
                })
            
        except Exception as e:
            print(f"{Fore.RED}✗ Exception: {str(e)}")
            results.append({
                'query': test['query'],
                'success': False,
                'error': str(e)
            })
        
        print(f"{Fore.WHITE}{'='*70}\n")
        await asyncio.sleep(1)  # Rate limiting
    
    # Summary
    print(f"\n{Fore.CYAN}{'='*70}")
    print(f"{Fore.CYAN}TEST SUMMARY")
    print(f"{Fore.CYAN}{'='*70}\n")
    
    successful = sum(1 for r in results if r['success'])
    with_sources = sum(1 for r in results if r.get('has_sources', False))
    fallback_count = sum(1 for r in results if r.get('fallback', False))
    
    print(f"{Fore.WHITE}Total Tests: {len(results)}")
    print(f"{Fore.GREEN}Successful: {successful}")
    print(f"{Fore.RED}Failed: {len(results) - successful}")
    print(f"{Fore.YELLOW}Success Rate: {successful/len(results)*100:.0f}%\n")
    
    if with_sources > 0:
        print(f"{Fore.CYAN}Web Search Performance:")
        print(f"  Queries with sources: {with_sources}/{successful}")
        print(f"  Fallback responses: {fallback_count}/{successful}")
        print(f"  Search success rate: {(with_sources/successful)*100:.0f}%\n")
    
    if successful > 0:
        print(f"{Fore.MAGENTA}Cost Analysis:")
        print(f"  Total Tokens: {total_tokens:,}")
        print(f"  Total Cost: ${total_cost:.6f}")
        print(f"  Avg Cost/Query: ${total_cost/successful:.6f}\n")
    
    # Failed tests
    failed = [r for r in results if not r['success']]
    if failed:
        print(f"{Fore.RED}Failed Tests:")
        for r in failed:
            print(f"  • {r['query']}")
            print(f"    Error: {r.get('error', 'Unknown')}")
        print()
    
    # Recommendations
    print(f"{Fore.CYAN}Recommendations:")
    if fallback_count == successful:
        print(f"{Fore.YELLOW}  ⚠️ All queries used fallback mode")
        print(f"  Check Tavily API key configuration in .env")
        print(f"  Current key: {'Set' if web_agent.tavily_api_key else 'Not set'}")
    elif with_sources > 0:
        print(f"{Fore.GREEN}  ✓ Web search is working!")
        print(f"  ✓ Tavily API integration successful")
    
    print(f"\n{Fore.CYAN}{'='*70}\n")


if __name__ == "__main__":
    asyncio.run(test_web_agent())
