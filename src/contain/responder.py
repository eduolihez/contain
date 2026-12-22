"""What Contain does once a compromised account is spotted."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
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


@dataclass(frozen=True)
class Power:
    """What a member can do in the server, as far as Contain can change it."""

    is_bot: bool = False
    removable: tuple[int, ...] = ()  # role IDs
    kept: tuple[str, ...] = ()  # names of powerful roles Contain cannot remove
    everyone: tuple[str, ...] = ()  # dangerous permissions of the @everyone role


class Actions(Protocol):
    def server_name(self, guild_id: int) -> str | None: ...
    def owner_id(self, guild_id: int) -> int | None: ...
    async def power(self, guild_id: int, user_id: int) -> Power: ...
    async def remove_roles(
        self, guild_id: int, user_id: int, role_ids: tuple[int, ...]) -> None: ...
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


RECOVERY_STEPS = (
    "1. Change your Discord password.\n"
    "2. Log out of all devices (User Settings > Devices).\n"
    "3. Turn on 2FA with an authenticator app."
)


def _and(parts: list[str]) -> str:
    return " and ".join(filter(None, (", ".join(parts[:-1]), parts[-1])))


def _what_happened(hit: Hit, settings: GuildSettings) -> str:
    if hit.reason == "mod-actions":
        return (f"made {settings.mod_action_limit} bans, kicks or deletions within "
                f"{span(settings.mod_window_seconds)}")
    if hit.reason == "scam-link":
        return "posted a link to a known scam site"
    return (f"posted the same message in {len(hit.channel_ids)} channels within "
            f"{span(settings.spam_window_seconds)}")


def moderator_dm(server: str | None, what: str, done: list[str], *, roles_removed: bool) -> str:
    """`done` holds only the steps that worked."""
    text = (
        f"{_intro(server)}\n\n"
        f"Your account just {what}. That can mean someone else is using it, so I "
        f"{_and(done or ['told the server owner'])}. You have not been banned.\n\n"
        f"If it wasn't you:\n{RECOVERY_STEPS}"
    )
    if roles_removed:
        text += ("\n\nOnce the account is yours again, ask the server owner or an "
                 "administrator to give your roles back.")
    return text


async def notify_owner(actions: Actions, guild_id: int, actor_id: int, what: str) -> None:
    """A hacked administrator could undo the protection quietly, so the owner hears about it."""
    owner_id = actions.owner_id(guild_id)
    if owner_id is None or owner_id == actor_id:
        return
    text = (f"{_intro(actions.server_name(guild_id))}\n\n<@{actor_id}> {what}. "
            "If you didn't expect that, check their account.")
    try:
        await actions.dm(owner_id, text)
    except Exception:  # noqa: BLE001 - the change is already made
        log.warning("could not tell the server owner about a change")


# How long more messages from an account that was just locked are only deleted.
QUIET_SECONDS = 60
MESSAGE_LIMIT = 2000
NAMED_ROLES = 5


def _role_names(names: tuple[str, ...]) -> str:
    shown = [_clean(n) for n in names[:NAMED_ROLES]]
    if len(names) > NAMED_ROLES:
        shown.append(f"and {len(names) - NAMED_ROLES} more")
    return ", ".join(shown)


async def respond_moderator(
    hit: Hit, *, actions: Actions, store: Store, now: float, settings: GuildSettings,
    on_unlocked: Callable[[], None] | None = None,
) -> str | None:
    """A moderator's account looks hacked: take its power away first, then tidy up and tell.
    `on_unlocked` is called if the roles or the timeout could not be applied."""
    async with store.account_lock(hit.guild_id, hit.user_id):
        return await _lock_moderator(
            hit, actions=actions, store=store, now=now, settings=settings,
            on_unlocked=on_unlocked)


async def _lock_moderator(
    hit: Hit, *, actions: Actions, store: Store, now: float, settings: GuildSettings,
    on_unlocked: Callable[[], None] | None,
) -> str | None:
    guild_id, user_id = hit.guild_id, hit.user_id
    owner_id, server = actions.owner_id(guild_id), actions.server_name(guild_id)
    is_owner = user_id == owner_id
    what, length = _what_happened(hit, settings), span(settings.timeout_minutes * 60)
    failed: list[str] = []

    async def step(name: str, coro) -> bool:
        try:
            await coro
        except Exception:  # noqa: BLE001 - one failed step must not skip the rest
            log.warning("step %s failed", name)
            failed.append(name)
            return False
        return True

    power, roles_removed, timed_out = Power(), False, False
    if not is_owner:
        try:
            power = await actions.power(guild_id, user_id)
        except Exception:  # noqa: BLE001 - the timeout and the alert can still work
            log.warning("could not read a moderator's roles")
            failed.append("roles")
        if power.is_bot:
            return None
    last = store.locked_at.get((guild_id, user_id))
    if (hit.message_ids and last is not None and 0 <= now - last < QUIET_SECONDS
            and not power.removable and "roles" not in failed):
        for channel_id, message_id in hit.message_ids:
            await step("delete", actions.delete_message(channel_id, message_id))
        return "already-locked"
    if not is_owner:
        if power.removable:
            try:
                store.save_roles(guild_id, user_id, power.removable, now=now)
            except Exception:  # noqa: BLE001 - never remove what could not be given back
                log.warning("could not save a moderator's roles")
                failed.append("roles")
            else:
                roles_removed = await step(
                    "roles", actions.remove_roles(guild_id, user_id, power.removable))
        # Second, because Discord refuses to time out anyone who is still an administrator.
        timed_out = await step(
            "timeout", actions.timeout(guild_id, user_id, settings.timeout_minutes))
    deleted = [await step("delete", actions.delete_message(channel_id, message_id))
               for channel_id, message_id in hit.message_ids]
    cleaned = bool(deleted) and all(deleted)

    if not is_owner:
        done = [text for ok, text in (
            (cleaned, "deleted the messages"), (roles_removed, "removed the roles I could" if power.kept else "removed your roles"),
            (timed_out, f"timed you out for {length}")) if ok]
        await step("dm", actions.dm(
            user_id, moderator_dm(server, what, done, roles_removed=roles_removed)))

    done = [text for ok, text in (
        (cleaned, "deleted the messages"), (roles_removed, "removed the roles I could" if power.kept else "removed their roles"),
        (timed_out, f"timed them out for {length}")) if ok]
    text = f"This account may be hacked: <@{user_id}> {what}."
    if done:
        text += f" I {_and(done)}."
    if is_owner:
        text += " They are the server owner, so I can't remove their roles or time them out."
    if "roles" in failed:
        text += " I could not remove their roles. Remove them by hand now."
    if power.kept:
        text += (" They still have these roles, which I can't remove: "
                 f"{_role_names(power.kept)}.")
    if power.everyone:
        text += (f" @\u200beveryone also has {', '.join(power.everyone)}, which I can't remove. "
                 "Take that away in Server Settings > Roles.")
    if failed:
        text += " Failed steps: " + ", ".join(dict.fromkeys(failed)) + "."
    if roles_removed:
        text += " When the account is safe again, /restore gives the roles back."

    label = "alert-only" if is_owner else "partial" if failed or power.kept else "mod-lock"
    store.locked_at[(guild_id, user_id)] = now
    if on_unlocked and {"roles", "timeout"} & set(failed):
        on_unlocked()
    try:
        store.record_incident(hit, action=label, created_at=now)
    except Exception:  # noqa: BLE001 - the alert matters more than the record
        log.warning("could not record the incident")
    try:
        await actions.alert(guild_id, text[:MESSAGE_LIMIT])
    except Exception:  # noqa: BLE001
        log.warning("could not post the moderator alert")
    # Always by DM too: whoever has the account may be able to read or delete the alert.
    if owner_id is not None:
        extra = f"\n\nIf it wasn't you:\n{RECOVERY_STEPS}" if is_owner else ""
        try:
            await actions.dm(owner_id, f"{_intro(server)}\n\n{text}{extra}"[:MESSAGE_LIMIT])
        except Exception:  # noqa: BLE001
            log.warning("could not send the alert to the server owner")
    return label
