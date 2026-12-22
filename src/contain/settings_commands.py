"""/settings: see and change what Contain does in one server."""

from __future__ import annotations

from dataclasses import replace

import discord
from discord import app_commands

from contain.responder import span
from contain.settings import LIMITS, GuildSettings
from contain.store import Store

# At module level because discord.py resolves command annotations from the module's names.
Channels = app_commands.Range[int, *LIMITS["spam_channels"]]
Seconds = app_commands.Range[int, *LIMITS["spam_window_seconds"]]
Minutes = app_commands.Range[int, *LIMITS["timeout_minutes"]]

ADMINS_ONLY = "Only the server owner or an administrator can do this."


def can_configure(user, guild) -> bool:
    """Checked here too: a server can open any slash command to other roles."""
    return user.id == guild.owner_id or user.guild_permissions.administrator


def describe(settings: GuildSettings) -> str:
    channel = settings.mod_log_channel_id
    window = span(settings.spam_window_seconds)
    alerts = f"<#{channel}>" if channel else "default channel, if there is one"
    return "\n".join((
        f"**Detection:** the same message in {settings.spam_channels} channels within {window}",
        f"**Timeout:** {span(settings.timeout_minutes * 60)}",
        f"**Alerts:** {alerts}",
    ))


def change_settings(store: Store, guild, user, **changes) -> str:
    """Save the values that were given (None means "leave it") and say what is set now."""
    if not can_configure(user, guild):
        return ADMINS_ONLY
    given = {name: value for name, value in changes.items() if value is not None}
    try:
        settings = replace(store.settings(guild.id), **given)
    except ValueError as exc:
        return f"Nothing changed: {exc}."
    store.save_settings(guild.id, settings)
    return describe(settings)


def build_settings_group(store: Store) -> app_commands.Group:
    group = app_commands.Group(
        name="settings", description="See and change what Contain does in this server.",
        default_permissions=discord.Permissions(administrator=True), guild_only=True,
    )
    async def change(interaction: discord.Interaction, **changes) -> None:
        text = change_settings(store, interaction.guild, interaction.user, **changes)
        await interaction.response.send_message(text, ephemeral=True)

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

    return group
