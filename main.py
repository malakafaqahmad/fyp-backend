from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from config import settings
from services.chroma_service import get_stats

from routers import ingest, query, blacklist, actions, integrations, auth, agents, orchestrations
from services.db_service import Base, engine

# Ensure tables exist
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Agentic RAG API",
    description="Secure Knowledge Retrieval & Agentic Automation Backend",
    version="1.0.0",
)

# ─── CORS ───────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─── Routers ────────────────────────────────────────────
app.include_router(ingest.router)
app.include_router(query.router)
app.include_router(blacklist.router)
app.include_router(actions.router)
app.include_router(integrations.router)
app.include_router(auth.router)
app.include_router(agents.router)
app.include_router(orchestrations.router)


# ─── Health / Stats ─────────────────────────────────────
@app.get("/api/health", tags=["System"])
def health():
    return {"status": "ok", "version": "1.0.0"}


@app.get("/api/stats", tags=["System"])
def stats():
    try:
        db_stats = get_stats()
    except Exception:
        db_stats = {"total_chunks": 0}
    return {
        "status": "ok",
        "llm_model": settings.LLM_MODEL,
        "embed_model": settings.EMBED_MODEL,
        **db_stats,
    }
