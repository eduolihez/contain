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


class SpamDetector:
    def __init__(self, threshold: int = 3, window_seconds: float = 60.0) -> None:
        self.threshold = threshold
        self.window = window_seconds
        # Entries are (expiry, time, channel_id, message_id): each server has its own window.
        self._seen: dict[tuple[int, int, str], list[tuple[float, float, int, int]]] = {}
        self._silenced: dict[tuple[int, int, str], float] = {}  # key -> expiry

    def __len__(self) -> int:
        return len(self._seen)

    def forget(self, guild_id: int, user_id: int, fingerprint: str) -> None:
        """Start counting from nothing again, ending any silence after a hit."""
        key = (guild_id, user_id, fingerprint)
        self._seen.pop(key, None)
        self._silenced.pop(key, None)

    def _prune(self, now: float) -> None:
        for key in list(self._seen):
            kept = [e for e in self._seen[key] if now <= e[0]]
            if kept:
                self._seen[key] = kept
            else:
                del self._seen[key]
        for key in [k for k, expiry in self._silenced.items() if now > expiry]:
            del self._silenced[key]

    def observe(
        self, *, guild_id: int, user_id: int, channel_id: int, message_id: int,
        fingerprint: str, now: float, threshold: int | None = None, window: float | None = None,
    ) -> Hit | None:
        threshold = self.threshold if threshold is None else threshold
        window = self.window if window is None else window
        self._prune(now)
        key = (guild_id, user_id, fingerprint)
        if key in self._silenced:
            return None
        # The window may have been shortened since the earlier messages were seen.
        entries = [e for e in self._seen.get(key, []) if now - e[1] <= window]
        entries.append((now + window, now, channel_id, message_id))
        self._seen[key] = entries
        channels = list(dict.fromkeys(e[2] for e in entries))
        if len(channels) < threshold:
            return None
        self._silenced[key] = now + window
        del self._seen[key]
        return Hit(
            guild_id=guild_id, user_id=user_id, fingerprint=fingerprint,
            channel_ids=tuple(channels),
            message_ids=tuple((c, m) for _, _, c, m in entries),
        )
