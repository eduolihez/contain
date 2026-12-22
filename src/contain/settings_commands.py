"""/settings: see and change what Contain does in one server."""

from __future__ import annotations

from dataclasses import replace

import discord
from discord import app_commands

from contain.messages import reply, span
from contain.responder import Actions, notify_owner
from contain.settings import LIMITS, GuildSettings
from contain.store import Store

# At module level because discord.py resolves command annotations from the module's names.
Channels = app_commands.Range[int, *LIMITS["spam_channels"]]
Seconds = app_commands.Range[int, *LIMITS["spam_window_seconds"]]
Minutes = app_commands.Range[int, *LIMITS["timeout_minutes"]]
Kicks = app_commands.Range[int, *LIMITS["kick_limit"]]
KickMinutes = app_commands.Range[int, *LIMITS["kick_window_minutes"]]
ModActions = app_commands.Range[int, *LIMITS["mod_action_limit"]]
ModSeconds = app_commands.Range[int, *LIMITS["mod_window_seconds"]]

ADMINS_ONLY = "Only the server owner or an administrator can do this."
# A hacked administrator must not be able to turn off what watches them.
OWNER_SETTINGS = {"mod_watch", "mod_action_limit", "mod_window_seconds"}
OWNER_ONLY = "Only the server owner can change how I watch moderators."
# While moderators are watched, loosening detection would blind the watch too.
WATCHED_SETTINGS = {"spam_channels", "spam_window_seconds", "timeout_minutes"}
OWNER_DETECTION = "While I watch moderators, only the server owner can change detection."


def can_configure(user, guild) -> bool:
    """Checked here too: a server can open any slash command to other roles."""
    return user.id == guild.owner_id or user.guild_permissions.administrator


def describe(settings: GuildSettings) -> str:
    channel = settings.mod_log_channel_id
    window = span(settings.spam_window_seconds)
    alerts = f"<#{channel}>" if channel else "default channel, if there is one"
    kicks = "off"
    if settings.kick_ban:
        kicks = f"{settings.kick_limit} kicks within {span(settings.kick_window_minutes * 60)}"
    moderators = "off"
    if settings.mod_watch:
        moderators = (f"spam, scam links, or {settings.mod_action_limit} bans, kicks or "
                      f"deletions within {span(settings.mod_window_seconds)}")
    return "\n".join((
        f"**Detection:** the same message in {settings.spam_channels} channels within {window}",
        f"**Timeout:** {span(settings.timeout_minutes * 60)}",
        f"**Alerts:** {alerts}",
        f"**Ban after repeated kicks:** {kicks}",
        f"**Lock moderator accounts after:** {moderators}",
    ))


def missing_names(settings: GuildSettings, mine: discord.Permissions) -> list[str]:
    needed = {"view_audit_log", "ban_members"} if settings.kick_ban else set()
    if settings.mod_watch:
        needed |= {"view_audit_log", "manage_roles", "moderate_members"}
    return [n.replace("_", " ").title() for n in sorted(needed) if not getattr(mine, n)]


def missing_permissions(settings: GuildSettings, mine: discord.Permissions) -> str:
    missing = missing_names(settings, mine)
    if not missing:
        return ""
    return (f"\n\nThis won't work yet: I'm missing {', '.join(missing)}. "
            "Give my role what's missing in Server Settings > Roles.")


def change_settings(store: Store, guild, user, *, retention_days: int = 30, **changes) -> str:
    return apply_settings(store, guild, user, retention_days=retention_days, **changes)[1]


def apply_settings(
    store: Store, guild, user, *, retention_days: int = 30, **changes,
) -> tuple[bool, str]:
    """Save the values that were given (None means "leave it") and say what is set now.
    The flag is False when nothing was saved because the request was refused."""
    if not can_configure(user, guild):
        return False, ADMINS_ONLY
    given = {name: value for name, value in changes.items() if value is not None}
    if OWNER_SETTINGS & given.keys() and user.id != guild.owner_id:
        return False, OWNER_ONLY
    current = store.settings(guild.id)
    if current.mod_watch and WATCHED_SETTINGS & given.keys() and user.id != guild.owner_id:
        return False, OWNER_DETECTION
    if "mod_log_channel_id" in given:
        channel = guild.get_channel(given["mod_log_channel_id"])
        mine = channel.permissions_for(guild.me) if channel else None
        if not (mine and mine.view_channel and mine.send_messages):
            return False, ("Nothing changed: I can't write in that channel. Let my role view it "
                           "and send messages there.")
    try:
        settings = replace(current, **given)
    except ValueError as exc:
        return False, f"Nothing changed: {exc}."
    if settings.kick_ban and settings.kick_window_minutes > retention_days * 24 * 60:
        return False, (f"Nothing changed: I only keep kicks for {retention_days} days, so the "
                       "time can't be longer than that.")
    if given:
        store.save_settings(guild.id, settings)
    return True, describe(settings) + missing_permissions(settings, guild.me.guild_permissions)


def build_settings_group(
    store: Store, retention_days: int = 30, actions: Actions | None = None,
) -> app_commands.Group:
    group = app_commands.Group(
        name="settings", description="See and change what Contain does in this server.",
        default_permissions=discord.Permissions(administrator=True), guild_only=True,
    )
    async def change(interaction: discord.Interaction, **changes) -> None:
        guild, user = interaction.guild, interaction.user
        before = store.settings(guild.id)
        text = change_settings(store, guild, user, retention_days=retention_days, **changes)
        await interaction.response.send_message(embed=reply(text), ephemeral=True)
        if actions and store.settings(guild.id) != before:
            await notify_owner(actions, guild.id, user.id, "changed my settings")

    @group.command(name="show", description="Show the current settings.")
    async def show(interaction: discord.Interaction) -> None:
        await change(interaction)

    @group.command(name="detection", description="When repeated messages count as an attack.")
    @app_commands.describe(
        channels="Same message in this many channels (default 3)",
        seconds="Within this many seconds (default 60)",
        timeout_minutes="How long to time the account out (default 60)",
    )
    async def detection(
        interaction: discord.Interaction, channels: Channels | None = None,
        seconds: Seconds | None = None, timeout_minutes: Minutes | None = None,
    ) -> None:
        await change(interaction, spam_channels=channels, spam_window_seconds=seconds,
                     timeout_minutes=timeout_minutes)

    @group.command(name="alerts", description="Choose the channel for moderator alerts.")
    @app_commands.describe(channel="A channel only your moderators can read")
    async def alerts(interaction: discord.Interaction, channel: discord.TextChannel) -> None:
        await change(interaction, mod_log_channel_id=channel.id)

    @group.command(name="kicks", description="Ban accounts that keep getting kicked.")
    @app_commands.describe(
        enabled="Turn it on or off (default off). Turning it off deletes the kick count",
        kicks="Ban at this many kicks (default 3)",
        minutes="Within this many minutes (default 1440, a day)",
    )
    async def kicks_(
        interaction: discord.Interaction, enabled: bool,
        kicks: Kicks | None = None, minutes: KickMinutes | None = None,
    ) -> None:
        await change(interaction, kick_ban=enabled, kick_limit=kicks,
                     kick_window_minutes=minutes)

    @group.command(name="moderators", description="Lock moderator accounts that look hacked.")
    @app_commands.describe(
        enabled="Turn it on or off (default off). Only the server owner can change this",
        actions="Lock at this many bans, kicks or deletions (default 3)",
        seconds="Within this many seconds (default 60)",
    )
    async def moderators(
        interaction: discord.Interaction, enabled: bool,
        actions: ModActions | None = None, seconds: ModSeconds | None = None,
    ) -> None:
        await change(interaction, mod_watch=enabled, mod_action_limit=actions,
                     mod_window_seconds=seconds)

    return group
