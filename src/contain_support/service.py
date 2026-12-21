"""Ticket actions on private threads. Discord objects come in as arguments, so tests use fakes."""

from __future__ import annotations

import contextlib
import logging
from datetime import UTC, datetime

import discord

from contain_support.store import TicketStore
from contain_support.tickets import (
    clean_subject,
    format_duration,
    open_refusal,
    parse_category,
    thread_name,
)

DETAILS_MAX = 1500
AMBER = 0xFBBF24
GREY = 0x6B7280
GREEN = 0x34D399

log = logging.getLogger("contain_support")


def opening_embed(
    *, number: int, category: str, subject: str, details: str, user, now: float
) -> discord.Embed:
    """The first message in a ticket thread: what was asked and what happens next."""
    embed = discord.Embed(
        title=f"Ticket #{number:04d} · {category}",
        description=f"**{subject}**\n\n>>> {details.strip()[:DETAILS_MAX]}",
        colour=AMBER,
        timestamp=datetime.fromtimestamp(now, tz=UTC),
    )
    embed.add_field(name="Opened by", value=user.mention, inline=True)
    embed.add_field(name="Category", value=category, inline=True)
    embed.add_field(name="Status", value="Open · waiting for staff", inline=True)
    embed.add_field(
        name="What happens next",
        value=(
            "1. A staff member claims this ticket and replies here.\n"
            "2. Add anything that helps: screenshots, error messages, what you already tried.\n"
            "3. Press **Close** once your issue is solved."
        ),
        inline=False,
    )
    embed.add_field(
        name="Security",
        value="Never post bot tokens, passwords or private keys. Staff will never ask for them.",
        inline=False,
    )
    embed.set_footer(text="Contain Support · Only you and staff can see this thread")
    return embed


async def open_ticket(
    *, store: TicketStore, channel, guild_id: int, user, category: str, subject: str,
    details: str, now: float, staff_role_ids: tuple[int, ...] = (), controls=None,
):
    """Create the private thread. Returns (thread, None) or (None, reason to show the user)."""
    refusal = open_refusal(
        has_open=store.open_for_user(guild_id, user.id) is not None,
        last_opened_at=store.last_opened_at(guild_id, user.id),
        now=now,
    )
    if refusal:
        return None, refusal
    try:
        category = parse_category(category)
        subject = clean_subject(subject)
    except ValueError:
        return None, "Please pick a category and give your ticket a short subject."

    if not hasattr(channel, "create_thread"):
        return None, "Tickets can only be opened from a normal text channel."

    number = store.open_ticket(
        guild_id=guild_id, user_id=user.id, category=category, opened_at=now
    )
    thread = None
    try:
        thread = await channel.create_thread(
            name=thread_name(number, user.name),
            type=discord.ChannelType.private_thread,
            invitable=False,
            reason=f"Ticket #{number:04d} opened",
        )
        await thread.add_user(user)
    except Exception as exc:  # noqa: BLE001 - any failure must free the user to retry
        store.discard(guild_id, number)
        if thread is not None:
            with contextlib.suppress(Exception):
                await thread.delete()
        if isinstance(exc, discord.Forbidden):
            return None, "I can't create private threads here. Please ping a staff member."
        return None, "Discord refused to create the ticket. Please try again in a minute."

    store.set_thread(guild_id, number, thread_id=thread.id)
    staff = " ".join(f"<@&{role_id}>" for role_id in staff_role_ids)
    body = f"{user.mention} {staff}".rstrip()
    kwargs = {
        "embed": opening_embed(
            number=number, category=category, subject=subject, details=details,
            user=user, now=now,
        ),
        "allowed_mentions": discord.AllowedMentions(
            everyone=False, users=[user], roles=[discord.Object(id=r) for r in staff_role_ids]
        )
    }
    if controls is not None:
        kwargs["view"] = controls
    await thread.send(body, **kwargs)
    return thread, None


def _with_status(message, status: str, *, colour: int):
    """Copy of the opening embed with its Status field and colour replaced."""
    if message is None or not message.embeds:
        return None
    embed = message.embeds[0].copy()
    embed.colour = colour
    for index, field in enumerate(embed.fields):
        if field.name == "Status":
            embed.set_field_at(index, name="Status", value=status, inline=field.inline)
            break
    return embed


async def _refresh_opening(message, status: str, *, colour: int, keep_controls) -> None:
    embed = _with_status(message, status, colour=colour)
    if embed is None:
        return
    kwargs = {"embed": embed}
    if keep_controls is None:
        kwargs["view"] = None
    try:
        await message.edit(**kwargs)
    except discord.HTTPException as exc:
        log.warning("Could not update the opening message: %s", exc)


async def close_ticket(
    *, store: TicketStore, thread, closed_by, now: float, log_channel,
    reason: str | None = None, opening_message=None,
) -> bool:
    row = store.close_ticket(thread.id, closed_by=closed_by.id, closed_at=now)
    if row is None:
        return False
    lasted = format_duration(now - row["opened_at"])
    notice = discord.Embed(
        title=f"Ticket #{row['number']:04d} closed",
        description="Thanks for reaching out. This thread is now locked and archived.",
        colour=GREY,
        timestamp=datetime.fromtimestamp(now, tz=UTC),
    )
    notice.add_field(name="Closed by", value=closed_by.mention, inline=True)
    notice.add_field(name="Open for", value=lasted, inline=True)
    if reason and reason.strip():
        notice.add_field(name="Reason", value=reason.strip()[:500], inline=False)
    notice.set_footer(text="Need more help? Open a new ticket from the support panel.")
    try:
        await thread.send(embed=notice, allowed_mentions=discord.AllowedMentions.none())
    except discord.HTTPException as exc:
        log.warning("Could not post the closing notice in thread %s: %s", thread.id, exc)

    await _refresh_opening(opening_message, "Closed", colour=GREY, keep_controls=None)

    if log_channel is not None:
        entry = discord.Embed(
            title=f"Ticket #{row['number']:04d} closed",
            colour=GREY,
            timestamp=datetime.fromtimestamp(now, tz=UTC),
        )
        entry.add_field(name="Category", value=row["category"], inline=True)
        entry.add_field(name="Opened by", value=f"<@{row['user_id']}>", inline=True)
        entry.add_field(name="Closed by", value=f"<@{closed_by.id}>", inline=True)
        entry.add_field(
            name="Handled by",
            value=f"<@{row['claimed_by']}>" if row["claimed_by"] else "Nobody claimed it",
            inline=True,
        )
        entry.add_field(name="Open for", value=lasted, inline=True)
        entry.set_footer(text="Metadata only. No ticket content is stored.")
        try:
            await log_channel.send(embed=entry, allowed_mentions=discord.AllowedMentions.none())
        except discord.HTTPException as exc:
            log.warning("Could not write to the ticket log channel: %s", exc)

    try:
        await thread.edit(archived=True, locked=True)
    except discord.HTTPException as exc:
        log.warning("Could not lock thread %s (%s); trying to archive only", thread.id, exc)
        try:
            await thread.edit(archived=True)
        except discord.HTTPException as exc2:
            log.warning("Could not archive thread %s: %s. Give the bot Manage Threads.",
                        thread.id, exc2)
    return True


async def claim_ticket(*, store: TicketStore, thread, staff, opening_message=None) -> bool:
    if not store.claim(thread.id, staff_id=staff.id):
        return False
    embed = discord.Embed(
        description=f"{staff.mention} has taken this ticket and will reply here.",
        colour=GREEN,
    )
    await thread.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
    await _refresh_opening(
        opening_message, f"Claimed by {staff.mention}", colour=AMBER, keep_controls=True)
    return True


async def add_member(*, store: TicketStore, thread, user) -> bool:
    if (row := store.by_thread(thread.id)) is None or row["status"] != "open":
        return False
    await thread.add_user(user)
    return True


async def remove_member(*, store: TicketStore, thread, user) -> bool:
    if (row := store.by_thread(thread.id)) is None or row["status"] != "open":
        return False
    await thread.remove_user(user)
    return True
