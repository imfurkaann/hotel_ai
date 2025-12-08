"""
Simple Vision Agent Test - Minimal test
"""
import requests
import json

API_BASE = "http://localhost:8000/api"

print("\n" + "="*70)
print("🧪 SIMPLE VISION AGENT TEST")
print("="*70)

# Test 1: Normal message (no image)
print("\n1️⃣ Test without image:")
try:
    response = requests.post(
        f"{API_BASE}/chat/",
        json={
            "message": "Merhaba",
            "has_image": False,
        },
        timeout=10
    )
    print(f"   Status: {response.status_code}")
    if response.status_code == 200:
        data = response.json()
        print(f"   Response: {data['content'][:100]}...")
        print(f"   Tokens: {data['tokens_used']}, Cost: ${data['cost_usd']:.6f}")
    else:
        print(f"   Error: {response.text}")
except Exception as e:
    print(f"   ❌ Error: {e}")

# Test 2: Message with image URL
print("\n2️⃣ Test with image URL:")
try:
    response = requests.post(
        f"{API_BASE}/chat/",
        json={
            "message": "Bu yemek kaç kalori?",
            "image_url": "https://images.unsplash.com/photo-1513104890138-7c749659a591?w=400",
            "has_image": True,
        },
        timeout=30
    )
    print(f"   Status: {response.status_code}")
    if response.status_code == 200:
        data = response.json()
        print(f"   Response preview: {data['content'][:200]}...")
        print(f"   Tokens: {data['tokens_used']}, Cost: ${data['cost_usd']:.6f}, Time: {data['latency_ms']}ms")
        if data.get('router_info'):
            print(f"   Intent: {data['router_info'].get('intent')}")
            print(f"   Route: {data['router_info'].get('route_to')}")
    else:
        print(f"   Error: {response.text}")
except Exception as e:
    print(f"   ❌ Error: {e}")

print("\n" + "="*70 + "\n")
