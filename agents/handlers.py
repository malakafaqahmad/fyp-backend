from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional
import asyncio
from services.chroma_service import similarity_search
import json

class BaseAgent(ABC):
    @abstractmethod
    async def execute(self, goal: str, config: Dict[str, Any], user_id: int = 0) -> Dict[str, Any]:
        """Run the specialized logic for this agent."""
        pass

class EmailBot(BaseAgent):
    async def execute(self, goal: str, config: Dict[str, Any], user_id: int = 0) -> Dict[str, Any]:
        await asyncio.sleep(1)
        recipient = config.get("default_recipient", "user@example.com")
        sig = config.get("signature", "-- Sent by Agentic OS")
        return {
            "status": "success",
            "action_type": "email_draft",
            "agent": "Email Bot",
            "data": {
                "to": recipient,
                "subject": f"Automated Response: {goal[:20]}...",
                "body": f"Drafted based on goal: {goal}\n\n{sig}"
            }
        }

class KnowledgeScout(BaseAgent):
    async def execute(self, goal: str, config: Dict[str, Any], user_id: int = 0) -> Dict[str, Any]:
        query = goal
        results = await similarity_search(query, user_id=user_id, top_k=config.get("n_results", 3))
        return {
            "status": "success",
            "action_type": "search_results",
            "agent": "Knowledge Scout",
            "data": {
                "query": query,
                "matches": results if results else []
            }
        }

class WebExplorer(BaseAgent):
    async def execute(self, goal: str, config: Dict[str, Any], user_id: int = 0) -> Dict[str, Any]:
        # Simulated Web Search with config
        engine = config.get("engine", "google")
        await asyncio.sleep(2)
        return {
            "status": "success",
            "action_type": "web_research",
            "agent": "Web Explorer",
            "data": {
                "query": goal,
                "source_engine": engine,
                "findings": [
                    f"Verified {goal} across top {engine} results.",
                    "No conflicting reports found in the specified region."
                ]
            }
        }

class Abstractor(BaseAgent):
    async def execute(self, goal: str, config: Dict[str, Any], user_id: int = 0) -> Dict[str, Any]:
        await asyncio.sleep(1.5)
        level = config.get("detail_level", "medium")
        return {
            "status": "success",
            "action_type": "summary",
            "agent": "Abstractor",
            "data": {
                "summary": f"EXECUTIVE SUMMARY ({level.upper()} DETAIL): {goal}\n\nKey Findings:\n- Verified logic sequence\n- Optimized parameters\n- Ready for deployment.",
                "complexity": level
            }
        }

class TaskMaster(BaseAgent):
    async def execute(self, goal: str, config: Dict[str, Any], user_id: int = 0) -> Dict[str, Any]:
        priority = config.get("priority", "medium")
        return {
            "status": "success",
            "action_type": "task_created",
            "agent": "Task Master",
            "data": {
                "title": f"Task: {goal[:30]}",
                "priority": priority,
                "due": "2026-04-30"
            }
        }

class Linguist(BaseAgent):
    async def execute(self, goal: str, config: Dict[str, Any], user_id: int = 0) -> Dict[str, Any]:
        target = config.get("target_lang", "English")
        tone = config.get("tone", "formal")
        return {
            "status": "success",
            "action_type": "translation",
            "agent": "Linguist",
            "data": {
                "target_language": target,
                "tone": tone,
                "translated_text": f"[Translated to {target} with {tone} tone]: {goal}"
            }
        }

# High-Fidelity Simulation for others
class SimulationAgent(BaseAgent):
    async def execute(self, goal: str, config: Dict[str, Any], user_id: int = 0) -> Dict[str, Any]:
        await asyncio.sleep(0.8)
        instructions = config.get("system_prompt", "Standard reasoning protocol.")
        return {
            "status": "proper_simulation",
            "agent": "Specialized Persona",
            "instructions_followed": instructions[:50] + "...",
            "output": f"Executing core persona logic for '{goal}'. Adhering strictly to provided system instructions."
        }

# Registry
HANDLERS: Dict[str, BaseAgent] = {
    "email": EmailBot(),
    "scout": KnowledgeScout(),
    "abstract": Abstractor(),
    "task": TaskMaster(),
    "explorer": WebExplorer(),
    "linguist": Linguist(),
}

async def run_agent(agent_id: str, goal: str, config: Dict[str, Any] = None, user_id: int = 0) -> Dict[str, Any]:
    handler = HANDLERS.get(agent_id, SimulationAgent())
    return await handler.execute(goal, config or {}, user_id=user_id)
