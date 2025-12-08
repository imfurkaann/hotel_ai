"""
Agent Performance Analysis & Optimization Recommendations
"""
import asyncio
from backend.agents.router_agent import RouterAgent
from backend.agents.db_agent import DatabaseAgent
from backend.agents.document_agent import DocumentAgent
from backend.agents.grm_agent import GuestRelationshipManagerAgent
from backend.agents.vision_agent import VisionAgent
from backend.services.openai_service import openai_manager
from backend.models.database import get_db
from colorama import init, Fore

init(autoreset=True)

async def analyze_agents():
    """Analyze all agents for performance bottlenecks."""
    
    print(f"\n{Fore.CYAN}{'='*70}")
    print(f"{Fore.CYAN}AGENT PERFORMANCE ANALYSIS")
    print(f"{Fore.CYAN}{'='*70}\n")
    
    # Test message
    test_message = "Havuzda bar var mı?"
    test_image_url = "https://images.unsplash.com/photo-1513104890138-7c749659a591?w=400"
    
    agents_to_test = []
    
    # 1. Router Agent
    print(f"{Fore.YELLOW}1️⃣  RouterAgent")
    print(f"   Purpose: Intent classification & routing")
    router = RouterAgent()
    
    import time
    start = time.time()
    result = await router.run({"message": test_message, "has_image": False})
    duration = time.time() - start
    
    if result["success"]:
        tokens = result["metadata"].get("tokens_used", 0)
        cost = result["metadata"].get("cost", 0)
        exec_time = result["metadata"].get("execution_time_ms", 0)
        
        print(f"   ✅ Status: Working")
        print(f"   ⚡ Time: {exec_time}ms ({duration:.2f}s actual)")
        print(f"   🎯 Tokens: {tokens}")
        print(f"   💰 Cost: ${cost:.6f}")
        print(f"   📊 Result: {result['result'].get('intent')} -> {result['result'].get('route_to')}")
        
        # Analysis
        if exec_time > 1000:
            print(f"   ⚠️  SLOW: Consider caching common patterns")
        if tokens > 200:
            print(f"   ⚠️  HIGH TOKENS: Shorten prompts")
            
        agents_to_test.append({
            "name": "RouterAgent",
            "time": exec_time,
            "tokens": tokens,
            "cost": cost,
            "status": "✅",
            "issues": []
        })
    else:
        print(f"   ❌ Status: ERROR - {result.get('error')}")
        agents_to_test.append({
            "name": "RouterAgent",
            "status": "❌",
            "error": result.get("error")
        })
    
    print()
    
    # 2. DB Agent
    print(f"{Fore.YELLOW}2️⃣  DatabaseAgent")
    print(f"   Purpose: Structured data queries")
    
    async for db in get_db():
        db_agent = DatabaseAgent(openai_manager)
        
        start = time.time()
        result = await db_agent.execute(
            user_message=test_message,
            conversation_history=[],
            db=db
        )
        duration = time.time() - start
        
        if "error" not in result:
            print(f"   ✅ Status: Working")
            print(f"   ⚡ Time: {duration:.2f}s")
            print(f"   🎯 Tokens: {result.get('tokens_used', 0)}")
            print(f"   💰 Cost: ${result.get('cost', 0):.6f}")
            print(f"   📊 Intent: {result.get('query_intent')}")
            print(f"   📝 Records: {result.get('records_found', 0)}")
            
            # Analysis
            if duration > 3.0:
                print(f"   ⚠️  SLOW: Query or LLM summary taking too long")
            if result.get('tokens_used', 0) > 1500:
                print(f"   ⚠️  HIGH TOKENS: Data summary too verbose")
                
            agents_to_test.append({
                "name": "DatabaseAgent",
                "time": int(duration * 1000),
                "tokens": result.get('tokens_used', 0),
                "cost": result.get('cost', 0),
                "status": "✅",
                "issues": []
            })
        else:
            print(f"   ❌ Status: ERROR - {result.get('error')}")
            agents_to_test.append({
                "name": "DatabaseAgent",
                "status": "❌",
                "error": result.get("error")
            })
        
        break  # Only need one DB session
    
    print()
    
    # 3. Document Agent
    print(f"{Fore.YELLOW}3️⃣  DocumentAgent")
    print(f"   Purpose: Policy & document queries")
    
    async for db in get_db():
        doc_agent = DocumentAgent(openai_manager)
        
        start = time.time()
        result = await doc_agent.execute(
            user_message="Check-in saati kaç?",
            conversation_history=[],
            db=db
        )
        duration = time.time() - start
        
        if "error" not in result:
            print(f"   ✅ Status: Working")
            print(f"   ⚡ Time: {duration:.2f}s")
            print(f"   🎯 Tokens: {result.get('tokens_used', 0)}")
            print(f"   💰 Cost: ${result.get('cost', 0):.6f}")
            print(f"   📄 Docs Found: {result.get('documents_found', 0)}")
            
            # Analysis
            if duration > 2.5:
                print(f"   ⚠️  SLOW: Embedding search or LLM generation slow")
            if result.get('tokens_used', 0) > 800:
                print(f"   ⚠️  HIGH TOKENS: Consider shorter context")
                
            agents_to_test.append({
                "name": "DocumentAgent",
                "time": int(duration * 1000),
                "tokens": result.get('tokens_used', 0),
                "cost": result.get('cost', 0),
                "status": "✅",
                "issues": []
            })
        else:
            print(f"   ❌ Status: ERROR - {result.get('error')}")
            agents_to_test.append({
                "name": "DocumentAgent",
                "status": "❌",
                "error": result.get("error")
            })
        
        break
    
    print()
    
    # 4. GRM Agent
    print(f"{Fore.YELLOW}4️⃣  GuestRelationshipManagerAgent")
    print(f"   Purpose: General response & fallback")
    
    grm_agent = GuestRelationshipManagerAgent(openai_manager)
    
    start = time.time()
    result = await grm_agent.execute(
        user_message="Merhaba",
        conversation_history=[],
        detected_language="tr"
    )
    duration = time.time() - start
    
    if "error" not in result:
        print(f"   ✅ Status: Working")
        print(f"   ⚡ Time: {duration:.2f}s")
        print(f"   🎯 Tokens: {result.get('tokens_used', 0)}")
        print(f"   💰 Cost: ${result.get('cost', 0):.6f}")
        
        # Analysis
        if duration > 2.0:
            print(f"   ⚠️  SLOW: Consider faster model for greetings")
        if result.get('tokens_used', 0) > 500:
            print(f"   ⚠️  HIGH TOKENS: Responses too long")
            
        agents_to_test.append({
            "name": "GRMAgent",
            "time": int(duration * 1000),
            "tokens": result.get('tokens_used', 0),
            "cost": result.get('cost', 0),
            "status": "✅",
            "issues": []
        })
    else:
        print(f"   ❌ Status: ERROR - {result.get('error')}")
        agents_to_test.append({
            "name": "GRMAgent",
            "status": "❌",
            "error": result.get("error")
        })
    
    print()
    
    # 5. Vision Agent
    print(f"{Fore.YELLOW}5️⃣  VisionAgent")
    print(f"   Purpose: Image analysis (GPT-4 Vision)")
    
    vision_agent = VisionAgent(openai_manager)
    
    start = time.time()
    result = await vision_agent.execute(
        user_message="Bu yemek kaç kalori?",
        image_url=test_image_url,
        conversation_history=[]
    )
    duration = time.time() - start
    
    if "error" not in result:
        print(f"   ✅ Status: Working")
        print(f"   ⚡ Time: {duration:.2f}s")
        print(f"   🎯 Tokens: {result.get('tokens_used', 0)}")
        print(f"   💰 Cost: ${result.get('cost', 0):.6f}")
        print(f"   🖼️  Type: {result.get('analysis_type')}")
        
        # Analysis
        if duration > 15.0:
            print(f"   ⚠️  SLOW: GPT-4 Vision is inherently slow (expected)")
        if result.get('cost', 0) > 0.01:
            print(f"   ⚠️  HIGH COST: GPT-4 Vision is expensive (expected)")
            
        agents_to_test.append({
            "name": "VisionAgent",
            "time": int(duration * 1000),
            "tokens": result.get('tokens_used', 0),
            "cost": result.get('cost', 0),
            "status": "✅",
            "issues": []
        })
    else:
        print(f"   ❌ Status: ERROR - {result.get('error')}")
        agents_to_test.append({
            "name": "VisionAgent",
            "status": "❌",
            "error": result.get("error")
        })
    
    print()
    
    # Summary
    print(f"\n{Fore.CYAN}{'='*70}")
    print(f"{Fore.CYAN}📊 SUMMARY")
    print(f"{Fore.CYAN}{'='*70}\n")
    
    working = [a for a in agents_to_test if a["status"] == "✅"]
    broken = [a for a in agents_to_test if a["status"] == "❌"]
    
    print(f"{Fore.GREEN}✅ Working Agents: {len(working)}/{len(agents_to_test)}")
    if broken:
        print(f"{Fore.RED}❌ Broken Agents: {len(broken)}")
        for agent in broken:
            print(f"   - {agent['name']}: {agent.get('error', 'Unknown error')}")
    
    if working:
        print(f"\n{Fore.YELLOW}⚡ Performance Comparison:")
        print(f"{'Agent':<20} {'Time':<12} {'Tokens':<10} {'Cost':<12}")
        print(f"{'-'*54}")
        for agent in sorted(working, key=lambda x: x["time"]):
            print(f"{agent['name']:<20} {agent['time']:>8}ms  {agent['tokens']:>8}  ${agent['cost']:>10.6f}")
        
        total_time = sum(a["time"] for a in working)
        total_tokens = sum(a["tokens"] for a in working)
        total_cost = sum(a["cost"] for a in working)
        
        print(f"{'-'*54}")
        print(f"{'TOTAL':<20} {total_time:>8}ms  {total_tokens:>8}  ${total_cost:>10.6f}")
    
    print(f"\n{Fore.CYAN}{'='*70}\n")
    
    # Recommendations
    print(f"{Fore.MAGENTA}💡 OPTIMIZATION RECOMMENDATIONS:\n")
    
    print(f"{Fore.WHITE}1. Parallel Execution:")
    print(f"   ✅ Already implemented in ChatOrchestrator")
    print(f"   DB + Document + Vision agents run in parallel\n")
    
    print(f"{Fore.WHITE}2. Caching:")
    print(f"   ✅ Semantic cache implemented")
    print(f"   💡 Consider adding router intent cache for common queries\n")
    
    print(f"{Fore.WHITE}3. Token Optimization:")
    print(f"   ✅ DB Agent: Reduced to 15 records, 800 tokens")
    print(f"   ✅ Doc Agent: Reduced to 400 tokens")
    print(f"   ✅ Router: 150 tokens, quick shortcuts\n")
    
    print(f"{Fore.WHITE}4. Model Selection:")
    print(f"   ✅ Using gpt-4o-mini for fast agents")
    print(f"   ✅ Using gpt-4o only for Vision (required)\n")
    
    print(f"{Fore.WHITE}5. Potential Improvements:")
    print(f"   • Add Redis cache for router decisions")
    print(f"   • Implement request batching for Vision")
    print(f"   • Consider streaming responses for GRM")
    print(f"   • Add circuit breaker for failing agents\n")
    
    print(f"{Fore.CYAN}{'='*70}\n")


if __name__ == "__main__":
    asyncio.run(analyze_agents())
