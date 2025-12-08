"""
Test Vision Agent - Resim analizi ve kalori tespiti testi
"""
import asyncio
import requests
import base64
from pathlib import Path

# Test için örnek yemek resimleri URL'leri
TEST_IMAGES = {
    "pizza": "https://images.unsplash.com/photo-1513104890138-7c749659a591?w=800",
    "burger": "https://images.unsplash.com/photo-1568901346375-23c9450c58cd?w=800",
    "salad": "https://images.unsplash.com/photo-1512621776951-a57141f2eefd?w=800",
}

API_BASE = "http://localhost:8000/api"


def download_and_encode_image(url: str) -> str:
    """Download image and convert to base64."""
    print(f"  📥 Downloading image from: {url[:50]}...")
    response = requests.get(url, timeout=10)
    response.raise_for_status()
    
    # Convert to base64
    image_data = base64.b64encode(response.content).decode('utf-8')
    base64_string = f"data:image/jpeg;base64,{image_data}"
    
    print(f"  ✅ Image downloaded and encoded ({len(base64_string)} chars)")
    return base64_string


def test_vision_with_image(image_name: str, image_url: str, message: str):
    """Test vision agent with a specific image."""
    print(f"\n{'='*70}")
    print(f"🧪 TEST: {image_name.upper()}")
    print(f"{'='*70}")
    print(f"📝 Message: {message}")
    
    try:
        # Download and encode image
        image_base64 = download_and_encode_image(image_url)
        
        # Send to API
        print(f"\n  🚀 Sending request to API...")
        payload = {
            "message": message,
            "image_base64": image_base64,
            "has_image": True,
            "metadata": {}
        }
        
        response = requests.post(
            f"{API_BASE}/chat/",
            json=payload,
            timeout=60
        )
        
        if response.status_code == 200:
            data = response.json()
            
            print(f"\n  ✅ SUCCESS!")
            print(f"\n  📊 METRICS:")
            print(f"     Tokens: {data['tokens_used']}")
            print(f"     Cost: ${data['cost_usd']:.6f}")
            print(f"     Latency: {data['latency_ms']}ms")
            
            print(f"\n  🤖 RESPONSE:")
            print(f"  {'-'*66}")
            # Format response with proper indentation
            for line in data['content'].split('\n'):
                print(f"  {line}")
            print(f"  {'-'*66}")
            
            # Debug info
            if data.get('router_info'):
                print(f"\n  🔍 ROUTER INFO:")
                print(f"     Intent: {data['router_info'].get('intent')}")
                print(f"     Route: {data['router_info'].get('route_to')}")
            
            if data.get('agent_responses'):
                print(f"\n  🤖 AGENTS USED:")
                for agent in data['agent_responses']:
                    print(f"     - {agent.get('agent', 'Unknown')}")
            
            return True
            
        else:
            print(f"\n  ❌ FAILED!")
            print(f"  Status: {response.status_code}")
            print(f"  Error: {response.text}")
            return False
            
    except Exception as e:
        print(f"\n  ❌ ERROR: {str(e)}")
        import traceback
        traceback.print_exc()
        return False


def test_vision_without_image():
    """Test what happens when has_image=True but no image provided."""
    print(f"\n{'='*70}")
    print(f"🧪 TEST: NO IMAGE PROVIDED (Edge Case)")
    print(f"{'='*70}")
    
    try:
        payload = {
            "message": "Bu yemek kaç kalori?",
            "has_image": False,  # No image
            "metadata": {}
        }
        
        response = requests.post(
            f"{API_BASE}/chat/",
            json=payload,
            timeout=30
        )
        
        if response.status_code == 200:
            data = response.json()
            print(f"\n  ✅ Response received")
            print(f"  📝 Content: {data['content'][:200]}...")
            return True
        else:
            print(f"\n  ❌ FAILED: {response.status_code}")
            return False
            
    except Exception as e:
        print(f"\n  ❌ ERROR: {str(e)}")
        return False


def main():
    """Run all vision agent tests."""
    print("\n" + "="*70)
    print("🎯 VISION AGENT TEST SUITE")
    print("="*70)
    print("Testing GPT-4 Vision integration for food calorie analysis")
    print()
    
    results = []
    
    # Test 1: Pizza
    results.append(
        test_vision_with_image(
            "Pizza",
            TEST_IMAGES["pizza"],
            "Bu yemek kaç kalori? Detaylı analiz yapar mısın?"
        )
    )
    
    # Test 2: Burger
    results.append(
        test_vision_with_image(
            "Burger",
            TEST_IMAGES["burger"],
            "Kalori ve besin değerlerini öğrenebilir miyim?"
        )
    )
    
    # Test 3: Salad
    results.append(
        test_vision_with_image(
            "Salad",
            TEST_IMAGES["salad"],
            "Bu salata kaç kalori?"
        )
    )
    
    # Test 4: No image (edge case)
    results.append(test_vision_without_image())
    
    # Summary
    print(f"\n{'='*70}")
    print(f"📊 TEST SUMMARY")
    print(f"{'='*70}")
    print(f"Total Tests: {len(results)}")
    print(f"Passed: {sum(results)} ✅")
    print(f"Failed: {len(results) - sum(results)} ❌")
    print(f"Success Rate: {sum(results)/len(results)*100:.1f}%")
    print(f"{'='*70}\n")


if __name__ == "__main__":
    main()
