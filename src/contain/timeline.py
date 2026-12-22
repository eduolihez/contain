"""Pure timeline logic for /incident: merge Contain's own log with audit-log entries."""

from __future__ import annotations

from dataclasses import dataclass

LABELS = {"contain": "Contain", "audit": "Audit log"}
MAX_CHARS = 4000
OTHER_INCIDENTS = {  # by fingerprint; the rest are messages
    "repeat-kicks": "Too many kicks",
    "mod-actions": "Too many moderator actions",
}


@dataclass(frozen=True)
class Event:
    ts: float
    source: str  # "contain" or "audit"
    text: str


def incident_events(incidents: list[dict], *, user_id: int) -> list[Event]:
    events = []
    for row in incidents:
        if row["user_id"] != user_id:
            continue
        n = len([c for c in str(row["channel_ids"]).split(",") if c])
        text = f"Compromised-account response ({row['action']}), {n} channels"
        if row["fingerprint"] in OTHER_INCIDENTS:
            text = f"{OTHER_INCIDENTS[row['fingerprint']]} ({row['action']})"
        events.append(Event(row["created_at"], "contain", text))
    return events


def build_timeline(contain: list[Event], audit: list[Event], limit: int = 25) -> list[Event]:
    merged = sorted([*contain, *audit], key=lambda e: e.ts, reverse=True)
    return merged[:limit]


def render(events: list[Event]) -> str:
    if not events:
        return "No events found for this member."
    lines = [f"<t:{int(e.ts)}:R> **{LABELS.get(e.source, e.source)}**: {e.text}" for e in events]
    out = ""
    for line in lines:
        if len(out) + len(line) + 1 > MAX_CHARS:
            break
        out += line + "\n"
    return out.rstrip()
