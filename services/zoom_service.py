import base64
import httpx
from datetime import datetime, timedelta
from typing import List, Dict, Optional
from config import settings

async def _get_access_token() -> str:
    """Gets Zoom OAuth access token using Server-to-Server OAuth credentials."""
    if not all([settings.ZOOM_ACCOUNT_ID, settings.ZOOM_CLIENT_ID, settings.ZOOM_CLIENT_SECRET]):
        raise ValueError("Zoom credentials not fully configured")
    
    url = f"https://zoom.us/oauth/token?grant_type=account_credentials&account_id={settings.ZOOM_ACCOUNT_ID}"
    auth_str = f"{settings.ZOOM_CLIENT_ID}:{settings.ZOOM_CLIENT_SECRET}"
    encoded_auth = base64.b64encode(auth_str.encode()).decode()
    
    headers = {
        "Authorization": f"Basic {encoded_auth}",
        "Content-Type": "application/x-www-form-urlencoded"
    }
    
    async with httpx.AsyncClient() as client:
        response = await client.post(url, headers=headers)
        if response.status_code != 200:
            raise Exception(f"Failed to get Zoom access token: {response.text}")
        return response.json()["access_token"]

async def fetch_meetings(limit: int = 3) -> List[Dict]:
    """
    Fetches recent meetings and their cloud recording transcripts from Zoom.
    """
    token = await _get_access_token()
    headers = {"Authorization": f"Bearer {token}"}
    
    meetings_data = []
    
    async with httpx.AsyncClient() as client:
        # 1. Fetch meetings for the user "me"
        # Since we want recordings, we look for recordings of recent meetings
        # We'll look at the last 7 days of recordings
        from_date = (datetime.utcnow() - timedelta(days=7)).strftime("%Y-%m-%d")
        recordings_url = f"https://api.zoom.us/v2/users/me/recordings?from={from_date}"
        
        response = await client.get(recordings_url, headers=headers)
        if response.status_code != 200:
            raise Exception(f"Failed to fetch Zoom recordings: {response.text}")
            
        recordings = response.json().get("meetings", [])
        
        for rec in recordings[:limit]:
            meeting_id = rec["id"]
            topic = rec["topic"]
            start_time = rec["start_time"]
            duration = rec["duration"]
            
            # 2. Find the transcript file in the recording files
            transcript_text = "No transcript available for this meeting."
            for file in rec.get("recording_files", []):
                if file.get("file_type") == "TRANSCRIPT" or "transcript" in file.get("file_extension", "").lower():
                    download_url = f"{file['download_url']}?access_token={token}"
                    content_resp = await client.get(download_url)
                    if content_resp.status_code == 200:
                        transcript_text = content_resp.text
                        break
            
            meetings_data.append({
                "id": str(meeting_id),
                "topic": topic,
                "start_time": start_time,
                "duration": duration,
                "transcript": transcript_text
            })
            
    return meetings_data

def format_meeting_for_ingestion(meeting: dict) -> str:
    """Formats a meeting transcript into a searchable text block."""
    return f"""
SOURCE: ZOOM
TOPIC: {meeting['topic']}
DATE: {meeting['start_time']}
DURATION: {meeting['duration']} minutes
TRANSCRIPT:
{meeting['transcript']}
    """.strip()
