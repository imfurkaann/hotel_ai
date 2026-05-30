"""
Test streaming API endpoint of Hotel AI Assistant.
"""
import requests
import json
import time
import sys

# Reconfigure stdout to use UTF-8 to prevent cp1252 encoding errors on Windows
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

BASE_URL = "http://127.0.0.1:8000"

def test_stream_chat(message):
    print(f"\n[CHAT] Sending streaming request: '{message}'")
    start_time = time.time()
    
    response = requests.post(
        f"{BASE_URL}/api/chat/stream",
        json={"message": message},
        stream=True
    )
    
    print(f"Status: {response.status_code}")
    if response.status_code != 200:
        print(f"[-] Error: {response.text}")
        return
        
    print("\n[+] Stream response:")
    first_token_time = None
    
    for line in response.iter_lines():
        if line:
            decoded_line = line.decode('utf-8')
            try:
                data = json.loads(decoded_line)
                data_type = data.get("type")
                
                if data_type == "metadata":
                    print(f"\n[Metadata] Session ID: {data.get('session_id')}, Intent: {data.get('intent')}, Language: {data.get('language')}")
                elif data_type == "token":
                    if first_token_time is None:
                        first_token_time = time.time()
                        print(f"[First Token Latency: {int((first_token_time - start_time) * 1000)}ms] ", end="", flush=True)
                    print(data.get("content"), end="", flush=True)
                elif data_type == "final":
                    print("\n")
                    print(f"[Final] Message ID: {data.get('message_id')}")
                    print(f"[Final] Tokens Used: {data.get('tokens_used')}")
                    print(f"[Final] Cost USD: ${data.get('cost_usd')}")
                    print(f"[Final] Latency: {data.get('latency_ms')}ms")
                    print(f"[Final] Suggestions: {data.get('suggestions')}")
                elif data_type == "error":
                    print(f"\n[Error] {data.get('content')}")
            except Exception as e:
                print(f"\nFailed to parse line. Error: {e}")

    total_latency = int((time.time() - start_time) * 1000)
    print(f"\nTotal client-side elapsed time: {total_latency}ms")

if __name__ == "__main__":
    # Test 1: Fast path greeting
    test_stream_chat("Merhaba")
    
    # Test 2: Standard question
    test_stream_chat("Check-in saati nedir?")
    
    # Test 3: Standard question again (to verify cache hit streaming)
    test_stream_chat("Check-in saati nedir?")
    
    # Test 4: Database query (which executes agent before streaming)
    test_stream_chat("Beach bar'da hangi içecekler var?")
