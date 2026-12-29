"""SQLite-backed local chat history and lightweight memory retrieval."""

from __future__ import annotations

import os
import re
import sqlite3
import threading
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any


_DATA_DIR = Path(
    os.environ.get("SPIDY_DATA_DIR", str(Path(__file__).resolve().parent))
).expanduser()
DATABASE_FILE = _DATA_DIR / "spidy_conversations.sqlite3"
_LOCK = threading.RLock()
_SCHEMA_READY = False

_STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "but", "by", "for",
    "from", "had", "has", "have", "he", "her", "here", "hers", "him",
    "his", "how", "i", "in", "is", "it", "its", "me", "my", "of",
    "on", "or", "our", "she", "so", "that", "the", "their", "them",
    "there", "they", "this", "to", "us", "was", "we", "were", "what",
    "when", "where", "which", "who", "why", "will", "with", "you",
    "your", "hai", "hain", "ho", "hua", "hui", "ka", "ki", "ko",
    "kya", "ke", "mein", "mera", "meri", "mere", "mujhe", "mai", "main",
    "par", "tha", "thi", "the", "ye", "woh", "aur", "ek", "bhi", "se",
}


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _connect() -> sqlite3.Connection:
    global _SCHEMA_READY
    with _LOCK:
        _DATA_DIR.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(DATABASE_FILE, timeout=15)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 15000")
        if not _SCHEMA_READY:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    session_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL DEFAULT 'New conversation',
                    started_at TEXT NOT NULL,
                    ended_at TEXT
                );
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL REFERENCES sessions(session_id) ON DELETE CASCADE,
                    role TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_messages_session_id
                    ON messages(session_id, id);
                CREATE INDEX IF NOT EXISTS idx_sessions_started_at
                    ON sessions(started_at);
                """
            )
            connection.commit()
            _SCHEMA_READY = True
        return connection


def _create_session(connection: sqlite3.Connection, title: str = "New conversation") -> str:
    session_id = uuid.uuid4().hex
    connection.execute(
        "INSERT INTO sessions(session_id, title, started_at) VALUES(?, ?, ?)",
        (session_id, title, _now()),
    )
    return session_id


def get_active_session_id() -> str:
    """Get the open conversation, creating one if this is Spidy's first run."""
    with _LOCK:
        connection = _connect()
        try:
            with connection:
                row = connection.execute(
                    "SELECT session_id FROM sessions WHERE ended_at IS NULL "
                    "ORDER BY started_at DESC LIMIT 1"
                ).fetchone()
                return row["session_id"] if row else _create_session(connection)
        finally:
            connection.close()


def load_recent_messages(session_id: str, limit: int = 20) -> list[dict[str, str]]:
    """Load the latest messages in chronological order for model context."""
    safe_limit = max(0, min(int(limit), 500))
    if not session_id or not safe_limit:
        return []

    with _LOCK:
        connection = _connect()
        try:
            rows = connection.execute(
                "SELECT role, content, created_at FROM messages "
                "WHERE session_id = ? ORDER BY id DESC LIMIT ?",
                (session_id, safe_limit),
            ).fetchall()
            return [dict(row) for row in reversed(rows)]
        finally:
            connection.close()


def save_exchange(session_id: str, user_text: str, assistant_text: str) -> str:
    """Save a user/assistant turn together and return the active session id."""
    user_text = str(user_text).strip()
    assistant_text = str(assistant_text).strip()
    if not user_text or not assistant_text:
        return session_id

    with _LOCK:
        connection = _connect()
        try:
            with connection:
                row = connection.execute(
                    "SELECT ended_at FROM sessions WHERE session_id = ?",
                    (session_id,),
                ).fetchone()
                if row is None or row["ended_at"] is not None:
                    session_id = _create_session(connection)

                timestamp = _now()
                connection.executemany(
                    "INSERT INTO messages(session_id, role, content, created_at) "
                    "VALUES(?, ?, ?, ?)",
                    (
                        (session_id, "user", user_text, timestamp),
                        (session_id, "assistant", assistant_text, timestamp),
                    ),
                )
                first_user_message = connection.execute(
                    "SELECT title FROM sessions WHERE session_id = ?",
                    (session_id,),
                ).fetchone()
                if first_user_message and first_user_message["title"] == "New conversation":
                    title = re.sub(r"\s+", " ", user_text).strip()[:72]
                    connection.execute(
                        "UPDATE sessions SET title = ? WHERE session_id = ?",
                        (title or "New conversation", session_id),
                    )
            return session_id
        finally:
            connection.close()


def start_new_session(session_id: str | None = None) -> str:
    """Close the current conversation and start a fresh one, keeping old chats."""
    with _LOCK:
        connection = _connect()
        try:
            with connection:
                if session_id:
                    connection.execute(
                        "UPDATE sessions SET ended_at = ? "
                        "WHERE session_id = ? AND ended_at IS NULL",
                        (_now(), session_id),
                    )
                else:
                    connection.execute(
                        "UPDATE sessions SET ended_at = ? WHERE ended_at IS NULL",
                        (_now(),),
                    )
                return _create_session(connection)
        finally:
            connection.close()


def clear_all_history() -> str:
    """Permanently delete all stored conversations and create an empty chat."""
    with _LOCK:
        connection = _connect()
        try:
            with connection:
                connection.execute("DELETE FROM sessions")
                return _create_session(connection)
        finally:
            connection.close()


def get_current_conversation(limit: int = 100) -> list[dict[str, str]]:
    """Return recent messages from the active chat for the GUI transcript."""
    return load_recent_messages(get_active_session_id(), limit)


def _tokens(text: str) -> set[str]:
    return {
        token.casefold()
        for token in re.findall(r"\w+", str(text), flags=re.UNICODE)
        if len(token) > 1 and token.casefold() not in _STOP_WORDS
    }


def _search(query: str, exclude_session_id: str | None, limit: int) -> list[dict[str, Any]]:
    query = str(query).strip()
    query_tokens = _tokens(query)
    if not query_tokens:
        return []

    with _LOCK:
        connection = _connect()
        try:
            rows = connection.execute(
                "SELECT m.session_id, m.role, m.content, m.created_at, s.title "
                "FROM messages AS m JOIN sessions AS s USING(session_id) "
                "WHERE (? IS NULL OR m.session_id != ?) "
                "ORDER BY m.id DESC LIMIT 8000",
                (exclude_session_id, exclude_session_id),
            ).fetchall()
        finally:
            connection.close()

    results: list[dict[str, Any]] = []
    query_phrase = " ".join(query.casefold().split())
    for row in rows:
        content = row["content"]
        message_tokens = _tokens(content)
        if not message_tokens:
            continue

        overlap = query_tokens.intersection(message_tokens)
        if not overlap:
            continue

        score = len(overlap) / max(1, len(query_tokens))
        if query_phrase and query_phrase in " ".join(content.casefold().split()):
            score += 1.0
        if score < 0.18:
            continue

        results.append({
            "session_id": row["session_id"],
            "title": row["title"],
            "role": row["role"],
            "content": content,
            "created_at": row["created_at"],
            "score": score,
        })

    results.sort(key=lambda item: (item["score"], item["created_at"]), reverse=True)
    return results[:max(0, min(int(limit), 20))]


def search_relevant_history(query: str, current_session_id: str, limit: int = 3) -> list[dict[str, Any]]:
    """Find likely relevant turns from older conversations for model context."""
    return _search(query, current_session_id, limit)


def search_conversation_history(query: str, limit: int = 5) -> list[dict[str, Any]]:
    """Search all local conversations for a direct user history query."""
    return _search(query, None, limit)
