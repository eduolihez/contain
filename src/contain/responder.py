"""What Contain does once a compromised account is spotted."""

from __future__ import annotations

import logging
from typing import Protocol

from discord.utils import escape_markdown, escape_mentions

from contain.detector import Hit
from contain.settings import DEFAULTS, GuildSettings
from contain.store import Store

log = logging.getLogger(__name__)

TIMEOUT_MINUTES = DEFAULTS.timeout_minutes


def span(seconds: int) -> str:
    """A length of time as people say it: "60 minutes", "2 hours 30 minutes", "28 days"."""
    units = [("day", 86400), ("hour", 3600), ("minute", 60), ("second", 1)]
    while len(units) > 1 and seconds < 2 * units[0][1]:
        units.pop(0)  # "60 minutes" rather than "1 hour"
    parts = []
    for name, size in units:
        count, seconds = divmod(seconds, size)
        if count:
            parts.append(f"{count} {name}{'' if count == 1 else 's'}")
    return " ".join(parts)


def _intro(server: str | None) -> str:
    where = f"in **{_clean(server)}**" if server else "in a server you are in"
    return f"Hi, this is Contain, the security bot {where}."


def _clean(server: str) -> str:
    """Server names are chosen by their owners: no formatting, links or pings in our DMs."""
    plain = server.replace("://", ":\u200b//")  # a zero-width space stops auto-linking
    return escape_mentions(escape_markdown(plain))


def _ask_a_moderator(server: str | None) -> str:
    who = f"**{_clean(server)}**" if server else "that server"
    return (
        "The timeout ends on its own. If you need it lifted sooner, send a direct message "
        f"to a moderator of {who}."
    )


def recovery_dm(server: str | None, minutes: int = TIMEOUT_MINUTES) -> str:
    return (
        f"{_intro(server)}\n\n"
        "Your account just posted the same message in several channels there. That usually "
        "means someone else is using it, so I removed the messages and timed you out for "
        f"{span(minutes * 60)}. You have not been banned.\n\n"
        "If you didn't post them:\n"
        "1. Change your Discord password.\n"
        "2. Log out of all devices (User Settings > Devices).\n"
        "3. Turn on 2FA with an authenticator app.\n\n"
        f"{_ask_a_moderator(server)}"
    )


def scam_dm(server: str | None, minutes: int = TIMEOUT_MINUTES) -> str:
    return (
        f"{_intro(server)}\n\n"
        "Your account posted a link to a known scam site there, so I removed the message and "
        f"timed you out for {span(minutes * 60)}. You have not been banned.\n\n"
        "If you opened that link or didn't post it yourself, change your Discord password, "
        "log out of all devices (User Settings > Devices) and turn on 2FA with an "
        "authenticator app.\n\n"
        f"{_ask_a_moderator(server)}"
    )


def honeypot_dm(server: str | None) -> str:
    return (
        f"{_intro(server)}\n\n"
        "Your account wrote in the honeypot channel, a trap that members are told not to use. "
        "Most accounts that post there are hacked or automated, so I'm removing you from the "
        "server. This is not a ban.\n\n"
        "If it was a mistake, you can rejoin with a new invite. If you didn't write anything, "
        "change your Discord password, log out of all devices (User Settings > Devices) and "
        "turn on 2FA with an authenticator app."
    )


def _kick_limit(settings: GuildSettings) -> str:
    return f"{settings.kick_limit} kicks within {span(settings.kick_window_minutes * 60)}"


def ban_dm(server: str | None, settings: GuildSettings) -> str:
    return (
        f"{_intro(server)}\n\n"
        f"Your account reached the limit of {_kick_limit(settings)}, so it is now banned from "
        "the server.\n\n"
        "If someone else was using it, change your Discord password, log out of all devices "
        "(User Settings > Devices) and turn on 2FA with an authenticator app. Only the "
        "server's moderators can lift the ban."
    )


class Actions(Protocol):
    def server_name(self, guild_id: int) -> str | None: ...
    async def timeout(self, guild_id: int, user_id: int, minutes: int) -> None: ...
    async def delete_message(self, channel_id: int, message_id: int) -> None: ...
    async def dm(self, user_id: int, text: str) -> None: ...
    async def alert(self, guild_id: int, text: str) -> None: ...
    async def kick(self, guild_id: int, user_id: int) -> None: ...
    async def ban(self, guild_id: int, user_id: int, reason: str) -> None: ...
    async def can_ban(self, guild_id: int, user_id: int) -> bool: ...
    async def is_bot(self, user_id: int) -> bool: ...


def is_exempt(*, is_bot: bool, is_webhook: bool, can_moderate: bool) -> bool:
    return is_bot or is_webhook or can_moderate


async def respond(
    hit: Hit, *, actions: Actions, store: Store, now: float,
    settings: GuildSettings = DEFAULTS,
) -> str:
    failed: list[str] = []

    async def step(name: str, coro) -> None:
        try:
            await coro
        except Exception:  # noqa: BLE001 - one failed step must not skip the rest
            log.warning("step %s failed", name)
            failed.append(name)

    await step("timeout", actions.timeout(
        hit.guild_id, hit.user_id, settings.timeout_minutes))
    for channel_id, message_id in hit.message_ids:
        await step("delete", actions.delete_message(channel_id, message_id))
    build_dm = scam_dm if hit.reason == "scam-link" else recovery_dm
    text = build_dm(actions.server_name(hit.guild_id), settings.timeout_minutes)
    await step("dm", actions.dm(hit.user_id, text))

    label = "partial" if failed else "timeout+delete"
    store.record_incident(hit, action=label, created_at=now)

    if hit.reason == "scam-link":
        text = f"Scam link removed: <@{hit.user_id}> posted a known scam link. Action: {label}."
    else:
        text = (
            f"Compromised account suspected: <@{hit.user_id}> posted the same message in "
            f"{len(hit.channel_ids)} channels within "
            f"{span(settings.spam_window_seconds)}. Action: {label}."
        )
    if failed:
        text += " Failed steps: " + ", ".join(dict.fromkeys(failed)) + "."
    try:
        await actions.alert(hit.guild_id, text)
    except Exception:  # noqa: BLE001
        log.warning("could not post the moderator alert")
    return label


async def respond_honeypot(
    guild_id: int, user_id: int, channel_id: int, message_id: int,
    *, actions: Actions, store: Store, now: float, settings: GuildSettings = DEFAULTS,
) -> str:
    """Someone wrote in the trap channel: delete, explain by DM, then kick.

    When this kick would be the one that gets them banned, ban them straight away.
    """
    failed: list[str] = []
    since = now - settings.kick_window_minutes * 60
    ban = (settings.kick_ban
           and store.count_kicks(guild_id, user_id, since=since) + 1 >= settings.kick_limit
           and await actions.can_ban(guild_id, user_id))

    async def step(name: str, coro) -> None:
        try:
            await coro
        except Exception:  # noqa: BLE001 - one failed step must not skip the rest
            log.warning("step %s failed", name)
            failed.append(name)

    await step("delete", actions.delete_message(channel_id, message_id))
    server = actions.server_name(guild_id)
    text = ban_dm(server, settings) if ban else honeypot_dm(server)
    await step("dm", actions.dm(user_id, text))  # before the kick: no shared server after
    if ban:
        await step("ban", actions.ban(
            guild_id, user_id, f"Contain: honeypot, {_kick_limit(settings)}"))
    if ban and "ban" not in failed:
        store.forget_kicks(guild_id, user_id)
    else:
        await step("kick", actions.kick(guild_id, user_id))
    label = "partial" if failed else "honeypot-ban" if ban else "honeypot-kick"
    hit = Hit(guild_id, user_id, "honeypot", (channel_id,), ((channel_id, message_id),),
              reason="honeypot")
    store.record_incident(hit, action=label, created_at=now)
    text = f"Honeypot triggered: <@{user_id}> wrote in the trap channel. Action: {label}."
    if ban:
        text += f" They reached the limit of {_kick_limit(settings)}."
    if failed:
        text += " Failed steps: " + ", ".join(dict.fromkeys(failed)) + "."
    try:
        await actions.alert(guild_id, text)
    except Exception:  # noqa: BLE001
        log.warning("could not post the moderator alert")
    return label


async def respond_repeat_kicks(
    guild_id: int, user_id: int, *, actions: Actions, store: Store, now: float,
    settings: GuildSettings,
) -> str:
    """The account was kicked too many times. It is already out, so ban first, then explain."""
    limit = _kick_limit(settings)
    text = f"<@{user_id}> reached the limit of {limit}."
    try:
        await actions.ban(guild_id, user_id, f"Contain: {limit}")
    except Exception:  # noqa: BLE001 - moderators need to know that nobody was banned
        log.warning("could not ban after repeated kicks")
        label = "partial"
        text += " I could not ban them: check that I have the Ban Members permission."
    else:
        label = "repeat-kick-ban"
        text += f" Action: {label}."
        store.forget_kicks(guild_id, user_id)
        try:
            await actions.dm(user_id, ban_dm(actions.server_name(guild_id), settings))
        except Exception:  # noqa: BLE001 - normal once they share no server with Contain
            text += " My DM explaining why did not reach them."
    hit = Hit(guild_id, user_id, "repeat-kicks", (), (), reason="repeat-kicks")
    store.record_incident(hit, action=label, created_at=now)
    try:
        await actions.alert(guild_id, text)
    except Exception:  # noqa: BLE001
        log.warning("could not post the moderator alert")
    return label
