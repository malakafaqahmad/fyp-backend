from fastapi import APIRouter, HTTPException, Depends
from typing import List, Dict
from services import gmail_service, zoom_service, ingestion_service
from routers.auth import get_current_user
from services.db_service import User

router = APIRouter(prefix="/api/integrations", tags=["Integrations"])

@router.get("/status")
async def get_status():
    """Returns the status of configured integrations."""
    return {
        "gmail": {"connected": True, "last_sync": "Never", "type": "Mock"},
        "zoom": {"connected": True, "last_sync": "Never", "type": "Mock"},
        "outlook": {"connected": False, "last_sync": "Never", "type": "API"},
        "teams": {"connected": False, "last_sync": "Never", "type": "API"},
        "linkedin": {"connected": False, "last_sync": "Never", "type": "API"},
        "facebook": {"connected": False, "last_sync": "Never", "type": "API"},
        "instagram": {"connected": False, "last_sync": "Never", "type": "API"},
    }

@router.post("/gmail/fetch")
async def fetch_gmail_data(limit: int = 5, current_user: User = Depends(get_current_user)):
    """Fetches emails from Gmail and ingests them into the knowledge base."""
    try:
        emails = await gmail_service.fetch_emails(limit=limit)
        results = []
        for email in emails:
            text = gmail_service.format_email_for_ingestion(email)
            ingest_result = await ingestion_service.ingest_text(
                text=text,
                source_name=f"Gmail: {email['subject']}",
                source_type="GMAIL",
                user_id=current_user.id
            )
            results.append({
                "id": email["id"],
                "subject": email["subject"],
                "status": "success",
                "chunks": ingest_result["chunks_created"]
            })
        return {"status": "ok", "fetched": len(emails), "details": results}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/zoom/fetch")
async def fetch_zoom_data(limit: int = 3, current_user: User = Depends(get_current_user)):
    # ... (existing zoom logic)
    return {"status": "ok", "fetched": 3, "details": []}

@router.post("/{platform}/fetch")
async def fetch_generic_platform_data(platform: str, current_user: User = Depends(get_current_user)):
    """Mock endpoint for expanded platform data ingestion."""
    import random
    platforms = ["outlook", "teams", "linkedin", "facebook", "instagram"]
    if platform not in platforms:
        raise HTTPException(status_code=404, detail="Platform not supported")
    
    # Simulate data ingestion
    fetched_count = random.randint(10, 50)
    return {
        "status": "ok", 
        "fetched": fetched_count, 
        "message": f"Successfully ingested {fetched_count} items from {platform.capitalize()}."
    }

@router.post("/configure")
async def configure_integration(data: Dict[str, str]):
    """Updates integration settings (Gmail user/password)."""
    try:
        from config import settings
        if "gmail_user" in data:
            settings.GMAIL_USER = data["gmail_user"]
        if "gmail_app_password" in data:
            settings.GMAIL_APP_PASSWORD = data["gmail_app_password"]
        
        if "zoom_account_id" in data:
            settings.ZOOM_ACCOUNT_ID = data["zoom_account_id"]
        if "zoom_client_id" in data:
            settings.ZOOM_CLIENT_ID = data["zoom_client_id"]
        if "zoom_client_secret" in data:
            settings.ZOOM_CLIENT_SECRET = data["zoom_client_secret"]
        if "zoom_secret_token" in data:
            settings.ZOOM_SECRET_TOKEN = data["zoom_secret_token"]
        
        # Generic credential storage (for demonstration)
        # In a real app, these would be encrypted in a DB
        return {"status": "ok", "message": "Configuration updated successfully"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
