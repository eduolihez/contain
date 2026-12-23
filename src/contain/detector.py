"""Spot one member posting the same message in several channels, in memory only."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Hit:
    guild_id: int
    user_id: int
    fingerprint: str
    channel_ids: tuple[int, ...]
    message_ids: tuple[tuple[int, int], ...]  # (channel_id, message_id)
    reason: str = "cross-channel"


# How often forgotten entries are cleared out, and how many messages a server can hold.
PRUNE_SECONDS = 10.0
MAX_PER_GUILD = 5000


class SpamDetector:
    def __init__(
        self, threshold: int = 3, window_seconds: float = 60.0, max_per_guild: int = MAX_PER_GUILD,
    ) -> None:
        self.threshold = threshold
        self.window = window_seconds
        self.max_per_guild = max_per_guild
        # guild -> (user, fingerprint) -> entries, least recently seen first.
        # Entries are (expiry, time, channel_id, message_id): each server has its own window.
        self._seen: dict[int, dict[tuple[int, str], list[tuple[float, float, int, int]]]] = {}
        self._pruned_at = float("-inf")
        self._silenced: dict[tuple[int, int, str], float] = {}  # key -> expiry

    def __len__(self) -> int:
        return sum(len(seen) for seen in self._seen.values())

    def forget(self, guild_id: int, user_id: int, fingerprint: str) -> None:
        """Start counting from nothing again, ending any silence after a hit."""
        key = (guild_id, user_id, fingerprint)
        self._seen.get(guild_id, {}).pop((user_id, fingerprint), None)
        self._silenced.pop(key, None)

    def _prune(self, now: float) -> None:
        for guild_id, seen in list(self._seen.items()):
            for key in [k for k, entries in seen.items() if all(now > e[0] for e in entries)]:
                del seen[key]
            if not seen:
                del self._seen[guild_id]
        for key in [k for k, expiry in self._silenced.items() if now > expiry]:
            del self._silenced[key]

    def observe(
        self, *, guild_id: int, user_id: int, channel_id: int, message_id: int,
        fingerprint: str, now: float, threshold: int | None = None, window: float | None = None,
    ) -> Hit | None:
        threshold = self.threshold if threshold is None else threshold
        window = self.window if window is None else window
        if now - self._pruned_at >= PRUNE_SECONDS:
            self._prune(now)
            self._pruned_at = now
        key = (guild_id, user_id, fingerprint)
        if now <= self._silenced.get(key, float("-inf")):
            return None
        seen = self._seen.setdefault(guild_id, {})
        # The window may have been shortened since the earlier messages were seen.
        entries = [e for e in seen.pop((user_id, fingerprint), [])
                   if now <= e[0] and now - e[1] <= window]
        entries.append((now + window, now, channel_id, message_id))
        seen[user_id, fingerprint] = entries
        if len(seen) > self.max_per_guild:
            del seen[next(iter(seen))]
        channels = list(dict.fromkeys(e[2] for e in entries))
        if len(channels) < threshold:
            return None
        self._silenced[key] = now + window
        del seen[user_id, fingerprint]
        return Hit(
            guild_id=guild_id, user_id=user_id, fingerprint=fingerprint,
            channel_ids=tuple(channels),
            message_ids=tuple((c, m) for _, _, c, m in entries),
        )
