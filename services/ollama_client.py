import httpx
import json
from config import settings


async def generate(prompt: str, system: str = "") -> str:
    """Generate text using qwen3:0.6b via Ollama."""
    payload = {
        "model": settings.LLM_MODEL,
        "prompt": prompt,
        "system": system,
        "stream": False,
        "options": {"temperature": 0.3, "num_predict": 1024},
    }
    async with httpx.AsyncClient(timeout=settings.OLLAMA_TIMEOUT) as client:
        print(f"[DEBUG] Ollama Generate - URL: {settings.OLLAMA_BASE_URL}/api/generate")
        resp = await client.post(f"{settings.OLLAMA_BASE_URL}/api/generate", json=payload)
        print(f"[DEBUG] Ollama Generate - Status: {resp.status_code}")
        resp.raise_for_status()
        data = resp.json()
        return data.get("response", "").strip()


async def embed(text: str) -> list[float]:
    """Generate embeddings using qwen3-embedding:0.6b via Ollama."""
    payload = {"model": settings.EMBED_MODEL, "input": text}
    async with httpx.AsyncClient(timeout=settings.OLLAMA_TIMEOUT) as client:
        print(f"[DEBUG] Ollama Embed - URL: {settings.OLLAMA_BASE_URL}/api/embed")
        resp = await client.post(f"{settings.OLLAMA_BASE_URL}/api/embed", json=payload)
        print(f"[DEBUG] Ollama Embed - Status: {resp.status_code}")
        resp.raise_for_status()
        data = resp.json()
        # Ollama embed returns {"embeddings": [[...]]}
        embeddings = data.get("embeddings", [])
        if embeddings:
            return embeddings[0]
        return []


async def embed_batch(texts: list[str]) -> list[list[float]]:
    """Embed multiple texts."""
    payload = {"model": settings.EMBED_MODEL, "input": texts}
    async with httpx.AsyncClient(timeout=settings.OLLAMA_TIMEOUT) as client:
        resp = await client.post(f"{settings.OLLAMA_BASE_URL}/api/embed", json=payload)
        resp.raise_for_status()
        data = resp.json()
        return data.get("embeddings", [])
