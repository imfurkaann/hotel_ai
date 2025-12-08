"""
COMPREHENSIVE OPTIMIZATION VALIDATION TEST
Tests all 5 critical optimizations with detailed analysis.
"""
import asyncio
import sys
import time
import json
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, List, Tuple

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent))

from backend.services.chat_orchestrator import ChatOrchestrator
from backend.models.database import AsyncSessionLocal

try:
    from colorama import Fore, Style, init
    init(autoreset=True)
    COLORS = True
except ImportError:
    print("⚠️  Colorama not installed, using plain text")
    class Fore:
        GREEN = RED = YELLOW = CYAN = MAGENTA = WHITE = ""
    class Style:
        RESET_ALL = BRIGHT = ""
    COLORS = False


class OptimizationValidator:
    """Comprehensive optimization testing and validation."""
    
    def __init__(self):
        self.orchestrator = ChatOrchestrator()
        self.test_results = {
            "greeting_zero_cost": [],
            "restaurant_no_grm": [],
            "db_optimization": [],
            "router_accuracy": [],
            "response_format": [],
            "token_comparison": []
        }
        self.stats = {
            "total_tests": 0,
            "passed": 0,
            "failed": 0,
            "warnings": 0,
            "start_time": time.time()
        }
        
        # Baseline values from previous simulation
        self.baselines = {
            "simple_greeting": 1092,
            "restaurant_query": 2482,
            "bar_query": 1856,
            "facility_query": 1500,
            "policy_question": 2156,
            "kids_club_query": 1645,
        }
    
    def print_header(self, title: str, char: str = "="):
        """Print formatted header."""
        width = 100
        print(f"\n{Fore.CYAN}{char * width}")
        print(f"{Fore.CYAN}{title.center(width)}")
        print(f"{Fore.CYAN}{char * width}\n")
    
    def print_test_result(self, test_num: int, name: str, passed: bool, details: str = ""):
        """Print individual test result."""
        status = f"{Fore.GREEN}✓ PASS" if passed else f"{Fore.RED}✗ FAIL"
        print(f"  Test {test_num:2d}: {name:<50} {status}")
        if details:
            print(f"          {Fore.WHITE}{details}")
    
    async def execute_query(self, message: str, session_id: str = None) -> Dict[str, Any]:
        """Execute a single query and return results."""
        start_time = time.time()
        
        try:
            async with AsyncSessionLocal() as db:
                result = await self.orchestrator.process_message(
                    db=db,
                    session_id=session_id,
                    message=message,
                    channel="chat"
                )
            
            elapsed = time.time() - start_time
            result["elapsed_time"] = elapsed
            return result
            
        except Exception as e:
            return {
                "error": str(e),
                "elapsed_time": time.time() - start_time
            }
    
    async def test_1_greeting_zero_cost(self):
        """
        TEST 1: Zero-Cost Greeting Fast Path
        Goal: All exact match greetings should be 0 tokens, 0 cost, instant response
        """
        self.print_header("TEST 1: ZERO-COST GREETING FAST PATH")
        
        test_cases = [
            # Exact matches - should be ZERO cost
            {"msg": "merhaba", "expect_zero": True, "expect_fast": True},
            {"msg": "selam", "expect_zero": True, "expect_fast": True},
            {"msg": "hello", "expect_zero": True, "expect_fast": True},
            {"msg": "hi", "expect_zero": True, "expect_fast": True},
            {"msg": "günaydın", "expect_zero": True, "expect_fast": True},
            {"msg": "iyi günler", "expect_zero": True, "expect_fast": True},
            {"msg": "teşekkürler", "expect_zero": True, "expect_fast": True},
            {"msg": "teşekkür ederim", "expect_zero": True, "expect_fast": True},
            {"msg": "hoşça kal", "expect_zero": True, "expect_fast": True},
            {"msg": "bye", "expect_zero": True, "expect_fast": True},
            
            # Complex greetings - should still be zero (short, no questions)
            {"msg": "Merhaba, nasılsınız?", "expect_zero": True, "expect_fast": True},
            {"msg": "Günaydın!", "expect_zero": True, "expect_fast": True},
        ]
        
        passed_count = 0
        total_count = len(test_cases)
        zero_cost_count = 0
        fast_path_count = 0
        
        print(f"Testing {total_count} greeting queries...\n")
        
        for i, test in enumerate(test_cases, 1):
            result = await self.execute_query(test["msg"])
            
            tokens = result.get("tokens_used", -1)
            cost = result.get("cost_usd", -1)
            fast_path = result.get("fast_path", False)
            latency = result.get("latency_ms", 999999)
            elapsed = result.get("elapsed_time", 0)
            
            # Check criteria
            is_zero_cost = (tokens == 0 and cost == 0.0)
            is_fast = fast_path and latency < 100
            passed = is_zero_cost and (test["expect_fast"] == False or is_fast)
            
            if is_zero_cost:
                zero_cost_count += 1
            if fast_path:
                fast_path_count += 1
            
            # Build details
            details = f"Tokens: {tokens}, Cost: ${cost:.6f}, Latency: {latency}ms, Fast: {fast_path}"
            
            self.print_test_result(i, f"'{test['msg']}'", passed, details)
            
            self.test_results["greeting_zero_cost"].append({
                "message": test["msg"],
                "tokens": tokens,
                "cost": cost,
                "fast_path": fast_path,
                "latency": latency,
                "elapsed": elapsed,
                "passed": passed
            })
            
            if passed:
                passed_count += 1
                self.stats["passed"] += 1
            else:
                self.stats["failed"] += 1
            
            self.stats["total_tests"] += 1
            await asyncio.sleep(0.1)
        
        # Summary
        print(f"\n{Fore.CYAN}{'─' * 100}")
        print(f"{Fore.CYAN}Summary:")
        print(f"  Zero-cost queries: {zero_cost_count}/{total_count} ({zero_cost_count/total_count*100:.0f}%)")
        print(f"  Fast path queries: {fast_path_count}/{total_count} ({fast_path_count/total_count*100:.0f}%)")
        print(f"  Passed tests: {passed_count}/{total_count} ({passed_count/total_count*100:.0f}%)")
        
        if passed_count == total_count:
            print(f"{Fore.GREEN}  ✓ PERFECT! All greeting optimizations working!")
        elif passed_count >= total_count * 0.8:
            print(f"{Fore.YELLOW}  ⚠ GOOD but some issues need attention")
        else:
            print(f"{Fore.RED}  ✗ FAILED! Greeting optimization not working properly")
        
        return passed_count == total_count
    
    async def test_2_restaurant_no_grm(self):
        """
        TEST 2: Restaurant Queries - No GRM (Direct DB Response)
        Goal: Restaurant queries should route to DB only, skip GRM, use <1500 tokens
        """
        self.print_header("TEST 2: RESTAURANT QUERIES - NO GRM OPTIMIZATION")
        
        test_cases = [
            {"msg": "Restoranlar saat kaçta açılıyor?", "expect_intent": "restaurant_query"},
            {"msg": "Hangi restoranlarınız var?", "expect_intent": "restaurant_query"},
            {"msg": "Açık büfe kaçta başlıyor?", "expect_intent": "restaurant_query"},
            {"msg": "A la carte restoranlar hangileri?", "expect_intent": "restaurant_query"},
            {"msg": "À la carte nerede?", "expect_intent": "restaurant_query"},
            {"msg": "Restoran menüsü görebilir miyim?", "expect_intent": "restaurant_query"},
            {"msg": "Yemek yerleri nerede?", "expect_intent": "restaurant_query"},
            {"msg": "Buffet saat kaça kadar açık?", "expect_intent": "restaurant_query"},
        ]
        
        passed_count = 0
        total_count = len(test_cases)
        correct_intent_count = 0
        optimized_count = 0  # <1500 tokens
        
        print(f"Testing {total_count} restaurant queries...\n")
        print(f"{'#':<4} {'Query':<45} {'Intent':<18} {'Route':<12} {'Tokens':<8} {'Status'}")
        print(f"{'─' * 100}")
        
        for i, test in enumerate(test_cases, 1):
            result = await self.execute_query(test["msg"])
            
            tokens = result.get("tokens_used", 0)
            cost = result.get("cost_usd", 0)
            intent = result.get("intent", "")
            router_info = result.get("router_info", {})
            route_to = router_info.get("route_to", [])
            agent_responses = result.get("agent_responses", [])
            
            # Check criteria
            has_db = "db" in route_to
            has_grm_in_route = "grm" in route_to
            is_correct_intent = intent == test["expect_intent"]
            is_optimized = tokens < 1500
            
            # Check if GRM was actually used (in agent_responses)
            grm_used = any("GRM" in agent.get("agent", "") or "GuestRelationship" in agent.get("agent", "") 
                          for agent in agent_responses)
            
            passed = has_db and not grm_used and is_optimized and is_correct_intent
            
            if is_correct_intent:
                correct_intent_count += 1
            if is_optimized:
                optimized_count += 1
            
            # Build status
            status_parts = []
            if is_correct_intent:
                status_parts.append(f"{Fore.GREEN}✓INT")
            else:
                status_parts.append(f"{Fore.RED}✗INT")
            
            if has_db:
                status_parts.append(f"{Fore.GREEN}✓DB")
            else:
                status_parts.append(f"{Fore.RED}✗DB")
            
            if not grm_used:
                status_parts.append(f"{Fore.GREEN}✓NoGRM")
            else:
                status_parts.append(f"{Fore.RED}✗GRM")
            
            if is_optimized:
                status_parts.append(f"{Fore.GREEN}✓OPT")
            else:
                status_parts.append(f"{Fore.YELLOW}⚠HIGH")
            
            status = f"{Fore.GREEN}PASS" if passed else f"{Fore.RED}FAIL"
            
            # Print row
            msg_short = test["msg"][:43] + ".." if len(test["msg"]) > 45 else test["msg"]
            route_str = ",".join(route_to)[:10]
            print(f"{i:<4} {msg_short:<45} {intent:<18} {route_str:<12} {tokens:<8} {status} {' '.join(status_parts)}")
            
            self.test_results["restaurant_no_grm"].append({
                "message": test["msg"],
                "intent": intent,
                "expected_intent": test["expect_intent"],
                "route_to": route_to,
                "tokens": tokens,
                "cost": cost,
                "grm_used": grm_used,
                "passed": passed
            })
            
            if passed:
                passed_count += 1
                self.stats["passed"] += 1
            else:
                self.stats["failed"] += 1
            
            self.stats["total_tests"] += 1
            await asyncio.sleep(0.2)
        
        # Summary
        baseline_tokens = self.baselines["restaurant_query"]
        avg_tokens = sum(r["tokens"] for r in self.test_results["restaurant_no_grm"]) / len(self.test_results["restaurant_no_grm"])
        improvement = ((baseline_tokens - avg_tokens) / baseline_tokens * 100)
        
        print(f"\n{Fore.CYAN}{'─' * 100}")
        print(f"{Fore.CYAN}Summary:")
        print(f"  Correct intent: {correct_intent_count}/{total_count} ({correct_intent_count/total_count*100:.0f}%)")
        print(f"  Optimized (<1500): {optimized_count}/{total_count} ({optimized_count/total_count*100:.0f}%)")
        print(f"  Baseline tokens: {baseline_tokens}")
        print(f"  Current avg: {int(avg_tokens)}")
        print(f"  Improvement: {improvement:.1f}%")
        print(f"  Passed tests: {passed_count}/{total_count} ({passed_count/total_count*100:.0f}%)")
        
        if improvement >= 40:
            print(f"{Fore.GREEN}  ✓ EXCELLENT! Target achieved (40%+ reduction)")
        elif improvement >= 20:
            print(f"{Fore.YELLOW}  ⚠ GOOD but below target (need 40%+)")
        else:
            print(f"{Fore.RED}  ✗ FAILED! Insufficient optimization")
        
        return passed_count >= total_count * 0.8  # 80% pass rate acceptable
    
    async def test_3_token_comparison(self):
        """
        TEST 3: Token Usage Comparison (Before/After)
        Goal: Measure token reduction across different query types
        """
        self.print_header("TEST 3: TOKEN USAGE COMPARISON")
        
        test_cases = [
            {"msg": "Merhaba", "type": "simple_greeting"},
            {"msg": "Restoranlar saat kaçta açılıyor?", "type": "restaurant_query"},
            {"msg": "Bar var mı?", "type": "bar_query"},
            {"msg": "Havuz kaçta açılıyor?", "type": "facility_query"},
            {"msg": "Check-in saati nedir?", "type": "policy_question"},
            {"msg": "Çocuk kulübü aktiviteleri neler?", "type": "kids_club_query"},
        ]
        
        print(f"{'Query Type':<25} {'Baseline':<12} {'Current':<12} {'Improvement':<15} {'Status'}")
        print(f"{'─' * 100}")
        
        total_improvement = 0
        count = 0
        
        for test in test_cases:
            result = await self.execute_query(test["msg"])
            
            tokens = result.get("tokens_used", 0)
            baseline = self.baselines.get(test["type"], 0)
            
            if baseline > 0:
                improvement = ((baseline - tokens) / baseline * 100)
                total_improvement += improvement
                count += 1
                
                if improvement >= 40:
                    status = f"{Fore.GREEN}✓ EXCELLENT"
                elif improvement >= 20:
                    status = f"{Fore.GREEN}✓ GOOD"
                elif improvement >= 0:
                    status = f"{Fore.YELLOW}⚠ MINOR"
                else:
                    status = f"{Fore.RED}✗ WORSE"
                
                print(f"{test['type']:<25} {baseline:<12} {tokens:<12} {improvement:>6.1f}%{' ':<8} {status}")
                
                self.test_results["token_comparison"].append({
                    "type": test["type"],
                    "baseline": baseline,
                    "current": tokens,
                    "improvement": improvement
                })
            
            await asyncio.sleep(0.2)
        
        avg_improvement = total_improvement / count if count > 0 else 0
        
        print(f"\n{Fore.CYAN}{'─' * 100}")
        print(f"{Fore.CYAN}Average Improvement: {avg_improvement:.1f}%")
        
        if avg_improvement >= 35:
            print(f"{Fore.GREEN}  ✓ EXCELLENT! Target exceeded")
            return True
        elif avg_improvement >= 25:
            print(f"{Fore.YELLOW}  ⚠ GOOD but below optimal")
            return True
        else:
            print(f"{Fore.RED}  ✗ INSUFFICIENT optimization")
            return False
    
    async def test_4_router_accuracy(self):
        """
        TEST 4: Router Intent Accuracy
        Goal: Measure intent classification accuracy (target: 85%+)
        """
        self.print_header("TEST 4: ROUTER INTENT CLASSIFICATION ACCURACY")
        
        test_cases = [
            # Restaurant queries
            {"msg": "Restoranlar var mı?", "expect": "restaurant_query"},
            {"msg": "Açık büfe nerede?", "expect": "restaurant_query"},
            {"msg": "À la carte restoranlar", "expect": "restaurant_query"},
            {"msg": "Yemek menüsü", "expect": "restaurant_query"},
            
            # Bar queries
            {"msg": "Bar saat kaçta açılıyor?", "expect": "bar_query"},
            {"msg": "Havuz barında ne var?", "expect": "bar_query"},
            {"msg": "İçecekler neler?", "expect": "bar_query"},
            
            # Facility queries
            {"msg": "Havuz var mı?", "expect": "facility_query"},
            {"msg": "Spa nerede?", "expect": "facility_query"},
            {"msg": "Gym kaçta açık?", "expect": "facility_query"},
            
            # Kids club queries
            {"msg": "Çocuk kulübü var mı?", "expect": "kids_club_query"},
            {"msg": "Mini club aktiviteleri", "expect": "kids_club_query"},
            
            # Policy queries
            {"msg": "Check-in saati nedir?", "expect": "policy_question"},
            {"msg": "İptal politikası", "expect": "policy_question"},
            {"msg": "All inclusive pakette neler var?", "expect": "package_info"},
        ]
        
        correct = 0
        total = len(test_cases)
        
        print(f"{'#':<4} {'Query':<50} {'Expected':<20} {'Detected':<20} {'Status'}")
        print(f"{'─' * 100}")
        
        for i, test in enumerate(test_cases, 1):
            result = await self.execute_query(test["msg"])
            
            detected = result.get("intent", "")
            is_correct = detected == test["expect"]
            
            if is_correct:
                correct += 1
                status = f"{Fore.GREEN}✓ CORRECT"
                self.stats["passed"] += 1
            else:
                status = f"{Fore.RED}✗ WRONG"
                self.stats["failed"] += 1
            
            msg_short = test["msg"][:48] + ".." if len(test["msg"]) > 50 else test["msg"]
            print(f"{i:<4} {msg_short:<50} {test['expect']:<20} {detected:<20} {status}")
            
            self.test_results["router_accuracy"].append({
                "message": test["msg"],
                "expected": test["expect"],
                "detected": detected,
                "correct": is_correct
            })
            
            self.stats["total_tests"] += 1
            await asyncio.sleep(0.15)
        
        accuracy = (correct / total * 100)
        
        print(f"\n{Fore.CYAN}{'─' * 100}")
        print(f"{Fore.CYAN}Router Accuracy: {accuracy:.1f}% ({correct}/{total})")
        
        if accuracy >= 85:
            print(f"{Fore.GREEN}  ✓ EXCELLENT! Target achieved (85%+)")
            return True
        elif accuracy >= 75:
            print(f"{Fore.YELLOW}  ⚠ GOOD but below target")
            return False
        else:
            print(f"{Fore.RED}  ✗ FAILED! Accuracy too low")
            return False
    
    async def test_5_response_format(self):
        """
        TEST 5: Response Format Standardization
        Goal: All agents should use 'answer' field
        """
        self.print_header("TEST 5: RESPONSE FORMAT STANDARDIZATION")
        
        test_cases = [
            {"msg": "Restoranlar saat kaçta açılıyor?", "expect_agent": "DatabaseAgent"},
            {"msg": "Check-in saati nedir?", "expect_agent": "DocumentAgent"},
            {"msg": "Bar var mı?", "expect_agent": "DatabaseAgent"},
        ]
        
        passed_count = 0
        total_count = len(test_cases)
        
        print(f"{'#':<4} {'Query':<50} {'Agent':<18} {'Has answer':<12} {'Status'}")
        print(f"{'─' * 100}")
        
        for i, test in enumerate(test_cases, 1):
            result = await self.execute_query(test["msg"])
            
            agent_responses = result.get("agent_responses", [])
            has_answer = False
            agent_name = "None"
            
            for agent in agent_responses:
                agent_name = agent.get("agent", "")
                if "answer" in agent:
                    has_answer = True
                    break
            
            passed = has_answer
            
            if passed:
                status = f"{Fore.GREEN}✓ PASS"
                passed_count += 1
                self.stats["passed"] += 1
            else:
                status = f"{Fore.RED}✗ FAIL"
                self.stats["failed"] += 1
            
            msg_short = test["msg"][:48] + ".." if len(test["msg"]) > 50 else test["msg"]
            has_str = "YES" if has_answer else "NO"
            print(f"{i:<4} {msg_short:<50} {agent_name:<18} {has_str:<12} {status}")
            
            self.test_results["response_format"].append({
                "message": test["msg"],
                "agent": agent_name,
                "has_answer": has_answer,
                "passed": passed
            })
            
            self.stats["total_tests"] += 1
            await asyncio.sleep(0.2)
        
        print(f"\n{Fore.CYAN}{'─' * 100}")
        print(f"{Fore.CYAN}Standardization: {passed_count}/{total_count} ({passed_count/total_count*100:.0f}%)")
        
        if passed_count == total_count:
            print(f"{Fore.GREEN}  ✓ PERFECT! All agents standardized")
            return True
        else:
            print(f"{Fore.YELLOW}  ⚠ Some agents missing 'answer' field")
            return False
    
    async def run_all_tests(self):
        """Run all optimization tests."""
        self.print_header("COMPREHENSIVE OPTIMIZATION VALIDATION", "=")
        
        print(f"{Fore.YELLOW}Running 5 critical optimization tests...")
        print(f"{Fore.YELLOW}This will take approximately 2-3 minutes...\n")
        
        test_results = {}
        
        try:
            # Run all tests
            print(f"\n{Fore.MAGENTA}Starting tests...")
            
            test_results["greeting"] = await self.test_1_greeting_zero_cost()
            test_results["restaurant"] = await self.test_2_restaurant_no_grm()
            test_results["tokens"] = await self.test_3_token_comparison()
            test_results["router"] = await self.test_4_router_accuracy()
            test_results["format"] = await self.test_5_response_format()
            
            # Overall summary
            self.print_final_summary(test_results)
            
            # Save detailed results
            self.save_results()
            
            return test_results
            
        except KeyboardInterrupt:
            print(f"\n{Fore.RED}Tests interrupted by user")
            return {}
        except Exception as e:
            print(f"\n{Fore.RED}Fatal error: {str(e)}")
            import traceback
            traceback.print_exc()
            return {}
    
    def print_final_summary(self, test_results: Dict[str, bool]):
        """Print comprehensive final summary."""
        self.print_header("FINAL SUMMARY", "=")
        
        total_time = time.time() - self.stats["start_time"]
        total = self.stats["total_tests"]
        passed = self.stats["passed"]
        failed = self.stats["failed"]
        pass_rate = (passed / total * 100) if total > 0 else 0
        
        # Test results
        print(f"{Fore.CYAN}Test Results:")
        print(f"  {'Total tests:':<30} {total}")
        print(f"  {Fore.GREEN}{'Passed:':<30} {passed} ({pass_rate:.1f}%)")
        print(f"  {Fore.RED}{'Failed:':<30} {failed}")
        print(f"  {'Total time:':<30} {total_time:.1f}s")
        
        # Individual test results
        print(f"\n{Fore.CYAN}Optimization Status:")
        
        tests = [
            ("Greeting Zero-Cost", test_results.get("greeting", False)),
            ("Restaurant No-GRM", test_results.get("restaurant", False)),
            ("Token Reduction", test_results.get("tokens", False)),
            ("Router Accuracy", test_results.get("router", False)),
            ("Response Format", test_results.get("format", False)),
        ]
        
        for name, status in tests:
            icon = f"{Fore.GREEN}✓" if status else f"{Fore.RED}✗"
            status_text = "WORKING" if status else "NEEDS WORK"
            print(f"  {icon} {name:<30} {status_text}")
        
        # Overall status
        passed_tests = sum(1 for _, status in tests if status)
        overall_rate = (passed_tests / len(tests) * 100)
        
        print(f"\n{Fore.CYAN}Overall Optimization Score: {overall_rate:.0f}%")
        
        if overall_rate >= 80:
            print(f"\n{Fore.GREEN}{'='*100}")
            print(f"{Fore.GREEN}✓ OPTIMIZATION SUCCESS! System is performing excellently.")
            print(f"{Fore.GREEN}{'='*100}")
        elif overall_rate >= 60:
            print(f"\n{Fore.YELLOW}{'='*100}")
            print(f"{Fore.YELLOW}⚠ PARTIAL SUCCESS. Some optimizations need refinement.")
            print(f"{Fore.YELLOW}{'='*100}")
        else:
            print(f"\n{Fore.RED}{'='*100}")
            print(f"{Fore.RED}✗ OPTIMIZATION FAILED. Significant issues detected.")
            print(f"{Fore.RED}{'='*100}")
        
        # Recommendations
        if not test_results.get("greeting", False):
            print(f"\n{Fore.YELLOW}⚠ Recommendation: Check router exact_greetings logic and orchestrator fast path")
        if not test_results.get("restaurant", False):
            print(f"\n{Fore.YELLOW}⚠ Recommendation: Verify GRM skip logic in orchestrator for single DB queries")
        if not test_results.get("router", False):
            print(f"\n{Fore.YELLOW}⚠ Recommendation: Improve router keyword patterns for better intent classification")
    
    def save_results(self):
        """Save detailed results to JSON file."""
        output = {
            "timestamp": datetime.now().isoformat(),
            "stats": self.stats,
            "baselines": self.baselines,
            "results": self.test_results
        }
        
        filename = "optimization_validation_results.json"
        with open(filename, "w", encoding="utf-8") as f:
            json.dump(output, f, indent=2, ensure_ascii=False)
        
        print(f"\n{Fore.GREEN}Detailed results saved to: {filename}")


async def main():
    """Main test runner."""
    print(f"\n{Fore.MAGENTA}{'='*100}")
    print(f"{Fore.MAGENTA}HOTEL AI OPTIMIZATION VALIDATION TEST SUITE")
    print(f"{Fore.MAGENTA}Testing 5 Critical Optimizations")
    print(f"{Fore.MAGENTA}{'='*100}\n")
    
    validator = OptimizationValidator()
    results = await validator.run_all_tests()
    
    # Exit code based on results
    if results:
        passed_tests = sum(1 for status in results.values() if status)
        if passed_tests >= 4:  # 80% pass rate
            sys.exit(0)
    
    sys.exit(1)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print(f"\n{Fore.YELLOW}Test interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n{Fore.RED}Fatal error: {str(e)}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
