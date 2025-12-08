"""
Full Vision Agent Test - Detailed analysis
"""
import requests
import json
import time

API_BASE = "http://localhost:8000/api"

def test_vision_query(message, image_url, test_name):
    """Test a vision query with detailed output."""
    print(f"\n{'='*70}")
    print(f"🧪 TEST: {test_name}")
    print(f"{'='*70}")
    print(f"📝 Message: {message}")
    print(f"🖼️  Image: {image_url[:50]}...")
    
    start = time.time()
    
    try:
        response = requests.post(
            f"{API_BASE}/chat/",
            json={
                "message": message,
                "image_url": image_url,
                "has_image": True,
            },
            timeout=45
        )
        
        elapsed = time.time() - start
        
        if response.status_code == 200:
            data = response.json()
            
            print(f"\n✅ SUCCESS (took {elapsed:.1f}s)")
            print(f"\n📊 METRICS:")
            print(f"   • Tokens: {data['tokens_used']}")
            print(f"   • Cost: ${data['cost_usd']:.6f}")
            print(f"   • Latency: {data['latency_ms']}ms")
            
            if data.get('router_info'):
                print(f"\n🔍 ROUTING:")
                print(f"   • Intent: {data['router_info'].get('intent')}")
                print(f"   • Route: {data['router_info'].get('route_to')}")
                print(f"   • Confidence: {data['router_info'].get('confidence', 'N/A')}")
            
            print(f"\n🤖 RESPONSE:")
            print(f"{'-'*70}")
            # Print response with proper formatting
            for line in data['content'].split('\n'):
                if line.strip():
                    print(f"   {line}")
            print(f"{'-'*70}")
            
            return {
                'success': True,
                'tokens': data['tokens_used'],
                'cost': data['cost_usd'],
                'latency': data['latency_ms'],
                'time': elapsed
            }
        else:
            print(f"\n❌ FAILED: Status {response.status_code}")
            print(f"   Error: {response.text[:200]}")
            return {'success': False}
            
    except Exception as e:
        print(f"\n❌ ERROR: {e}")
        return {'success': False}


def main():
    """Run vision agent tests."""
    print("\n" + "="*70)
    print("🎯 VISION AGENT - DETAILED TEST SUITE")
    print("="*70)
    print("Testing GPT-4 Vision for food calorie analysis\n")
    
    tests = [
        {
            'name': 'Pizza Analysis',
            'message': 'Bu yemek kaç kalori? Detaylı analiz yapar mısın?',
            'image': 'https://images.unsplash.com/photo-1513104890138-7c749659a591?w=400'
        },
        {
            'name': 'Burger Calories',
            'message': 'Kaç kalori var bu hamburgerde?',
            'image': 'https://images.unsplash.com/photo-1568901346375-23c9450c58cd?w=400'
        },
        {
            'name': 'Healthy Salad',
            'message': 'Bu salatanın besin değerleri neler?',
            'image': 'https://images.unsplash.com/photo-1512621776951-a57141f2eefd?w=400'
        },
        {
            'name': 'Breakfast Plate',
            'message': 'Kahvaltı tabağımın kalorisi ne kadar?',
            'image': 'https://images.unsplash.com/photo-1533089860892-a7c6f0a88666?w=400'
        }
    ]
    
    results = []
    total_tokens = 0
    total_cost = 0
    total_time = 0
    
    for test in tests:
        result = test_vision_query(
            test['message'],
            test['image'],
            test['name']
        )
        results.append(result)
        
        if result['success']:
            total_tokens += result['tokens']
            total_cost += result['cost']
            total_time += result['time']
        
        time.sleep(1)  # Small delay between tests
    
    # Summary
    successful = sum(1 for r in results if r['success'])
    
    print(f"\n{'='*70}")
    print(f"📊 TEST SUMMARY")
    print(f"{'='*70}")
    print(f"Total Tests: {len(results)}")
    print(f"✅ Passed: {successful}")
    print(f"❌ Failed: {len(results) - successful}")
    print(f"Success Rate: {successful/len(results)*100:.0f}%")
    
    if successful > 0:
        print(f"\n💰 COST ANALYSIS:")
        print(f"   • Total Tokens: {total_tokens:,}")
        print(f"   • Total Cost: ${total_cost:.6f}")
        print(f"   • Avg Cost/Query: ${total_cost/successful:.6f}")
        print(f"   • Total Time: {total_time:.1f}s")
        print(f"   • Avg Time/Query: {total_time/successful:.1f}s")
    
    print(f"{'='*70}\n")


if __name__ == "__main__":
    main()
