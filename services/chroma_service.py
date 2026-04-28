import chromadb
from chromadb.config import Settings as ChromaSettings
from config import settings as app_settings
from services.ollama_client import embed, embed_batch
import uuid

_client: chromadb.PersistentClient = None
_collection = None


def get_client() -> chromadb.PersistentClient:
    global _client
    if _client is None:
        _client = chromadb.PersistentClient(
            path=app_settings.CHROMA_PERSIST_DIR,
        )
    return _client


def get_collection():
    global _collection
    if _collection is None:
        client = get_client()
        _collection = client.get_or_create_collection(
            name="rag_documents",
            metadata={"hnsw:space": "cosine"},
        )
    return _collection


async def add_documents(chunks: list[dict], user_id: int):
    """
    chunks: list of {"text": str, "metadata": dict}
    """
    collection = get_collection()
    texts = [c["text"] for c in chunks]
    embeddings = await embed_batch(texts)
    ids = [str(uuid.uuid4()) for _ in chunks]
    
    # Inject user_id into all chunk metadatas
    metadatas = []
    for c in chunks:
        m = c["metadata"].copy()
        m["user_id"] = user_id
        metadatas.append(m)

    collection.add(
        ids=ids,
        embeddings=embeddings,
        documents=texts,
        metadatas=metadatas,
    )
    return ids


async def similarity_search(query: str, user_id: int, top_k: int = None) -> list[dict]:
    """Returns top_k most similar chunks for a specific user."""
    if top_k is None:
        top_k = app_settings.TOP_K_RESULTS
    collection = get_collection()
    count = collection.count()
    if count == 0:
        return []
    
    query_embedding = await embed(query)
    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=min(top_k, count),
        where={"user_id": user_id}, # Tenant isolation
        include=["documents", "metadatas", "distances"],
    )
    output = []
    for i, doc in enumerate(results["documents"][0]):
        output.append({
            "text": doc,
            "metadata": results["metadatas"][0][i],
            "score": 1 - results["distances"][0][i],  # cosine similarity
        })
    return output


def get_stats() -> dict:
    collection = get_collection()
    return {"total_chunks": collection.count()}


def reset_db():
    global _client, _collection
    client = get_client()
    try:
        client.delete_collection("rag_documents")
    except Exception:
        pass
    _collection = None
    # Re-initialize
    get_collection()


def get_system_inventory(user_id: int = None) -> dict:
    """
    Retrieves unique files and their metadata from ChromaDB for a user.
    Note: We are moving to Postgres for this, but keeping this for compatibility.
    """
    collection = get_collection()
    where = {"user_id": user_id} if user_id else {}
    results = collection.get(where=where, include=['metadatas'])
    
    inventory = {}
    if results and results.get('metadatas'):
        for meta in results['metadatas']:
            source = meta.get('source', 'Unknown')
            if source not in inventory:
                inventory[source] = {
                    "source_type": meta.get('source_type', 'Unknown'),
                    "ingested_at": meta.get('ingested_at', 'N/A'),
                }
    
    return inventory

def clear_db():
    """Clear all data from ChromaDB for a fresh start."""
    global _client, _collection
    client = get_client()
    try:
        client.delete_collection("rag_documents")
    except Exception:
        pass
    _collection = None
    get_collection()
    print("[INFO] ChromaDB collection cleared.")
