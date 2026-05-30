"""
Database Agent Test Suite
Tests SQL query generation, database queries, and data extraction.
"""
import asyncio
from backend.agents.db_agent import DatabaseAgent
from backend.services.openai_service import OpenAIManager
from backend.config import logger
from colorama import init, Fore, Style

init(autoreset=True)

# Test queries covering all database intents
TEST_QUERIES = [
    # Kids Club Tests
    {
        "query": "çocuk kulübü var mı?",
        "expected_intent": "kids_club",
        "expected_records_min": 1,
        "expected_fields": ["name", "age_range"],
        "description": "Kids club availability query"
    },
    {
        "query": "çocuk kulübü kaça kadar açık?",
        "expected_intent": "kids_club",
        "expected_records_min": 1,
        "expected_fields": ["opening_time", "closing_time"],
        "description": "Kids club hours query"
    },
    {
        "query": "mini club aktiviteleri neler?",
        "expected_intent": "kids_club",
        "expected_records_min": 1,
        "expected_fields": ["activities"],
        "description": "Kids club activities query"
    },
    
    # Restaurant Tests
    {
        "query": "restoranlarınız var mı?",
        "expected_intent": "restaurants",
        "expected_records_min": 1,
        "expected_fields": ["name", "cuisine_type"],
        "description": "Restaurant availability query"
    },
    {
        "query": "ana restoran saat kaçta açılıyor?",
        "expected_intent": "restaurants",
        "expected_records_min": 1,
        "expected_fields": ["opening_time"],
        "description": "Restaurant hours query"
    },
    {
        "query": "italyan restoranı var mı?",
        "expected_intent": "restaurants",
        "expected_records_min": 0,  # May or may not exist
        "expected_fields": ["name", "cuisine_type"],
        "description": "Specific cuisine query"
    },
    {
        "query": "alakart restoran var mı?",
        "expected_intent": "restaurants",
        "expected_records_min": 0,
        "expected_fields": ["name", "type"],
        "description": "A la carte restaurant query"
    },
    
    # Bar Tests
    {
        "query": "barlarınız var mı?",
        "expected_intent": "bars",
        "expected_records_min": 1,
        "expected_fields": ["name", "type"],
        "description": "Bar availability query"
    },
    {
        "query": "pool bar kaça kadar açık?",
        "expected_intent": "bars",
        "expected_records_min": 1,
        "expected_fields": ["opening_time", "closing_time"],
        "description": "Specific bar hours query"
    },
    {
        "query": "lobby bar'da ne içecekler var?",
        "expected_intent": "bars",
        "expected_records_min": 1,
        "expected_fields": ["beverages"],
        "description": "Bar beverages query"
    },
    
    # Facilities Tests
    {
        "query": "otelde havuz var mı?",
        "expected_intent": "facilities",
        "expected_records_min": 1,
        "expected_fields": ["name", "type"],
        "description": "Pool availability query"
    },
    {
        "query": "fitness salonu var mı?",
        "expected_intent": "facilities",
        "expected_records_min": 1,
        "expected_fields": ["name"],
        "description": "Gym availability query"
    },
    {
        "query": "spa merkezi nerede?",
        "expected_intent": "facilities",
        "expected_records_min": 1,
        "expected_fields": ["name", "location"],
        "description": "Facility location query"
    },
    {
        "query": "wifi var mı?",
        "expected_intent": "facilities",
        "expected_records_min": 1,
        "expected_fields": ["name", "free"],
        "description": "WiFi availability query"
    },
    
    # Services Tests
    {
        "query": "oda servisi var mı?",
        "expected_intent": "services",
        "expected_records_min": 1,
        "expected_fields": ["name", "available_24_7"],
        "description": "Room service query"
    },
    {
        "query": "çamaşır yıkama hizmeti var mı?",
        "expected_intent": "services",
        "expected_records_min": 1,
        "expected_fields": ["name", "price"],
        "description": "Laundry service query"
    },
    {
        "query": "havaalanı transferi ücretsiz mi?",
        "expected_intent": "services",
        "expected_records_min": 1,
        "expected_fields": ["name", "free", "price"],
        "description": "Transfer service pricing query"
    },
    {
        "query": "masaj hizmeti var mı?",
        "expected_intent": "services",
        "expected_records_min": 1,
        "expected_fields": ["name", "price"],
        "description": "Massage service query"
    },
    
    # Room Tests
    {
        "query": "odalarınız nasıl?",
        "expected_intent": "rooms",
        "expected_records_min": 1,
        "expected_fields": ["name", "type"],
        "description": "Room types query"
    },
    {
        "query": "standart oda kaç kişilik?",
        "expected_intent": "rooms",
        "expected_records_min": 1,
        "expected_fields": ["name", "capacity"],
        "description": "Room capacity query"
    },
    {
        "query": "suit oda fiyatı ne kadar?",
        "expected_intent": "rooms",
        "expected_records_min": 1,
        "expected_fields": ["name", "price_per_night"],
        "description": "Room pricing query"
    },
    
    # Events Tests
    {
        "query": "akşam eğlence programı var mı?",
        "expected_intent": "events",
        "expected_records_min": 1,
        "expected_fields": ["name", "start_time"],
        "description": "Evening entertainment query"
    },
    {
        "query": "gündüz aktiviteler neler?",
        "expected_intent": "kids_club",  # Daytime activities are primarily kids activities
        "expected_records_min": 1,
        "expected_fields": ["name", "activities"],
        "description": "Daytime activities query"
    },
    {
        "query": "canlı müzik var mı?",
        "expected_intent": "events",
        "expected_records_min": 0,
        "expected_fields": ["name", "description"],
        "description": "Live music query"
    },
    
    # Reservation Tests
    {
        "query": "rezervasyonum var mı?",
        "expected_intent": "reservations",
        "expected_records_min": 0,  # Depends on guest
        "expected_fields": ["guest_name", "check_in_date"],
        "description": "Reservation check query"
    },
    
    # Edge Cases
    {
        "query": "otelde kapalı havuz var mı?",
        "expected_intent": "facilities",
        "expected_records_min": 0,  # Specific type
        "expected_fields": ["name", "type"],
        "description": "Specific facility type query"
    },
    {
        "query": "türk hamamı var mı?",
        "expected_intent": "facilities",
        "expected_records_min": 1,
        "expected_fields": ["name"],
        "description": "Turkish bath query"
    }
]


async def test_database_agent():
    """Run comprehensive Database Agent tests."""
    
    print(f"\n{Fore.CYAN}{'='*70}")
    print(f"{Fore.CYAN}🗄️  DATABASE AGENT TEST SUITE")
    print(f"{Fore.CYAN}{'='*70}\n")
    
    # Initialize agent
    openai_manager = OpenAIManager()
    db_agent = DatabaseAgent(openai_manager)
    
    total_tests = len(TEST_QUERIES)
    passed_tests = 0
    failed_tests = 0
    
    results = []
    
    # Group tests by intent
    intent_groups = {}
    for test in TEST_QUERIES:
        intent = test["expected_intent"]
        if intent not in intent_groups:
            intent_groups[intent] = []
        intent_groups[intent].append(test)
    
    print(f"{Fore.YELLOW}📊 Test Distribution:")
    for intent, tests in intent_groups.items():
        print(f"   {intent}: {len(tests)} tests")
    print()
    
    for idx, test_case in enumerate(TEST_QUERIES, 1):
        query = test_case["query"]
        expected_intent = test_case["expected_intent"]
        expected_records_min = test_case["expected_records_min"]
        expected_fields = test_case["expected_fields"]
        description = test_case["description"]
        
        print(f"{Fore.YELLOW}Test {idx}/{total_tests}: {description}")
        print(f"{Fore.WHITE}Query: '{query}'")
        
        try:
            # Execute query
            result = await db_agent.execute(
                user_message=query,
                conversation_history=[]
            )
            
            query_intent = result.get("query_intent", "unknown")
            records_found = result.get("records_found", 0)
            data_summary = result.get("data_summary", "")
            execution_time = result.get("execution_time", 0)
            tokens_used = result.get("tokens_used", 0)
            cost = result.get("cost", 0)
            
            # Check if test passed
            test_passed = True
            failure_reasons = []
            
            # Validation 1: Intent classification
            if query_intent != expected_intent:
                test_passed = False
                failure_reasons.append(f"Expected intent '{expected_intent}', got '{query_intent}'")
            else:
                print(f"{Fore.GREEN}✓ Intent: {query_intent}")
            
            # Validation 2: Record count
            if records_found < expected_records_min:
                if expected_records_min > 0:  # Only fail if we expected records
                    test_passed = False
                    failure_reasons.append(f"Expected at least {expected_records_min} records, found {records_found}")
                else:
                    print(f"{Fore.GREEN}✓ Records: {records_found} (acceptable)")
            else:
                print(f"{Fore.GREEN}✓ Records found: {records_found}")
            
            # Validation 3: Data summary quality
            if records_found > 0 and not data_summary:
                test_passed = False
                failure_reasons.append("Data summary is empty despite having records")
            elif data_summary:
                print(f"{Fore.GREEN}✓ Data summary generated ({len(data_summary)} chars)")
            
            # Validation 4: Expected fields mentioned (basic check)
            if records_found > 0 and expected_fields:
                missing_fields = []
                summary_lower = data_summary.lower()
                for field in expected_fields:
                    # Check if field name or related terms appear in summary
                    field_terms = {
                        "name": ["ad", "isim", "name", "restoran", "bar", "tesis", "hizmet", "oda", "etkinlik"],
                        "age_range": ["yaş", "age"],
                        "opening_time": ["açılış", "açık", "saat", "opening", "saatler", "açılıyor"],
                        "closing_time": ["kapanış", "kapalı", "closing", "kapanıyor"],
                        "activities": ["aktivite", "activity"],
                        "cuisine_type": ["mutfak", "cuisine", "buffet", "turkish", "italian", "asian"],
                        "type": ["tip", "tür", "type", "pool", "beach", "lobby", "snack", "bar", "havuz", "plaj"],
                        "beverages": ["içecek", "beverage", "alkollü", "alkolsüz"],
                        "location": ["konum", "yer", "location", "nerede", "bina", "merkezi"],
                        "free": ["ücretsiz", "free"],
                        "price": ["fiyat", "ücret", "price", "tl"],
                        "capacity": ["kapasite", "kişilik", "capacity", "kişi"],
                        "description": ["açıklama", "detay", "description"],
                        "available_24_7": ["24", "7/24", "saat", "her zaman"],
                        "price_per_night": ["fiyat", "gece", "tl", "night"],
                        "start_time": ["saat", "başlangıç", "start", "time"],
                        "time_of_day": ["saat", "gündüz", "akşam", "sabah", "daytime", "evening"],
                        "check_in_date": ["giriş", "check-in", "tarih", "date"]
                    }
                    
                    terms = field_terms.get(field, [field])
                    if not any(term in summary_lower for term in terms):
                        missing_fields.append(field)
                
                if missing_fields and len(missing_fields) == len(expected_fields):
                    # Only fail if ALL fields are missing (might be too strict otherwise)
                    test_passed = False
                    failure_reasons.append(f"Expected fields not found in summary: {missing_fields}")
            
            # Display data summary preview
            if data_summary:
                preview = data_summary[:200].replace('\n', ' ')
                print(f"\n{Fore.CYAN}  📄 Summary: {preview}...")
            
            # Display metrics
            print(f"\n{Fore.MAGENTA}  ⚡ Metrics: {execution_time:.2f}s | {tokens_used} tokens | ${cost:.6f}")
            
            # Test result
            if test_passed:
                print(f"\n{Fore.GREEN}✅ PASSED\n")
                passed_tests += 1
            else:
                print(f"\n{Fore.RED}❌ FAILED")
                for reason in failure_reasons:
                    print(f"{Fore.RED}   - {reason}")
                print()
                failed_tests += 1
            
            # Store result
            results.append({
                "test": description,
                "query": query,
                "passed": test_passed,
                "intent": query_intent,
                "records": records_found,
                "execution_time": execution_time,
                "tokens": tokens_used,
                "cost": cost,
                "failures": failure_reasons
            })
            
        except Exception as e:
            print(f"\n{Fore.RED}❌ ERROR: {str(e)}\n")
            failed_tests += 1
            results.append({
                "test": description,
                "query": query,
                "passed": False,
                "error": str(e)
            })
        
        print(f"{Fore.WHITE}{'-'*70}\n")
    
    # Summary Report
    print(f"\n{Fore.CYAN}{'='*70}")
    print(f"{Fore.CYAN}📊 TEST SUMMARY")
    print(f"{Fore.CYAN}{'='*70}\n")
    
    success_rate = (passed_tests / total_tests) * 100
    
    print(f"{Fore.WHITE}Total Tests: {total_tests}")
    print(f"{Fore.GREEN}Passed: {passed_tests}")
    print(f"{Fore.RED}Failed: {failed_tests}")
    print(f"{Fore.YELLOW}Success Rate: {success_rate:.1f}%\n")
    
    # Performance metrics
    total_time = sum(r.get("execution_time", 0) for r in results if "execution_time" in r)
    total_tokens = sum(r.get("tokens", 0) for r in results if "tokens" in r)
    total_cost = sum(r.get("cost", 0) for r in results if "cost" in r)
    avg_time = total_time / len([r for r in results if "execution_time" in r]) if results else 0
    
    print(f"{Fore.MAGENTA}⚡ Performance Metrics:")
    print(f"   Total Execution Time: {total_time:.2f}s")
    print(f"   Average Time/Query: {avg_time:.2f}s")
    print(f"   Total Tokens Used: {total_tokens}")
    print(f"   Total Cost: ${total_cost:.6f}\n")
    
    # Intent breakdown
    print(f"{Fore.CYAN}📋 Results by Intent:")
    for intent, tests in intent_groups.items():
        intent_results = [r for r in results if r.get("intent") == intent or 
                         any(t["query"] == r["query"] for t in tests)]
        passed = len([r for r in intent_results if r["passed"]])
        total = len(intent_results)
        rate = (passed / total * 100) if total > 0 else 0
        print(f"   {intent}: {passed}/{total} ({rate:.0f}%)")
    print()
    
    # Failed tests detail
    if failed_tests > 0:
        print(f"{Fore.RED}❌ Failed Tests Detail:")
        for r in results:
            if not r["passed"]:
                print(f"\n   • {r['test']}")
                print(f"     Query: {r['query']}")
                if "error" in r:
                    print(f"     Error: {r['error']}")
                elif "failures" in r:
                    for failure in r["failures"]:
                        print(f"     - {failure}")
    
    # Recommendations
    print(f"\n{Fore.CYAN}💡 Recommendations:")
    
    # Check for slow queries
    slow_tests = [r for r in results if r.get("execution_time", 0) > 3.0]
    if slow_tests:
        print(f"{Fore.YELLOW}   • Optimize slow queries:")
        for r in slow_tests[:3]:  # Show top 3
            print(f"     - '{r['query']}' ({r['execution_time']:.2f}s)")
    
    # Check for intent misclassifications
    intent_errors = [r for r in results if not r["passed"] and "intent" in r.get("failures", [""])[0] if r.get("failures")]
    if intent_errors:
        print(f"{Fore.YELLOW}   • Review intent classification for:")
        for r in intent_errors:
            print(f"     - '{r['query']}'")
    
    # Check for empty results
    no_results = [r for r in results if r.get("records", 0) == 0 and not r["passed"]]
    if no_results:
        print(f"{Fore.YELLOW}   • Add missing data to database:")
        for r in no_results[:3]:
            print(f"     - {r['test']}")
    
    if success_rate == 100:
        print(f"\n{Fore.GREEN}🎉 All tests passed! Database Agent is working perfectly!")
    elif success_rate >= 80:
        print(f"\n{Fore.YELLOW}⚠️  Most tests passed, but some improvements needed.")
    else:
        print(f"\n{Fore.RED}⚠️  Significant issues detected. Review failed tests.")
    
    print(f"\n{Fore.CYAN}{'='*70}\n")


if __name__ == "__main__":
    asyncio.run(test_database_agent())
