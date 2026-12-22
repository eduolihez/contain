"""/restore: give a moderator back the roles Contain removed."""

from __future__ import annotations

import discord

from contain.detector import SpamDetector
from contain.responder import Actions, notify_owner
from contain.settings_commands import ADMINS_ONLY, can_configure
from contain.store import Store


async def restore(
    store: Store, guild, actor, user_id: int, *, actions: Actions | None = None,
    watch: SpamDetector | None = None,
) -> str:
    """Return the saved roles and end the timeout; whatever fails stays saved."""
    if not can_configure(actor, guild):
        return ADMINS_ONLY
    if actor.id == user_id:
        return "You can't restore your own roles. Ask the server owner or another administrator."
    async with store.account_lock(guild.id, user_id):
        reply, changed = await _give_back(store, guild, actor, user_id)
    if changed:
        store.locked_at.pop((guild.id, user_id), None)
        if watch:
            watch.forget(guild.id, user_id, "mod-actions")
        if actions:
            await notify_owner(actions, guild.id, actor.id,
                               f"used /restore on <@{user_id}>")
    return reply


async def _give_back(store: Store, guild, actor, user_id: int) -> tuple[str, bool]:
    """The reply, and whether anything changed on the account."""
    saved = store.saved_roles(guild.id, user_id)
    if not saved:
        return f"There are no saved roles for <@{user_id}>.", False
    try:
        member = await guild.fetch_member(user_id)
    except discord.NotFound:
        return f"<@{user_id}> is not in the server. I'll keep their roles saved for now.", False

    existing = [role for role in map(guild.get_role, saved) if role is not None]
    # Discord doesn't let an administrator hand out roles at or above their own. Neither do we.
    allowed = [r for r in existing if r.is_assignable()
               and (actor.id == guild.owner_id or r < actor.top_role)]
    left = [r for r in existing if r not in allowed]
    reason, notes, untimed = f"Contain: /restore by {actor.id}", [], False
    try:
        await member.timeout(None, reason=reason)
        untimed = True
    except discord.HTTPException:
        notes.append("I couldn't end their timeout, so do that by hand.")
    if allowed:
        try:
            await member.add_roles(*allowed, reason=reason, atomic=False)
        except discord.HTTPException:
            refused = ("Discord didn't let me give the roles back. Check that I have Manage "
                       "Roles and that my role is above theirs. The roles are still saved.")
            return " ".join((refused, *notes)), untimed
        notes.insert(0, f"<@{user_id}> has these roles back: {_names(allowed)}.")
    store.keep_saved_roles(guild.id, user_id, tuple(r.id for r in left))
    if left:
        notes.append(f"I couldn't return {_names(left)}, because of where those roles are in "
                     "the list. The server owner can add them by hand.")
    if len(existing) < len(saved):
        notes.append("Some of their old roles no longer exist.")
    return " ".join(notes), untimed or bool(allowed)


def _names(roles) -> str:
    return ", ".join(discord.utils.escape_markdown(role.name) for role in roles)
