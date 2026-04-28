import asyncio
import base64
import httpx
from datetime import datetime, timedelta

# Mocking settings for standalone test
class MockSettings:
    # Variation 1: kNot0Q4lShSGcZ0fD33B8g (failed)
    # Variation 2: kNot0Q4IShSGcZ0fD33B8g (Testing)
    ZOOM_ACCOUNT_ID = "kNot0Q4IShSGcZ0fD33B8g"
    ZOOM_CLIENT_ID = "30h5NE50Qd9292Z0osDkQ"
    ZOOM_CLIENT_SECRET = "5eBNqMLov9dYvqHkh5QCPaUAzxnNPNjh"
    ZOOM_SECRET_TOKEN = "ndJQSmyVTfyYTGAjcmy-fg"

settings = MockSettings()

async def _get_access_token() -> str:
    url = f"https://zoom.us/oauth/token?grant_type=account_credentials&account_id={settings.ZOOM_ACCOUNT_ID}"
    auth_str = f"{settings.ZOOM_CLIENT_ID}:{settings.ZOOM_CLIENT_SECRET}"
    encoded_auth = base64.b64encode(auth_str.encode()).decode()
    
    headers = {
        "Authorization": f"Basic {encoded_auth}",
        "Content-Type": "application/x-www-form-urlencoded"
    }
    
    print(f"Requesting token from {url}...")
    async with httpx.AsyncClient() as client:
        response = await client.post(url, headers=headers)
        print(f"Token Response Status: {response.status_code}")
        if response.status_code != 200:
            print(f"Token Error: {response.text}")
            return None
        return response.json()["access_token"]

async def fetch_meetings(limit: int = 3):
    token = await _get_access_token()
    if not token:
        return
    
    headers = {"Authorization": f"Bearer {token}"}
    
    async with httpx.AsyncClient() as client:
        from_date = (datetime.utcnow() - timedelta(days=7)).strftime("%Y-%m-%d")
        recordings_url = f"https://api.zoom.us/v2/users/me/recordings?from={from_date}"
        
        print(f"Fetching recordings from {recordings_url}...")
        response = await client.get(recordings_url, headers=headers)
        print(f"Recordings Status: {response.status_code}")
        if response.status_code != 200:
            print(f"Recordings Error: {response.text}")
            return
            
        recordings = response.json().get("meetings", [])
        print(f"Found {len(recordings)} meetings with recordings.")
        
        for rec in recordings[:limit]:
            print(f"Meeting: {rec['topic']} (ID: {rec['id']})")
            for file in rec.get("recording_files", []):
                print(f"  File: {file.get('file_type')} / {file.get('file_extension')}")

async def main():
    await fetch_meetings()

if __name__ == "__main__":
    asyncio.run(main())
