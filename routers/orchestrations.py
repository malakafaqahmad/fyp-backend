from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List, Dict, Any, Optional
import json
import os
import uuid
import asyncio
from datetime import datetime

router = APIRouter(prefix="/api/orchestrations", tags=["Orchestrations"])

DATA_DIR = "data"
FLOW_FILE = os.path.join(DATA_DIR, "orchestrations.json")

def ensure_data_dir():
    if not os.path.exists(DATA_DIR):
        os.makedirs(DATA_DIR)
    if not os.path.exists(FLOW_FILE):
        with open(FLOW_FILE, "w") as f:
            json.dump([], f)

def load_flows():
    ensure_data_dir()
    with open(FLOW_FILE, "r") as f:
        return json.load(f)

def save_flows(flows):
    ensure_data_dir()
    with open(FLOW_FILE, "w") as f:
        json.dump(flows, f, indent=2)

class Step(BaseModel):
    agent_id: str
    instruction: str

class Orchestration(BaseModel):
    id: Optional[str] = None
    name: str
    steps: List[Step]
    schedule_time: Optional[str] = None # ISO format
    status: str = "active"

@router.get("/")
async def get_orchestrations():
    return load_flows()

@router.post("/")
async def create_orchestration(flow: Orchestration):
    flows = load_flows()
    flow.id = str(uuid.uuid4())
    flows.append(flow.dict())
    save_flows(flows)
    
    if flow.schedule_time:
        # Simple background task for scheduling (mock)
        # In production, use APScheduler or Celery
        asyncio.create_task(schedule_flow(flow))
        
    return flow

async def schedule_flow(flow: Orchestration):
    """Wait until schedule_time and run."""
    # Convert ISO to datetime
    try:
        target = datetime.fromisoformat(flow.schedule_time)
        now = datetime.now()
        delay = (target - now).total_seconds()
        if delay > 0:
            print(f"Flow {flow.name} scheduled in {delay} seconds.")
            await asyncio.sleep(delay)
            print(f"EXECUTING FLOW: {flow.name} with {len(flow.steps)} steps.")
            # Here we would call the orchestrator node-by-node
    except Exception as e:
        print(f"Scheduling failed: {e}")

@router.delete("/{flow_id}")
async def delete_orchestration(flow_id: str):
    flows = load_flows()
    new_flows = [f for f in flows if f['id'] != flow_id]
    save_flows(new_flows)
    return {"status": "deleted"}
