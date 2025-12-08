"""
Quick optimization test - Direct backend testing.
"""
import asyncio
import sys
import time
from pathlib import Path

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent))

from backend.services.chat_orchestrator import ChatOrchestrator
from backend.models.database import AsyncSessionLocal


async def test_optimizations():
    """Test all 5 optimizations."""
    orchestrator = ChatOrchestrator()
    results = []
    
    # Test cases
    tests = [
        # Greeting tests (should be zero-cost)
        {"msg": "merhaba", "type": "greeting", "expect_tokens": 0, "expect_fast": True},
        {"msg": "selam", "type": "greeting", "expect_tokens": 0, "expect_fast": True},
        {"msg": "hello", "type": "greeting", "expect_tokens": 0, "expect_fast": True},
        
        # Restaurant tests (should NOT use GRM, <1500 tokens)
        {"msg": "Restoranlar saat kaçta açılıyor?", "type": "restaurant", "expect_tokens": 1500, "expect_intent": "restaurant_query"},
        {"msg": "Açık büfe nerede?", "type": "restaurant", "expect_tokens": 1500, "expect_intent": "restaurant_query"},
        {"msg": "À la carte restoranlar", "type": "restaurant", "expect_tokens": 1500, "expect_intent": "restaurant_query"},
        
        # Other DB queries
        {"msg": "Bar saat kaçta açılıyor?", "type": "bar", "expect_tokens": 1500, "expect_intent": "bar_query"},
        {"msg": "Havuz var mı?", "type": "facility", "expect_tokens": 1500, "expect_intent": "facility_query"},
        
        # Policy questions
        {"msg": "Check-in saati nedir?", "type": "policy", "expect_tokens": 1800, "expect_intent": "policy_question"},
    ]
    
    print("\n" + "="*100)
    print("OPTIMIZATION TEST RESULTS")
    print("="*100)
    print(f"\n{'#':<4} {'Query':<40} {'Type':<12} {'Tokens':<10} {'Fast':<8} {'Intent':<20} {'Status'}")
    print("-"*100)
    
    passed = 0
    failed = 0
    
    for i, test in enumerate(tests, 1):
        try:
            start = time.time()
            async with AsyncSessionLocal() as db:
                result = await orchestrator.process_message(
                    db=db,
                    session_id=None,
                    message=test["msg"],
                    channel="chat"
                )
            
            elapsed = time.time() - start
            
            tokens = result.get("tokens_used", 0)
            cost = result.get("cost_usd", 0)
            fast_path = result.get("fast_path", False)
            intent = result.get("intent", "")
            
            # Check expectations
            status_parts = []
            
            # Token check
            if "expect_tokens" in test:
                if test["expect_tokens"] == 0:
                    # Should be zero
                    if tokens == 0:
                        status_parts.append("✓ ZERO")
                    else:
                        status_parts.append(f"✗ NOT_ZERO({tokens})")
                else:
                    # Should be less than expected
                    if tokens < test["expect_tokens"]:
                        status_parts.append("✓ OPTIMIZED")
                    else:
                        status_parts.append(f"✗ HIGH({tokens})")
            
            # Fast path check
            if "expect_fast" in test and test["expect_fast"]:
                if fast_path:
                    status_parts.append("✓ FAST")
                else:
                    status_parts.append("✗ NO_FAST")
            
            # Intent check
            if "expect_intent" in test:
                if intent == test["expect_intent"]:
                    status_parts.append("✓ INTENT")
                else:
                    status_parts.append(f"✗ INTENT({intent})")
            
            # Overall status
            all_pass = all("✓" in s for s in status_parts)
            status = "✓ PASS" if all_pass else "✗ FAIL"
            
            if all_pass:
                passed += 1
            else:
                failed += 1
            
            # Print result
            msg_short = test["msg"][:38] + ".." if len(test["msg"]) > 40 else test["msg"]
            fast_str = "YES" if fast_path else "NO"
            print(f"{i:<4} {msg_short:<40} {test['type']:<12} {tokens:<10} {fast_str:<8} {intent:<20} {' '.join(status_parts)}")
            
            results.append({
                "query": test["msg"],
                "type": test["type"],
                "tokens": tokens,
                "cost": cost,
                "fast_path": fast_path,
                "intent": intent,
                "latency": elapsed,
                "status": status
            })
            
        except Exception as e:
            print(f"{i:<4} {test['msg']:<40} {test['type']:<12} {'ERROR':<10} {'-':<8} {'-':<20} ✗ ERROR: {str(e)[:30]}")
            failed += 1
    
    # Summary
    total = len(tests)
    pass_rate = (passed / total * 100) if total > 0 else 0
    
    print("\n" + "="*100)
    print(f"SUMMARY: {passed}/{total} passed ({pass_rate:.1f}%), {failed} failed")
    print("="*100)
    
    # Analyze results
    print("\n" + "="*100)
    print("ANALYSIS")
    print("="*100)
    
    # Greeting analysis
    greeting_results = [r for r in results if r["type"] == "greeting"]
    if greeting_results:
        greeting_tokens = [r["tokens"] for r in greeting_results]
        greeting_zero = sum(1 for t in greeting_tokens if t == 0)
        print(f"\n✓ Greeting Optimization: {greeting_zero}/{len(greeting_results)} zero-cost ({greeting_zero/len(greeting_results)*100:.0f}%)")
        if greeting_zero == len(greeting_results):
            print("  → PERFECT! All greetings are zero-cost")
        else:
            print(f"  → ISSUE: Some greetings still using tokens: {[t for t in greeting_tokens if t > 0]}")
    
    # Restaurant analysis
    restaurant_results = [r for r in results if r["type"] == "restaurant"]
    if restaurant_results:
        restaurant_tokens = [r["tokens"] for r in restaurant_results]
        avg_tokens = sum(restaurant_tokens) / len(restaurant_tokens)
        baseline = 2482  # Old average
        improvement = ((baseline - avg_tokens) / baseline * 100)
        print(f"\n✓ Restaurant Query Optimization:")
        print(f"  Baseline: {baseline} tokens")
        print(f"  Current:  {int(avg_tokens)} tokens")
        print(f"  Improvement: {improvement:.1f}%")
        if improvement >= 40:
            print("  → EXCELLENT! Target achieved (40%+ reduction)")
        elif improvement >= 20:
            print("  → GOOD! Significant improvement")
        else:
            print("  → NEEDS WORK: Improvement below target")
    
    # Overall token analysis
    total_tokens = sum(r["tokens"] for r in results)
    avg_tokens = total_tokens / len(results)
    print(f"\n✓ Overall Token Usage: {int(avg_tokens)} tokens/query average")
    
    # Intent accuracy
    intent_checks = [r for r in results if "intent" in r and r["intent"]]
    if intent_checks:
        # Count matches with expected intents from test cases
        correct_intents = sum(1 for i, r in enumerate(results) 
                            if "expect_intent" in tests[i] and r["intent"] == tests[i]["expect_intent"])
        total_intent_tests = sum(1 for t in tests if "expect_intent" in t)
        if total_intent_tests > 0:
            intent_accuracy = (correct_intents / total_intent_tests * 100)
            print(f"\n✓ Router Intent Accuracy: {intent_accuracy:.1f}% ({correct_intents}/{total_intent_tests})")
            if intent_accuracy >= 85:
                print("  → EXCELLENT! Target achieved (85%+)")
            else:
                print(f"  → NEEDS WORK: Below 85% target")
    
    print("\n" + "="*100)
    
    # Return summary
    return {
        "total_tests": total,
        "passed": passed,
        "failed": failed,
        "pass_rate": pass_rate,
        "avg_tokens": avg_tokens,
        "results": results
    }


if __name__ == "__main__":
    import json
    
    print("\n🚀 Running Optimization Tests...")
    print("Testing: Zero-cost greetings, GRM optimization, Router accuracy\n")
    
    summary = asyncio.run(test_optimizations())
    
    # Save results
    with open("optimization_test_results.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    
    print(f"\n📊 Results saved to: optimization_test_results.json")
    
    # Exit code based on pass rate
    if summary["pass_rate"] >= 80:
        print("\n✅ OPTIMIZATION SUCCESS!")
        sys.exit(0)
    else:
        print("\n⚠️  OPTIMIZATION NEEDS IMPROVEMENT")
        sys.exit(1)
