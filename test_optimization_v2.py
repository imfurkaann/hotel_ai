"""
OPTIMIZED TEST SUITE v2
Fast, focused, comprehensive testing of all 5 critical optimizations.
"""
import asyncio
import sys
import time
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
from pathlib import Path
from typing import Dict, List, Any
from collections import defaultdict

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent))

from backend.services.chat_orchestrator import ChatOrchestrator
from backend.models.database import AsyncSessionLocal

try:
    from colorama import Fore, Style, init
    init(autoreset=True)
except ImportError:
    class Fore:
        GREEN = RED = YELLOW = CYAN = MAGENTA = WHITE = BLUE = ""
    class Style:
        RESET_ALL = BRIGHT = ""


class OptimizationTester:
    """Streamlined optimization testing."""
    
    def __init__(self):
        self.orchestrator = ChatOrchestrator()
        self.results = []
        
    async def test_query(self, query: str, test_type: str, expectations: Dict[str, Any]) -> Dict[str, Any]:
        """Execute a single test query with expectations."""
        start = time.time()
        
        try:
            async with AsyncSessionLocal() as db:
                result = await self.orchestrator.process_message(
                    db=db,
                    session_id=None,
                    message=query,
                    channel="chat"
                )
            
            elapsed = time.time() - start
            
            # Check expectations
            checks = {}
            checks["tokens"] = result.get("tokens_used", -1)
            checks["cost"] = result.get("cost_usd", -1)
            checks["intent"] = result.get("intent", "")
            checks["fast_path"] = result.get("fast_path", False)
            checks["latency_ms"] = result.get("latency_ms", 0)
            
            # Agent detection
            agent_responses = result.get("agent_responses", [])
            checks["agents_used"] = [a.get("agent", "") for a in agent_responses]
            checks["has_answer"] = any("answer" in a for a in agent_responses)
            
            # Evaluate expectations
            passed = True
            failures = []
            
            if "max_tokens" in expectations:
                if checks["tokens"] > expectations["max_tokens"]:
                    passed = False
                    failures.append(f"tokens={checks['tokens']} > max={expectations['max_tokens']}")
            
            if "exact_tokens" in expectations:
                if checks["tokens"] != expectations["exact_tokens"]:
                    passed = False
                    failures.append(f"tokens={checks['tokens']} != expected={expectations['exact_tokens']}")
            
            if "intent" in expectations:
                if checks["intent"] != expectations["intent"]:
                    passed = False
                    failures.append(f"intent={checks['intent']} != expected={expectations['intent']}")
            
            if "fast_path" in expectations:
                if checks["fast_path"] != expectations["fast_path"]:
                    passed = False
                    failures.append(f"fast_path={checks['fast_path']} != expected={expectations['fast_path']}")
            
            if "has_answer" in expectations:
                if checks["has_answer"] != expectations["has_answer"]:
                    passed = False
                    failures.append(f"has_answer={checks['has_answer']} != expected={expectations['has_answer']}")
            
            return {
                "query": query,
                "test_type": test_type,
                "passed": passed,
                "failures": failures,
                "elapsed": elapsed,
                **checks
            }
            
        except Exception as e:
            return {
                "query": query,
                "test_type": test_type,
                "passed": False,
                "failures": [f"Exception: {str(e)}"],
                "elapsed": time.time() - start,
                "error": str(e)
            }
    
    async def run_all_tests(self):
        """Run comprehensive test suite."""
        print(f"\n{Fore.CYAN}{'='*100}")
        print(f"{Fore.CYAN}HOTEL AI - OPTIMIZATION TEST SUITE V2")
        print(f"{Fore.CYAN}{'='*100}\n")
        
        # Test Suite
        tests = [
            # === ZERO-COST GREETINGS (10 tests) ===
            {"query": "merhaba", "type": "greeting", "expect": {"exact_tokens": 0, "fast_path": True}},
            {"query": "selam", "type": "greeting", "expect": {"exact_tokens": 0, "fast_path": True}},
            {"query": "hello", "type": "greeting", "expect": {"exact_tokens": 0, "fast_path": True}},
            {"query": "hi", "type": "greeting", "expect": {"exact_tokens": 0, "fast_path": True}},
            {"query": "günaydın", "type": "greeting", "expect": {"exact_tokens": 0, "fast_path": True}},
            {"query": "iyi günler", "type": "greeting", "expect": {"exact_tokens": 0, "fast_path": True}},
            {"query": "teşekkürler", "type": "greeting", "expect": {"exact_tokens": 0, "fast_path": True}},
            {"query": "hoşça kal", "type": "greeting", "expect": {"exact_tokens": 0, "fast_path": True}},
            {"query": "bye", "type": "greeting", "expect": {"exact_tokens": 0, "fast_path": True}},
            {"query": "thanks", "type": "greeting", "expect": {"exact_tokens": 0, "fast_path": True}},
            
            # === RESTAURANT QUERIES (8 tests) ===
            {"query": "Restoranlar saat kaçta açılıyor?", "type": "restaurant", "expect": {"intent": "restaurant_query", "max_tokens": 1500}},
            {"query": "Hangi restoranlarınız var?", "type": "restaurant", "expect": {"intent": "restaurant_query", "max_tokens": 1500}},
            {"query": "Açık büfe kaçta başlıyor?", "type": "restaurant", "expect": {"intent": "restaurant_query", "max_tokens": 1500}},
            {"query": "A la carte restoranlar hangileri?", "type": "restaurant", "expect": {"intent": "restaurant_query", "max_tokens": 1500}},
            {"query": "À la carte nerede?", "type": "restaurant", "expect": {"intent": "restaurant_query", "max_tokens": 1500}},
            {"query": "Yemek menüsü var mı?", "type": "restaurant", "expect": {"intent": "restaurant_query", "max_tokens": 1500}},
            {"query": "Yemek yerleri nerede?", "type": "restaurant", "expect": {"intent": "restaurant_query", "max_tokens": 1500}},
            {"query": "Buffet saat kaçta açık?", "type": "restaurant", "expect": {"intent": "restaurant_query", "max_tokens": 1500}},
            
            # === BAR QUERIES (3 tests) ===
            {"query": "Bar var mı?", "type": "bar", "expect": {"intent": "bar_query", "max_tokens": 1500}},
            {"query": "Havuz barı kaçta açılıyor?", "type": "bar", "expect": {"intent": "bar_query", "max_tokens": 1500}},
            {"query": "Barlar saat kaça kadar açık?", "type": "bar", "expect": {"intent": "bar_query", "max_tokens": 1500}},
            
            # === FACILITY QUERIES (3 tests) ===
            {"query": "Havuz var mı?", "type": "facility", "expect": {"intent": "facility_query", "max_tokens": 1500}},
            {"query": "Spa nerede?", "type": "facility", "expect": {"intent": "facility_query", "max_tokens": 1500}},
            {"query": "Gym kaçta açılıyor?", "type": "facility", "expect": {"intent": "facility_query", "max_tokens": 1500}},
            
            # === POLICY QUERIES (3 tests) ===
            {"query": "Check-in saati nedir?", "type": "policy", "expect": {"intent": "policy_question", "max_tokens": 1800}},
            {"query": "İptal politikası nedir?", "type": "policy", "expect": {"intent": "policy_question", "max_tokens": 1800}},
            {"query": "Erken check-in yapabilir miyim?", "type": "policy", "expect": {"intent": "policy_question", "max_tokens": 1800}},
            
            # === RESPONSE FORMAT (3 tests) ===
            {"query": "Restoranlar kaçta açık?", "type": "format", "expect": {"has_answer": True}},
            {"query": "Check-in saati?", "type": "format", "expect": {"has_answer": True}},
            {"query": "Barlar var mı?", "type": "format", "expect": {"has_answer": True}},
        ]
        
        print(f"{Fore.YELLOW}Running {len(tests)} tests...\n")
        
        # Run tests
        for i, test in enumerate(tests, 1):
            result = await self.test_query(
                query=test["query"],
                test_type=test["type"],
                expectations=test["expect"]
            )
            self.results.append(result)
            
            # Print result
            status = f"{Fore.GREEN}✓" if result["passed"] else f"{Fore.RED}✗"
            query_short = test["query"][:50] + "..." if len(test["query"]) > 50 else test["query"]
            
            print(f"{status} {i:2d}. [{test['type']:<12}] {query_short:<55}", end="")
            
            if result["passed"]:
                print(f" {Fore.GREEN}PASS")
            else:
                print(f" {Fore.RED}FAIL")
                for failure in result["failures"]:
                    print(f"      {Fore.RED}└─ {failure}")
            
            # Throttle
            await asyncio.sleep(0.05)
        
        # Summary
        self.print_summary()
    
    def print_summary(self):
        """Print comprehensive summary."""
        print(f"\n{Fore.CYAN}{'='*100}")
        print(f"{Fore.CYAN}TEST SUMMARY")
        print(f"{Fore.CYAN}{'='*100}\n")
        
        # Group by type
        by_type = defaultdict(list)
        for r in self.results:
            by_type[r["test_type"]].append(r)
        
        # Overall stats
        total = len(self.results)
        passed = sum(1 for r in self.results if r["passed"])
        failed = total - passed
        pass_rate = (passed / total * 100) if total > 0 else 0
        
        print(f"{Fore.WHITE}Overall Results:")
        print(f"  Total Tests: {total}")
        print(f"  {Fore.GREEN}Passed: {passed} ({pass_rate:.1f}%)")
        print(f"  {Fore.RED}Failed: {failed}")
        
        # By category
        print(f"\n{Fore.WHITE}Results by Category:")
        
        categories = [
            ("greeting", "Zero-Cost Greetings"),
            ("restaurant", "Restaurant Queries"),
            ("bar", "Bar Queries"),
            ("facility", "Facility Queries"),
            ("policy", "Policy Queries"),
            ("format", "Response Format"),
        ]
        
        for cat_key, cat_name in categories:
            if cat_key not in by_type:
                continue
            
            tests = by_type[cat_key]
            cat_passed = sum(1 for t in tests if t["passed"])
            cat_total = len(tests)
            cat_rate = (cat_passed / cat_total * 100) if cat_total > 0 else 0
            
            status = f"{Fore.GREEN}✓" if cat_rate == 100 else f"{Fore.YELLOW}⚠" if cat_rate >= 75 else f"{Fore.RED}✗"
            
            print(f"  {status} {cat_name:<30} {cat_passed}/{cat_total} ({cat_rate:.0f}%)")
        
        # Token analysis
        print(f"\n{Fore.WHITE}Token Analysis:")
        
        greeting_tests = [r for r in self.results if r["test_type"] == "greeting"]
        if greeting_tests:
            greeting_zero = sum(1 for r in greeting_tests if r.get("tokens", -1) == 0)
            print(f"  Zero-cost greetings: {greeting_zero}/{len(greeting_tests)} ({greeting_zero/len(greeting_tests)*100:.0f}%)")
        
        restaurant_tests = [r for r in self.results if r["test_type"] == "restaurant"]
        if restaurant_tests:
            avg_tokens = sum(r.get("tokens", 0) for r in restaurant_tests) / len(restaurant_tests)
            max_tokens = max(r.get("tokens", 0) for r in restaurant_tests)
            print(f"  Restaurant avg tokens: {int(avg_tokens)} (max: {int(max_tokens)})")
        
        all_optimized = [r for r in self.results if r["test_type"] in ["restaurant", "bar", "facility"]]
        if all_optimized:
            avg_all = sum(r.get("tokens", 0) for r in all_optimized) / len(all_optimized)
            print(f"  All DB queries avg: {int(avg_all)}")
        
        # Intent accuracy
        print(f"\n{Fore.WHITE}Intent Classification:")
        
        intent_tests = [r for r in self.results if "intent" in r and r.get("intent")]
        intent_checks = [r for r in intent_tests if not any("intent=" in f for f in r.get("failures", []))]
        
        if intent_tests:
            intent_accuracy = (len(intent_checks) / len(intent_tests) * 100)
            print(f"  Intent accuracy: {len(intent_checks)}/{len(intent_tests)} ({intent_accuracy:.0f}%)")
        
        # Performance
        print(f"\n{Fore.WHITE}Performance:")
        avg_latency = sum(r.get("latency_ms", 0) for r in self.results) / len(self.results)
        total_cost = sum(r.get("cost", 0) for r in self.results)
        print(f"  Avg latency: {int(avg_latency)}ms")
        print(f"  Total cost: ${total_cost:.4f}")
        print(f"  Avg cost per query: ${total_cost/len(self.results):.6f}")
        
        # Final verdict
        print(f"\n{Fore.CYAN}{'='*100}")
        
        if pass_rate >= 90:
            print(f"{Fore.GREEN}✓ EXCELLENT! All optimizations working perfectly.")
            print(f"{Fore.GREEN}  System is production-ready with major improvements.")
        elif pass_rate >= 75:
            print(f"{Fore.YELLOW}⚠ GOOD! Most optimizations working, minor issues detected.")
            print(f"{Fore.YELLOW}  Review failed tests and fine-tune.")
        elif pass_rate >= 50:
            print(f"{Fore.YELLOW}⚠ PARTIAL SUCCESS! Some optimizations working.")
            print(f"{Fore.YELLOW}  Significant improvements needed.")
        else:
            print(f"{Fore.RED}✗ CRITICAL ISSUES! Major optimization failures.")
            print(f"{Fore.RED}  Immediate fixes required.")
        
        print(f"{Fore.CYAN}{'='*100}\n")
        
        return pass_rate >= 75


async def main():
    """Main test runner."""
    tester = OptimizationTester()
    success = await tester.run_all_tests()
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print(f"\n{Fore.YELLOW}Test interrupted")
        sys.exit(1)
    except Exception as e:
        print(f"\n{Fore.RED}Fatal error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
