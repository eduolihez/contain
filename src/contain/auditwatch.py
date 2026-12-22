"""What Contain does when something shows up in a server's audit log."""

from __future__ import annotations

import discord

from contain.detector import Hit, SpamDetector
from contain.responder import Actions, respond_moderator, respond_repeat_kicks
from contain.store import Store

Action = discord.AuditLogAction
# What a hacked moderator account does to wreck a server.
DESTRUCTIVE = {
    Action.kick, Action.ban, Action.member_prune, Action.channel_delete, Action.role_delete,
}


async def handle_audit_entry(
    entry, *, store: Store, actions: Actions, bot_id: int, watch: SpamDetector,
) -> None:
    if entry.action in (Action.kick, Action.ban):  # discord.py can't build every other target
        target_id = getattr(entry.target, "id", None)
        if target_id and entry.action is Action.kick:
            await _handle_kick(entry, target_id, store=store, actions=actions)
        elif target_id:
            store.forget_kicks(entry.guild.id, target_id)
    # Contain kicks and bans too: counting itself would make it act against itself.
    if entry.action in DESTRUCTIVE and entry.user_id not in (None, bot_id):
        await _watch_moderator(entry, store=store, actions=actions, watch=watch)


async def _handle_kick(entry, user_id: int, *, store: Store, actions: Actions) -> None:
    """Every kick counts, whoever did it, Contain included: the audit log is the only source."""
    guild_id, at = entry.guild.id, entry.created_at.timestamp()
    settings = store.settings(guild_id)
    if not settings.kick_ban or not store.record_kick(entry.id, guild_id, user_id, at):
        return
    since = at - settings.kick_window_minutes * 60
    if store.count_kicks(guild_id, user_id, since=since) < settings.kick_limit:
        return
    if await actions.is_bot(user_id):
        return
    await respond_repeat_kicks(
        guild_id, user_id, actions=actions, store=store, now=at, settings=settings)


async def _watch_moderator(
    entry, *, store: Store, actions: Actions, watch: SpamDetector,
) -> None:
    guild_id, user_id, at = entry.guild.id, entry.user_id, entry.created_at.timestamp()
    settings = store.settings(guild_id)
    if not settings.mod_watch:
        return
    # Same sliding window as repeated messages, with audit log entries instead of channels.
    for n in range(_weight(entry, settings.mod_action_limit)):
        if watch.observe(
            guild_id=guild_id, user_id=user_id, channel_id=entry.id * 100 + n,
            message_id=entry.id, fingerprint="mod-actions", now=at,
            threshold=settings.mod_action_limit, window=settings.mod_window_seconds,
        ):
            break
    else:
        return
    hit = Hit(guild_id, user_id, "mod-actions", (), (), reason="mod-actions")
    await respond_moderator(
        hit, actions=actions, store=store, now=at, settings=settings,
        on_unlocked=lambda: watch.forget(guild_id, user_id, "mod-actions"))


def _weight(entry, limit: int) -> int:
    """A prune is one entry that can remove hundreds of members: count each of them."""
    if entry.action is not Action.member_prune:
        return 1
    removed = getattr(getattr(entry, "extra", None), "members_removed", None)
    return 1 if removed is None else min(removed, limit)
