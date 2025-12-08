"""
FULL SYSTEM SIMULATION - 50 Realistic Guest Queries
Türk misafir perspektifinden gerçekçi otel sorguları
"""
import asyncio
import json
from datetime import datetime
from typing import Dict, List, Any
from colorama import init, Fore, Style

from backend.agents import (
    RouterAgent,
    GuestRelationshipManagerAgent,
    DatabaseAgent,
    DocumentAgent,
    VisionAgent,
    WebAgent
)
from backend.services.openai_service import openai_manager

init(autoreset=True)


# 50 Gerçekçi Türk Misafir Sorusu
TEST_QUERIES = [
    # === GREETING & SIMPLE (5 sorgu) ===
    {"id": 1, "query": "Merhaba", "expected_intent": "simple_greeting", "category": "Greeting"},
    {"id": 2, "query": "Günaydın, nasılsınız?", "expected_intent": "simple_greeting", "category": "Greeting"},
    {"id": 3, "query": "Teşekkür ederim", "expected_intent": "simple_greeting", "category": "Greeting"},
    {"id": 4, "query": "İyi akşamlar", "expected_intent": "simple_greeting", "category": "Greeting"},
    {"id": 5, "query": "Hoşça kalın, görüşürüz", "expected_intent": "simple_greeting", "category": "Greeting"},
    
    # === RESTAURANT QUERIES (7 sorgu) ===
    {"id": 6, "query": "Restoranlar saat kaçta açılıyor?", "expected_intent": "restaurant_query", "category": "Restaurant"},
    {"id": 7, "query": "Ana restoranda bu akşam ne var?", "expected_intent": "restaurant_query", "category": "Restaurant"},
    {"id": 8, "query": "İtalyan restoranı var mı?", "expected_intent": "restaurant_query", "category": "Restaurant"},
    {"id": 9, "query": "A la carte restoran için rezervasyon nasıl yapılır?", "expected_intent": "restaurant_query", "category": "Restaurant"},
    {"id": 10, "query": "Vejetaryen menü seçenekleri neler?", "expected_intent": "restaurant_query", "category": "Restaurant"},
    {"id": 11, "query": "Havuz başında yemek yiyebilir miyiz?", "expected_intent": "restaurant_query", "category": "Restaurant"},
    {"id": 12, "query": "Çocuklar için özel menü var mı?", "expected_intent": "restaurant_query", "category": "Restaurant"},
    
    # === BAR QUERIES (5 sorgu) ===
    {"id": 13, "query": "Havuz barında hangi içecekler var?", "expected_intent": "bar_query", "category": "Bar"},
    {"id": 14, "query": "Lobby bar saat kaça kadar açık?", "expected_intent": "bar_query", "category": "Bar"},
    {"id": 15, "query": "Alkollü içecekler all inclusive'de dahil mi?", "expected_intent": "bar_query", "category": "Bar"},
    {"id": 16, "query": "Plaj barında kokteyl var mı?", "expected_intent": "bar_query", "category": "Bar"},
    {"id": 17, "query": "Gece geç saatte içecek nereden alabiliriz?", "expected_intent": "bar_query", "category": "Bar"},
    
    # === FACILITY QUERIES (6 sorgu) ===
    {"id": 18, "query": "Havuz saat kaçta açılıyor?", "expected_intent": "facility_query", "category": "Facility"},
    {"id": 19, "query": "Spa merkezi hizmetleri neler?", "expected_intent": "facility_query", "category": "Facility"},
    {"id": 20, "query": "Fitness center 24 saat açık mı?", "expected_intent": "facility_query", "category": "Facility"},
    {"id": 21, "query": "Kapalı havuz var mı?", "expected_intent": "facility_query", "category": "Facility"},
    {"id": 22, "query": "Sauna ve hamam ücretsiz mi?", "expected_intent": "facility_query", "category": "Facility"},
    {"id": 23, "query": "Tenis kortu rezervasyon gerektiriyor mu?", "expected_intent": "facility_query", "category": "Facility"},
    
    # === KIDS CLUB QUERIES (4 sorgu) ===
    {"id": 24, "query": "Çocuk kulübü kaç yaş için?", "expected_intent": "kids_club_query", "category": "Kids Club"},
    {"id": 25, "query": "Mini club aktiviteleri neler?", "expected_intent": "kids_club_query", "category": "Kids Club"},
    {"id": 26, "query": "Çocuk kulübü ücretsiz mi?", "expected_intent": "kids_club_query", "category": "Kids Club"},
    {"id": 27, "query": "Bebek bakıcısı hizmeti var mı?", "expected_intent": "kids_club_query", "category": "Kids Club"},
    
    # === SERVICE QUERIES (5 sorgu) ===
    {"id": 28, "query": "Masaj yaptırmak istiyorum, fiyatları nedir?", "expected_intent": "service_query", "category": "Service"},
    {"id": 29, "query": "Havalimanı transferi sağlıyor musunuz?", "expected_intent": "service_query", "category": "Service"},
    {"id": 30, "query": "Oda servisi 24 saat mı?", "expected_intent": "service_query", "category": "Service"},
    {"id": 31, "query": "Çamaşır yıkama hizmeti var mı?", "expected_intent": "service_query", "category": "Service"},
    {"id": 32, "query": "Doktor hizmeti mevcut mu?", "expected_intent": "service_query", "category": "Service"},
    
    # === POLICY QUESTIONS (6 sorgu) ===
    {"id": 33, "query": "Check-in saati kaç?", "expected_intent": "policy_question", "category": "Policy"},
    {"id": 34, "query": "Check-out'tan sonra havuza girebilir miyiz?", "expected_intent": "policy_question", "category": "Policy"},
    {"id": 35, "query": "Evcil hayvan getirebilir miyiz?", "expected_intent": "policy_question", "category": "Policy"},
    {"id": 36, "query": "İptal politikası nedir?", "expected_intent": "policy_question", "category": "Policy"},
    {"id": 37, "query": "Erken check-in ücretli mi?", "expected_intent": "policy_question", "category": "Policy"},
    {"id": 38, "query": "Odalarda sigara içilebilir mi?", "expected_intent": "policy_question", "category": "Policy"},
    
    # === ROOM QUERIES (4 sorgu) ===
    {"id": 39, "query": "Deniz manzaralı oda fiyatları nedir?", "expected_intent": "room_query", "category": "Room"},
    {"id": 40, "query": "Aile odaları kaç kişilik?", "expected_intent": "room_query", "category": "Room"},
    {"id": 41, "query": "Odalarda minibar var mı?", "expected_intent": "room_query", "category": "Room"},
    {"id": 42, "query": "Suit oda özellikleri nelerdir?", "expected_intent": "room_query", "category": "Room"},
    
    # === WEB SEARCH QUERIES (4 sorgu) ===
    {"id": 43, "query": "Otelden Side antik kentine nasıl gidilir?", "expected_intent": "web_search", "category": "Web Search"},
    {"id": 44, "query": "Antalya'da bugün hava nasıl?", "expected_intent": "web_search", "category": "Web Search"},
    {"id": 45, "query": "Yakında market var mı?", "expected_intent": "web_search", "category": "Web Search"},
    {"id": 46, "query": "Havalimanından otele nasıl ulaşırım?", "expected_intent": "web_search", "category": "Web Search"},
    
    # === GENERAL QUESTIONS (3 sorgu) ===
    {"id": 47, "query": "Otel hakkında bilgi verir misiniz?", "expected_intent": "general_question", "category": "General"},
    {"id": 48, "query": "WiFi şifresi nedir?", "expected_intent": "general_question", "category": "General"},
    {"id": 49, "query": "Otelde hangi diller konuşuluyor?", "expected_intent": "general_question", "category": "General"},
    
    # === CONTACT INFO (1 sorgu) ===
    {"id": 50, "query": "Resepsiyonun telefon numarası nedir?", "expected_intent": "contact_info", "category": "Contact"},
]


class TestSimulator:
    """Full system test simulator."""
    
    def __init__(self):
        self.router = RouterAgent()
        self.results = []
        self.start_time = None
        
    async def run_simulation(self):
        """Run full 50-query simulation."""
        print(f"\n{Fore.CYAN}{'='*80}")
        print(f"{Fore.CYAN}🏨 HOTEL AI SYSTEM - FULL SIMULATION TEST")
        print(f"{Fore.CYAN}📋 Testing {len(TEST_QUERIES)} realistic guest queries")
        print(f"{Fore.CYAN}{'='*80}\n")
        
        self.start_time = datetime.now()
        
        # Run all queries
        for query_data in TEST_QUERIES:
            await self.test_query(query_data)
            await asyncio.sleep(0.5)  # Small delay between queries
        
        # Print summary
        self.print_summary()
        
    async def test_query(self, query_data: Dict):
        """Test a single query."""
        query_id = query_data["id"]
        query = query_data["query"]
        expected_intent = query_data["expected_intent"]
        category = query_data["category"]
        
        print(f"{Fore.YELLOW}[{query_id}/50] {category}")
        print(f"{Fore.WHITE}Query: {query}")
        print(f"{Fore.CYAN}Expected Intent: {expected_intent}")
        
        start = datetime.now()
        
        try:
            # Route the query
            router_result = await self.router.run({
                "message": query,
                "has_image": False
            })
            
            if not router_result["success"]:
                raise Exception("Router failed")
            
            route_data = router_result["result"]
            detected_intent = route_data["intent"]
            confidence = route_data["confidence"]
            route_to = route_data["route_to"]
            
            # Check if intent matches
            intent_match = detected_intent == expected_intent
            
            # Calculate execution time
            execution_time = (datetime.now() - start).total_seconds()
            
            # Store result
            result = {
                "id": query_id,
                "query": query,
                "category": category,
                "expected_intent": expected_intent,
                "detected_intent": detected_intent,
                "confidence": confidence,
                "route_to": route_to,
                "intent_match": intent_match,
                "execution_time": execution_time,
                "tokens_used": router_result["metadata"]["tokens_used"],
                "cost": router_result["metadata"]["cost"],
                "success": True
            }
            
            self.results.append(result)
            
            # Print result
            if intent_match:
                print(f"{Fore.GREEN}✓ Intent Match: {detected_intent}")
            else:
                print(f"{Fore.RED}✗ Intent Mismatch: Got '{detected_intent}' (expected '{expected_intent}')")
            
            print(f"{Fore.MAGENTA}Route: {', '.join(route_to)}")
            print(f"{Fore.CYAN}Confidence: {confidence:.2%}")
            print(f"{Fore.CYAN}Time: {execution_time:.3f}s | Tokens: {result['tokens_used']} | Cost: ${result['cost']:.6f}")
            
            # Show reasoning if available
            if route_data.get("reasoning"):
                print(f"{Fore.WHITE}Reasoning: {route_data['reasoning'][:80]}...")
            
        except Exception as e:
            print(f"{Fore.RED}✗ Error: {str(e)}")
            
            result = {
                "id": query_id,
                "query": query,
                "category": category,
                "expected_intent": expected_intent,
                "detected_intent": None,
                "confidence": 0.0,
                "route_to": [],
                "intent_match": False,
                "execution_time": (datetime.now() - start).total_seconds(),
                "tokens_used": 0,
                "cost": 0.0,
                "success": False,
                "error": str(e)
            }
            
            self.results.append(result)
        
        print(f"{Fore.WHITE}{'-'*80}\n")
    
    def print_summary(self):
        """Print comprehensive test summary."""
        total_time = (datetime.now() - self.start_time).total_seconds()
        
        print(f"\n{Fore.CYAN}{'='*80}")
        print(f"{Fore.CYAN}📊 TEST SUMMARY")
        print(f"{Fore.CYAN}{'='*80}\n")
        
        # Basic stats
        total_queries = len(self.results)
        successful = sum(1 for r in self.results if r["success"])
        failed = total_queries - successful
        
        print(f"{Fore.WHITE}Total Queries: {total_queries}")
        print(f"{Fore.GREEN}Successful: {successful}")
        print(f"{Fore.RED}Failed: {failed}")
        print(f"{Fore.YELLOW}Success Rate: {successful/total_queries*100:.1f}%\n")
        
        # Intent accuracy
        intent_matches = sum(1 for r in self.results if r["intent_match"])
        print(f"{Fore.CYAN}Intent Classification Accuracy:")
        print(f"{Fore.GREEN}Correct: {intent_matches}/{successful}")
        print(f"{Fore.YELLOW}Accuracy: {intent_matches/successful*100:.1f}%\n")
        
        # Performance metrics
        total_tokens = sum(r["tokens_used"] for r in self.results)
        total_cost = sum(r["cost"] for r in self.results)
        avg_time = sum(r["execution_time"] for r in self.results) / total_queries
        
        print(f"{Fore.MAGENTA}Performance Metrics:")
        print(f"  Total Time: {total_time:.2f}s")
        print(f"  Avg Time/Query: {avg_time:.3f}s")
        print(f"  Total Tokens: {total_tokens:,}")
        print(f"  Total Cost: ${total_cost:.6f}")
        print(f"  Avg Cost/Query: ${total_cost/total_queries:.6f}\n")
        
        # Category breakdown
        print(f"{Fore.CYAN}Category Breakdown:")
        categories = {}
        for result in self.results:
            cat = result["category"]
            if cat not in categories:
                categories[cat] = {"total": 0, "correct": 0}
            categories[cat]["total"] += 1
            if result["intent_match"]:
                categories[cat]["correct"] += 1
        
        for cat, stats in sorted(categories.items()):
            accuracy = stats["correct"] / stats["total"] * 100
            color = Fore.GREEN if accuracy >= 90 else Fore.YELLOW if accuracy >= 70 else Fore.RED
            print(f"  {color}{cat:15s}: {stats['correct']:2d}/{stats['total']:2d} ({accuracy:5.1f}%)")
        
        print()
        
        # Intent distribution
        print(f"{Fore.CYAN}Intent Distribution:")
        intents = {}
        for result in self.results:
            intent = result["detected_intent"]
            if intent:
                intents[intent] = intents.get(intent, 0) + 1
        
        for intent, count in sorted(intents.items(), key=lambda x: x[1], reverse=True):
            print(f"  {intent:20s}: {count:2d} queries")
        
        print()
        
        # Route distribution
        print(f"{Fore.CYAN}Agent Route Distribution:")
        routes = {}
        for result in self.results:
            for route in result["route_to"]:
                routes[route] = routes.get(route, 0) + 1
        
        for route, count in sorted(routes.items(), key=lambda x: x[1], reverse=True):
            print(f"  {route:10s}: {count:2d} times")
        
        print()
        
        # Confidence analysis
        confidences = [r["confidence"] for r in self.results if r["success"]]
        if confidences:
            avg_confidence = sum(confidences) / len(confidences)
            min_confidence = min(confidences)
            max_confidence = max(confidences)
            
            print(f"{Fore.CYAN}Confidence Analysis:")
            print(f"  Average: {avg_confidence:.2%}")
            print(f"  Min: {min_confidence:.2%}")
            print(f"  Max: {max_confidence:.2%}\n")
        
        # Failed queries
        failed_queries = [r for r in self.results if not r["success"]]
        if failed_queries:
            print(f"{Fore.RED}Failed Queries:")
            for r in failed_queries:
                print(f"  [{r['id']}] {r['query']}")
                print(f"       Error: {r.get('error', 'Unknown')}\n")
        
        # Misclassified queries
        misclassified = [r for r in self.results if r["success"] and not r["intent_match"]]
        if misclassified:
            print(f"{Fore.YELLOW}Misclassified Queries:")
            for r in misclassified:
                print(f"  [{r['id']}] {r['query']}")
                print(f"       Expected: {r['expected_intent']}")
                print(f"       Got: {r['detected_intent']} ({r['confidence']:.1%})\n")
        
        # Overall assessment
        print(f"{Fore.CYAN}{'='*80}")
        print(f"{Fore.CYAN}🎯 OVERALL ASSESSMENT")
        print(f"{Fore.CYAN}{'='*80}\n")
        
        accuracy = intent_matches / successful * 100 if successful > 0 else 0
        
        if accuracy >= 95:
            print(f"{Fore.GREEN}🌟 EXCELLENT! System is performing at high accuracy.")
        elif accuracy >= 85:
            print(f"{Fore.GREEN}✓ GOOD! System is working well with minor issues.")
        elif accuracy >= 70:
            print(f"{Fore.YELLOW}⚠️  FAIR. Some improvements needed.")
        else:
            print(f"{Fore.RED}✗ POOR. Significant improvements required.")
        
        print(f"\n{Fore.WHITE}Accuracy: {accuracy:.1f}%")
        print(f"{Fore.WHITE}Avg Response Time: {avg_time:.3f}s")
        print(f"{Fore.WHITE}Total Cost: ${total_cost:.6f}")
        
        print(f"\n{Fore.CYAN}{'='*80}\n")
        
        # Save detailed results to JSON
        output_file = "simulation_results.json"
        with open(output_file, "w", encoding="utf-8") as f:
            json.dump({
                "timestamp": datetime.now().isoformat(),
                "summary": {
                    "total_queries": total_queries,
                    "successful": successful,
                    "failed": failed,
                    "intent_accuracy": accuracy,
                    "total_time": total_time,
                    "avg_time": avg_time,
                    "total_tokens": total_tokens,
                    "total_cost": total_cost
                },
                "results": self.results
            }, f, indent=2, ensure_ascii=False)
        
        print(f"{Fore.GREEN}📄 Detailed results saved to: {output_file}\n")


async def main():
    """Run simulation."""
    simulator = TestSimulator()
    await simulator.run_simulation()


if __name__ == "__main__":
    asyncio.run(main())
