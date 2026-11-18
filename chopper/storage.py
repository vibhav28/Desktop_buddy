"""Conversation history, stored in SQLite.

SQLite is a database that lives in a single file. There is no server to
start and nothing to configure: Python opens the file, runs SQL against
it, and closes it. The file sits next to the settings, in ~/.chopper/.

Everything stays on this machine. Delete chopper.db and the history is
gone for good.
"""

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DB_DIR = Path.home() / ".chopper"
DB_FILE = DB_DIR / "chopper.db"

# How many messages to keep on disk. Older ones are pruned after each
# save, so the file cannot grow forever.
MAX_STORED_MESSAGES = 400

SCHEMA = """
CREATE TABLE IF NOT EXISTS messages (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    role       TEXT NOT NULL,
    content    TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


def _connect():
    DB_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_FILE)
    connection.row_factory = sqlite3.Row
    return connection


def init_db():
    """Create the table if this is the first run. Safe to call every time."""
    with _connect() as conn:
        conn.executescript(SCHEMA)


def add_message(role, content):
    """Save one message, then prune anything beyond MAX_STORED_MESSAGES."""
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with _connect() as conn:
        conn.execute(
            "INSERT INTO messages (role, content, created_at) VALUES (?, ?, ?)",
            (role, content, now),
        )
        conn.execute(
            """DELETE FROM messages WHERE id NOT IN (
                   SELECT id FROM messages ORDER BY id DESC LIMIT ?
               )""",
            (MAX_STORED_MESSAGES,),
        )


def recent_messages(limit=20):
    """The most recent messages, oldest first, ready for llm.build_messages."""
    with _connect() as conn:
        rows = conn.execute(
            "SELECT role, content FROM messages ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]


def message_count():
    with _connect() as conn:
        return conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0]


def clear_messages():
    """Wipe the history. There is no undo."""
    with _connect() as conn:
        conn.execute("DELETE FROM messages")
