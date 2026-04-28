import json
import re
import os
from pathlib import Path
from config import settings
import uuid


def load_blacklist() -> list[dict]:
    path = Path(settings.BLACKLIST_FILE)
    if not path.exists():
        return []
    with open(path, "r") as f:
        return json.load(f)


def save_blacklist(entries: list[dict]):
    with open(settings.BLACKLIST_FILE, "w") as f:
        json.dump(entries, f, indent=2)


def add_entry(term: str, description: str = "") -> dict:
    entries = load_blacklist()
    entry = {"id": str(uuid.uuid4()), "term": term, "description": description}
    entries.append(entry)
    save_blacklist(entries)
    return entry


def delete_entry(entry_id: str) -> bool:
    entries = load_blacklist()
    new_entries = [e for e in entries if e["id"] != entry_id]
    if len(new_entries) == len(entries):
        return False
    save_blacklist(new_entries)
    return True


def redact_text(text: str, blacklist: list[dict] = None) -> tuple[str, list[str]]:
    """
    Redact blacklisted terms from text using regex (case-insensitive).
    Returns (redacted_text, list_of_found_terms).
    """
    if blacklist is None:
        blacklist = load_blacklist()

    found_terms = []
    redacted = text

    for entry in blacklist:
        term = entry["term"]
        pattern = re.compile(re.escape(term), re.IGNORECASE)
        if pattern.search(redacted):
            found_terms.append(term)
            redacted = pattern.sub("[REDACTED]", redacted)

    return redacted, found_terms


def is_query_restricted(query: str, blacklist: list[dict] = None) -> tuple[bool, list[str]]:
    """Check if a query is asking for restricted/blacklisted information."""
    if blacklist is None:
        blacklist = load_blacklist()
    _, found = redact_text(query, blacklist)
    return len(found) > 0, found
