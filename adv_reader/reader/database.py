from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class AppDatabase:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        return connection

    def initialize(self) -> None:
        with self.connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS books (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    source_path TEXT NOT NULL,
                    source_type TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    scenario TEXT NOT NULL,
                    script_path TEXT NOT NULL,
                    original_sentence_count INTEGER NOT NULL,
                    llm_generated_node_count INTEGER NOT NULL,
                    original_text_ratio REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS reading_progress (
                    book_id TEXT PRIMARY KEY,
                    chapter_id TEXT NOT NULL,
                    node_index INTEGER NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS favorites (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    book_id TEXT NOT NULL,
                    node_id TEXT NOT NULL,
                    text TEXT NOT NULL,
                    note TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS save_slots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    book_id TEXT NOT NULL,
                    slot_number INTEGER NOT NULL,
                    label TEXT NOT NULL DEFAULT '',
                    chapter_id TEXT NOT NULL,
                    node_index INTEGER NOT NULL,
                    saved_at TEXT NOT NULL,
                    UNIQUE(book_id, slot_number)
                );
                """
            )

    def upsert_book(self, book: dict[str, Any]) -> None:
        now = datetime.now(timezone.utc).isoformat()
        payload = {**book, "created_at": book.get("created_at") or now}
        with self.connect() as connection:
            connection.execute(
                """
                INSERT INTO books (
                    id, title, source_path, source_type, created_at, scenario, script_path,
                    original_sentence_count, llm_generated_node_count, original_text_ratio
                ) VALUES (
                    :id, :title, :source_path, :source_type, :created_at, :scenario, :script_path,
                    :original_sentence_count, :llm_generated_node_count, :original_text_ratio
                )
                ON CONFLICT(id) DO UPDATE SET
                    title=excluded.title,
                    source_path=excluded.source_path,
                    source_type=excluded.source_type,
                    scenario=excluded.scenario,
                    script_path=excluded.script_path,
                    original_sentence_count=excluded.original_sentence_count,
                    llm_generated_node_count=excluded.llm_generated_node_count,
                    original_text_ratio=excluded.original_text_ratio
                """,
                payload,
            )

    def list_books(self) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute("SELECT * FROM books ORDER BY created_at DESC").fetchall()
        return [dict(row) for row in rows]

    def get_book(self, book_id: str) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute("SELECT * FROM books WHERE id = ?", (book_id,)).fetchone()
        return dict(row) if row else None

    def save_progress(self, book_id: str, chapter_id: str, node_index: int) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self.connect() as connection:
            connection.execute(
                """
                INSERT INTO reading_progress (book_id, chapter_id, node_index, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(book_id) DO UPDATE SET
                    chapter_id=excluded.chapter_id,
                    node_index=excluded.node_index,
                    updated_at=excluded.updated_at
                """,
                (book_id, chapter_id, node_index, now),
            )

    def get_progress(self, book_id: str) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT chapter_id, node_index FROM reading_progress WHERE book_id = ?",
                (book_id,),
            ).fetchone()
        return dict(row) if row else None

    def add_favorite(self, book_id: str, node_id: str, text: str, note: str = "") -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self.connect() as connection:
            connection.execute(
                "INSERT INTO favorites (book_id, node_id, text, note, created_at) VALUES (?, ?, ?, ?, ?)",
                (book_id, node_id, text, note, now),
            )

    def list_favorites(self, book_id: str) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT book_id, node_id, text, note, created_at FROM favorites WHERE book_id = ? ORDER BY created_at DESC",
                (book_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def set_setting(self, key: str, value: Any) -> None:
        serialized = json.dumps(value, ensure_ascii=False)
        with self.connect() as connection:
            connection.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, serialized),
            )

    def get_setting(self, key: str, default: Any = None) -> Any:
        with self.connect() as connection:
            row = connection.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return json.loads(row["value"]) if row else default

    # ─── save slots ─────────────────────────────────────────────

    def save_slot(
        self, book_id: str, slot_number: int, chapter_id: str,
        node_index: int, label: str = "",
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self.connect() as connection:
            connection.execute(
                """
                INSERT INTO save_slots (book_id, slot_number, label, chapter_id, node_index, saved_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(book_id, slot_number) DO UPDATE SET
                    label=excluded.label,
                    chapter_id=excluded.chapter_id,
                    node_index=excluded.node_index,
                    saved_at=excluded.saved_at
                """,
                (book_id, slot_number, label, chapter_id, node_index, now),
            )

    def load_slot(self, book_id: str, slot_number: int) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT book_id, slot_number, label, chapter_id, node_index, saved_at "
                "FROM save_slots WHERE book_id = ? AND slot_number = ?",
                (book_id, slot_number),
            ).fetchone()
        return dict(row) if row else None

    def list_slots(self, book_id: str) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT book_id, slot_number, label, chapter_id, node_index, saved_at "
                "FROM save_slots WHERE book_id = ? ORDER BY slot_number",
                (book_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def delete_slot(self, book_id: str, slot_number: int) -> None:
        with self.connect() as connection:
            connection.execute(
                "DELETE FROM save_slots WHERE book_id = ? AND slot_number = ?",
                (book_id, slot_number),
            )
