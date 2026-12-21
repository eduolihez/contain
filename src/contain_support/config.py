"""Settings for the ticket bot, loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass

from contain.config import ConfigError


@dataclass(frozen=True)
class SupportConfig:
    token: str
    staff_role_ids: tuple[int, ...]
    log_channel_id: int | None
    retention_days: int


def load_config(env: dict[str, str] | None = None) -> SupportConfig:
    env = dict(os.environ) if env is None else env
    token = env.get("SUPPORT_DISCORD_TOKEN", "").strip()
    if not token:
        raise ConfigError("SUPPORT_DISCORD_TOKEN is not set")

    roles = env.get("SUPPORT_STAFF_ROLE_IDS", "").strip()
    channel = env.get("TICKET_LOG_CHANNEL_ID", "").strip()
    try:
        role_ids = tuple(int(part) for part in roles.split(",") if part.strip())
        log_channel = int(channel) if channel else None
        retention = int(env.get("RETENTION_DAYS", "30") or "30")
    except ValueError as exc:
        raise ConfigError(
            "SUPPORT_STAFF_ROLE_IDS, TICKET_LOG_CHANNEL_ID and RETENTION_DAYS must be integers"
        ) from exc
    if retention < 1:
        raise ConfigError("RETENTION_DAYS must be at least 1")

    return SupportConfig(
        token=token, staff_role_ids=role_ids, log_channel_id=log_channel,
        retention_days=retention,
    )
