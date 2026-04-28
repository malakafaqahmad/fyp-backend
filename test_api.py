import httpx
import json

def test_query():
    url = "http://127.0.0.1:8000/api/query"
    payload = {"query": "test"}
    print(f"Sending POST to {url} with {payload}...")
    try:
        response = httpx.post(url, json=payload, timeout=300.0)
        print(f"Status: {response.status_code}")
        print(f"Response: {response.text}")
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    test_query()
