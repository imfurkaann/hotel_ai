"""
Performance Testing Suite for Hotel AI System
Tests latency, throughput, and speed optimization effectiveness
"""

import os
import sys
import asyncio
import time
import statistics
from typing import Dict, List
from datetime import datetime

# Add project root to path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from backend.services.chat_orchestrator import ChatOrchestrator
from backend.services.session_service import SessionService
from backend.models.database import get_db
from colorama import init, Fore, Style

init(autoreset=True)


class PerformanceTester:
    def __init__(self):
        self.results: List[Dict] = []
        
    async def test_query(self, query: str, category: str, max_latency_ms: int) -> Dict:
        """Test a single query and measure performance"""
        async for db in get_db():
            session = await SessionService.create_session(db=db, channel="chat")
            
            start_time = time.time()
            orchestrator = ChatOrchestrator()
            response = await orchestrator.process_message(
                db=db,
                session_id=session.id,
                message=query
            )
            end_time = time.time()
            
            latency_ms = int((end_time - start_time) * 1000)
            
            result = {
                "query": query,
                "category": category,
                "latency_ms": latency_ms,
                "max_latency_ms": max_latency_ms,
                "tokens": response.get("tokens", 0),
                "cost": response.get("cost", 0),
                "agents_used": response.get("metadata", {}).get("agents_used", []),
                "fast_path": response.get("fast_path", False),
                "answer": response.get("answer", "")[:100],  # First 100 chars
                "pass": latency_ms <= max_latency_ms
            }
            
            self.results.append(result)
            
            # Print result
            status = f"{Fore.GREEN}✓ PASS{Fore.RESET}" if result["pass"] else f"{Fore.RED}✗ FAIL{Fore.RESET}"
            print(f"{status} [{Fore.CYAN}{category:12}{Fore.RESET}] {query[:50]:52} {Fore.YELLOW}{latency_ms:5}ms{Fore.RESET} (max: {max_latency_ms}ms)")
            if not result["pass"]:
                print(f"      └─ {Fore.RED}{latency_ms}ms > {max_latency_ms}ms (+{latency_ms - max_latency_ms}ms){Fore.RESET}")
            
            return result
    
    async def run_tests(self):
        """Run all performance tests"""
        print(f"\n{Fore.CYAN}{Style.BRIGHT}{'='*90}{Style.RESET_ALL}")
        print(f"{Fore.CYAN}{Style.BRIGHT}⚡ PERFORMANCE TEST SUITE - Speed & Latency Benchmark{Style.RESET_ALL}")
        print(f"{Fore.CYAN}{Style.BRIGHT}{'='*90}{Style.RESET_ALL}\n")
        
        test_cases = [
            # Zero-cost greetings - expect <100ms (instant)
            ("merhaba", "greeting", 100),
            ("hi", "greeting", 100),
            ("teşekkürler", "greeting", 100),
            ("günaydın", "greeting", 100),
            
            # Simple queries - expect <2500ms
            ("Restoranlar kaçta açık?", "restaurant", 2500),
            ("Ana restoran saat kaçta açılıyor?", "restaurant", 2500),
            ("Bar var mı?", "bar", 2500),
            ("Havuz barı açık mı?", "bar", 2500),
            ("Spa var mı?", "facility", 2500),
            ("Gym saat kaça kadar açık?", "facility", 2500),
            
            # Policy queries (document lookup) - expect <3000ms
            ("Check-in saati nedir?", "policy", 3000),
            ("İptal politikası nedir?", "policy", 3000),
            ("Erken check-in yapabilir miyim?", "policy", 3000),
            
            # Complex queries - expect <3500ms
            ("Akdeniz restoranında ne var?", "restaurant", 3500),
            ("Hangi barlarda canlı müzik var?", "bar", 3500),
            ("All inclusive pakette neler dahil?", "policy", 3500),
            
            # Room queries - expect <3000ms
            ("Suite oda özellikleri nedir?", "room", 3000),
            ("Deluxe oda fiyatı ne kadar?", "room", 3000),
        ]
        
        total_start = time.time()
        
        for query, category, max_latency in test_cases:
            await self.test_query(query, category, max_latency)
            await asyncio.sleep(0.1)  # Small delay between tests
        
        total_time = time.time() - total_start
        
        # Print summary
        self.print_summary(total_time)
    
    def print_summary(self, total_time: float):
        """Print detailed performance summary"""
        print(f"\n{Fore.CYAN}{Style.BRIGHT}{'='*90}{Style.RESET_ALL}")
        print(f"{Fore.CYAN}{Style.BRIGHT}📊 PERFORMANCE SUMMARY{Style.RESET_ALL}")
        print(f"{Fore.CYAN}{Style.BRIGHT}{'='*90}{Style.RESET_ALL}\n")
        
        passed = sum(1 for r in self.results if r["pass"])
        failed = len(self.results) - passed
        pass_rate = (passed / len(self.results)) * 100
        
        print(f"Overall Results:")
        print(f"  Total Tests: {len(self.results)}")
        print(f"  {Fore.GREEN}Passed: {passed} ({pass_rate:.1f}%){Fore.RESET}")
        print(f"  {Fore.RED}Failed: {failed}{Fore.RESET}")
        print(f"  Total Time: {total_time:.2f}s")
        print()
        
        # Latency statistics
        latencies = [r["latency_ms"] for r in self.results]
        avg_latency = statistics.mean(latencies)
        median_latency = statistics.median(latencies)
        min_latency = min(latencies)
        max_latency = max(latencies)
        p95_latency = statistics.quantiles(latencies, n=20)[18] if len(latencies) >= 20 else max_latency
        
        print(f"Latency Statistics:")
        print(f"  {Fore.CYAN}Avg latency: {avg_latency:.0f}ms{Fore.RESET}")
        print(f"  Median latency: {median_latency:.0f}ms")
        print(f"  {Fore.GREEN}Min latency: {min_latency}ms{Fore.RESET}")
        print(f"  {Fore.RED}Max latency: {max_latency}ms{Fore.RESET}")
        print(f"  P95 latency: {p95_latency:.0f}ms")
        if len(latencies) > 1:
            print(f"  Std dev: {statistics.stdev(latencies):.0f}ms")
        print()
        
        # Category breakdown
        categories = {}
        for result in self.results:
            cat = result["category"]
            if cat not in categories:
                categories[cat] = []
            categories[cat].append(result["latency_ms"])
        
        print(f"Results by Category:")
        for cat, latencies_cat in sorted(categories.items()):
            passed_cat = sum(1 for r in self.results if r["category"] == cat and r["pass"])
            total_cat = sum(1 for r in self.results if r["category"] == cat)
            avg_lat = statistics.mean(latencies_cat)
            status = f"{Fore.GREEN}✓{Fore.RESET}" if passed_cat == total_cat else f"{Fore.YELLOW}⚠{Fore.RESET}"
            print(f"  {status} {cat:12} {passed_cat}/{total_cat} ({Fore.CYAN}{avg_lat:.0f}ms{Fore.RESET} avg)")
        print()
        
        # Fast-path analysis
        fast_path_count = sum(1 for r in self.results if r["fast_path"])
        print(f"Fast-Path Analysis:")
        print(f"  Zero-cost queries: {fast_path_count}/{len(self.results)} ({fast_path_count/len(self.results)*100:.0f}%)")
        fast_path_latencies = [r["latency_ms"] for r in self.results if r["fast_path"]]
        if fast_path_latencies:
            print(f"  Avg fast-path latency: {Fore.GREEN}{statistics.mean(fast_path_latencies):.0f}ms{Fore.RESET}")
        print()
        
        # Token and cost analysis
        total_tokens = sum(r["tokens"] for r in self.results)
        total_cost = sum(r["cost"] for r in self.results)
        avg_tokens = total_tokens / len(self.results) if self.results else 0
        avg_cost = total_cost / len(self.results) if self.results else 0
        
        print(f"Token & Cost Analysis:")
        print(f"  Total tokens: {total_tokens:,}")
        print(f"  Avg tokens per query: {avg_tokens:.0f}")
        print(f"  Total cost: ${total_cost:.4f}")
        print(f"  Avg cost per query: ${avg_cost:.6f}")
        print()
        
        # Performance targets
        targets_met = []
        if avg_latency <= 2500:
            targets_met.append(f"{Fore.GREEN}✓ Avg latency <2500ms (EXCELLENT){Fore.RESET}")
        elif avg_latency <= 3000:
            targets_met.append(f"{Fore.YELLOW}⚠ Avg latency <3000ms (GOOD){Fore.RESET}")
        else:
            targets_met.append(f"{Fore.RED}✗ Avg latency >3000ms (NEEDS IMPROVEMENT){Fore.RESET}")
        
        if p95_latency <= 3500:
            targets_met.append(f"{Fore.GREEN}✓ P95 latency <3500ms (EXCELLENT){Fore.RESET}")
        else:
            targets_met.append(f"{Fore.RED}✗ P95 latency >3500ms (NEEDS IMPROVEMENT){Fore.RESET}")
        
        if fast_path_count >= 3:
            targets_met.append(f"{Fore.GREEN}✓ Fast-path working (zero-cost queries){Fore.RESET}")
        else:
            targets_met.append(f"{Fore.YELLOW}⚠ Fast-path limited{Fore.RESET}")
        
        print(f"Performance Targets:")
        for target in targets_met:
            print(f"  {target}")
        print()
        
        # Response quality check (first 3 answers)
        print(f"Response Quality Sample (first 3 non-greeting answers):")
        non_greeting = [r for r in self.results if r["category"] != "greeting"][:3]
        for i, result in enumerate(non_greeting, 1):
            print(f"  {i}. {Fore.CYAN}{result['query'][:40]}{Fore.RESET}")
            print(f"     └─ {result['answer']}...")
        print()
        
        # Final verdict
        if pass_rate >= 85 and avg_latency <= 2500:
            print(f"{Fore.GREEN}{Style.BRIGHT}✓ PERFORMANCE EXCELLENT! All targets met.{Style.RESET_ALL}\n")
            return 0
        elif pass_rate >= 70 and avg_latency <= 3000:
            print(f"{Fore.YELLOW}{Style.BRIGHT}⚠ PERFORMANCE GOOD. Some improvements possible.{Style.RESET_ALL}\n")
            return 0
        else:
            print(f"{Fore.RED}{Style.BRIGHT}✗ PERFORMANCE NEEDS IMPROVEMENT. Optimization required.{Style.RESET_ALL}\n")
            return 1


async def main():
    tester = PerformanceTester()
    exit_code = await tester.run_tests()
    sys.exit(exit_code)


if __name__ == "__main__":
    asyncio.run(main())
