"""Settings loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class Config:
    token: str
    mod_log_channel_id: int | None
    retention_days: int


def load_config(env: dict[str, str] | None = None) -> Config:
    env = dict(os.environ) if env is None else env
    token = env.get("DISCORD_TOKEN", "").strip()
    if not token:
        raise ConfigError("DISCORD_TOKEN is not set")

    channel = env.get("MOD_LOG_CHANNEL_ID", "").strip()
    try:
        channel_id = int(channel) if channel else None
        retention = int(env.get("RETENTION_DAYS", "30") or "30")
    except ValueError as exc:
        raise ConfigError("MOD_LOG_CHANNEL_ID and RETENTION_DAYS must be integers") from exc
    if retention < 1:
        raise ConfigError("RETENTION_DAYS must be at least 1")

    return Config(token=token, mod_log_channel_id=channel_id, retention_days=retention)
