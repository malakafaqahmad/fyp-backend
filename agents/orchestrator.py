"""
LangGraph Orchestrator Agent
Flow: security_check → query_planner → retrieval → self_correction → output_filter → action_classifier → ecosystem_executor
"""
from typing import TypedDict, Annotated, Optional, Dict, Any
import json
import re
from agents.handlers import run_agent, HANDLERS
from routers import agents # For loading configs

from langgraph.graph import StateGraph, END, add_messages
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg_pool import AsyncConnectionPool
from datetime import datetime

from langchain_core.messages import HumanMessage, AIMessage
from services.ollama_client import generate
from services.chroma_service import similarity_search
from services.blacklist_service import is_query_restricted, redact_text
from services.db_service import SessionLocal, UserDocument, Conversation
from config import settings


# ─────────────────────────────────────────────
# State Schema
# ─────────────────────────────────────────────
class AgentState(TypedDict):
    messages: Annotated[list, add_messages]
    query: str
    plan: list[str]
    context_chunks: list[dict]
    answer: str
    action_cards: list[dict]
    reasoning_steps: list[dict]
    execution_results: list[dict]
    blocked: bool
    blocked_reason: str
    retry_count: int
    route: str
    user_id: int  # Tenant ID


# ─────────────────────────────────────────────
# Node: Security Check
# ─────────────────────────────────────────────
async def security_check(state: AgentState) -> AgentState:
    print(f"[DEBUG] Node: security_check - input: {state['query']}")
    query = state["query"]
    is_restricted, found_terms = is_query_restricted(query)

    step = {
        "node": "Security Check",
        "icon": "shield",
        "details": f"Query scanned for {len(found_terms)} restricted term(s).",
    }

    if is_restricted:
        step["status"] = "blocked"
        step["details"] = f"Query references restricted terms: {', '.join(found_terms)}"
        state["reasoning_steps"].append(step)
        state["blocked"] = True
        state["blocked_reason"] = f"Your query references restricted content: {', '.join(found_terms)}"
        return state

    step["status"] = "passed"
    state["reasoning_steps"].append(step)
    state["blocked"] = False
    return state


# ─────────────────────────────────────────────
# Node: Query Planner
# ─────────────────────────────────────────────
async def query_planner(state: AgentState) -> AgentState:
    print(f"[DEBUG] Node: query_planner - query: {state['query']}")
    if state.get("blocked"):
        print(f"[DEBUG] query_planner - query is blocked")
        return state

    print(f"[DEBUG] query_planner - calling LLM...")

    system = (
        "You are a query planner for a RAG system. Given the user's query, "
        "output a JSON object with keys: 'intent' ('search' or 'action'), "
        "'action_type' (null, 'email', 'task', or 'schedule'), "
        "'search_queries': a list of 1-3 search queries to retrieve relevant context. "
        "Output ONLY the JSON, no explanation."
    )
    prompt = f"User query: {state['query']}"

    raw = await generate(prompt, system=system)

    # Extract JSON from the response
    try:
        # Remove <think> tags if present (qwen3 thinking tokens)
        clean = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).strip()
        # Find JSON object
        match = re.search(r"\{.*\}", clean, re.DOTALL)
        plan_data = json.loads(match.group()) if match else {}
    except Exception:
        plan_data = {}

    # Intent Detection for Inventory
    inventory_keywords = ["list all", "show files", "what documents", "inventory", "upload time", "available files"]
    user_q = state["query"].lower()
    if any(k in user_q for k in inventory_keywords):
        intent = "inventory"
    else:
        intent = plan_data.get("intent", "search")

    action_type = plan_data.get("action_type", None)
    search_queries = plan_data.get("search_queries", [state["query"]])
    if not isinstance(search_queries, list):
        search_queries = [state["query"]]

    state["plan"] = search_queries
    state["route"] = intent # Set route for conditional edge
    state["reasoning_steps"].append({
        "node": "Query Planner",
        "icon": "brain",
        "status": "done",
        "details": f"Intent: {intent}. {f'Will run {len(search_queries)} search(es).' if intent != 'inventory' else 'Fetching database inventory.'}",
        "intent": intent,
        "action_type": action_type,
    })

    # Store action_type for later
    state["_intent"] = intent  # type: ignore
    state["_action_type"] = action_type  # type: ignore
    return state


# ─────────────────────────────────────────────
# Node: Inventory Node
# ─────────────────────────────────────────────
async def inventory_node(state: AgentState) -> AgentState:
    print(f"[DEBUG] Node: inventory_node - user_id: {state['user_id']}")
    if state.get("blocked"):
        print(f"[DEBUG] inventory_node - query is blocked")
        return state

    # 1. Fetch from SQL registry for the specific user
    db = SessionLocal()
    try:
        docs = db.query(UserDocument).filter(UserDocument.user_id == state["user_id"]).all()
        inventory_count = len(docs)
        if not docs:
            response = "Your knowledge base is currently empty. No documents have been ingested yet."
        else:
            response = "### 📇 Your Document Inventory\n\n"
            response += "Here are the files currently stored in your personal workspace:\n\n"
            response += "| Filename | Type | Ingested At |\n"
            response += "| :--- | :--- | :--- |\n"
            for doc in docs:
                response += f"| {doc.filename} | {doc.source_type} | {doc.uploaded_at.strftime('%Y-%m-%d %H:%M')} |\n"
            
            response += f"\n\nTotal files: **{inventory_count}**"
    finally:
        db.close()

    state["answer"] = response
    state["reasoning_steps"].append({
        "node": "System Inventory",
        "icon": "database",
        "status": "done",
        "details": f"Retrieved {inventory_count} file(s) from your SQL registry.",
    })
    return state


# ─────────────────────────────────────────────
# Node: Retrieval
# ─────────────────────────────────────────────
async def retrieval(state: AgentState) -> AgentState:
    print(f"[DEBUG] Node: retrieval")
    if state.get("blocked"):
        return state

    queries = state.get("plan", [state["query"]])
    user_id = state["user_id"]
    all_chunks = []
    seen_texts = set()

    for q in queries:
        chunks = await similarity_search(q, user_id=user_id) # Filtered by user_id
        for chunk in chunks:
            if chunk["text"] not in seen_texts:
                seen_texts.add(chunk["text"])
                all_chunks.append(chunk)

    state["context_chunks"] = all_chunks
    state["reasoning_steps"].append({
        "node": "Retrieval",
        "icon": "database",
        "status": "done" if all_chunks else "empty",
        "details": f"Found {len(all_chunks)} relevant chunk(s) from the knowledge base.",
    })
    return state


# ─────────────────────────────────────────────
# Node: Self-Correction
# ─────────────────────────────────────────────
async def self_correction(state: AgentState) -> AgentState:
    if state.get("blocked"):
        return state

    retry = state.get("retry_count", 0)
    if state["context_chunks"] or retry >= 2:
        return state

    # No results — rephrase and retry
    system = (
        "You are a search query optimizer. The original query returned no results. "
        "Return a JSON array of 2 alternative, broader phrasings. Output ONLY JSON array."
    )
    raw = await generate(state["query"], system=system)
    try:
        clean = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).strip()
        match = re.search(r"\[.*\]", clean, re.DOTALL)
        alternatives = json.loads(match.group()) if match else [state["query"]]
    except Exception:
        alternatives = [state["query"]]

    state["plan"] = alternatives
    state["retry_count"] = retry + 1
    state["reasoning_steps"].append({
        "node": "Self-Correction",
        "icon": "refresh",
        "status": "retrying",
        "details": f"No results found. Retrying with {len(alternatives)} rephrased queries (attempt {retry+1}).",
    })
    return state


# ─────────────────────────────────────────────
# Node: Output Filter
# ─────────────────────────────────────────────
async def output_filter(state: AgentState) -> AgentState:
    print(f"[DEBUG] Node: output_filter")
    if state.get("blocked"):
        state["answer"] = f"⛔ Access Denied: {state['blocked_reason']}"
        return state

    chunks = state.get("context_chunks", [])
    if not chunks:
        state["answer"] = (
            "I couldn't find relevant information in the knowledge base for your query. "
            "Please try uploading related documents first."
        )
        state["reasoning_steps"].append({
            "node": "Answer Generation",
            "icon": "message",
            "status": "no_results",
            "details": "No context found to generate an answer.",
        })
        return state

    context = "\n\n---\n\n".join(
        f"[Source: {c['metadata'].get('source','Unknown')} | {c['metadata'].get('ingested_at','')}]\n{c['text']}"
        for c in chunks
    )

    system = (
        "You are a helpful AI assistant. Answer the user's question based ONLY on the provided context. "
        "Be concise and accurate. If the context doesn't contain the answer, say so clearly. "
        "Do NOT reveal any [REDACTED] content."
    )
    prompt = f"Context:\n{context}\n\nQuestion: {state['query']}\n\nAnswer:"

    raw_answer = await generate(prompt, system=system)
    # Strip thinking tokens
    clean_answer = re.sub(r"<think>.*?</think>", "", raw_answer, flags=re.DOTALL).strip()

    # Post-filter: redact any blacklisted terms that might slip through
    final_answer, _ = redact_text(clean_answer)

    state["answer"] = final_answer
    state["reasoning_steps"].append({
        "node": "Answer Generation",
        "icon": "message",
        "status": "done",
        "details": f"Generated answer from {len(chunks)} context chunk(s). Post-filter applied.",
    })
    
    return state # Keep state consistent


# ─────────────────────────────────────────────
# Node: Action Classifier
# ─────────────────────────────────────────────
async def action_classifier(state: AgentState) -> AgentState:
    if state.get("blocked") or not state.get("context_chunks"):
        return state

    # Extract intent from planner
    planner_intent = state.get("_intent", "search")
    
    # Sophisticated Multi-Agent decomposition prompt with 40+ agents
    system = (
        "You are the Orchestration Leader of an Enterprise Multi-Agent Ecosystem (41 Specialized Agents). "
        "AVAILABLE AGENTS:\n"
        "- PRODUCTIVITY: Email Bot, Task Master, Time Keeper, Influencer, Ghost Writer, Grammarian, Headline Hero, Quick Responder.\n"
        "- ANALYSIS: Knowledge Scout, Abstractor, Data Harvester, Scribe, Pattern Finder, Sentiment Sentry, Archivist, Trend Tracker.\n"
        "- OPERATIONS: Linguist, Web Explorer, Care Agent, Controller, Counsel, Talent Scout, Closer, Logistics Hub, Event Planner, Navigator.\n"
        "- SECURITY: Gatekeeper, Ops Guard, Audit Bot, Falcon.\n"
        "- CREATIVE & INTEL: Creative Lead, Code Pilot, Debate Master, Journalist, Keynote Pro, Layout Logic, Media Maven, Omni-Search, UX Researcher.\n"
        "Analyze the context and user query. Decompose the request into a precise sequence of tasks. "
        "Return a JSON array of action cards. Each card must have: "
        "'type' ('email', 'task', 'schedule', 'search', 'summary', 'translate', 'analyze', 'logistics', 'code', 'design', etc.), "
        "'title' (action name), 'agent' (name of agent), 'data' (schema-specific context)."
    )
    
    answer = state.get("answer", "")
    query = state["query"]
    
    prompt = f"User Request: {query}\nInformation Found: {answer}\n\nDecompose this into specific agent actions."
    
    raw = await generate(prompt, system=system)
    action_cards = []
    
    try:
        clean = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).strip()
        match = re.search(r"\[.*\]", clean, re.DOTALL)
        if match:
            action_cards = json.loads(match.group())
        else:
            match_obj = re.search(r"\{.*\}", clean, re.DOTALL)
            if match_obj:
                card = json.loads(match_obj.group())
                action_cards = [card] if isinstance(card, dict) else []
    except Exception:
        action_cards = []

    state["action_cards"] = action_cards
    if action_cards:
        state["reasoning_steps"].append({
            "node": "Ecosystem Orchestration",
            "icon": "zap",
            "status": "done",
            "details": f"Delegated workflow to {len(action_cards)} specialized agents in the ecosystem.",
        })
    return state


async def ecosystem_executor(state: AgentState) -> AgentState:
    """Run real handlers for the generated action cards."""
    cards = state.get("action_cards", [])
    if not cards:
        return state
        
    execution_results = []
    try:
        current_configs = agents.load_configs()
    except Exception:
        current_configs = {}

    for card in cards:
        agent_raw = card.get("agent", "").lower().replace(" ", "")
        target_id = None
        for hid in HANDLERS.keys():
            if hid in agent_raw:
                target_id = hid
                break
        
        if target_id:
            goal = card.get("data", {}).get("goal") or card.get("title") or state["query"]
            config = current_configs.get(target_id, {})
            result = await run_agent(target_id, goal, config, user_id=state["user_id"])
            execution_results.append(result)
            
            state["reasoning_steps"].append({
                "node": f"Functional {card.get('agent')}",
                "icon": "check",
                "status": "done",
                "details": f"Executed functional handler for {card.get('agent')}. Status: {result.get('status')}",
            })
    
    state["execution_results"] = execution_results
    return state


# ─────────────────────────────────────────────
# Conditional Edges
# ─────────────────────────────────────────────
def should_retry(state: AgentState) -> str:
    if state.get("blocked"):
        return "output_filter"
    if not state["context_chunks"] and state.get("retry_count", 0) < 2:
        return "retrieval"
    return "output_filter"


# ─────────────────────────────────────────────
# Graph Setup & Persistence
# ─────────────────────────────────────────────

_checkpointer = None

def get_graph():
    global _checkpointer
    workflow = StateGraph(AgentState)

    workflow.add_node("security_check", security_check)
    workflow.add_node("query_planner", query_planner)
    workflow.add_node("retrieval", retrieval)
    workflow.add_node("inventory_node", inventory_node)
    workflow.add_node("self_correction", self_correction)
    workflow.add_node("output_filter", output_filter)
    workflow.add_node("action_classifier", action_classifier)
    workflow.add_node("ecosystem_executor", ecosystem_executor)

    workflow.set_entry_point("security_check")
    workflow.add_edge("security_check", "query_planner")
    
    workflow.add_conditional_edges("query_planner", lambda x: x["route"], {
        "inventory": "inventory_node",
        "search": "retrieval",
        "action": "retrieval",
    })

    workflow.add_edge("inventory_node", END)
    workflow.add_edge("retrieval", "self_correction")
    workflow.add_conditional_edges("self_correction", should_retry, {
        "retrieval": "retrieval",
        "output_filter": "output_filter",
    })
    workflow.add_edge("output_filter", "action_classifier")
    workflow.add_edge("action_classifier", "ecosystem_executor")
    workflow.add_edge("ecosystem_executor", END)

    # Persistence
    if _checkpointer is None:
        print(f"[DEBUG] Initializing AsyncPostgresSaver checkpointer...")
        pg_uri = settings.DATABASE_URL.replace("postgresql+psycopg://", "postgresql://")
        _pool = AsyncConnectionPool(conninfo=pg_uri, max_size=10, kwargs={"autocommit": True})
        _checkpointer = AsyncPostgresSaver(_pool)
    
    return workflow.compile(checkpointer=_checkpointer)

_setup_done = False

async def run_agent(query: str, user_id: int, thread_id: str = "default") -> dict:
    """Run the orchestrator with user isolation and persistent memory."""
    global _setup_done
    graph = get_graph()
    
    if not _setup_done:
        try:
            await graph.checkpointer.conn.open()
        except Exception:
            pass 
        await graph.checkpointer.setup()
        _setup_done = True

    config = {"configurable": {"thread_id": f"user_{user_id}_{thread_id}"}}
    
    initial_state: AgentState = {
        "messages": [HumanMessage(content=query)],
        "query": query,
        "plan": [],
        "context_chunks": [],
        "answer": "",
        "action_cards": [],
        "reasoning_steps": [],
        "execution_results": [],
        "blocked": False,
        "blocked_reason": "",
        "retry_count": 0,
        "route": "search",
        "user_id": user_id,
    }
    
    result = await graph.ainvoke(initial_state, config=config)
    
    # Extract historical messages
    history = []
    if "messages" in result:
        for m in result["messages"]:
            role = "user" if isinstance(m, HumanMessage) else "assistant"
            history.append(f"{role}: {m.content}")

    # Record Conversation
    try:
        db = SessionLocal()
        existing = db.query(Conversation).filter(
            Conversation.user_id == user_id,
            Conversation.thread_id == thread_id
        ).first()

        if not existing:
            title = query[:40] + ("..." if len(query) > 40 else "")
            new_conv = Conversation(user_id=user_id, thread_id=thread_id, title=title)
            db.add(new_conv)
        else:
            if len(history) >= 4 and ("..." in existing.title or len(existing.title) < 20):
                try:
                    summary_prompt = f"Summarize the following chat intent in 3-5 words for a sidebar title. Do not use quotes or punctuation.\n\nChat:\n{history[-4:]}"
                    new_title = await generate(prompt=summary_prompt, model=settings.LLM_MODEL)
                    if new_title and len(new_title.strip()) > 2:
                        existing.title = new_title.strip()
                except Exception:
                    pass
            existing.updated_at = datetime.utcnow()
        db.commit()
    finally:
        db.close()

    sources = []
    for chunk in result.get("context_chunks", []):
        meta = chunk.get("metadata", {})
        sources.append({
            "source": meta.get("source", "Unknown"),
            "source_type": meta.get("source_type", ""),
            "ingested_at": meta.get("ingested_at", ""),
            "score": round(chunk.get("score", 0), 3),
        })

    return {
        "answer": result.get("answer", ""),
        "reasoning_steps": result.get("reasoning_steps", []),
        "action_cards": result.get("action_cards", []),
        "execution_results": result.get("execution_results", []),
        "sources": sources,
        "blocked": result.get("blocked", False),
    }


async def get_thread_history(user_id: int, thread_id: str):
    """Retrieves full message history from the checkpointer for a specific user thread."""
    config = {"configurable": {"thread_id": f"user_{user_id}_{thread_id}"}}
    try:
        graph = get_graph()
        state = await graph.aget_state(config)
        messages = state.values.get("messages", [])
        serializable = []
        for m in messages:
            role = "user" if getattr(m, 'type', '') == 'human' else "assistant"
            serializable.append({"role": role, "content": getattr(m, 'content', str(m))})
        return serializable
    except Exception as e:
        print(f"[ERROR] Failed to fetch thread history: {e}")
        return []
