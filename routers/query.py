from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from sqlalchemy import text
from agents.orchestrator import run_agent, get_thread_history
from routers.auth import get_current_user, User
from services.db_service import engine, get_db, Conversation
from sqlalchemy.orm import Session
from sqlalchemy import text

router = APIRouter(prefix="/api/query", tags=["Query"])


class QueryRequest(BaseModel):
    query: str
    thread_id: str = "default"


@router.post("")
async def query(req: QueryRequest, current_user: User = Depends(get_current_user)):
    """Run agentic query with user isolation."""
    if not req.query.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty.")
    try:
        result = await run_agent(
            query=req.query, 
            user_id=current_user.id,
            thread_id=req.thread_id
        )
        return result
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/threads")
async def get_threads(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Get unique conversation metadata for the current user."""
    try:
        chats = db.query(Conversation).filter(
            Conversation.user_id == current_user.id
        ).order_by(Conversation.updated_at.desc()).all()
        
        return {
            "threads": [
                {
                    "thread_id": c.thread_id,
                    "title": c.title,
                    "updated_at": c.updated_at.isoformat()
                } for c in chats
            ]
        }
    except Exception as e:
        print(f"[ERROR] Failed to fetch threads: {e}")
        return {"threads": []}


@router.get("/threads/{thread_id}")
async def get_history(thread_id: str, current_user: User = Depends(get_current_user)):
    """Retrieve message history for a specific thread."""
    history = await get_thread_history(current_user.id, thread_id)
    return {"history": history}


@router.delete("/threads/{thread_id}")
async def delete_thread(thread_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Hard delete a thread and its reasoning memory."""
    try:
        # 1. Delete from Registry
        conv = db.query(Conversation).filter(
            Conversation.user_id == current_user.id,
            Conversation.thread_id == thread_id
        ).first()
        if not conv:
            raise HTTPException(status_code=404, detail="Thread not found")
        
        db.delete(conv)
        db.commit()

        # 2. Delete from Checkpointer (SQL)
        prefix = f"user_{current_user.id}_{thread_id}"
        with engine.connect() as conn:
            # We delete from all LangGraph internal tables for this thread
            for table in ["checkpoints", "checkpoint_blobs", "checkpoint_writes"]:
                try:
                    conn.execute(
                        text(f"DELETE FROM {table} WHERE thread_id = :tid"),
                        {"tid": prefix}
                    )
                except Exception:
                    pass
            conn.commit()

        return {"status": "success", "message": f"Thread {thread_id} deleted."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
