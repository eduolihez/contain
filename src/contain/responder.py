"""What Contain does once a compromised account is spotted."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from contain.detector import Hit
from contain.messages import (
    AMBER,
    RED,
    Message,
    alert,
    ban_dm,
    clean,
    honeypot_dm,
    kick_limit,
    moderator_dm,
    owner_alert_dm,
    owner_notice_dm,
    recovery_dm,
    scam_dm,
    span,
)
from contain.settings import DEFAULTS, GuildSettings
from contain.store import Store

log = logging.getLogger(__name__)

# A slow invite must not leave a hacked account in the server.
INVITE_SECONDS = 5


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
    async def dm(self, user_id: int, message: Message) -> None: ...
    async def alert(self, guild_id: int, message: Message) -> None: ...
    async def invite(self, guild_id: int, *, avoid_channel_id: int) -> str | None: ...
    async def kick(self, guild_id: int, user_id: int) -> None: ...
    async def ban(self, guild_id: int, user_id: int, reason: str) -> None: ...
    async def can_ban(self, guild_id: int, user_id: int) -> bool: ...
    async def can_kick(self, guild_id: int, user_id: int) -> bool: ...
    async def is_bot(self, user_id: int) -> bool: ...


def _just_reported(store: Store, account: tuple[int, int, str], now: float) -> bool:
    last = store.reported.get(account)
    return last is not None and 0 <= now - last < QUIET_SECONDS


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
    account = (hit.guild_id, hit.user_id, "spam")
    if "timeout" in failed:
        if _just_reported(store, account, now):
            return "partial"
        store.reported[account] = now
    scam = hit.reason == "scam-link"
    build_dm = scam_dm if scam else recovery_dm
    await step("dm", actions.dm(
        hit.user_id, build_dm(actions.server_name(hit.guild_id), settings.timeout_minutes)))

    label = "partial" if failed else "timeout+delete"
    store.record_incident(hit, action=label, created_at=now)

    done = [text for name, text in (
        ("delete", "deleted the message" if scam else "deleted the messages"),
        ("timeout", f"timed them out for {span(settings.timeout_minutes * 60)}"),
        ("dm", "sent them a DM"),
    ) if name not in failed]
    try:
        await actions.alert(hit.guild_id, alert(
            "Scam link" if scam else "This account may be hacked",
            hit.user_id, _what_happened(hit, settings), done=done, failed=failed))
    except Exception:  # noqa: BLE001
        log.warning("could not post the moderator alert")
    return label


async def respond_honeypot(
    guild_id: int, user_id: int, channel_id: int, message_id: int,
    *, actions: Actions, store: Store, now: float, settings: GuildSettings = DEFAULTS,
) -> str:
    """Someone wrote in the trap channel: delete, explain by DM, then kick.

    When this kick would be the one that gets them banned, ban them straight away.
    A burst is handled once: while that runs, later messages are only deleted, so there
    is one DM, sent before the kick, and one invite.
    """
    account = (guild_id, user_id)
    if account in store.trapping:
        try:
            await actions.delete_message(channel_id, message_id)
        except Exception:  # noqa: BLE001
            log.warning("step delete failed")
        return "honeypot-delete"
    store.trapping.add(account)  # before the first await
    try:
        return await _spring_trap(
            guild_id, user_id, channel_id, message_id,
            actions=actions, store=store, now=now, settings=settings)
    finally:
        store.trapping.discard(account)


async def _spring_trap(
    guild_id: int, user_id: int, channel_id: int, message_id: int,
    *, actions: Actions, store: Store, now: float, settings: GuildSettings,
) -> str:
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
    account = (guild_id, user_id, "honeypot")
    # They are still here because removing them failed: try again, without repeating the DM.
    again = _just_reported(store, account, now)
    server = actions.server_name(guild_id)
    invite = None
    if not again:
        invite = None if ban else await _way_back(actions, guild_id, user_id, channel_id)
        message = ban_dm(server, settings) if ban else honeypot_dm(server, invite)
        await step("dm", actions.dm(user_id, message))  # before the kick: no shared server after
    if ban:
        await step("ban", actions.ban(
            guild_id, user_id, f"Contain: honeypot, {kick_limit(settings)}"))
    banned = ban and "ban" not in failed
    if banned:
        store.forget_kicks(guild_id, user_id)
    else:
        await step("kick", actions.kick(guild_id, user_id))
    if not banned and "kick" in failed:
        if again:
            return "honeypot-delete"
        store.reported[account] = now
    else:
        store.reported.pop(account, None)
    label = "partial" if failed else "honeypot-ban" if ban else "honeypot-kick"
    hit = Hit(guild_id, user_id, "honeypot", (channel_id,), ((channel_id, message_id),),
              reason="honeypot")
    store.record_incident(hit, action=label, created_at=now)
    done = [text for name, text in (
        ("delete", "deleted the message"),
        ("dm", "sent them a DM with a one-use invite" if invite else "sent them a DM"),
        ("ban", "banned them") if banned else ("kick", "kicked them"),
    ) if name not in failed and not (again and name == "dm")]
    notes = [f"They reached the limit of {kick_limit(settings)}."] if ban else []
    try:
        await actions.alert(guild_id, alert(
            "Honeypot triggered", user_id, "wrote in the trap channel",
            done=done, failed=failed, notes=notes, color=RED if ban else AMBER))
    except Exception:  # noqa: BLE001
        log.warning("could not post the moderator alert")
    return label


async def _way_back(
    actions: Actions, guild_id: int, user_id: int, honeypot_id: int,
) -> str | None:
    """An invite for whoever wrote in the honeypot by mistake. The kick doesn't depend on it.

    None for someone Contain cannot kick: they stay, and each message would make another.
    """
    async def make() -> str | None:
        if not await actions.can_kick(guild_id, user_id):
            return None
        return await actions.invite(guild_id, avoid_channel_id=honeypot_id)

    try:
        return await asyncio.wait_for(make(), INVITE_SECONDS)
    except Exception:  # noqa: BLE001
        log.warning("could not create an invite for a kicked member")
        return None


async def respond_repeat_kicks(
    guild_id: int, user_id: int, *, actions: Actions, store: Store, now: float,
    settings: GuildSettings,
) -> str:
    """The account was kicked too many times. It is already out, so ban first, then explain."""
    limit = kick_limit(settings)
    done, failed, notes = [], [], []
    try:
        await actions.ban(guild_id, user_id, f"Contain: {limit}")
    except Exception:  # noqa: BLE001 - moderators need to know that nobody was banned
        log.warning("could not ban after repeated kicks")
        label = "partial"
        failed.append("ban")
        notes.append("Check that I have the Ban Members permission.")
    else:
        label = "repeat-kick-ban"
        done.append("banned them")
        store.forget_kicks(guild_id, user_id)
        try:
            await actions.dm(user_id, ban_dm(actions.server_name(guild_id), settings))
        except Exception:  # noqa: BLE001 - normal once they share no server with Contain
            failed.append("dm")
        else:
            done.append("sent them a DM")
    hit = Hit(guild_id, user_id, "repeat-kicks", (), (), reason="repeat-kicks")
    store.record_incident(hit, action=label, created_at=now)
    try:
        await actions.alert(guild_id, alert(
            "Kicked too many times", user_id, f"reached the limit of {limit}",
            done=done, failed=failed, notes=notes))
    except Exception:  # noqa: BLE001
        log.warning("could not post the moderator alert")
    return label


def _what_happened(hit: Hit, settings: GuildSettings) -> str:
    if hit.reason == "mod-actions":
        return (f"made {settings.mod_action_limit} bans, kicks or deletions within "
                f"{span(settings.mod_window_seconds)}")
    if hit.reason == "scam-link":
        return "posted a link to a known scam site"
    return (f"posted the same message in {len(hit.channel_ids)} channels within "
            f"{span(settings.spam_window_seconds)}")


async def notify_owner(actions: Actions, guild_id: int, actor_id: int, what: str) -> None:
    """A hacked administrator could undo the protection quietly, so the owner hears about it."""
    owner_id = actions.owner_id(guild_id)
    if owner_id is None or owner_id == actor_id:
        return
    try:
        await actions.dm(owner_id, owner_notice_dm(actions.server_name(guild_id), actor_id, what))
    except Exception:  # noqa: BLE001 - the change is already made
        log.warning("could not tell the server owner about a change")


# How long more messages from an account that was just locked are only deleted.
QUIET_SECONDS = 60
NAMED_ROLES = 5


def _role_names(names: tuple[str, ...]) -> str:
    shown = [clean(n) for n in names[:NAMED_ROLES]]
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
    notes = []
    if is_owner:
        notes.append("They are the server owner, so I can't remove their roles or time them out.")
    if "roles" in failed:
        notes.append("I could not remove their roles. Remove them by hand now.")
    if power.kept:
        notes.append("They still have these roles, which I can't remove: "
                     f"{_role_names(power.kept)}.")
    if power.everyone:
        notes.append(f"@\u200beveryone also has {', '.join(power.everyone)}, which I can't "
                     "remove. Take that away in Server Settings > Roles.")
    if roles_removed:
        notes.append("When the account is safe again, /restore gives the roles back.")
    left = ""
    if is_owner:
        left = "This is the server owner's account, so I couldn't stop it. Check it now."
    elif power.kept:
        left = "They still have roles I can't remove. Remove them by hand now."
    message = alert("This moderator account may be hacked", user_id, what,
                    done=done, failed=failed, notes=notes, left=left)

    label = "alert-only" if is_owner else "partial" if failed or power.kept else "mod-lock"
    store.locked_at[(guild_id, user_id)] = now
    if on_unlocked and {"roles", "timeout"} & set(failed):
        on_unlocked()
    try:
        store.record_incident(hit, action=label, created_at=now)
    except Exception:  # noqa: BLE001 - the alert matters more than the record
        log.warning("could not record the incident")
    try:
        await actions.alert(guild_id, message)
    except Exception:  # noqa: BLE001
        log.warning("could not post the moderator alert")
    # Always by DM too: whoever has the account may be able to read or delete the alert.
    if owner_id is not None:
        try:
            await actions.dm(owner_id, owner_alert_dm(server, message, is_owner=is_owner))
        except Exception:  # noqa: BLE001
            log.warning("could not send the alert to the server owner")
    return label
