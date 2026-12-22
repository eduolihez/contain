"""SQLite log of incidents. Only hashes and metadata: there is no column for message text."""

from __future__ import annotations

import sqlite3

from contain.detector import Hit
from contain.settings import GuildSettings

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

_HONEYPOT = """
CREATE TABLE IF NOT EXISTS honeypots (
    guild_id INTEGER PRIMARY KEY,
    channel_id INTEGER NOT NULL
)
"""

_SETTINGS = """
CREATE TABLE IF NOT EXISTS guild_settings (
    guild_id INTEGER PRIMARY KEY,
    data TEXT NOT NULL
)
"""


class Store:
    def __init__(self, path: str) -> None:
        self._db = sqlite3.connect(path)
        self._db.row_factory = sqlite3.Row
        self._db.execute(_SCHEMA)
        self._db.execute(_HONEYPOT)
        self._db.execute(_SETTINGS)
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

    def settings(self, guild_id: int) -> GuildSettings:
        row = self._db.execute(
            "SELECT data FROM guild_settings WHERE guild_id = ?", (guild_id,)
        ).fetchone()
        return GuildSettings.from_json(row["data"]) if row else GuildSettings()

    def save_settings(self, guild_id: int, settings: GuildSettings) -> None:
        self._db.execute(
            "INSERT INTO guild_settings (guild_id, data) VALUES (?, ?)"
            " ON CONFLICT(guild_id) DO UPDATE SET data = excluded.data",
            (guild_id, settings.to_json()),
        )
        self._db.commit()

    def set_honeypot(self, guild_id: int, channel_id: int) -> None:
        self._db.execute(
            "INSERT INTO honeypots (guild_id, channel_id) VALUES (?, ?)"
            " ON CONFLICT(guild_id) DO UPDATE SET channel_id = excluded.channel_id",
            (guild_id, channel_id),
        )
        self._db.commit()

    def honeypot_channel(self, guild_id: int) -> int | None:
        row = self._db.execute(
            "SELECT channel_id FROM honeypots WHERE guild_id = ?", (guild_id,)
        ).fetchone()
        return int(row["channel_id"]) if row else None

    def clear_honeypot(self, guild_id: int) -> None:
        self._db.execute("DELETE FROM honeypots WHERE guild_id = ?", (guild_id,))
        self._db.commit()
