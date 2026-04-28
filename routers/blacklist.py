from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from services.blacklist_service import load_blacklist, add_entry, delete_entry

router = APIRouter(prefix="/api/blacklist", tags=["Blacklist"])


class BlacklistEntryCreate(BaseModel):
    term: str
    description: str = ""


@router.get("")
def get_blacklist():
    return {"entries": load_blacklist()}


@router.post("")
def create_entry(body: BlacklistEntryCreate):
    if not body.term.strip():
        raise HTTPException(status_code=400, detail="Term cannot be empty.")
    entry = add_entry(body.term.strip(), body.description)
    return {"status": "added", "entry": entry}


@router.delete("/{entry_id}")
def remove_entry(entry_id: str):
    deleted = delete_entry(entry_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Entry not found.")
    return {"status": "deleted", "id": entry_id}
