"""SQLite-backed conversation and message persistence for the ChatGPT-style UI."""

from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ChatStore:
    """Thread-safe SQLite store for chat conversations, messages, and memory traces."""

    def __init__(self, db_path: str | Path = "data/chats.db") -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS conversations (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    model TEXT NOT NULL,
                    memory_mode TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS messages (
                    id TEXT PRIMARY KEY,
                    conversation_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    recalled_memories TEXT NOT NULL DEFAULT '[]',
                    learned_memories TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_conv_user_updated ON conversations(user_id, updated_at DESC)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_msg_conv_created ON messages(conversation_id, created_at ASC)"
            )

    def create_conversation(
        self,
        user_id: str = "default_user",
        title: str = "New chat",
        model: str = "gpt-4o-mini",
        memory_mode: str = "oss",
    ) -> dict[str, Any]:
        conv_id = str(uuid.uuid4())
        now = _utc_now()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO conversations (id, user_id, title, model, memory_mode, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (conv_id, user_id, title, model, memory_mode, now, now),
            )
        return self.get_conversation(conv_id)  # type: ignore[return-value]

    def get_conversation(
        self, conversation_id: str, user_id: str | None = None
    ) -> dict[str, Any] | None:
        with self._connect() as conn:
            if user_id is None:
                row = conn.execute(
                    "SELECT * FROM conversations WHERE id = ?", (conversation_id,)
                ).fetchone()
            else:
                row = conn.execute(
                    "SELECT * FROM conversations WHERE id = ? AND user_id = ?",
                    (conversation_id, user_id),
                ).fetchone()
        return dict(row) if row else None

    def list_conversations(self, user_id: str | None = None) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if user_id:
                rows = conn.execute(
                    "SELECT * FROM conversations WHERE user_id = ? ORDER BY updated_at DESC",
                    (user_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM conversations ORDER BY updated_at DESC"
                ).fetchall()
        return [dict(row) for row in rows]

    def update_conversation(
        self,
        conversation_id: str,
        *,
        title: str | None = None,
        model: str | None = None,
        memory_mode: str | None = None,
        user_id: str | None = None,
    ) -> dict[str, Any] | None:
        fields: list[str] = []
        values: list[Any] = []
        if title is not None:
            fields.append("title = ?")
            values.append(title)
        if model is not None:
            fields.append("model = ?")
            values.append(model)
        if memory_mode is not None:
            fields.append("memory_mode = ?")
            values.append(memory_mode)
        if not fields:
            return self.get_conversation(conversation_id, user_id=user_id)

        fields.append("updated_at = ?")
        values.append(_utc_now())
        values.append(conversation_id)
        where = "id = ?"
        if user_id is not None:
            where += " AND user_id = ?"
            values.append(user_id)

        with self._connect() as conn:
            conn.execute(
                f"UPDATE conversations SET {', '.join(fields)} WHERE {where}",
                values,
            )
        return self.get_conversation(conversation_id, user_id=user_id)

    def delete_conversation(
        self, conversation_id: str, user_id: str | None = None
    ) -> bool:
        with self._connect() as conn:
            if user_id is None:
                cursor = conn.execute(
                    "DELETE FROM conversations WHERE id = ?", (conversation_id,)
                )
            else:
                cursor = conn.execute(
                    "DELETE FROM conversations WHERE id = ? AND user_id = ?",
                    (conversation_id, user_id),
                )
        return cursor.rowcount > 0

    def list_messages(self, conversation_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM messages WHERE conversation_id = ? ORDER BY created_at ASC",
                (conversation_id,),
            ).fetchall()
        result: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            item["recalled_memories"] = json.loads(item["recalled_memories"])
            item["learned_memories"] = json.loads(item["learned_memories"])
            result.append(item)
        return result

    def add_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        *,
        recalled_memories: list[dict[str, Any]] | None = None,
        learned_memories: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        msg_id = str(uuid.uuid4())
        now = _utc_now()
        recalled_json = json.dumps(recalled_memories or [])
        learned_json = json.dumps(learned_memories or [])
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO messages (
                    id, conversation_id, role, content, recalled_memories, learned_memories, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (msg_id, conversation_id, role, content, recalled_json, learned_json, now),
            )
            conn.execute(
                "UPDATE conversations SET updated_at = ? WHERE id = ?",
                (now, conversation_id),
            )
        return {
            "id": msg_id,
            "conversation_id": conversation_id,
            "role": role,
            "content": content,
            "recalled_memories": recalled_memories or [],
            "learned_memories": learned_memories or [],
            "created_at": now,
        }

    def list_users(self) -> list[str]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT DISTINCT user_id FROM conversations ORDER BY user_id ASC"
            ).fetchall()
        users = [row["user_id"] for row in rows]
        if "default_user" not in users:
            users.insert(0, "default_user")
        return users

