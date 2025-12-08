"""
Quick test for bar beverages display
"""
import asyncio
from backend.agents.db_agent import DatabaseAgent
from backend.services.openai_service import openai_manager
from colorama import init, Fore, Style

init(autoreset=True)


async def test_bar_query():
    """Test bar beverage query."""
    
    print(f"\n{Fore.CYAN}{'='*70}")
    print(f"{Fore.CYAN}🍹 BAR & BEVERAGES TEST")
    print(f"{Fore.CYAN}{'='*70}\n")
    
    # Initialize agent
    db_agent = DatabaseAgent(openai_manager)
    
    # Test query
    query = "Pool bar'da hangi içecekler var?"
    
    print(f"{Fore.YELLOW}Query: {query}\n")
    
    # Execute
    result = await db_agent.execute(query)
    
    # Display results
    print(f"{Fore.GREEN}Intent: {result.get('intent')}")
    print(f"{Fore.GREEN}Records Found: {result.get('records_found')}\n")
    
    print(f"{Fore.CYAN}{'='*70}")
    print(f"{Fore.CYAN}SUMMARY:")
    print(f"{Fore.CYAN}{'='*70}\n")
    
    print(result.get('data_summary', 'No summary'))
    
    print(f"\n{Fore.CYAN}{'='*70}")
    print(f"{Fore.CYAN}RAW DATA:")
    print(f"{Fore.CYAN}{'='*70}\n")
    
    import json
    print(json.dumps(result.get('data', []), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(test_bar_query())
