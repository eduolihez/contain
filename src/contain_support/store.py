"""SQLite log of tickets. Only metadata: there is no column for subjects or messages."""

from __future__ import annotations

import sqlite3

_SCHEMA = """
CREATE TABLE IF NOT EXISTS tickets (
    id INTEGER PRIMARY KEY,
    guild_id INTEGER NOT NULL,
    number INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    thread_id INTEGER,
    category TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',
    claimed_by INTEGER,
    closed_by INTEGER,
    opened_at REAL NOT NULL,
    closed_at REAL,
    UNIQUE (guild_id, number)
)
"""


class TicketStore:
    def __init__(self, path: str) -> None:
        self._db = sqlite3.connect(path)
        self._db.row_factory = sqlite3.Row
        self._db.execute(_SCHEMA)
        self._db.commit()

    def columns(self) -> list[str]:
        return [r["name"] for r in self._db.execute("PRAGMA table_info(tickets)")]

    def open_ticket(self, *, guild_id: int, user_id: int, category: str, opened_at: float) -> int:
        row = self._db.execute(
            "SELECT COALESCE(MAX(number), 0) + 1 AS n FROM tickets WHERE guild_id = ?",
            (guild_id,),
        ).fetchone()
        number = int(row["n"])
        self._db.execute(
            "INSERT INTO tickets (guild_id, number, user_id, category, opened_at)"
            " VALUES (?, ?, ?, ?, ?)",
            (guild_id, number, user_id, category, opened_at),
        )
        self._db.commit()
        return number

    def set_thread(self, guild_id: int, number: int, *, thread_id: int) -> None:
        self._db.execute(
            "UPDATE tickets SET thread_id = ? WHERE guild_id = ? AND number = ?",
            (thread_id, guild_id, number),
        )
        self._db.commit()

    def open_for_user(self, guild_id: int, user_id: int) -> dict | None:
        row = self._db.execute(
            "SELECT * FROM tickets WHERE guild_id = ? AND user_id = ? AND status = 'open'",
            (guild_id, user_id),
        ).fetchone()
        return dict(row) if row else None

    def by_thread(self, thread_id: int) -> dict | None:
        row = self._db.execute(
            "SELECT * FROM tickets WHERE thread_id = ?", (thread_id,)
        ).fetchone()
        return dict(row) if row else None

    def last_opened_at(self, guild_id: int, user_id: int) -> float | None:
        row = self._db.execute(
            "SELECT MAX(opened_at) AS t FROM tickets WHERE guild_id = ? AND user_id = ?",
            (guild_id, user_id),
        ).fetchone()
        return row["t"]

    def claim(self, thread_id: int, *, staff_id: int) -> bool:
        cur = self._db.execute(
            "UPDATE tickets SET claimed_by = ? WHERE thread_id = ? AND status = 'open'",
            (staff_id, thread_id),
        )
        self._db.commit()
        return cur.rowcount > 0

    def close_ticket(self, thread_id: int, *, closed_by: int, closed_at: float) -> dict | None:
        cur = self._db.execute(
            "UPDATE tickets SET status = 'closed', closed_by = ?, closed_at = ?"
            " WHERE thread_id = ? AND status = 'open'",
            (closed_by, closed_at, thread_id),
        )
        self._db.commit()
        return self.by_thread(thread_id) if cur.rowcount else None

    def purge_closed_older_than(self, *, now: float, retention_days: int) -> int:
        cur = self._db.execute(
            "DELETE FROM tickets WHERE status = 'closed' AND closed_at < ?",
            (now - retention_days * 86400.0,),
        )
        self._db.commit()
        return cur.rowcount

    def discard(self, guild_id: int, number: int) -> None:
        """Forget a ticket whose thread could not be created."""
        self._db.execute(
            "DELETE FROM tickets WHERE guild_id = ? AND number = ? AND thread_id IS NULL",
            (guild_id, number),
        )
        self._db.commit()
