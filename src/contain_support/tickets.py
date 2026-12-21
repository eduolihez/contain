"""Pure ticket rules: categories, subject cleanup, thread names, who may open a ticket."""

from __future__ import annotations

import re

CATEGORIES = ("Setup", "Permissions", "AutoMod", "Incidents", "Other")
COOLDOWN_SECONDS = 60.0
SUBJECT_MAX = 100
THREAD_NAME_MAX = 100


def parse_category(value: str) -> str:
    wanted = value.strip().lower()
    for category in CATEGORIES:
        if category.lower() == wanted:
            return category
    raise ValueError(f"unknown category: {value!r}")


def clean_subject(text: str) -> str:
    subject = " ".join(text.split())[:SUBJECT_MAX].strip()
    if not subject:
        raise ValueError("subject is empty")
    return subject


def thread_name(number: int, username: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", username.lower()).strip("-") or "user"
    return f"ticket-{number:04d}-{slug}"[:THREAD_NAME_MAX].rstrip("-")


def open_refusal(*, has_open: bool, last_opened_at: float | None, now: float) -> str | None:
    """Return why the user cannot open a ticket right now, or None if they can."""
    if has_open:
        return "You already have an open ticket. Please use that one or ask staff to close it."
    if last_opened_at is not None and now - last_opened_at < COOLDOWN_SECONDS:
        return "Please wait a minute before opening another ticket."
    return None


def format_duration(seconds: float) -> str:
    minutes = int(seconds // 60)
    if minutes < 1:
        return "under a minute"
    days, rest = divmod(minutes, 1440)
    hours, mins = divmod(rest, 60)
    if days:
        return f"{days}d {hours}h" if hours else f"{days}d"
    if hours:
        return f"{hours}h {mins}m" if mins else f"{hours}h"
    return f"{mins}m"
