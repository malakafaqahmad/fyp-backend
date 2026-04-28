from fastapi import APIRouter, UploadFile, File, HTTPException, Depends
from services.ingestion_service import ingest_file, ingest_text
from routers.auth import get_current_user, User
from pydantic import BaseModel
from typing import Optional

router = APIRouter(prefix="/api/ingest", tags=["Ingest"])


class TextIngestRequest(BaseModel):
    text: str
    source_name: str
    source_type: str


@router.post("/file")
async def upload_file(
    file: UploadFile = File(...), 
    current_user: User = Depends(get_current_user)
):
    """Securely upload and ingest a file for the current user."""
    try:
        content = await file.read()
        result = await ingest_file(
            file_bytes=content, 
            filename=file.filename,
            user_id=current_user.id
        )
        return {"status": "success", "data": result}
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/text")
async def upload_text(
    req: TextIngestRequest, 
    current_user: User = Depends(get_current_user)
):
    """Securely ingest raw text for the current user."""
    try:
        result = await ingest_text(
            text=req.text, 
            source_name=req.source_name, 
            source_type=req.source_type,
            user_id=current_user.id
        )
        return {"status": "success", "data": result}
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/reset")
async def reset_database(current_user: User = Depends(get_current_user)):
    """Clear ALL documents from the knowledge base (Admin only - currently anyone authenticated)."""
    from services.chroma_service import clear_db
    try:
        # In a real app, check if current_user.is_admin
        clear_db()
        return {"status": "success", "message": "Knowledge base reset successfully."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
