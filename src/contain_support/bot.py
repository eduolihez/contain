"""Contain Support: the Discord side of the ticket bot. Rules live in tickets.py and service.py."""

from __future__ import annotations

import contextlib
import time
from dataclasses import dataclass

import discord
from discord import app_commands
from discord.ext import tasks

from contain_support.config import SupportConfig
from contain_support.service import (
    add_member,
    claim_ticket,
    close_ticket,
    open_ticket,
    remove_member,
)
from contain_support.store import TicketStore
from contain_support.tickets import CATEGORIES

AMBER = 0xFBBF24
NOT_A_TICKET = "This only works inside an open ticket thread."
STAFF_ONLY = "Only the support team can do that."


def reply(text: str) -> discord.Embed:
    """An answer that only the person who asked sees."""
    return discord.Embed(description=text, color=AMBER)


def is_staff(member, staff_role_ids: tuple[int, ...]) -> bool:
    perms = getattr(member, "guild_permissions", None)
    if perms is not None and (perms.manage_threads or perms.administrator):
        return True
    return any(role.id in staff_role_ids for role in getattr(member, "roles", ()))


def can_close(member, ticket: dict, staff_role_ids: tuple[int, ...]) -> bool:
    return member.id == ticket["user_id"] or is_staff(member, staff_role_ids)


def build_intents() -> discord.Intents:
    """Default intents plus Message Content, needed to copy a ticket into its HTML transcript."""
    intents = discord.Intents.default()
    intents.message_content = True
    return intents


def build_presence() -> discord.Activity:
    return discord.Activity(type=discord.ActivityType.watching, name="for new tickets")


@dataclass
class Runtime:
    config: SupportConfig
    store: TicketStore
    client: discord.Client

    def log_channel(self, guild: discord.Guild):
        cid = self.config.log_channel_id
        return guild.get_channel(cid) if cid else None


class TicketModal(discord.ui.Modal):
    def __init__(self, rt: Runtime, category: str) -> None:
        super().__init__(title=f"New ticket: {category}", timeout=600)
        self.rt = rt
        self.category = category
        self.subject = discord.ui.TextInput(
            label="Subject", max_length=100, placeholder="Short summary")
        self.details = discord.ui.TextInput(
            label="What happened?", style=discord.TextStyle.paragraph, max_length=1000,
            required=False, placeholder="Steps, error messages, what you expected")
        self.add_item(self.subject)
        self.add_item(self.details)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        try:
            thread, refusal = await open_ticket(
                store=self.rt.store, channel=interaction.channel, guild_id=interaction.guild.id,
                user=interaction.user, category=self.category, subject=str(self.subject),
                details=str(self.details) or "(no details given)", now=time.time(),
                staff_role_ids=self.rt.config.staff_role_ids, controls=TicketControls(self.rt),
            )
            text = refusal if thread is None else f"Your ticket is open: {thread.mention}"
        except Exception:  # noqa: BLE001 - the user must always get an answer
            text = "Something went wrong opening your ticket. Please try again in a minute."
        await interaction.followup.send(embed=reply(text), ephemeral=True)

    async def on_error(self, interaction: discord.Interaction, error: Exception) -> None:
        if not interaction.response.is_done():
            await interaction.response.send_message(
                embed=reply("Something went wrong."), ephemeral=True)


class CategorySelect(discord.ui.Select):
    def __init__(self, rt: Runtime) -> None:
        super().__init__(
            custom_id="support:category", placeholder="Open a ticket: pick a category",
            options=[discord.SelectOption(label=c) for c in CATEGORIES],
        )
        self.rt = rt

    async def callback(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_modal(TicketModal(self.rt, self.values[0]))
        try:  # reset the menu so the same category can be picked again
            await interaction.message.edit(view=PanelView(self.rt))
        except discord.HTTPException:
            pass


class PanelView(discord.ui.View):
    def __init__(self, rt: Runtime) -> None:
        super().__init__(timeout=None)
        self.add_item(CategorySelect(rt))


class TicketControls(discord.ui.View):
    def __init__(self, rt: Runtime) -> None:
        super().__init__(timeout=None)
        self.rt = rt

    @discord.ui.button(label="Claim", style=discord.ButtonStyle.secondary,
                       custom_id="support:claim")
    async def claim(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not is_staff(interaction.user, self.rt.config.staff_role_ids):
            await interaction.response.send_message(embed=reply(STAFF_ONLY), ephemeral=True)
            return
        ok = await claim_ticket(store=self.rt.store, thread=interaction.channel,
                                staff=interaction.user, opening_message=interaction.message)
        if not ok:
            await interaction.response.send_message(embed=reply(NOT_A_TICKET), ephemeral=True)
            return
        await interaction.response.send_message(embed=reply("You took this ticket."), ephemeral=True)

    @discord.ui.button(label="Close", style=discord.ButtonStyle.danger,
                       custom_id="support:close")
    async def close(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await _close(self.rt, interaction, reason=None, opening=interaction.message)


async def _close(
    rt: Runtime, interaction: discord.Interaction, *, reason: str | None, opening=None
) -> None:
    ticket = rt.store.by_thread(interaction.channel.id)
    if ticket is None or ticket["status"] != "open":
        await interaction.response.send_message(embed=reply(NOT_A_TICKET), ephemeral=True)
        return
    if not can_close(interaction.user, ticket, rt.config.staff_role_ids):
        await interaction.response.send_message(embed=reply(STAFF_ONLY), ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    outcome = await close_ticket(
        store=rt.store, thread=interaction.channel, closed_by=interaction.user,
        now=time.time(), log_channel=rt.log_channel(interaction.guild), reason=reason,
        opening_message=opening,
    )
    if outcome == "deleted":
        return  # the thread is gone, and the notice in it already said so
    text = NOT_A_TICKET if outcome is None else (
        "Ticket closed. I couldn't save a full copy to the ticket log, "
        "so the thread was archived instead of deleted.")
    with contextlib.suppress(discord.HTTPException):
        await interaction.followup.send(embed=reply(text), ephemeral=True)


def build_client(config: SupportConfig, *, db_path: str = "data/support.db") -> discord.Client:
    client = discord.Client(
        intents=build_intents(), activity=build_presence(), status=discord.Status.online)
    client.tree = tree = app_commands.CommandTree(client)
    rt = Runtime(config=config, store=TicketStore(db_path), client=client)

    @tasks.loop(hours=24)
    async def purge() -> None:
        rt.store.purge_closed_older_than(now=time.time(), retention_days=config.retention_days)

    ticket = app_commands.Group(
        name="ticket", description="Support tickets.", guild_only=True)

    @ticket.command(name="panel", description="Post the ticket panel in this channel.")
    @app_commands.default_permissions(manage_guild=True)
    async def panel(interaction: discord.Interaction) -> None:
        # Discord ignores default permissions on a subcommand, so it is checked here.
        if not getattr(getattr(interaction.user, "guild_permissions", None), "manage_guild", False):
            await interaction.response.send_message(
                embed=reply("You need Manage Server to post the panel."), ephemeral=True)
            return
        embed = discord.Embed(
            title="Need help?",
            description=(
                "Pick a category below and describe the problem. A private thread opens "
                "with the support team. One open ticket per person."),
            color=AMBER,
        )
        embed.set_footer(text="When a ticket closes, the support team keeps a copy of the "
                              "conversation and its files. The thread is then deleted, or "
                              "archived if the copy is incomplete. The bot keeps the ticket "
                              f"number and dates for {config.retention_days} days.")
        if not isinstance(interaction.channel, discord.TextChannel):
            await interaction.response.send_message(
                embed=reply("Post the panel in a normal text channel."), ephemeral=True)
            return
        await interaction.channel.send(embed=embed, view=PanelView(rt))
        await interaction.response.send_message(embed=reply("Panel posted."), ephemeral=True)

    @ticket.command(name="close", description="Close this ticket.")
    @app_commands.describe(reason="Optional note shown in the thread")
    async def close(interaction: discord.Interaction, reason: str | None = None) -> None:
        await _close(rt, interaction, reason=reason)

    @ticket.command(name="claim", description="Take this ticket (staff).")
    async def claim(interaction: discord.Interaction) -> None:
        if not is_staff(interaction.user, config.staff_role_ids):
            await interaction.response.send_message(embed=reply(STAFF_ONLY), ephemeral=True)
            return
        ok = await claim_ticket(store=rt.store, thread=interaction.channel,
                                staff=interaction.user)
        await interaction.response.send_message(
            embed=reply("You took this ticket." if ok else NOT_A_TICKET), ephemeral=True)

    @ticket.command(name="add", description="Add someone to this ticket (staff).")
    @app_commands.describe(member="Who to add")
    async def add(interaction: discord.Interaction, member: discord.Member) -> None:
        if not is_staff(interaction.user, config.staff_role_ids):
            await interaction.response.send_message(embed=reply(STAFF_ONLY), ephemeral=True)
            return
        ok = await add_member(store=rt.store, thread=interaction.channel, user=member)
        await interaction.response.send_message(
            embed=reply(f"Added {member.mention} to this ticket." if ok else NOT_A_TICKET),
            ephemeral=True)

    @ticket.command(name="remove", description="Remove someone from this ticket (staff).")
    @app_commands.describe(member="Who to remove")
    async def remove(interaction: discord.Interaction, member: discord.Member) -> None:
        if not is_staff(interaction.user, config.staff_role_ids):
            await interaction.response.send_message(embed=reply(STAFF_ONLY), ephemeral=True)
            return
        ok = await remove_member(store=rt.store, thread=interaction.channel, user=member)
        await interaction.response.send_message(
            embed=reply(f"Removed {member.mention} from this ticket." if ok else NOT_A_TICKET),
            ephemeral=True)

    tree.add_command(ticket)

    @client.event
    async def setup_hook() -> None:
        client.add_view(PanelView(rt))
        client.add_view(TicketControls(rt))

    @client.event
    async def on_raw_thread_delete(payload: discord.RawThreadDeleteEvent) -> None:
        store = rt.store
        store.close_ticket(payload.thread_id, closed_by=0, closed_at=time.time())

    @client.event
    async def on_ready() -> None:
        print(f"Contain Support is online as {client.user}")
        await tree.sync()
        if not purge.is_running():
            purge.start()

    return client
