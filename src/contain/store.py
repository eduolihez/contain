"""SQLite log of incidents. Only hashes and metadata: there is no column for message text."""

from __future__ import annotations

import sqlite3

from contain.detector import Hit

_SCHEMA = """
CREATE TABLE IF NOT EXISTS incidents (
    id INTEGER PRIMARY KEY,
    guild_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    fingerprint TEXT NOT NULL,
    channel_ids TEXT NOT NULL,
    action TEXT NOT NULL,
    created_at REAL NOT NULL
)
"""


class Store:
    def __init__(self, path: str) -> None:
        self._db = sqlite3.connect(path)
        self._db.row_factory = sqlite3.Row
        self._db.execute(_SCHEMA)
        self._db.commit()

    def columns(self) -> list[str]:
        return [r["name"] for r in self._db.execute("PRAGMA table_info(incidents)")]

    def dump(self) -> list[str]:
        return list(self._db.iterdump())

    def record_incident(self, hit: Hit, *, action: str, created_at: float) -> int:
        cur = self._db.execute(
            "INSERT INTO incidents (guild_id, user_id, fingerprint, channel_ids, action, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (hit.guild_id, hit.user_id, hit.fingerprint,
             ",".join(map(str, hit.channel_ids)), action, created_at),
        )
        self._db.commit()
        return int(cur.lastrowid)

    def purge_older_than(self, *, now: float, retention_days: int) -> int:
        cur = self._db.execute(
            "DELETE FROM incidents WHERE created_at < ?", (now - retention_days * 86400.0,)
        )
        self._db.commit()
        return cur.rowcount

    def list_incidents(self, guild_id: int) -> list[dict]:
        rows = self._db.execute(
            "SELECT * FROM incidents WHERE guild_id = ? ORDER BY id", (guild_id,)
        )
        return [dict(r) for r in rows]
