"""SQLite log of incidents. Only hashes and metadata: there is no column for message text."""

from __future__ import annotations

import asyncio
import json
import sqlite3
from weakref import WeakValueDictionary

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

_KICKS = """
CREATE TABLE IF NOT EXISTS kicks (
    entry_id INTEGER PRIMARY KEY,
    guild_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    created_at REAL NOT NULL
)
"""

_SAVED_ROLES = """
CREATE TABLE IF NOT EXISTS saved_roles (
    guild_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    role_ids TEXT NOT NULL,
    created_at REAL NOT NULL,
    PRIMARY KEY (guild_id, user_id)
)
"""

# Answers to changes asked in the web panel, so a change is never applied twice.
_PANEL_RESULTS = """
CREATE TABLE IF NOT EXISTS panel_results (
    change_id INTEGER PRIMARY KEY,
    request TEXT NOT NULL,
    status TEXT NOT NULL,
    text TEXT NOT NULL,
    created_at REAL NOT NULL
)
"""

MERGE_SECONDS = 24 * 60 * 60


class Store:
    def __init__(self, path: str) -> None:
        # In memory only. One moderator account is locked or restored at a time.
        self.locked_at: dict[tuple[int, int], float] = {}
        # Accounts the honeypot is dealing with right now.
        self.trapping: set[tuple[int, int]] = set()
        # Accounts Contain could not stop, and when moderators were last told about them,
        # per kind of incident: one failing must not silence the other.
        self.reported: dict[tuple[int, int, str], float] = {}
        self._account_locks: WeakValueDictionary = WeakValueDictionary()
        self._db = sqlite3.connect(path)
        self._db.row_factory = sqlite3.Row
        self._db.execute(_SCHEMA)
        self._db.execute(_HONEYPOT)
        self._db.execute(_SETTINGS)
        self._db.execute(_KICKS)
        self._db.execute(_SAVED_ROLES)
        self._db.execute(_PANEL_RESULTS)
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
        oldest = (now - retention_days * 86400.0,)
        removed = sum(
            self._db.execute(f"DELETE FROM {table} WHERE created_at < ?", oldest).rowcount
            for table in ("incidents", "kicks", "saved_roles", "panel_results")
        )
        self._db.commit()
        return removed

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
        if not settings.kick_ban:
            self._db.execute("DELETE FROM kicks WHERE guild_id = ?", (guild_id,))
        self._db.commit()

    def record_kick(self, entry_id: int, guild_id: int, user_id: int, created_at: float) -> bool:
        """False when this audit log entry was already recorded."""
        cur = self._db.execute(
            "INSERT OR IGNORE INTO kicks (entry_id, guild_id, user_id, created_at)"
            " VALUES (?, ?, ?, ?)", (entry_id, guild_id, user_id, created_at),
        )
        self._db.commit()
        return cur.rowcount == 1

    def count_kicks(self, guild_id: int, user_id: int, *, since: float) -> int:
        return self._db.execute(
            "SELECT COUNT(*) FROM kicks WHERE guild_id = ? AND user_id = ? AND created_at >= ?",
            (guild_id, user_id, since),
        ).fetchone()[0]

    def saved_roles(self, guild_id: int, user_id: int) -> tuple[int, ...]:
        row = self._db.execute(
            "SELECT role_ids FROM saved_roles WHERE guild_id = ? AND user_id = ?",
            (guild_id, user_id),
        ).fetchone()
        return tuple(json.loads(row[0])) if row else ()

    def save_roles(
        self, guild_id: int, user_id: int, role_ids: tuple[int, ...], *, now: float,
    ) -> None:
        """Add to what was saved today: a second lock must not lose the roles of the first one.
        Anything older is replaced, so /restore never brings back roles taken away since."""
        row = self._db.execute(
            "SELECT created_at FROM saved_roles WHERE guild_id = ? AND user_id = ?",
            (guild_id, user_id)).fetchone()
        recent = row is not None and now - row[0] <= MERGE_SECONDS
        old = self.saved_roles(guild_id, user_id) if recent else ()
        merged = dict.fromkeys((*old, *role_ids))
        self._db.execute(
            "INSERT OR REPLACE INTO saved_roles (guild_id, user_id, role_ids, created_at)"
            " VALUES (?, ?, ?, ?)", (guild_id, user_id, json.dumps(list(merged)), now),
        )
        self._db.commit()

    def keep_saved_roles(self, guild_id: int, user_id: int, role_ids: tuple[int, ...]) -> None:
        """Keep only these; the date stays, so the retention period does not start again."""
        who = (guild_id, user_id)
        if role_ids:
            self._db.execute(
                "UPDATE saved_roles SET role_ids = ? WHERE guild_id = ? AND user_id = ?",
                (json.dumps(list(role_ids)), *who))
        else:
            self._db.execute(
                "DELETE FROM saved_roles WHERE guild_id = ? AND user_id = ?", who)
        self._db.commit()

    def change_result(self, change_id: int, request: str) -> tuple[str, str] | None:
        """(status, text) already given to this exact request, or None."""
        row = self._db.execute(
            "SELECT status, text FROM panel_results WHERE change_id = ? AND request = ?",
            (change_id, request)).fetchone()
        return (row["status"], row["text"]) if row else None

    def save_change_result(
        self, change_id: int, request: str, status: str, text: str, *, now: float,
    ) -> None:
        self._db.execute(
            "INSERT OR REPLACE INTO panel_results (change_id, request, status, text, created_at)"
            " VALUES (?, ?, ?, ?, ?)", (change_id, request, status, text, now))
        self._db.commit()

    def account_lock(self, guild_id: int, user_id: int) -> asyncio.Lock:
        return self._account_locks.setdefault((guild_id, user_id), asyncio.Lock())

    def forget_kicks(self, guild_id: int, user_id: int) -> None:
        self._db.execute(
            "DELETE FROM kicks WHERE guild_id = ? AND user_id = ?", (guild_id, user_id))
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
