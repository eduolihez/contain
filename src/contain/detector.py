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
        self._seen: dict[tuple[int, int, str], list[tuple[float, int, int]]] = {}
        self._silenced: dict[tuple[int, int, str], float] = {}

    def __len__(self) -> int:
        return len(self._seen)

    def _prune(self, now: float) -> None:
        for key in list(self._seen):
            kept = [e for e in self._seen[key] if now - e[0] <= self.window]
            if kept:
                self._seen[key] = kept
            else:
                del self._seen[key]
        for key in [k for k, t in self._silenced.items() if now - t > self.window]:
            del self._silenced[key]

    def observe(
        self, *, guild_id: int, user_id: int, channel_id: int, message_id: int,
        fingerprint: str, now: float,
    ) -> Hit | None:
        self._prune(now)
        key = (guild_id, user_id, fingerprint)
        if key in self._silenced:
            return None
        entries = self._seen.setdefault(key, [])
        entries.append((now, channel_id, message_id))
        channels = list(dict.fromkeys(c for _, c, _ in entries))
        if len(channels) < self.threshold:
            return None
        self._silenced[key] = now
        del self._seen[key]
        return Hit(
            guild_id=guild_id, user_id=user_id, fingerprint=fingerprint,
            channel_ids=tuple(channels),
            message_ids=tuple((c, m) for _, c, m in entries),
        )
