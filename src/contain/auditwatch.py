"""What Contain does when something shows up in a server's audit log."""

from __future__ import annotations

import discord

from contain.responder import Actions, respond_repeat_kicks
from contain.store import Store

Action = discord.AuditLogAction


async def handle_audit_entry(entry, *, store: Store, actions: Actions, bot_id: int) -> None:
    target_id = getattr(entry.target, "id", None)
    if entry.action is Action.kick and target_id:
        await _handle_kick(entry, target_id, store=store, actions=actions)
    elif entry.action is Action.ban and target_id:
        store.forget_kicks(entry.guild.id, target_id)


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
