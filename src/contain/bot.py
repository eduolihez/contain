"""Glue between discord.py events and the detection core."""

from __future__ import annotations

import hashlib
import logging
import time
from functools import partial
from datetime import timedelta

import discord
from discord import app_commands
from discord.ext import tasks

from contain.auditwatch import handle_audit_entry
from contain.config import Config
from contain.detector import Hit, SpamDetector
from contain.fingerprint import fingerprint
from contain.messages import HONEYPOT_NOTICE, INVITE_DAYS, Message, reply
from contain.responder import (
    Actions,
    Power,
    is_exempt,
    notify_owner,
    respond,
    respond_honeypot,
    respond_moderator,
)
from contain.restore import restore
from contain.scamdomains import scam_domains_in
from contain.settings_commands import build_settings_group, can_configure
from contain.store import Store
from contain.sync import http_post, safe_sync
from contain.timeline import Event, build_timeline, incident_events, render

log = logging.getLogger(__name__)


async def handle_message(
    *, detector: SpamDetector, store: Store, actions: Actions, now: float, guild_id: int,
    channel_id: int, message_id: int, user_id: int, content: str, is_bot: bool,
    is_webhook: bool, can_moderate: bool, privileged: bool = False,
) -> Hit | None:
    """`privileged` is staff who are not exempt, but are dangerous if their account is taken."""
    if is_bot or is_webhook:
        return None
    settings = store.settings(guild_id)
    if can_moderate and not settings.mod_watch:
        return None
    watched = settings.mod_watch and (can_moderate or privileged)
    answer = respond_moderator if watched else respond
    try:
        scam = scam_domains_in(content)
    except Exception:  # noqa: BLE001 - the repeat check must still run
        log.warning("scam link check failed")  # no details: they could quote the message
        scam = []
    if scam:
        digest = hashlib.sha256(("scam:" + ",".join(scam)).encode()).hexdigest()
        hit = Hit(guild_id, user_id, digest, (channel_id,), ((channel_id, message_id),),
                  reason="scam-link")
        await answer(hit, actions=actions, store=store, now=now, settings=settings)
        return hit
    fp = fingerprint(content)
    if fp is None:
        return None
    hit = detector.observe(
        guild_id=guild_id, user_id=user_id, channel_id=channel_id, message_id=message_id,
        fingerprint=fp, now=now, threshold=settings.spam_channels,
        window=settings.spam_window_seconds,
    )
    if hit is not None:
        await answer(hit, actions=actions, store=store, now=now, settings=settings)
    return hit


async def handle_honeypot(
    *, store: Store, actions: Actions, now: float, guild_id: int, channel_id: int,
    message_id: int, user_id: int, is_bot: bool, is_webhook: bool, can_moderate: bool,
) -> bool:
    """True when the message was in the guild's honeypot channel and the author was kicked."""
    if is_exempt(is_bot=is_bot, is_webhook=is_webhook, can_moderate=can_moderate):
        return False
    if store.honeypot_channel(guild_id) != channel_id:
        return False
    await respond_honeypot(guild_id, user_id, channel_id, message_id,
                           actions=actions, store=store, now=now,
                           settings=store.settings(guild_id))
    return True


async def post(channel, message: Message) -> None:
    """Send to a server channel, as plain text where Contain can't post embeds."""
    quiet = discord.AllowedMentions.none()
    if channel.permissions_for(channel.guild.me).embed_links:
        try:
            await channel.send(message.content, embed=message.embed, allowed_mentions=quiet)
            return
        except discord.Forbidden:
            log.warning("embed refused, sending text instead")
    await channel.send(message.plain(), allowed_mentions=quiet)


def _can_write(channel) -> bool:
    mine = channel.permissions_for(channel.guild.me)
    send = (mine.send_messages_in_threads if isinstance(channel, discord.Thread)
            else mine.send_messages)
    return mine.view_channel and send


def audit_events(entries, *, user_id: int) -> list[Event]:
    """Turn audit-log entries about one member into timeline events."""
    events = []
    for e in entries:
        try:
            target = e.target
        except (TypeError, ValueError, AttributeError):
            # discord.py fails to build targets for some entries (no target id): skip them.
            continue
        if target is None or getattr(target, "id", None) != user_id:
            continue
        text = str(e.action.name).replace("_", " ")
        if e.reason:
            text += f" ({e.reason})"
        events.append(Event(e.created_at.timestamp(), "audit", text))
    return events


async def create_honeypot(guild, store: Store, *, name: str):
    """Create the trap channel (or reuse the current one), post the notice, remember it."""
    current = store.honeypot_channel(guild.id)
    existing = current and guild.get_channel(current)
    if existing:
        return existing
    overwrites = {
        guild.default_role: discord.PermissionOverwrite(
            view_channel=True, send_messages=True, read_message_history=True),
        guild.me: discord.PermissionOverwrite(
            view_channel=True, send_messages=True, manage_messages=True),
    }
    channel = await guild.create_text_channel(
        name, overwrites=overwrites, position=0, reason="Contain: honeypot channel")
    await post(channel, HONEYPOT_NOTICE)
    store.set_honeypot(guild.id, channel.id)
    return channel


async def remove_honeypot(guild, store: Store) -> bool:
    """Delete the trap channel (and its notice with it). False if no honeypot was set."""
    current = store.honeypot_channel(guild.id)
    if current is None:
        return False
    channel = guild.get_channel(current)
    if channel is not None:
        await channel.delete(reason="Contain: honeypot turned off")
    store.clear_honeypot(guild.id)
    return True


POWERFUL = discord.Permissions(
    administrator=True, ban_members=True, kick_members=True, moderate_members=True,
    manage_guild=True, manage_channels=True, manage_roles=True, manage_webhooks=True,
    manage_messages=True, mention_everyone=True,
)
# Without mention_everyone, which Discord gives to @everyone in new servers.
DANGEROUS = discord.Permissions(
    POWERFUL.value & ~discord.Permissions(mention_everyone=True).value)

# Discord refuses timeouts over 28 days, and its clock may not match ours.
LONGEST_TIMEOUT = timedelta(days=28) - timedelta(minutes=1)


# How long Contain stops trying something Discord has just refused.
REFUSED_SECONDS = 60


class Refused(Exception):
    """Contain already knows that Discord would say no, so it doesn't ask."""


class DiscordActions:
    def __init__(
        self, client: discord.Client, mod_log_channel_id: int | None, store: Store | None = None,
    ) -> None:
        self.client = client
        self.mod_log_channel_id = mod_log_channel_id
        self.store = store
        self._refused: dict[tuple[str, int], float] = {}  # (action, where) -> until

    async def _ask(self, action: str, where: int, request) -> None:
        """Discord blocks bots that keep making requests it refuses."""
        if time.monotonic() < self._refused.get((action, where), 0):
            raise Refused(action)
        try:
            await request()
        except discord.Forbidden:
            self._refused[action, where] = time.monotonic() + REFUSED_SECONDS
            raise

    def _guild_where_i_may(self, guild_id: int, permission: str):
        guild = self.client.get_guild(guild_id)
        if guild is None:
            raise LookupError("server not found")
        if not getattr(guild.me.guild_permissions, permission):
            raise Refused(permission)
        return guild

    async def _member_below_me(self, guild, user_id: int):
        member = await guild.fetch_member(user_id)
        if user_id == guild.owner_id or member.top_role >= guild.me.top_role:
            raise Refused("ranked too high")
        return member

    def server_name(self, guild_id: int) -> str | None:
        guild = self.client.get_guild(guild_id)
        return guild.name if guild else None

    def owner_id(self, guild_id: int) -> int | None:
        guild = self.client.get_guild(guild_id)
        return guild.owner_id if guild else None

    async def _fresh_member(self, guild_id: int, user_id: int):
        """Straight from Discord: without the members intent, cached roles can be old."""
        guild = self.client.get_guild(guild_id)
        if guild is None:
            raise LookupError("server not found")
        return await guild.fetch_member(user_id)

    async def power(self, guild_id: int, user_id: int) -> Power:
        member = await self._fresh_member(guild_id, user_id)
        fixed = [r for r in member.roles if not r.is_default() and not r.is_assignable()]
        everyone = self.client.get_guild(guild_id).default_role.permissions
        return Power(
            is_bot=member.bot,
            removable=tuple(r.id for r in member.roles if r.is_assignable()),
            kept=tuple(r.name for r in fixed if r.permissions.value & POWERFUL.value),
            everyone=tuple(name.replace("_", " ").title() for name, on in everyone
                           if on and getattr(DANGEROUS, name)),
        )

    async def remove_roles(self, guild_id: int, user_id: int, role_ids: tuple[int, ...]) -> None:
        """All in one request, so the account is never left with half of them."""
        self._guild_where_i_may(guild_id, "manage_roles")
        member = await self._fresh_member(guild_id, user_id)
        keep = [r for r in member.roles if not r.is_default() and r.id not in role_ids]
        await self._ask("roles", guild_id, lambda: member.edit(
            roles=keep, reason="Contain: moderator account may be hacked"))

    async def timeout(self, guild_id: int, user_id: int, minutes: int) -> None:
        guild = self._guild_where_i_may(guild_id, "moderate_members")
        # Fetched, not cached: their roles may have been removed a moment ago.
        member = await self._member_below_me(guild, user_id)
        if member.guild_permissions.administrator:
            raise Refused("administrators cannot be timed out")
        length = min(timedelta(minutes=minutes), LONGEST_TIMEOUT)
        await self._ask("timeout", guild_id, lambda: member.timeout(
            length, reason="Contain: compromised account"))

    async def kick(self, guild_id: int, user_id: int) -> None:
        guild = self._guild_where_i_may(guild_id, "kick_members")
        member = await self._member_below_me(guild, user_id)
        await self._ask("kick", guild_id, lambda: member.kick(
            reason="Contain: wrote in the honeypot channel"))

    async def ban(self, guild_id: int, user_id: int, reason: str) -> None:
        """Ban by ID: the account may already be out of the server."""
        guild = self._guild_where_i_may(guild_id, "ban_members")
        await self._ask("ban", guild_id, lambda: guild.ban(
            discord.Object(user_id), reason=reason, delete_message_seconds=0))

    async def can_ban(self, guild_id: int, user_id: int) -> bool:
        return await self._can_remove(guild_id, user_id, "ban_members")

    async def can_kick(self, guild_id: int, user_id: int) -> bool:
        return await self._can_remove(guild_id, user_id, "kick_members")

    async def _can_remove(self, guild_id: int, user_id: int, permission: str) -> bool:
        guild = self.client.get_guild(guild_id)
        if guild is None or user_id == guild.owner_id:
            return False
        try:
            member = guild.get_member(user_id) or await guild.fetch_member(user_id)
        except discord.HTTPException:
            return False
        return (getattr(guild.me.guild_permissions, permission)
                and member.top_role < guild.me.top_role)

    async def is_bot(self, user_id: int) -> bool:
        try:
            user = self.client.get_user(user_id) or await self.client.fetch_user(user_id)
        except discord.HTTPException:
            return False
        return user.bot

    async def delete_message(self, channel_id: int, message_id: int) -> None:
        channel = self.client.get_channel(channel_id)
        if channel is None:
            raise LookupError("channel not found")
        mine = channel.permissions_for(channel.guild.me)
        if not (mine.view_channel and mine.manage_messages):
            raise Refused("manage_messages")
        await self._ask("delete", channel_id, lambda: channel.get_partial_message(
            message_id).delete())

    async def dm(self, user_id: int, message: Message) -> None:
        user = self.client.get_user(user_id) or await self.client.fetch_user(user_id)
        await user.send(message.content, embed=message.embed)

    async def invite(self, guild_id: int, *, avoid_channel_id: int) -> str | None:
        """A one-use invite to a channel everyone can see. None if Contain can't make one."""
        guild = self.client.get_guild(guild_id)
        # Only Contain's own roles switch invites on: @everyone usually has Create Invite.
        if guild is None or not any(
                role.permissions.create_instant_invite or role.permissions.administrator
                for role in guild.me.roles if not role.is_default()):
            return None
        for channel in guild.text_channels:
            if (channel.id != avoid_channel_id
                    and channel.permissions_for(guild.default_role).view_channel
                    and channel.permissions_for(guild.me).create_instant_invite):
                invite = await channel.create_invite(
                    max_uses=1, max_age=INVITE_DAYS * 86400, unique=True,
                    reason="Contain: for a member kicked by the honeypot")
                return invite.url
        return None

    async def alert(self, guild_id: int, message: Message) -> None:
        """Post in the server's own alert channel; never in a channel of another server."""
        own = self.store.settings(guild_id).mod_log_channel_id if self.store else None
        for channel_id in (own, self.mod_log_channel_id):
            channel = channel_id and self.client.get_channel(channel_id)
            if channel and channel.guild.id == guild_id and _can_write(channel):
                await self._ask("alert", channel_id, partial(post, channel, message))
                return
        log.warning("no alert channel for this server")


def build_intents() -> discord.Intents:
    """Default intents plus Message Content: the only privileged one Contain needs."""
    intents = discord.Intents.default()
    intents.message_content = True
    return intents


def build_presence() -> discord.Activity:
    """The status line under the bot's name: "Watching for compromised accounts"."""
    return discord.Activity(type=discord.ActivityType.watching, name="for compromised accounts")


def build_client(config: Config) -> discord.Client:
    # message_content is privileged: Contain hashes text in memory to compare messages and
    # never stores it.
    client = discord.Client(
        intents=build_intents(), activity=build_presence(), status=discord.Status.online)
    tree = app_commands.CommandTree(client)
    detector = SpamDetector()
    mod_watch = SpamDetector()
    store = Store("data/contain.db")
    actions = DiscordActions(client, config.mod_log_channel_id, store)

    @tasks.loop(hours=24)
    async def purge() -> None:
        store.purge_older_than(now=time.time(), retention_days=config.retention_days)

    post = http_post(config.panel_url, config.panel_key) if config.panel_url else None

    @tasks.loop(seconds=30)
    async def panel_sync() -> None:
        await safe_sync(post=post, client=client, store=store, actions=actions,
                        retention_days=config.retention_days)

    @tree.command(name="incident", description="Show what happened to a member: a timeline.")
    @app_commands.describe(member="The member to look into")
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.guild_only()
    async def incident(interaction: discord.Interaction, member: discord.Member) -> None:
        await interaction.response.defer(ephemeral=True)
        audit: list[Event] = []
        note = f"Contain keeps incident metadata for {config.retention_days} days."
        # Contain can read the audit log; whoever asks must be allowed to as well.
        if not interaction.user.guild_permissions.view_audit_log:
            note += " Audit log hidden: you need the View Audit Log permission."
        else:
            try:
                entries = [e async for e in interaction.guild.audit_logs(limit=100)]
                audit = audit_events(entries, user_id=member.id)
                note += " The audit log reaches back about 45 days."
            except discord.Forbidden:
                note += " Audit log unavailable: Contain needs the View Audit Log permission."
        mine = incident_events(store.list_incidents(interaction.guild.id), user_id=member.id)
        embed = discord.Embed(
            title=f"Incident timeline: {member.display_name}",
            description=render(build_timeline(mine, audit)),
            color=0x2DD4BF,
        )
        embed.set_footer(text=note)
        await interaction.followup.send(embed=embed, ephemeral=True)

    honeypot = app_commands.Group(
        name="honeypot", description="Trap channel: anyone who writes there is kicked.",
        default_permissions=discord.Permissions(administrator=True), guild_only=True,
    )

    async def may_change_honeypot(interaction: discord.Interaction) -> bool:
        if can_configure(interaction.user, interaction.guild):
            return True
        await interaction.followup.send(
            embed=reply("Only the server owner or an administrator can change the honeypot."),
            ephemeral=True)
        return False

    @honeypot.command(name="set", description="Create the trap channel and post the notice.")
    @app_commands.describe(name="Channel name (default: honeypot)")
    async def honeypot_set(interaction: discord.Interaction, name: str = "honeypot") -> None:
        await interaction.response.defer(ephemeral=True)
        if not await may_change_honeypot(interaction):
            return
        try:
            channel = await create_honeypot(interaction.guild, store, name=name)
        except discord.Forbidden:
            await interaction.followup.send(
                embed=reply("I cannot create the channel. Give me Manage Channels first."),
                ephemeral=True)
            return
        await interaction.followup.send(
            embed=reply(f"Honeypot is on in {channel.mention}. Make sure my role is above the "
                        "members I should be able to kick."), ephemeral=True)
        await notify_owner(actions, interaction.guild.id, interaction.user.id,
                           "turned the honeypot on")

    @honeypot.command(name="off", description="Turn the honeypot off and delete its channel.")
    async def honeypot_off(interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        if not await may_change_honeypot(interaction):
            return
        try:
            removed = await remove_honeypot(interaction.guild, store)
        except discord.Forbidden:
            await interaction.followup.send(
                embed=reply("I cannot delete the channel. Give me Manage Channels first."),
                ephemeral=True)
            return
        text = "Honeypot is off and its channel is gone." if removed else "No honeypot was set."
        await interaction.followup.send(embed=reply(text), ephemeral=True)
        if removed:
            await notify_owner(actions, interaction.guild.id, interaction.user.id,
                               "turned the honeypot off")

    @tree.command(name="restore", description="Give back the roles Contain removed.")
    @app_commands.describe(member="Someone who has their account back")
    @app_commands.default_permissions(administrator=True)
    @app_commands.guild_only()
    async def restore_(interaction: discord.Interaction, member: discord.User) -> None:
        await interaction.response.defer(ephemeral=True)
        text = await restore(store, interaction.guild, interaction.user, member.id,
                             actions=actions, watch=mod_watch)
        await interaction.followup.send(embed=reply(text), ephemeral=True)

    tree.add_command(honeypot)
    tree.add_command(build_settings_group(store, config.retention_days, actions))

    @client.event
    async def on_ready() -> None:
        print(f"Contain is online as {client.user}")
        await tree.sync()
        if not purge.is_running():
            purge.start()
        if post and not panel_sync.is_running():
            panel_sync.start()

    @client.event
    async def on_audit_log_entry_create(entry: discord.AuditLogEntry) -> None:
        await handle_audit_entry(entry, store=store, actions=actions, bot_id=client.user.id,
                                 watch=mod_watch)

    @client.event
    async def on_message(message: discord.Message) -> None:
        if message.guild is None:
            return
        perms = message.author.guild_permissions if hasattr(message.author, "guild_permissions") else None
        can_moderate = bool(perms and (perms.administrator or perms.moderate_members
                                       or perms.manage_messages))
        privileged = bool(perms and perms.value & DANGEROUS.value)
        if await handle_honeypot(
            store=store, actions=actions, now=time.time(), guild_id=message.guild.id,
            channel_id=message.channel.id, message_id=message.id, user_id=message.author.id,
            is_bot=message.author.bot, is_webhook=message.webhook_id is not None,
            can_moderate=can_moderate,
        ):
            return
        await handle_message(
            detector=detector, store=store, actions=actions, now=time.time(),
            guild_id=message.guild.id, channel_id=message.channel.id, message_id=message.id,
            user_id=message.author.id, content=message.content, is_bot=message.author.bot,
            is_webhook=message.webhook_id is not None,
            can_moderate=can_moderate, privileged=privileged,
        )

    return client
