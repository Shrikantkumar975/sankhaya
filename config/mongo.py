"""Optional MongoDB helper using pymongo.

All helpers return None / no-op gracefully when MONGO_URI is unset,
pymongo is not installed, or MongoDB is unreachable, so the Django app
and test suite never break when running in SQLite-only mode.
"""
import logging
from datetime import datetime, timezone

from django.conf import settings

try:
    from pymongo import MongoClient
    from pymongo.errors import PyMongoError
except ImportError:  # pragma: no cover - handled gracefully if pymongo isn't installed
    MongoClient = None
    PyMongoError = Exception

logger = logging.getLogger(__name__)

_client = None
_client_uri = None


def get_client():
    """Return a cached MongoClient when MONGO_URI is configured, else None."""
    global _client, _client_uri
    uri = getattr(settings, "MONGO_URI", "")
    if not uri or MongoClient is None:
        return None
    if _client is None or _client_uri != uri:
        _client = MongoClient(uri, serverSelectionTimeoutMS=1500)
        _client_uri = uri
    return _client


def get_db():
    """Return the configured MongoDB database, or None if unavailable."""
    client = get_client()
    if client is None:
        return None
    db_name = getattr(settings, "MONGO_DB_NAME", "sankhaya") or "sankhaya"
    return client[db_name]


def _role_for(user):
    if user is None or not getattr(user, "is_authenticated", False):
        return "Anonymous"
    if user.has_perm("assessments.add_material"):
        return "Trainer"
    return "Learner"


def log_activity(user, event, meta=None):
    """Append an event document to MongoDB `activity_logs`."""
    db = get_db()
    if db is None:
        return None
    doc = {
        "user_id": getattr(user, "pk", None),
        "username": getattr(user, "username", ""),
        "role": _role_for(user),
        "event": event,
        "meta": meta or {},
        "created_at": datetime.now(timezone.utc),
    }
    try:
        return db["activity_logs"].insert_one(doc).inserted_id
    except PyMongoError as exc:
        logger.warning("MongoDB log_activity failed: %s", exc)
        return None


def save_material_extraction(material, file_name="", file_size_bytes=0, text=""):
    """Store extracted material text chunks in MongoDB `material_extractions`."""
    db = get_db()
    if db is None:
        return None
    paragraphs = [p.strip() for p in (text or "").split("\n\n") if p.strip()]
    chunks = [{"index": idx, "text": chunk} for idx, chunk in enumerate(paragraphs)]
    doc = {
        "material_id": material.pk,
        "uploaded_by_id": material.uploaded_by_id,
        "competency_id": material.competency_id,
        "title": material.title,
        "file_name": file_name or "",
        "file_size_bytes": file_size_bytes or 0,
        "chunk_count": len(chunks),
        "chunks": chunks,
        "updated_at": datetime.now(timezone.utc),
    }
    try:
        db["material_extractions"].update_one(
            {"material_id": material.pk},
            {"$set": doc, "$setOnInsert": {"created_at": datetime.now(timezone.utc)}},
            upsert=True,
        )
        return material.pk
    except PyMongoError as exc:
        logger.warning("MongoDB save_material_extraction failed: %s", exc)
        return None


def log_llm_generation(material, trainer, status, generated_count=0, error_message="", model="gemini"):
    """Record an AI Quiz Studio generation attempt in MongoDB `llm_logs`."""
    db = get_db()
    if db is None:
        return None
    doc = {
        "material_id": material.pk,
        "trainer_id": getattr(trainer, "pk", None),
        "model": model,
        "prompt_chars": len(material.text or ""),
        "generated_count": generated_count,
        "status": status,
        "error": error_message,
        "created_at": datetime.now(timezone.utc),
    }
    try:
        return db["llm_logs"].insert_one(doc).inserted_id
    except PyMongoError as exc:
        logger.warning("MongoDB log_llm_generation failed: %s", exc)
        return None
