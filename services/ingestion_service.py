import io
import os
from pathlib import Path
from datetime import datetime
from typing import Optional

# PDF
from pypdf import PdfReader

# DOCX
from docx import Document

# JSON/CSV
import json
import csv

import hashlib
from config import settings
from services.blacklist_service import redact_text
from services.chroma_service import add_documents
from services.db_service import SessionLocal, UserDocument


def _chunk_text(text: str, chunk_size: int = None, overlap: int = None) -> list[str]:
    """Simple word-based sliding window chunker."""
    if chunk_size is None:
        chunk_size = settings.CHUNK_SIZE
    if overlap is None:
        overlap = settings.CHUNK_OVERLAP

    words = text.split()
    chunks = []
    start = 0
    while start < len(words):
        end = start + chunk_size
        chunk = " ".join(words[start:end])
        chunks.append(chunk)
        start += chunk_size - overlap
    return chunks


def _parse_pdf(file_bytes: bytes) -> str:
    reader = PdfReader(io.BytesIO(file_bytes))
    pages = []
    for page in reader.pages:
        text = page.extract_text()
        if text:
            pages.append(text)
    return "\n\n".join(pages)


def _parse_docx(file_bytes: bytes) -> str:
    doc = Document(io.BytesIO(file_bytes))
    paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
    return "\n\n".join(paragraphs)


def _parse_json(file_bytes: bytes) -> str:
    data = json.loads(file_bytes.decode("utf-8"))
    if isinstance(data, list):
        parts = []
        for item in data:
            if isinstance(item, dict):
                parts.append(" | ".join(f"{k}: {v}" for k, v in item.items()))
            else:
                parts.append(str(item))
        return "\n".join(parts)
    return json.dumps(data, indent=2)


def _parse_csv(file_bytes: bytes) -> str:
    reader = csv.DictReader(io.StringIO(file_bytes.decode("utf-8")))
    rows = []
    for row in reader:
        rows.append(" | ".join(f"{k}: {v}" for k, v in row.items()))
    return "\n".join(rows)


async def ingest_file(
    file_bytes: bytes,
    filename: str,
    user_id: int,
    source_type: Optional[str] = None,
) -> dict:
    """
    Full ingestion pipeline:
    1. Parse (PDF/DOCX/JSON/CSV)
    2. Redact blacklisted terms
    3. Chunk
    4. Embed + store in ChromaDB
    Returns summary of what was ingested.
    """
    ext = Path(filename).suffix.lower()

    if ext == ".pdf":
        raw_text = _parse_pdf(file_bytes)
        detected_source = source_type or "PDF"
    elif ext in (".docx", ".doc"):
        raw_text = _parse_docx(file_bytes)
        detected_source = source_type or "DOCX"
    elif ext == ".json":
        raw_text = _parse_json(file_bytes)
        detected_source = source_type or "JSON"
    elif ext == ".csv":
        raw_text = _parse_csv(file_bytes)
        detected_source = source_type or "CSV"
    else:
        raise ValueError(f"Unsupported file type: {ext}")

    # Run blacklist redaction
    redacted_text, redacted_terms = redact_text(raw_text)

    # Chunk
    chunks_text = _chunk_text(redacted_text)

    # Build metadata per chunk
    ingest_date = datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
    chunks = [
        {
            "text": chunk,
            "metadata": {
                "source": filename,
                "source_type": detected_source,
                "ingested_at": ingest_date,
                "chunk_index": i,
            },
        }
        for i, chunk in enumerate(chunks_text)
        if chunk.strip()
    ]

    # Calculate file hash
    file_hash = hashlib.sha256(file_bytes).hexdigest()

    if chunks:
        ids = await add_documents(chunks, user_id=user_id)
        
        # Register in Postgres
        db = SessionLocal()
        try:
            db_doc = UserDocument(
                user_id=user_id,
                filename=filename,
                file_hash=file_hash,
                source_type=detected_source,
                uploaded_at=datetime.utcnow()
            )
            db.add(db_doc)
            db.commit()
        finally:
            db.close()
    else:
        ids = []

    return {
        "filename": filename,
        "source_type": detected_source,
        "total_chars": len(raw_text),
        "chunks_created": len(chunks),
        "redacted_terms": redacted_terms,
        "chunk_ids": ids,
    }


async def ingest_text(
    text: str,
    source_name: str,
    source_type: str,
    user_id: int,
) -> dict:
    """
    Ingests raw text directly (e.g. from an API).
    1. Redact
    2. Chunk
    3. Embed + Store
    """
    # Run blacklist redaction
    redacted_text, redacted_terms = redact_text(text)

    # Chunk
    chunks_text = _chunk_text(redacted_text)

    # Build metadata per chunk
    ingest_date = datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
    chunks = [
        {
            "text": chunk,
            "metadata": {
                "source": source_name,
                "source_type": source_type,
                "ingested_at": ingest_date,
                "chunk_index": i,
            },
        }
        for i, chunk in enumerate(chunks_text)
        if chunk.strip()
    ]

    # Calculate hash for text
    file_hash = hashlib.sha256(text.encode()).hexdigest()

    if chunks:
        ids = await add_documents(chunks, user_id=user_id)
        
        # Register in Postgres
        db = SessionLocal()
        try:
            db_doc = UserDocument(
                user_id=user_id,
                filename=source_name,
                file_hash=file_hash,
                source_type=source_type,
                uploaded_at=datetime.utcnow()
            )
            db.add(db_doc)
            db.commit()
        finally:
            db.close()
    else:
        ids = []

    return {
        "source": source_name,
        "source_type": source_type,
        "total_chars": len(text),
        "chunks_created": len(chunks),
        "redacted_terms": redacted_terms,
        "chunk_ids": ids,
    }
