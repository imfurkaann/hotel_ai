"""
Test script for optimization validation.
Tests all 5 critical optimizations and measures improvements.
"""
import asyncio
import time
import json
import sys
from datetime import datetime
from typing import Dict, Any, List
from pathlib import Path

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent))

# Import directly from backend
from backend.services.chat_orchestrator import ChatOrchestrator
from backend.models.database import AsyncSessionLocal

try:
    from colorama import Fore, Style, init
    init(autoreset=True)
except ImportError:
    # Fallback if colorama not available
    class Fore:
        GREEN = RED = YELLOW = CYAN = MAGENTA = ""
    class Style:
        RESET_ALL = ""


class OptimizationTester:
    """Test optimization improvements."""
    
    def __init__(self):
        self.results = {
            "greeting_zero_cost": [],
            "restaurant_no_grm": [],
            "db_query_comparison": [],
            "response_format_check": [],
            "accuracy_check": []
        }
        self.summary = {
            "total_tests": 0,
            "passed": 0,
            "failed": 0,
            "warnings": 0
        }
    
    async def test_greeting_zero_cost(self):
        """Test 1: Greeting queries should be zero-cost."""
        print(f"\n{Fore.CYAN}{'='*80}")
        print(f"{Fore.CYAN}TEST 1: Zero-Cost Greeting Fast Path")
        print(f"{Fore.CYAN}{'='*80}\n")
        
        test_cases = [
            {"message": "merhaba", "expected_tokens": 0, "expected_fast_path": True},
            {"message": "selam", "expected_tokens": 0, "expected_fast_path": True},
            {"message": "hello", "expected_tokens": 0, "expected_fast_path": True},
            {"message": "günaydın", "expected_tokens": 0, "expected_fast_path": True},
            {"message": "teşekkürler", "expected_tokens": 0, "expected_fast_path": True},
            {"message": "Merhaba, nasılsınız?", "expected_tokens": 0, "expected_fast_path": True},
        ]
        
        orchestrator = ChatOrchestrator()
        
        for i, test in enumerate(test_cases, 1):
            try:
                async with AsyncSessionLocal() as db:
                    response = await orchestrator.process_message(
                        db=db,
                        session_id=None,
                        message=test["message"],
                        channel="chat"
                    )
                
                tokens = response.get("tokens_used", -1)
                cost = response.get("cost_usd", -1)
                fast_path = response.get("fast_path", False)
                latency = response.get("latency_ms", 0)
                
                # Check expectations
                is_zero_cost = tokens == 0 and cost == 0.0
                is_fast = latency < 100  # Should be < 100ms
                
                if is_zero_cost and fast_path:
                    print(f"{Fore.GREEN}✓ Test {i}: '{test['message']}'")
                    print(f"  Tokens: {tokens}, Cost: ${cost:.6f}, Latency: {latency}ms, Fast Path: {fast_path}")
                    self.results["greeting_zero_cost"].append({
                        "test": test["message"],
                        "status": "passed",
                        "tokens": tokens,
                        "cost": cost,
                        "latency": latency,
                        "fast_path": fast_path
                    })
                    self.summary["passed"] += 1
                else:
                    print(f"{Fore.RED}✗ Test {i} FAILED: '{test['message']}'")
                    print(f"  Expected: tokens=0, cost=0, fast_path=True")
                    print(f"  Got: tokens={tokens}, cost=${cost:.6f}, fast_path={fast_path}")
                    self.results["greeting_zero_cost"].append({
                        "test": test["message"],
                        "status": "failed",
                        "tokens": tokens,
                        "cost": cost,
                        "fast_path": fast_path
                    })
                    self.summary["failed"] += 1
                
                self.summary["total_tests"] += 1
                time.sleep(0.5)
                
            except Exception as e:
                print(f"{Fore.RED}✗ Test {i} ERROR: {str(e)}")
                self.results["greeting_zero_cost"].append({
                    "test": test["message"],
                    "status": "error",
                    "error": str(e)
                })
                self.summary["failed"] += 1
                self.summary["total_tests"] += 1
    
    async def test_restaurant_no_grm(self):
        """Test 2: Restaurant queries should NOT use GRM (direct DB response)."""
        print(f"\n{Fore.CYAN}{'='*80}")
        print(f"{Fore.CYAN}TEST 2: Restaurant Queries - No GRM (Direct Response)")
        print(f"{Fore.CYAN}{'='*80}\n")
        
        test_cases = [
            {"message": "Restoranlar saat kaçta açılıyor?", "expected_intent": "restaurant_query"},
            {"message": "Hangi restoranlarınız var?", "expected_intent": "restaurant_query"},
            {"message": "Açık büfe kaçta başlıyor?", "expected_intent": "restaurant_query"},
            {"message": "A la carte restoranları göster", "expected_intent": "restaurant_query"},
            {"message": "Restoran menüsü var mı?", "expected_intent": "restaurant_query"},
        ]
        
        for i, test in enumerate(test_cases, 1):
            try:
                import requests
                response = requests.post(
                    f"{API_BASE}/chat/",
                    json={"message": test["message"]},
                    timeout=15
                )
                
                if response.status_code != 200:
                    print(f"{Fore.RED}✗ Test {i} FAILED: HTTP {response.status_code}")
                    self.summary["failed"] += 1
                    self.summary["total_tests"] += 1
                    continue
                
                data = response.json()
                tokens = data.get("tokens_used", 0)
                cost = data.get("cost_usd", 0)
                intent = data.get("intent", "")
                router_info = data.get("router_info", {})
                route_to = router_info.get("route_to", [])
                
                # Check if DB only (no GRM)
                has_db = "db" in route_to
                has_grm = "grm" in route_to
                is_correct_intent = intent == test["expected_intent"]
                is_optimized = tokens < 1500  # Should be < 1500 (was ~2482)
                
                if has_db and not has_grm and is_optimized:
                    print(f"{Fore.GREEN}✓ Test {i}: '{test['message'][:50]}...'")
                    print(f"  Intent: {intent}, Route: {route_to}")
                    print(f"  Tokens: {tokens} (OPTIMIZED ✓), Cost: ${cost:.6f}")
                    self.results["restaurant_no_grm"].append({
                        "test": test["message"],
                        "status": "passed",
                        "intent": intent,
                        "route_to": route_to,
                        "tokens": tokens,
                        "cost": cost,
                        "optimized": True
                    })
                    self.summary["passed"] += 1
                else:
                    status = []
                    if not has_db:
                        status.append("Missing DB route")
                    if has_grm:
                        status.append("GRM used (should be skipped)")
                    if not is_optimized:
                        status.append(f"High tokens: {tokens}")
                    if not is_correct_intent:
                        status.append(f"Wrong intent: {intent}")
                    
                    print(f"{Fore.YELLOW}⚠ Test {i} WARNING: '{test['message'][:50]}...'")
                    print(f"  Issues: {', '.join(status)}")
                    print(f"  Intent: {intent}, Route: {route_to}, Tokens: {tokens}")
                    self.results["restaurant_no_grm"].append({
                        "test": test["message"],
                        "status": "warning",
                        "intent": intent,
                        "route_to": route_to,
                        "tokens": tokens,
                        "issues": status
                    })
                    self.summary["warnings"] += 1
                
                self.summary["total_tests"] += 1
                time.sleep(0.5)
                
            except Exception as e:
                print(f"{Fore.RED}✗ Test {i} ERROR: {str(e)}")
                self.summary["failed"] += 1
                self.summary["total_tests"] += 1
    
    async def test_token_comparison(self):
        """Test 3: Compare token usage before/after optimization."""
        print(f"\n{Fore.CYAN}{'='*80}")
        print(f"{Fore.CYAN}TEST 3: Token Usage Comparison")
        print(f"{Fore.CYAN}{'='*80}\n")
        
        # Expected baselines (from simulation)
        baselines = {
            "simple_greeting": 1092,
            "restaurant_query": 2482,
            "policy_question": 2156,
            "facility_query": 1500,
        }
        
        test_cases = [
            {"message": "Merhaba", "type": "simple_greeting", "baseline": baselines["simple_greeting"]},
            {"message": "Restoranlar saat kaçta açılıyor?", "type": "restaurant_query", "baseline": baselines["restaurant_query"]},
            {"message": "Check-in saati nedir?", "type": "policy_question", "baseline": baselines["policy_question"]},
            {"message": "Havuz var mı?", "type": "facility_query", "baseline": baselines["facility_query"]},
        ]
        
        print(f"{'Query Type':<25} {'Baseline':<12} {'Current':<12} {'Improvement':<15} {'Status'}")
        print(f"{'-'*80}")
        
        for test in test_cases:
            try:
                import requests
                response = requests.post(
                    f"{API_BASE}/chat/",
                    json={"message": test["message"]},
                    timeout=15
                )
                
                if response.status_code == 200:
                    data = response.json()
                    current_tokens = data.get("tokens_used", 0)
                    baseline_tokens = test["baseline"]
                    
                    improvement = ((baseline_tokens - current_tokens) / baseline_tokens * 100) if baseline_tokens > 0 else 0
                    
                    if improvement >= 30:
                        status = f"{Fore.GREEN}✓ GREAT"
                    elif improvement >= 10:
                        status = f"{Fore.GREEN}✓ GOOD"
                    elif improvement >= 0:
                        status = f"{Fore.YELLOW}⚠ MINOR"
                    else:
                        status = f"{Fore.RED}✗ WORSE"
                    
                    print(f"{test['type']:<25} {baseline_tokens:<12} {current_tokens:<12} {improvement:>6.1f}%{' ':<8} {status}")
                    
                    self.results["db_query_comparison"].append({
                        "type": test["type"],
                        "baseline": baseline_tokens,
                        "current": current_tokens,
                        "improvement": improvement
                    })
                    
                    if improvement >= 0:
                        self.summary["passed"] += 1
                    else:
                        self.summary["failed"] += 1
                else:
                    print(f"{test['type']:<25} {'ERROR':<12} {'-':<12} {'-':<15} {Fore.RED}✗ FAILED")
                    self.summary["failed"] += 1
                
                self.summary["total_tests"] += 1
                time.sleep(0.5)
                
            except Exception as e:
                print(f"{test['type']:<25} {'ERROR':<12} {'-':<12} {'-':<15} {Fore.RED}✗ ERROR")
                self.summary["failed"] += 1
                self.summary["total_tests"] += 1
    
    async def test_response_format(self):
        """Test 4: Check standardized 'answer' field in all agents."""
        print(f"\n{Fore.CYAN}{'='*80}")
        print(f"{Fore.CYAN}TEST 4: Response Format Standardization (answer field)")
        print(f"{Fore.CYAN}{'='*80}\n")
        
        test_cases = [
            {"message": "Restoranlar saat kaçta açılıyor?", "expected_agent": "DatabaseAgent"},
            {"message": "Check-in saati nedir?", "expected_agent": "DocumentAgent"},
            # Vision test skipped (requires image)
        ]
        
        for i, test in enumerate(test_cases, 1):
            try:
                import requests
                response = requests.post(
                    f"{API_BASE}/chat/",
                    json={"message": test["message"]},
                    timeout=15
                )
                
                if response.status_code == 200:
                    data = response.json()
                    agent_responses = data.get("agent_responses", [])
                    
                    has_answer_field = False
                    agent_name = ""
                    
                    for agent in agent_responses:
                        agent_name = agent.get("agent", "")
                        if "answer" in agent:
                            has_answer_field = True
                            break
                    
                    if has_answer_field:
                        print(f"{Fore.GREEN}✓ Test {i}: {agent_name} has 'answer' field")
                        self.results["response_format_check"].append({
                            "test": test["message"][:50],
                            "agent": agent_name,
                            "has_answer": True,
                            "status": "passed"
                        })
                        self.summary["passed"] += 1
                    else:
                        print(f"{Fore.YELLOW}⚠ Test {i}: {agent_name} missing 'answer' field")
                        self.results["response_format_check"].append({
                            "test": test["message"][:50],
                            "agent": agent_name,
                            "has_answer": False,
                            "status": "warning"
                        })
                        self.summary["warnings"] += 1
                else:
                    self.summary["failed"] += 1
                
                self.summary["total_tests"] += 1
                time.sleep(0.5)
                
            except Exception as e:
                print(f"{Fore.RED}✗ Test {i} ERROR: {str(e)}")
                self.summary["failed"] += 1
                self.summary["total_tests"] += 1
    
    async def test_router_accuracy(self):
        """Test 5: Router keyword matching accuracy."""
        print(f"\n{Fore.CYAN}{'='*80}")
        print(f"{Fore.CYAN}TEST 5: Router Accuracy (Keyword Matching)")
        print(f"{Fore.CYAN}{'='*80}\n")
        
        test_cases = [
            {"message": "Restoranlarınız var mı?", "expected": "restaurant_query"},
            {"message": "Açık büfe nerede?", "expected": "restaurant_query"},
            {"message": "À la carte restoranlar", "expected": "restaurant_query"},
            {"message": "Bar saat kaçta açılıyor?", "expected": "bar_query"},
            {"message": "Havuz var mı?", "expected": "facility_query"},
            {"message": "Çocuk kulübü kaçta?", "expected": "kids_club_query"},
        ]
        
        correct = 0
        total = len(test_cases)
        
        for i, test in enumerate(test_cases, 1):
            try:
                import requests
                response = requests.post(
                    f"{API_BASE}/chat/",
                    json={"message": test["message"]},
                    timeout=15
                )
                
                if response.status_code == 200:
                    data = response.json()
                    detected_intent = data.get("intent", "")
                    
                    if detected_intent == test["expected"]:
                        print(f"{Fore.GREEN}✓ Test {i}: '{test['message']}' → {detected_intent}")
                        correct += 1
                        self.results["accuracy_check"].append({
                            "message": test["message"],
                            "expected": test["expected"],
                            "detected": detected_intent,
                            "status": "correct"
                        })
                        self.summary["passed"] += 1
                    else:
                        print(f"{Fore.RED}✗ Test {i}: '{test['message']}'")
                        print(f"  Expected: {test['expected']}, Got: {detected_intent}")
                        self.results["accuracy_check"].append({
                            "message": test["message"],
                            "expected": test["expected"],
                            "detected": detected_intent,
                            "status": "incorrect"
                        })
                        self.summary["failed"] += 1
                else:
                    self.summary["failed"] += 1
                
                self.summary["total_tests"] += 1
                time.sleep(0.5)
                
            except Exception as e:
                print(f"{Fore.RED}✗ Test {i} ERROR: {str(e)}")
                self.summary["failed"] += 1
                self.summary["total_tests"] += 1
        
        accuracy = (correct / total * 100) if total > 0 else 0
        print(f"\n{Fore.CYAN}Router Accuracy: {accuracy:.1f}% ({correct}/{total})")
        
        if accuracy >= 85:
            print(f"{Fore.GREEN}✓ Target achieved (85%+)")
        else:
            print(f"{Fore.YELLOW}⚠ Below target (need 85%+)")
    
    def print_summary(self):
        """Print test summary."""
        print(f"\n{Fore.CYAN}{'='*80}")
        print(f"{Fore.CYAN}TEST SUMMARY")
        print(f"{Fore.CYAN}{'='*80}\n")
        
        total = self.summary["total_tests"]
        passed = self.summary["passed"]
        failed = self.summary["failed"]
        warnings = self.summary["warnings"]
        
        pass_rate = (passed / total * 100) if total > 0 else 0
        
        print(f"Total Tests: {total}")
        print(f"{Fore.GREEN}Passed: {passed} ({pass_rate:.1f}%)")
        print(f"{Fore.RED}Failed: {failed}")
        print(f"{Fore.YELLOW}Warnings: {warnings}")
        
        if pass_rate >= 90:
            print(f"\n{Fore.GREEN}✓ EXCELLENT - All optimizations working!")
        elif pass_rate >= 70:
            print(f"\n{Fore.YELLOW}⚠ GOOD - Some issues need attention")
        else:
            print(f"\n{Fore.RED}✗ POOR - Major issues found")
    
    def save_results(self):
        """Save detailed results to JSON."""
        output = {
            "timestamp": datetime.now().isoformat(),
            "summary": self.summary,
            "results": self.results
        }
        
        filename = "optimization_test_results.json"
        with open(filename, "w", encoding="utf-8") as f:
            json.dump(output, f, indent=2, ensure_ascii=False)
        
        print(f"\n{Fore.GREEN}Results saved to: {filename}")
    
    async def run_all_tests(self):
        """Run all optimization tests."""
        print(f"{Fore.MAGENTA}{'='*80}")
        print(f"{Fore.MAGENTA}OPTIMIZATION VALIDATION TEST SUITE")
        print(f"{Fore.MAGENTA}{'='*80}\n")
        
        print(f"{Fore.YELLOW}Testing 5 critical optimizations...")
        print(f"{Fore.YELLOW}Server: {API_BASE}\n")
        
        try:
            # Run all tests
            await self.test_greeting_zero_cost()
            await self.test_restaurant_no_grm()
            await self.test_token_comparison()
            await self.test_response_format()
            await self.test_router_accuracy()
            
            # Print summary
            self.print_summary()
            
            # Save results
            self.save_results()
            
        except KeyboardInterrupt:
            print(f"\n{Fore.RED}Tests interrupted by user")
        except Exception as e:
            print(f"\n{Fore.RED}Fatal error: {str(e)}")


async def main():
    """Main test runner."""
    tester = OptimizationTester()
    await tester.run_all_tests()


if __name__ == "__main__":
    asyncio.run(main())
