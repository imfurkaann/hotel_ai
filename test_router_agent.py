"""
Router Agent Test Suite
Tests intent classification and routing decisions.
"""
import asyncio
from backend.agents.router_agent import RouterAgent
from backend.config import logger
from colorama import init, Fore, Style

init(autoreset=True)

# Comprehensive test queries covering all intents and edge cases
TEST_QUERIES = [
    # Database Queries (should route to 'db')
    {
        "query": "Restoranlarınız var mı?",
        "expected_intent": "restaurant_query",
        "expected_route": ["db"],
        "description": "Restaurant availability query"
    },
    {
        "query": "Çocuk kulübü kaça kadar açık?",
        "expected_intent": "kids_club_query",
        "expected_route": ["db"],
        "description": "Kids club hours query"
    },
    {
        "query": "Havuz barı var mı?",
        "expected_intent": "bar_query",
        "expected_route": ["db"],
        "description": "Bar availability query"
    },
    {
        "query": "Spa merkezinde hangi hizmetler var?",
        "expected_intent": "facility_query",
        "expected_route": ["db"],
        "description": "Facility services query"
    },
    {
        "query": "Standart oda fiyatı ne kadar?",
        "expected_intent": "room_query",
        "expected_route": ["db"],
        "description": "Room pricing query"
    },
    {
        "query": "Masaj hizmeti var mı?",
        "expected_intent": "service_query",
        "expected_route": ["db"],
        "description": "Service availability query"
    },
    {
        "query": "Bu akşam hangi etkinlikler var?",
        "expected_intent": "event_query",
        "expected_route": ["db"],
        "description": "Event schedule query"
    },
    {
        "query": "Rezervasyonumu kontrol edebilir misiniz?",
        "expected_intent": "reservation_query",
        "expected_route": ["db"],
        "description": "Reservation check query"
    },
    
    # Document Queries (should route to 'doc')
    {
        "query": "Check-in saati nedir?",
        "expected_intent": "policy_question",
        "expected_route": ["doc"],
        "description": "Check-in policy query"
    },
    {
        "query": "Rezervasyonumu iptal edebilir miyim?",
        "expected_intent": "policy_question",
        "expected_route": ["doc"],
        "description": "Cancellation policy query"
    },
    {
        "query": "Evcil hayvan getirebilir miyim?",
        "expected_intent": "policy_question",
        "expected_route": ["doc"],
        "description": "Pet policy query"
    },
    {
        "query": "Her şey dahil pakette neler var?",
        "expected_intent": "package_info",
        "expected_route": ["doc"],
        "description": "Package details query"
    },
    {
        "query": "All inclusive'de alkollü içecekler dahil mi?",
        "expected_intent": "package_info",
        "expected_route": ["doc"],
        "description": "Package coverage query"
    },
    {
        "query": "Erken çıkış ücreti var mı?",
        "expected_intent": "policy_question",
        "expected_route": ["doc"],
        "description": "Early checkout policy"
    },
    
    # Hybrid Queries (should route to both 'db' and 'doc')
    {
        "query": "Spa'da masaj var mı ve fiyatı ne kadar?",
        "expected_intent": "hybrid_query",
        "expected_route": ["db", "doc"],
        "description": "Hybrid spa query"
    },
    {
        "query": "Havuz kaça kadar açık ve havuz barında ne içecekler var?",
        "expected_intent": "hybrid_query",
        "expected_route": ["db", "doc"],
        "description": "Hybrid pool query"
    },
    
    # Simple Greetings (should route to 'grm' only)
    {
        "query": "Merhaba",
        "expected_intent": "simple_greeting",
        "expected_route": ["grm"],
        "description": "Turkish greeting"
    },
    {
        "query": "Hello",
        "expected_intent": "simple_greeting",
        "expected_route": ["grm"],
        "description": "English greeting"
    },
    {
        "query": "Teşekkür ederim",
        "expected_intent": "simple_greeting",
        "expected_route": ["grm"],
        "description": "Thank you message"
    },
    {
        "query": "İyi günler",
        "expected_intent": "simple_greeting",
        "expected_route": ["grm"],
        "description": "Good day greeting"
    },
    
    # General Questions
    {
        "query": "Otel hakkında bilgi verir misiniz?",
        "expected_intent": "general_question",
        "expected_route": ["grm"],
        "description": "General hotel info"
    },
    {
        "query": "Size nasıl ulaşabilirim?",
        "expected_intent": "contact_info",
        "expected_route": ["grm"],
        "description": "Contact information query"
    },
    
    # Edge Cases and Ambiguous Queries
    {
        "query": "Restoran",
        "expected_intent": "restaurant_query",
        "expected_route": ["db"],
        "description": "Single word query"
    },
    {
        "query": "Çocuklar için ne var?",
        "expected_intent": "kids_club_query",
        "expected_route": ["db"],
        "description": "Ambiguous kids query"
    },
    {
        "query": "Ücretsiz mi?",
        "expected_intent": "general_question",
        "expected_route": ["grm"],
        "description": "Context-dependent query"
    },
    {
        "query": "Do you have a pool?",
        "expected_intent": "facility_query",
        "expected_route": ["db"],
        "description": "English facility query"
    },
    {
        "query": "Haben Sie Restaurants?",
        "expected_intent": "restaurant_query",
        "expected_route": ["db"],
        "description": "German restaurant query"
    },
]


async def test_router_agent():
    """Run comprehensive Router Agent tests."""
    
    print(f"\n{Fore.CYAN}{'='*70}")
    print(f"{Fore.CYAN}🧭 ROUTER AGENT TEST SUITE")
    print(f"{Fore.CYAN}{'='*70}\n")
    
    # Initialize router
    router = RouterAgent()
    
    total_tests = len(TEST_QUERIES)
    passed_tests = 0
    failed_tests = 0
    
    results = []
    
    # Group tests by expected route
    route_groups = {}
    for test in TEST_QUERIES:
        route_key = "+".join(sorted(test["expected_route"]))
        if route_key not in route_groups:
            route_groups[route_key] = []
        route_groups[route_key].append(test)
    
    print(f"{Fore.YELLOW}📊 Test Distribution:")
    for route, tests in route_groups.items():
        print(f"   Route to '{route}': {len(tests)} tests")
    print()
    
    for idx, test_case in enumerate(TEST_QUERIES, 1):
        query = test_case["query"]
        expected_intent = test_case["expected_intent"]
        expected_route = test_case["expected_route"]
        description = test_case["description"]
        
        print(f"{Fore.YELLOW}Test {idx}/{total_tests}: {description}")
        print(f"{Fore.WHITE}Query: '{query}'")
        
        try:
            # Execute router
            result = await router.run({
                "message": query,
                "has_image": False
            })
            
            if not result.get("success"):
                raise Exception(f"Router failed: {result.get('error', 'Unknown error')}")
            
            route_data = result["result"]
            detected_intent = route_data["intent"]
            detected_route = route_data["route_to"]
            confidence = route_data["confidence"]
            reasoning = route_data.get("reasoning", "No reasoning provided")
            
            # Validation
            test_passed = True
            failure_reasons = []
            
            # Validation 1: Intent classification
            intent_match = detected_intent == expected_intent
            if not intent_match:
                test_passed = False
                failure_reasons.append(f"Expected intent '{expected_intent}', got '{detected_intent}'")
            else:
                print(f"{Fore.GREEN}✓ Intent: {detected_intent}")
            
            # Validation 2: Routing decision
            # Sort both lists for comparison
            expected_sorted = sorted(expected_route)
            detected_sorted = sorted(detected_route)
            route_match = expected_sorted == detected_sorted
            
            if not route_match:
                test_passed = False
                failure_reasons.append(f"Expected route {expected_route}, got {detected_route}")
            else:
                print(f"{Fore.GREEN}✓ Route: {detected_route}")
            
            # Validation 3: Confidence (should be reasonable)
            if confidence < 0.3:
                print(f"{Fore.YELLOW}⚠ Low confidence: {confidence:.2f}")
            else:
                print(f"{Fore.GREEN}✓ Confidence: {confidence:.2f}")
            
            # Show reasoning
            print(f"{Fore.CYAN}  Reasoning: {reasoning}")
            
            # Track results
            if test_passed:
                passed_tests += 1
                print(f"{Fore.GREEN}✅ PASSED\n")
            else:
                failed_tests += 1
                print(f"{Fore.RED}❌ FAILED")
                for reason in failure_reasons:
                    print(f"{Fore.RED}   - {reason}")
                print()
            
            results.append({
                "query": query,
                "description": description,
                "expected_intent": expected_intent,
                "detected_intent": detected_intent,
                "expected_route": expected_route,
                "detected_route": detected_route,
                "confidence": confidence,
                "passed": test_passed,
                "failure_reasons": failure_reasons
            })
            
        except Exception as e:
            failed_tests += 1
            print(f"{Fore.RED}✗ Error: {str(e)}\n")
            results.append({
                "query": query,
                "description": description,
                "passed": False,
                "error": str(e)
            })
    
    # Summary
    print(f"{Fore.CYAN}{'='*70}")
    print(f"{Fore.CYAN}📊 TEST SUMMARY")
    print(f"{Fore.CYAN}{'='*70}\n")
    
    print(f"{Fore.YELLOW}Total Tests: {total_tests}")
    print(f"{Fore.GREEN}Passed: {passed_tests}")
    print(f"{Fore.RED}Failed: {failed_tests}")
    print(f"{Fore.CYAN}Success Rate: {passed_tests/total_tests*100:.1f}%\n")
    
    # Intent accuracy breakdown
    intent_stats = {}
    for r in results:
        if "expected_intent" in r:
            intent = r["expected_intent"]
            if intent not in intent_stats:
                intent_stats[intent] = {"total": 0, "correct": 0}
            intent_stats[intent]["total"] += 1
            if r["detected_intent"] == r["expected_intent"]:
                intent_stats[intent]["correct"] += 1
    
    print(f"{Fore.YELLOW}📋 Intent Classification Accuracy:")
    for intent, stats in sorted(intent_stats.items()):
        accuracy = stats["correct"] / stats["total"] * 100
        color = Fore.GREEN if accuracy >= 80 else Fore.YELLOW if accuracy >= 60 else Fore.RED
        print(f"   {color}{intent}: {stats['correct']}/{stats['total']} ({accuracy:.0f}%)")
    
    # Route accuracy breakdown
    route_stats = {}
    for r in results:
        if "expected_route" in r:
            route_key = "+".join(sorted(r["expected_route"]))
            if route_key not in route_stats:
                route_stats[route_key] = {"total": 0, "correct": 0}
            route_stats[route_key]["total"] += 1
            if sorted(r["detected_route"]) == sorted(r["expected_route"]):
                route_stats[route_key]["correct"] += 1
    
    print(f"\n{Fore.YELLOW}🎯 Routing Decision Accuracy:")
    for route, stats in sorted(route_stats.items()):
        accuracy = stats["correct"] / stats["total"] * 100
        color = Fore.GREEN if accuracy >= 80 else Fore.YELLOW if accuracy >= 60 else Fore.RED
        print(f"   {color}Route to '{route}': {stats['correct']}/{stats['total']} ({accuracy:.0f}%)")
    
    # Failed tests detail
    if failed_tests > 0:
        print(f"\n{Fore.RED}❌ Failed Tests Detail:\n")
        for r in results:
            if not r["passed"] and "failure_reasons" in r:
                print(f"{Fore.YELLOW}   • {r['description']}")
                print(f"{Fore.WHITE}     Query: {r['query']}")
                for reason in r["failure_reasons"]:
                    print(f"{Fore.RED}     - {reason}")
                print()
    
    # Overall assessment
    print(f"{Fore.CYAN}{'='*70}")
    success_rate = passed_tests / total_tests * 100
    
    if success_rate >= 90:
        print(f"{Fore.GREEN}✅ Excellent! Router Agent is performing very well.")
    elif success_rate >= 75:
        print(f"{Fore.YELLOW}⚠️  Good performance, but some improvements needed.")
    else:
        print(f"{Fore.RED}❌ Significant issues detected. Review failed tests.")
    
    print(f"{Fore.CYAN}{'='*70}\n")
    
    return results


if __name__ == "__main__":
    asyncio.run(test_router_agent())
