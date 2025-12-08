"""
Test script for Hotel AI Assistant API
"""
import requests
import json

BASE_URL = "http://127.0.0.1:8000"

def test_health():
    """Test health endpoint"""
    print("\n🔍 Testing health endpoint...")
    response = requests.get(f"{BASE_URL}/health")
    print(f"Status: {response.status_code}")
    print(f"Response: {json.dumps(response.json(), indent=2)}")

def test_chat(message):
    """Test chat endpoint"""
    print(f"\n💬 Sending message: '{message}'")
    
    response = requests.post(
        f"{BASE_URL}/api/chat/",
        json={"message": message}
    )
    
    print(f"Status: {response.status_code}")
    if response.status_code == 200:
        data = response.json()
        print(f"\n✅ Response:")
        print(f"Session ID: {data['session_id']}")
        print(f"Content: {data['content']}")
        print(f"Tokens: {data['tokens_used']}")
        print(f"Cost: ${data['cost_usd']:.6f}")
        print(f"Latency: {data['latency_ms']}ms")
        return data['session_id']
    else:
        print(f"❌ Error: {response.text}")
        return None

def test_conversation():
    """Test full conversation"""
    print("\n" + "="*60)
    print("🏨 Hotel AI Assistant - Test Suite")
    print("="*60)
    
    # Test 1: Health check
    test_health()
    
    # Test 2: Simple greeting
    print("\n" + "-"*60)
    print("Test 1: Simple Greeting (should be zero-cost)")
    print("-"*60)
    session_id = test_chat("Merhaba")
    
    # Test 3: Hotel question
    if session_id:
        print("\n" + "-"*60)
        print("Test 2: Hotel Policy Question")
        print("-"*60)
        test_chat("Check-in saati nedir?")
    
    # Test 4: Reservation query
    print("\n" + "-"*60)
    print("Test 3: Reservation Query")
    print("-"*60)
    test_chat("15 Aralık için rezervasyonum var mı?")
    
    # Test 4: Restaurant/Bar query (Database Agent)
    print("\n" + "-"*60)
    print("Test 4: Restaurant Query (Database Agent)")
    print("-"*60)
    test_chat("Otelde hangi restoranlar var?")
    
    # Test 5: Bar/Beverage query (Database Agent)
    print("\n" + "-"*60)
    print("Test 5: Bar Query (Database Agent)")
    print("-"*60)
    test_chat("Beach bar'da hangi içecekler var?")
    
    # Test 6: Kids club query (Database Agent)
    print("\n" + "-"*60)
    print("Test 6: Kids Club Query (Database Agent)")
    print("-"*60)
    test_chat("Çocuk kulübünde hangi aktiviteler var?")
    
    # Test 7: Thank you (zero-cost)
    print("\n" + "-"*60)
    print("Test 7: Thank You (should be zero-cost)")
    print("-"*60)
    test_chat("Teşekkür ederim")
    
    print("\n" + "="*60)
    print("✅ Test completed!")
    print("="*60)

if __name__ == "__main__":
    test_conversation()
