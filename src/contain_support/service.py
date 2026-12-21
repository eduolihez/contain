"""Ticket actions on private threads. Discord objects come in as arguments, so tests use fakes."""

from __future__ import annotations

import asyncio
import contextlib
import io
import logging
import re
from dataclasses import dataclass
from dataclasses import field as dc_field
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
from contain_support.transcript import (
    MAX_MESSAGES,
    attachment_names,
    fit_transcript,
    line_from_message,
)

DETAILS_MAX = 1500
AMBER = 0xFBBF24
GREY = 0x6B7280
GREEN = 0x34D399
UPLOAD_LIMIT = 8 * 1024 * 1024  # below Discord's 10 MiB floor for every server
DELETE_DELAY = 5.0  # seconds the closing notice stays up before the thread goes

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
    embed.set_footer(text="Contain Support · Only you and staff can see this thread. "
                          "Staff keep a copy when it closes.")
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


@dataclass
class _Copy:
    """What close_ticket could read from the thread before deleting it."""

    file: discord.File | None
    problem: str | None = None  # why the copy is not complete, if it isn't
    attachments: list = dc_field(default_factory=list)  # (discord.Attachment, saved name)


async def _read_transcript(thread, ticket: dict, guild, max_bytes: int) -> _Copy:
    """The thread as an in-memory HTML file, plus the attachments still to copy."""
    try:
        messages = [m async for m in thread.history(limit=MAX_MESSAGES + 1, oldest_first=True)]
    except discord.HTTPException as exc:
        log.warning("Could not read thread %s for its transcript: %s", thread.id, exc)
        return _Copy(None, "the thread could not be read")
    capped = len(messages) > MAX_MESSAGES
    messages = messages[:MAX_MESSAGES]
    lines = [line_from_message(m) for m in messages]
    data, kept = fit_transcript(
        ticket=ticket, thread_name=thread.name or "", guild_name=getattr(guild, "name", ""),
        lines=lines, max_bytes=max_bytes, capped=capped,
    )
    slug = re.sub(r"[^a-z0-9-]", "", (thread.name or "").lower()) or f"ticket-{ticket['number']:04d}"
    file = discord.File(io.BytesIO(data), filename=f"{slug}.html",
                        description=f"Transcript of ticket #{ticket['number']:04d}")
    if capped or kept < len(lines):
        return _Copy(file, "the thread was too long to copy in full")
    attachments = [a for m in messages for a in m.attachments]
    if any(a.size > max_bytes for a in attachments):
        return _Copy(file, "some attachments are too large to copy")
    return _Copy(file, None, list(zip(attachments, attachment_names(lines), strict=True)))


async def _log_entry(log_channel, entry: discord.Embed, transcript) -> bool:
    kwargs = {"embed": entry, "allowed_mentions": discord.AllowedMentions.none()}
    if transcript is not None:
        kwargs["file"] = transcript
    try:
        await log_channel.send(**kwargs)
    except discord.HTTPException as exc:
        log.warning("Could not write to the ticket log channel: %s", exc)
        return False
    return True


def _batches(attachments: list, max_bytes: int) -> list[list]:
    """Group attachments into messages of at most 10 files and max_bytes in total."""
    batches, size = [], 0
    for item in attachments:
        if not batches or len(batches[-1]) == 10 or size + item[0].size > max_bytes:
            batches.append([])
            size = 0
        batches[-1].append(item)
        size += item[0].size
    return batches


async def _upload_attachments(log_channel, number: int, attachments: list, max_bytes: int) -> bool:
    """Copy the thread's attachments into the log, one batch in memory at a time."""
    batches = _batches(attachments, max_bytes)
    for i, batch in enumerate(batches, start=1):
        try:
            files = [await a.to_file(filename=name) for a, name in batch]
            await log_channel.send(
                f"Attachments from ticket #{number:04d} ({i}/{len(batches)})",
                files=files, allowed_mentions=discord.AllowedMentions.none(),
            )
        except discord.HTTPException as exc:
            log.warning("Could not copy the attachments of ticket #%04d: %s", number, exc)
            with contextlib.suppress(discord.HTTPException):
                await log_channel.send(
                    f"Some attachments from ticket #{number:04d} could not be copied here, "
                    "so its thread was archived instead of deleted.",
                    allowed_mentions=discord.AllowedMentions.none(),
                )
            return False
    return True


async def _archive(thread) -> None:
    try:
        await thread.edit(archived=True, locked=True)
    except discord.HTTPException as exc:
        log.warning("Could not lock thread %s (%s); trying to archive only", thread.id, exc)
        try:
            await thread.edit(archived=True)
        except discord.HTTPException as exc2:
            log.warning("Could not archive thread %s: %s. Give the bot Manage Threads.",
                        thread.id, exc2)


async def close_ticket(
    *, store: TicketStore, thread, closed_by, now: float, log_channel,
    reason: str | None = None, opening_message=None, delete_delay: float = DELETE_DELAY,
) -> str | None:
    """Close the ticket. Returns "deleted", "archived", or None if it was not open.

    The thread is only deleted once its HTML copy is safely in the ticket log;
    if anything on the way fails, it is locked and archived instead.
    """
    row = store.close_ticket(thread.id, closed_by=closed_by.id, closed_at=now)
    if row is None:
        return None
    reason = reason.strip()[:500] if reason and reason.strip() else None
    ticket = {**row, "reason": reason}
    lasted = format_duration(now - row["opened_at"])
    when = datetime.fromtimestamp(now, tz=UTC)

    await _refresh_opening(opening_message, "Closed", colour=GREY, keep_controls=None)

    saved = False
    if log_channel is not None:
        # Lock first so nothing is posted between reading the thread and deleting it.
        try:
            await thread.edit(locked=True)
        except discord.HTTPException as exc:
            log.warning("Could not lock thread %s before copying it: %s", thread.id, exc)
        guild = getattr(log_channel, "guild", None)
        max_bytes = min(getattr(guild, "filesize_limit", UPLOAD_LIMIT), UPLOAD_LIMIT)
        copy = await _read_transcript(thread, ticket, guild, max_bytes)
        entry = discord.Embed(title=f"Ticket #{row['number']:04d} closed", colour=GREY,
                              timestamp=when)
        entry.add_field(name="Category", value=row["category"], inline=True)
        entry.add_field(name="Opened by", value=f"<@{row['user_id']}>", inline=True)
        entry.add_field(name="Closed by", value=f"<@{closed_by.id}>", inline=True)
        entry.add_field(
            name="Handled by",
            value=f"<@{row['claimed_by']}>" if row["claimed_by"] else "Nobody claimed it",
            inline=True,
        )
        entry.add_field(name="Open for", value=lasted, inline=True)
        if reason:
            entry.add_field(name="Reason", value=reason, inline=False)
        if copy.file is None:
            footer = f"No transcript: {copy.problem}. The thread was archived."
        elif copy.problem:
            footer = f"Partial transcript attached: {copy.problem}. The thread was archived."
        elif copy.attachments:
            count = len(copy.attachments)
            footer = (f"HTML transcript attached, with {count} attachment"
                      f"{'s' if count != 1 else ''} copied below. Staff only.")
        else:
            footer = "HTML transcript attached. Staff only."
        entry.set_footer(text=footer)
        logged = await _log_entry(log_channel, entry, copy.file)
        if not logged and copy.file is not None:
            # Usually a missing Attach Files permission: still leave a record.
            entry.set_footer(text="No transcript: it could not be uploaded here. "
                                  "The thread was archived.")
            await _log_entry(log_channel, entry, None)
        saved = logged and copy.file is not None and copy.problem is None
        if saved and copy.attachments:
            saved = await _upload_attachments(log_channel, row["number"], copy.attachments,
                                              max_bytes)

    notice = discord.Embed(
        title=f"Ticket #{row['number']:04d} closed",
        description=(
            "Thanks for reaching out. Staff have a copy of this conversation, "
            "and this thread will be deleted in a few seconds."
            if saved else
            "Thanks for reaching out. This thread is now locked and archived."
        ),
        colour=GREY,
        timestamp=when,
    )
    notice.add_field(name="Closed by", value=closed_by.mention, inline=True)
    notice.add_field(name="Open for", value=lasted, inline=True)
    if reason:
        notice.add_field(name="Reason", value=reason, inline=False)
    notice.set_footer(text="Need more help? Open a new ticket from the support panel.")
    try:
        await thread.send(embed=notice, allowed_mentions=discord.AllowedMentions.none())
    except discord.HTTPException as exc:
        log.warning("Could not post the closing notice in thread %s: %s", thread.id, exc)

    if saved:
        if delete_delay:
            await asyncio.sleep(delete_delay)
        try:
            await thread.delete(reason=f"Ticket #{row['number']:04d} closed; transcript saved")
            return "deleted"
        except discord.HTTPException as exc:
            log.warning("Could not delete thread %s (%s). Give the bot Manage Threads.",
                        thread.id, exc)
    await _archive(thread)
    return "archived"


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
