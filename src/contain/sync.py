"""The web panel. Contain stays the source of truth: it sends a snapshot of each server,
collects the changes asked for there and checks them like /settings does."""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import asdict, fields

import aiohttp
import discord

from contain.messages import owner_notice_dm
from contain.responder import Actions
from contain.settings import GuildSettings
from contain.settings_commands import apply_settings, missing_names
from contain.store import Store

log = logging.getLogger(__name__)

FIELDS = frozenset(f.name for f in fields(GuildSettings))
NOT_UNDERSTOOD = "Nothing changed: the request was not understood."
MAX_CHANGES = 50  # per round, whatever the panel sends
MAX_ANSWER_BYTES = 1_000_000


def _writable(guild) -> list:
    wanted = []
    for channel in guild.text_channels:
        mine = channel.permissions_for(guild.me)
        if mine.view_channel and mine.send_messages:
            wanted.append(channel)
    return wanted


def snapshot(guild, store: Store) -> dict:
    """What the panel shows for one server. IDs are strings: JavaScript numbers lose digits."""
    settings = store.settings(guild.id)
    data = asdict(settings)
    if data["mod_log_channel_id"] is not None:
        data["mod_log_channel_id"] = str(data["mod_log_channel_id"])
    return {
        "id": str(guild.id),
        "name": guild.name,
        "owner_id": str(guild.owner_id),
        "settings": data,
        "channels": [{"id": str(c.id), "name": c.name} for c in _writable(guild)],
        "missing": missing_names(settings, guild.me.guild_permissions),
    }


def _values(asked, guild) -> dict | None:
    """The fields of a request as settings values, or None if any of it is not valid."""
    if not isinstance(asked, dict) or not asked or not set(asked) <= FIELDS:
        return None
    values = dict(asked)
    if any(value is None for value in values.values()):
        return None
    if "mod_log_channel_id" in values:
        wanted = values["mod_log_channel_id"]
        found = [c.id for c in _writable(guild) if str(c.id) == wanted]
        if not found:
            return None
        values["mod_log_channel_id"] = found[0]
    return values


async def apply_change(
    change: dict, *, client, store: Store, actions: Actions, retention_days: int,
) -> dict:
    """Apply one requested change once and return the answer for the panel.

    Raises if Discord cannot be asked right now: the change stays pending."""
    change_id = change["id"]
    request = json.dumps(change, sort_keys=True)
    done = store.change_result(change_id, request)
    if done is None:
        *done, notify = await _decide(change, client, store, retention_days)
        # Stored before the DM, so a restart while it is being sent cannot apply this twice.
        store.save_change_result(change_id, request, *done, now=time.time())
        if notify:
            await _tell_owner(actions, *notify)
    return {"id": change_id, "status": done[0], "text": done[1]}


async def _decide(change, client, store, retention_days) -> tuple[str, str, tuple | None]:
    """(status, text, who to tell the owner about, if anything really changed)."""
    try:
        guild_id, actor_id = int(change["guild_id"]), int(change["actor_id"])
    except (KeyError, TypeError, ValueError):
        return "refused", NOT_UNDERSTOOD, None
    guild = client.get_guild(guild_id)
    if guild is None:
        return "refused", "Nothing changed: I am not in that server.", None
    if guild.me is None:
        raise RuntimeError("the server is unavailable")
    try:
        actor = await guild.fetch_member(actor_id)  # live, never what the panel believes
    except discord.NotFound:
        return "refused", "Nothing changed: that account is not in the server.", None
    values = _values(change.get("fields"), guild)
    if values is None:
        return "refused", NOT_UNDERSTOOD, None
    before = store.settings(guild_id)
    saved, text = apply_settings(
        store, guild, actor, retention_days=retention_days, **values)
    if not saved:
        return "refused", text, None
    changed = store.settings(guild_id) != before
    return "applied", text, (guild_id, actor_id) if changed else None


async def _tell_owner(actions: Actions, guild_id: int, actor_id: int) -> None:
    """Unlike /settings, the owner hears about their own changes too: whoever stole a panel
    session would be changing things in their name."""
    owner_id = actions.owner_id(guild_id)
    if owner_id is None:
        return
    notice = owner_notice_dm(
        actions.server_name(guild_id), actor_id, "changed my settings from the web panel")
    try:
        await actions.dm(owner_id, notice)
    except Exception:  # noqa: BLE001 - the change is already made
        log.warning("could not tell the server owner about a panel change")


def _requested(answer) -> list[dict]:
    changes = answer.get("changes") if isinstance(answer, dict) else None
    if not isinstance(changes, list):
        return []
    return [c for c in changes if isinstance(c, dict) and type(c.get("id")) is int]


async def sync_once(
    *, post: Callable[[dict], Awaitable[object]], client, store: Store, actions: Actions,
    retention_days: int,
) -> None:
    def body(results: list[dict]) -> dict:
        guilds, unavailable = [], []
        for guild in client.guilds:
            try:
                guilds.append(snapshot(guild, store))
            except Exception as exc:  # noqa: BLE001 - one server must not stop the rest
                # Sent apart so the panel keeps what it had instead of forgetting the server.
                unavailable.append(str(guild.id))
                log.warning("no panel snapshot for server %s: %s", guild.id, exc)
        return {"guilds": guilds, "unavailable": unavailable, "results": results}

    results = []
    for change in _requested(await post(body([])))[:MAX_CHANGES]:
        try:
            results.append(await apply_change(
                change, client=client, store=store, actions=actions,
                retention_days=retention_days))
        except Exception as exc:  # noqa: BLE001 - left pending, the others still run
            log.warning("panel change %s not applied yet: %s", change["id"], exc)
    if results:
        await post(body(results))


async def safe_sync(**kwargs) -> None:
    """One round that never raises: an error escaping a tasks.loop stops it for good."""
    try:
        await sync_once(**kwargs)
    except Exception as exc:  # noqa: BLE001 - whatever it is, try again next round
        log.warning("panel sync failed: %s", exc)


def http_post(url: str, key: str) -> Callable[[dict], Awaitable[object]]:
    """POST the bot's side of the sync. No redirects: the key only goes to PANEL_URL."""
    async def post(body: dict) -> object:
        timeout = aiohttp.ClientTimeout(total=10)
        async with (
            aiohttp.ClientSession(timeout=timeout) as session,
            session.post(f"{url}/api/sync", json=body, allow_redirects=False,
                         headers={"Authorization": f"Bearer {key}"}) as response,
        ):
            if response.status != 200:
                raise RuntimeError(f"the panel answered {response.status}")
            answer = bytearray()
            async for chunk in response.content.iter_chunked(65536):
                answer += chunk
                if len(answer) > MAX_ANSWER_BYTES:
                    raise RuntimeError("the panel's answer is too big")
            return json.loads(answer)

    return post
