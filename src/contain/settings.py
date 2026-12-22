"""Per-server settings. The defaults are what Contain does when nobody has changed anything."""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass, fields, replace

log = logging.getLogger(__name__)

LIMITS = {
    "spam_channels": (2, 10),
    "spam_window_seconds": (10, 600),
    "timeout_minutes": (1, 28 * 24 * 60),
    "kick_limit": (2, 10),
    "kick_window_minutes": (10, 30 * 24 * 60),
    "mod_action_limit": (2, 10),
    "mod_window_seconds": (10, 600),
}
SWITCHES = ("kick_ban", "mod_watch")


@dataclass(frozen=True)
class GuildSettings:
    spam_channels: int = 3
    spam_window_seconds: int = 60
    timeout_minutes: int = 60
    mod_log_channel_id: int | None = None
    kick_ban: bool = False  # ban an account that gets kicked kick_limit times in the window
    kick_limit: int = 3
    kick_window_minutes: int = 24 * 60
    mod_watch: bool = False  # treat moderators' accounts as hackable too
    mod_action_limit: int = 3
    mod_window_seconds: int = 60

    def __post_init__(self) -> None:
        for name, (low, high) in LIMITS.items():
            value = getattr(self, name)
            if type(value) is not int or not low <= value <= high:  # bool is an int: refuse it
                label = name.replace("_", " ")
                raise ValueError(f"{label} must be a whole number from {low} to {high}")
        for name in SWITCHES:
            if type(getattr(self, name)) is not bool:
                raise ValueError(f"{name.replace('_', ' ')} must be on or off")
        channel = self.mod_log_channel_id
        if channel is not None and (type(channel) is not int or channel <= 0):
            raise ValueError("mod log channel id must be a channel ID")

    def to_json(self) -> str:
        return json.dumps(asdict(self))

    @classmethod
    def from_json(cls, text: str) -> GuildSettings:
        """Read stored settings. Whatever is missing, unknown or invalid keeps its default."""
        settings = cls()
        try:
            data = json.loads(text)
        except ValueError:
            data = None
        if not isinstance(data, dict):
            log.warning("stored settings are unreadable: using the defaults")
            return settings
        for name in (f.name for f in fields(cls)):
            if name not in data:
                continue
            try:
                settings = replace(settings, **{name: data[name]})
            except ValueError as exc:
                log.warning("ignoring a stored setting: %s", exc)
        return settings


DEFAULTS = GuildSettings()
