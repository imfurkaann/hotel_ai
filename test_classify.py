import requests
import json
import sys
sys.stdout.reconfigure(encoding='utf-8')

BASE_URL = "http://127.0.0.1:8000"

def test_chat(message):
    print(f"\n💬 Query: '{message}'")
    response = requests.post(
        f"{BASE_URL}/api/chat/",
        json={"message": message}
    )
    print(f"Status: {response.status_code}")
    if response.status_code == 200:
        data = response.json()
        print(f"Content: {data['content']}")
        print(f"Tokens: {data.get('tokens_used')}")
        print(f"Cost: ${data.get('cost_usd')}")
        print(f"Latency: {data.get('latency_ms')}ms")
        
        # Print router info if available
        if 'router_info' in data:
            print(f"Router Info: {data['router_info']}")
        
        # Print agent responses if available
        if 'agent_responses' in data:
            for r in data['agent_responses']:
                print(f"Agent {r['agent']} Data Count: {len(r.get('data', []))}")
    else:
        print(f"Error: {response.text}")

if __name__ == '__main__':
    test_chat("çocuk kulübü hangi yaş aralığında çocukları kabul ediyor")
