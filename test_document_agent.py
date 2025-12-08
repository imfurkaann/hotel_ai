"""
Document Agent Test Suite
Tests semantic search, document retrieval, and answer generation.
"""
import asyncio
from backend.agents.document_agent import DocumentAgent
from backend.services.openai_service import OpenAIManager
from backend.config import logger
from colorama import init, Fore, Style

init(autoreset=True)

# Test queries covering different document categories
TEST_QUERIES = [
    # Check-in/Check-out Policy Tests
    {
        "query": "check-in saati nedir?",
        "expected_category": "checkin_policy",
        "expected_min_similarity": 0.4,
        "description": "Check-in time query"
    },
    {
        "query": "odadan ne zaman çıkmalıyım?",
        "expected_category": "checkin_policy",
        "expected_min_similarity": 0.35,  # Lowered threshold
        "description": "Check-out time query"
    },
    {
        "query": "giriş yaparken hangi belgeler gerekli?",
        "expected_category": "checkin_policy",
        "expected_min_similarity": 0.4,
        "description": "Required documents query"
    },
    
    # Cancellation Policy Tests
    {
        "query": "rezervasyonumu iptal edebilir miyim?",
        "expected_category": "cancellation_policy",
        "expected_min_similarity": 0.4,
        "description": "Cancellation possibility query"
    },
    {
        "query": "iptal ücreti ne kadar?",
        "expected_category": "cancellation_policy",
        "expected_min_similarity": 0.4,
        "description": "Cancellation fee query"
    },
    {
        "query": "ücretsiz iptal süresi nedir?",
        "expected_category": "cancellation_policy",
        "expected_min_similarity": 0.4,
        "description": "Free cancellation period query"
    },
    
    # All-Inclusive Package Tests
    {
        "query": "her şey dahil pakette neler var?",
        "expected_category": "package_info",
        "expected_min_similarity": 0.4,
        "description": "Package contents query"
    },
    {
        "query": "all inclusive'de hangi içecekler var?",
        "expected_category": "package_info",
        "expected_min_similarity": 0.4,
        "description": "Beverage inclusion query"
    },
    {
        "query": "mini bar ücretsiz mi?",
        "expected_category": "package_info",
        "expected_min_similarity": 0.4,
        "description": "Mini bar query"
    },
    
    # Edge Cases
    {
        "query": "spa hizmetleri var mı?",
        "expected_category": "package_info",  # Spa info is in package (hamam, masaj)
        "expected_min_similarity": 0.35,
        "description": "Spa services query (in package docs)"
    },
    {
        "query": "covid politikanız nedir?",
        "expected_category": None,  # Not in our documents
        "expected_min_similarity": 0.0,
        "description": "Missing policy query"
    }
]


async def test_document_agent():
    """Run comprehensive Document Agent tests."""
    
    print(f"\n{Fore.CYAN}{'='*70}")
    print(f"{Fore.CYAN}📄 DOCUMENT AGENT TEST SUITE")
    print(f"{Fore.CYAN}{'='*70}\n")
    
    # Initialize agent
    openai_manager = OpenAIManager()
    doc_agent = DocumentAgent(openai_manager)
    
    total_tests = len(TEST_QUERIES)
    passed_tests = 0
    failed_tests = 0
    
    results = []
    
    for idx, test_case in enumerate(TEST_QUERIES, 1):
        query = test_case["query"]
        expected_category = test_case["expected_category"]
        expected_min_similarity = test_case["expected_min_similarity"]
        description = test_case["description"]
        
        print(f"{Fore.YELLOW}Test {idx}/{total_tests}: {description}")
        print(f"{Fore.WHITE}Query: '{query}'")
        
        try:
            # Execute query
            result = await doc_agent.execute(
                user_message=query,
                conversation_history=[]
            )
            
            docs_found = result.get("documents_found", 0)
            relevant_docs = result.get("relevant_docs", [])
            answer = result.get("answer", "")
            execution_time = result.get("execution_time", 0)
            tokens_used = result.get("tokens_used", 0)
            cost = result.get("cost", 0)
            
            # Check if test passed
            test_passed = True
            failure_reasons = []
            
            # Validation 1: Document count
            if expected_category is not None:
                if docs_found == 0:
                    test_passed = False
                    failure_reasons.append("No documents found")
                else:
                    print(f"{Fore.GREEN}✓ Found {docs_found} documents")
            else:
                if docs_found > 0:
                    test_passed = False
                    failure_reasons.append(f"Expected 0 docs, found {docs_found}")
                else:
                    print(f"{Fore.GREEN}✓ Correctly found no documents")
            
            # Validation 2: Category match
            if expected_category and relevant_docs:
                found_categories = [doc["category"] for doc in relevant_docs]
                if expected_category not in found_categories:
                    test_passed = False
                    failure_reasons.append(f"Expected category '{expected_category}', found {found_categories}")
                else:
                    print(f"{Fore.GREEN}✓ Category match: {expected_category}")
            
            # Validation 3: Similarity threshold
            if relevant_docs:
                top_similarity = relevant_docs[0]["similarity"]
                if top_similarity < expected_min_similarity:
                    test_passed = False
                    failure_reasons.append(f"Top similarity {top_similarity:.3f} below threshold {expected_min_similarity}")
                else:
                    print(f"{Fore.GREEN}✓ Top similarity: {top_similarity:.3f}")
            
            # Validation 4: Answer quality (basic check)
            if expected_category and not answer:
                test_passed = False
                failure_reasons.append("Empty answer generated")
            elif expected_category and answer:
                print(f"{Fore.GREEN}✓ Answer generated ({len(answer)} chars)")
            
            # Display relevant documents
            if relevant_docs:
                print(f"\n{Fore.CYAN}  📚 Retrieved Documents:")
                for i, doc in enumerate(relevant_docs, 1):
                    print(f"    {i}. Category: {doc['category']}, Similarity: {doc['similarity']:.3f}")
                    preview = doc['content_preview'][:100].replace('\n', ' ')
                    print(f"       Preview: {preview}...")
            
            # Display answer preview
            if answer:
                answer_preview = answer[:150].replace('\n', ' ')
                print(f"\n{Fore.CYAN}  💬 Answer: {answer_preview}...")
            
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
                "docs_found": docs_found,
                "top_similarity": relevant_docs[0]["similarity"] if relevant_docs else 0.0,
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
    
    low_similarity_tests = [r for r in results if r.get("top_similarity", 1.0) < 0.45]
    if low_similarity_tests:
        print(f"{Fore.YELLOW}   • Consider improving embeddings or document chunking:")
        for r in low_similarity_tests:
            print(f"     - '{r['query']}' (similarity: {r['top_similarity']:.3f})")
    
    slow_tests = [r for r in results if r.get("execution_time", 0) > 2.0]
    if slow_tests:
        print(f"{Fore.YELLOW}   • Optimize performance for slow queries:")
        for r in slow_tests:
            print(f"     - '{r['query']}' ({r['execution_time']:.2f}s)")
    
    missing_content = [r for r in results if not r["passed"] and "Missing policy" in r.get("test", "")]
    if missing_content:
        print(f"{Fore.YELLOW}   • Add missing policy documents:")
        for r in missing_content:
            print(f"     - {r['query']}")
    
    if success_rate == 100:
        print(f"\n{Fore.GREEN}🎉 All tests passed! Document Agent is working perfectly!")
    elif success_rate >= 80:
        print(f"\n{Fore.YELLOW}⚠️  Most tests passed, but some improvements needed.")
    else:
        print(f"\n{Fore.RED}⚠️  Significant issues detected. Review failed tests.")
    
    print(f"\n{Fore.CYAN}{'='*70}\n")


if __name__ == "__main__":
    asyncio.run(test_document_agent())
