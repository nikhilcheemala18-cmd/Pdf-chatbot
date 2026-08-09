import json
import os
import secrets
import sqlite3
import uuid
from datetime import datetime, timezone

DB_PATH = os.getenv("SQLITE_DB_PATH", "./app.db")


def _now():
    return datetime.now(timezone.utc).isoformat()


def _connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    with _connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS documents (
                id TEXT PRIMARY KEY,
                session_id TEXT NOT NULL REFERENCES sessions(id),
                filename TEXT NOT NULL,
                stored_path TEXT NOT NULL,
                status TEXT NOT NULL,
                pages INTEGER,
                total_chunks INTEGER,
                size_bytes INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL REFERENCES sessions(id),
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                sources TEXT,
                created_at TEXT NOT NULL
            )
        """)


def new_session_id():
    # Random, unguessable, carries no embedded information.
    return secrets.token_urlsafe(24)


def new_document_id():
    return uuid.uuid4().hex


def create_session():
    session_id = new_session_id()
    now = _now()
    with _connect() as conn:
        conn.execute(
            "INSERT INTO sessions (id, created_at, updated_at) VALUES (?, ?, ?)",
            (session_id, now, now),
        )
    return {"id": session_id, "created_at": now, "updated_at": now}


def get_session(session_id):
    with _connect() as conn:
        row = conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
    return dict(row) if row else None


def touch_session(session_id):
    with _connect() as conn:
        conn.execute(
            "UPDATE sessions SET updated_at = ? WHERE id = ?",
            (_now(), session_id),
        )


def add_document(document_id, session_id, filename, stored_path, status, pages=None, total_chunks=None, size_bytes=0):
    now = _now()
    with _connect() as conn:
        conn.execute(
            """INSERT INTO documents
               (id, session_id, filename, stored_path, status, pages, total_chunks, size_bytes, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (document_id, session_id, filename, stored_path, status, pages, total_chunks, size_bytes, now),
        )
    return get_document(document_id)


def get_document(document_id):
    with _connect() as conn:
        row = conn.execute("SELECT * FROM documents WHERE id = ?", (document_id,)).fetchone()
    return dict(row) if row else None


def list_documents(session_id):
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM documents WHERE session_id = ? ORDER BY created_at ASC",
            (session_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def count_documents(session_id):
    with _connect() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM documents WHERE session_id = ?", (session_id,)
        ).fetchone()
    return row["n"]


def count_indexed_documents(session_id):
    with _connect() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM documents WHERE session_id = ? AND status = 'indexed'",
            (session_id,),
        ).fetchone()
    return row["n"]


def total_uploaded_bytes(session_id):
    with _connect() as conn:
        row = conn.execute(
            "SELECT COALESCE(SUM(size_bytes), 0) AS total FROM documents WHERE session_id = ?",
            (session_id,),
        ).fetchone()
    return row["total"]


def remove_document(document_id):
    with _connect() as conn:
        conn.execute("DELETE FROM documents WHERE id = ?", (document_id,))


def add_message(session_id, role, content, sources=None):
    now = _now()
    sources_json = json.dumps(sources) if sources is not None else None
    with _connect() as conn:
        conn.execute(
            "INSERT INTO messages (session_id, role, content, sources, created_at) VALUES (?, ?, ?, ?, ?)",
            (session_id, role, content, sources_json, now),
        )


def list_messages(session_id):
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM messages WHERE session_id = ? ORDER BY id ASC",
            (session_id,),
        ).fetchall()
    messages = []
    for row in rows:
        message = dict(row)
        message["sources"] = json.loads(message["sources"]) if message["sources"] else []
        messages.append(message)
    return messages


init_db()
