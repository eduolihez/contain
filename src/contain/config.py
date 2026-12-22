"""Settings loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from urllib.parse import urlsplit


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class Config:
    token: str
    mod_log_channel_id: int | None
    retention_days: int
    panel_url: str | None = None
    panel_key: str | None = None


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

    url = env.get("PANEL_URL", "").strip().rstrip("/") or None
    key = env.get("BOT_API_KEY", "").strip() or None
    if (url is None) != (key is None):
        raise ConfigError("The web panel needs both PANEL_URL and BOT_API_KEY")
    if url and (urlsplit(url).scheme != "https" or not urlsplit(url).netloc):
        raise ConfigError("PANEL_URL must be an https:// address")
    if key and len(key) < 32:
        raise ConfigError("BOT_API_KEY must be at least 32 characters")

    return Config(token=token, mod_log_channel_id=channel_id, retention_days=retention,
                  panel_url=url, panel_key=key)
