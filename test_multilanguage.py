"""
Multi-Language Support Test
Tests language detection and response generation in 4 languages.
"""
import sys, asyncio
sys.stdout.reconfigure(encoding='utf-8')
from backend.services.openai_service import OpenAIManager
from backend.services.language_detector import LanguageDetector
from backend.agents.grm_agent import GuestRelationshipManagerAgent
from colorama import init, Fore, Style

init(autoreset=True)


async def test_multilanguage():
    """Test language detection and response generation."""
    
    print(f"\n{Fore.CYAN}{'='*70}")
    print(f"{Fore.CYAN}🌍 MULTI-LANGUAGE SUPPORT TEST")
    print(f"{Fore.CYAN}{'='*70}\n")
    
    # Initialize services
    openai_manager = OpenAIManager()
    lang_detector = LanguageDetector(openai_manager)
    grm = GuestRelationshipManagerAgent()
    
    # Test messages in 4 languages
    test_messages = {
        "tr": {
            "message": "Restoranlarınız var mı?",
            "expected_lang": "tr",
            "description": "Turkish - Restaurant inquiry"
        },
        "en": {
            "message": "Do you have restaurants?",
            "expected_lang": "en",
            "description": "English - Restaurant inquiry"
        },
        "de": {
            "message": "Haben Sie Restaurants?",
            "expected_lang": "de",
            "description": "German - Restaurant inquiry"
        },
        "ru": {
            "message": "У вас есть рестораны?",
            "expected_lang": "ru",
            "description": "Russian - Restaurant inquiry"
        },
        "fr": {
            "message": "Avez-vous des restaurants?",
            "expected_lang": "fr",
            "description": "French - Restaurant inquiry"
        },
        "es": {
            "message": "¿Tiene restaurantes?",
            "expected_lang": "es",
            "description": "Spanish - Restaurant inquiry"
        }
    }
    
    results = []
    
    for lang_code, test in test_messages.items():
        message = test["message"]
        expected_lang = test["expected_lang"]
        description = test["description"]
        
        print(f"{Fore.YELLOW}Testing: {description}")
        print(f"{Fore.WHITE}Message: '{message}'")
        
        try:
            # Step 1: Detect language
            detected_lang = await lang_detector.detect_language(message)
            
            # Check if detection is correct
            lang_match = detected_lang == expected_lang
            
            if lang_match:
                print(f"{Fore.GREEN}✓ Language detected: {detected_lang}")
            else:
                print(f"{Fore.RED}✗ Language mismatch: expected {expected_lang}, got {detected_lang}")
            
            # Step 2: Generate response in detected language
            grm_result = await grm.run({
                "user_message": message,
                "intent": "restaurant_query",
                "context": [],
                "agent_responses": {
                    "database": {
                        "data_summary": "12 restoran bulundu. Ana Restoran (Buffet): 07:00-22:00, Bella Italia (Italian): 18:30-23:00"
                    }
                },
                "language": detected_lang
            })
            
            # GRM run() returns {"success": True, "result": {"response": ...}}
            if not grm_result.get("success"):
                raise Exception(f"GRM failed: {grm_result.get('error', 'Unknown error')}")
            
            response = grm_result["result"]["response"]
            
            # Check if response is in correct language (basic check)
            response_lang_indicators = {
                "tr": ["restoran", "var", "mevcut", "bulundu"],
                "en": ["restaurant", "have", "available", "found"],
                "de": ["restaurant", "haben", "verfügbar", "gefunden"],
                "ru": ["ресторан", "есть", "доступен", "найден"],
                "fr": ["restaurant", "avez", "disponible", "trouvé"],
                "es": ["restaurante", "tiene", "disponible", "encontrado"]
            }
            
            indicators = response_lang_indicators[detected_lang]
            response_matches = any(ind in response.lower() for ind in indicators)
            
            if response_matches:
                print(f"{Fore.GREEN}✓ Response in correct language")
                print(f"{Fore.CYAN}  Response preview: {response[:100]}...")
            else:
                print(f"{Fore.YELLOW}⚠ Response language unclear")
                print(f"{Fore.CYAN}  Response preview: {response[:100]}...")
            
            results.append({
                "lang": lang_code,
                "detection_correct": lang_match,
                "response_correct": response_matches
            })
            
            print()
            
        except Exception as e:
            print(f"{Fore.RED}✗ Error: {str(e)}")
            results.append({
                "lang": lang_code,
                "detection_correct": False,
                "response_correct": False
            })
            print()
    
    # Summary
    print(f"{Fore.CYAN}{'='*70}")
    print(f"{Fore.CYAN}📊 TEST SUMMARY")
    print(f"{Fore.CYAN}{'='*70}\n")
    
    total_tests = len(results)
    detection_success = sum(1 for r in results if r["detection_correct"])
    response_success = sum(1 for r in results if r["response_correct"])
    
    print(f"{Fore.YELLOW}Total Languages Tested: {total_tests}")
    print(f"{Fore.GREEN}Language Detection Success: {detection_success}/{total_tests} ({detection_success/total_tests*100:.0f}%)")
    print(f"{Fore.GREEN}Response Generation Success: {response_success}/{total_tests} ({response_success/total_tests*100:.0f}%)")
    
    if detection_success == total_tests and response_success == total_tests:
        print(f"\n{Fore.GREEN}✅ All tests passed! Multi-language support is working correctly.")
    else:
        print(f"\n{Fore.YELLOW}⚠️  Some tests failed. Review the results above.")
    
    print(f"\n{Fore.CYAN}{'='*70}\n")


if __name__ == "__main__":
    asyncio.run(test_multilanguage())
