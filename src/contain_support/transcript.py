"""A self-contained HTML copy of a ticket thread, built in memory and never written to disk."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass
from datetime import UTC, datetime

import discord

from contain_support.tickets import format_duration

MAX_MESSAGES = 5000
_CHAT_TYPES = {
    discord.MessageType.default,
    discord.MessageType.reply,
    discord.MessageType.chat_input_command,
    discord.MessageType.context_menu_command,
}
_MENTION = re.compile(r"<@!?(\d+)>")

_CSS = """
:root{color-scheme:dark}
body{margin:0;background:#1e1f22;color:#dbdee1;font:15px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif}
header{padding:24px 32px;background:#111214;border-bottom:1px solid #2b2d31}
h1{margin:0;font-size:20px;color:#fff}h1 span{color:#fbbf24}
.sub{margin:4px 0 0;color:#949ba4}
dl{display:grid;grid-template-columns:repeat(auto-fill,minmax(190px,1fr));gap:12px 24px;margin:18px 0 0}
dt{font-size:11px;text-transform:uppercase;letter-spacing:.06em;color:#949ba4}
dd{margin:2px 0 0;color:#f2f3f5}
main{padding:16px 32px 40px;max-width:960px}
.msg{display:grid;grid-template-columns:40px 1fr;gap:12px;padding:8px 0}
.avatar{width:40px;height:40px;border-radius:50%;background:#fbbf24;color:#111214;display:grid;place-items:center;font-weight:700}
.bot .avatar{background:#2dd4bf}
.name{font-weight:600;color:#fff}
.tag{font-size:10px;background:#5865f2;color:#fff;border-radius:3px;padding:1px 4px;margin-left:6px}
.time{color:#949ba4;font-size:12px;margin-left:8px}
.body{white-space:pre-wrap;overflow-wrap:anywhere}
.system{color:#949ba4;font-style:italic;padding:4px 0 4px 52px}
.embed{border-left:4px solid #fbbf24;background:#2b2d31;border-radius:4px;padding:10px 14px;margin-top:6px;max-width:560px}
.embed b{display:block;color:#fff}
.field{margin-top:8px}.field i{display:block;font-style:normal;font-size:12px;font-weight:600;color:#b5bac1}
.file{margin-top:4px}.file a{color:#00a8fc}
.note{margin:16px 0;padding:10px 14px;border:1px solid #fbbf24;border-radius:6px;color:#fbbf24}
footer{padding:16px 32px;color:#949ba4;font-size:12px;border-top:1px solid #2b2d31}
"""


@dataclass(frozen=True)
class Line:
    author: str
    author_id: int
    bot: bool
    created_at: datetime
    content: str
    attachments: tuple[tuple[str, str, int], ...] = ()
    embeds: tuple[tuple[str, str, tuple[tuple[str, str], ...]], ...] = ()
    system: bool = False


def line_from_message(message) -> Line:
    system = message.type not in _CHAT_TYPES
    return Line(
        author=message.author.display_name,
        author_id=message.author.id,
        bot=bool(message.author.bot),
        created_at=message.created_at,
        content=(message.system_content if system else message.clean_content) or "",
        attachments=tuple((a.filename, a.url, a.size) for a in message.attachments),
        embeds=tuple(
            (e.title or "", e.description or "",
             tuple((f.name or "", f.value or "") for f in e.fields))
            for e in message.embeds
        ),
        system=system,
    )


def _when(value) -> str:
    if value is None:
        return "-"
    if not isinstance(value, datetime):
        value = datetime.fromtimestamp(value, tz=UTC)
    return value.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC")


def _text(raw: str, names: dict[int, str]) -> str:
    def name(match: re.Match) -> str:
        user_id = int(match.group(1))
        return f"@{names[user_id]}" if user_id in names else match.group(0)

    return html.escape(_MENTION.sub(name, raw))


def _who(user_id, names: dict[int, str]) -> str:
    if not user_id:
        return "-"
    name = names.get(user_id)
    return html.escape(f"{name} ({user_id})" if name else str(user_id))


def _size(n: int) -> str:
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.1f} KB"
    return f"{n / (1024 * 1024):.1f} MB"


def attachment_names(lines: list[Line]) -> list[str]:
    """Numbered, filesystem-safe names for every attachment, in thread order.

    The transcript labels each attachment with the same name the bot uses when
    it uploads the file to the ticket log, so staff can match them up.
    """
    names = []
    for ln in lines:
        for filename, _url, _size in ln.attachments:
            safe = re.sub(r"[^A-Za-z0-9._-]+", "_", filename).strip("._")[-80:] or "file"
            names.append(f"{len(names) + 1:02d}-{safe}")
    return names


def _message(line: Line, names: dict[int, str], saved: list[str]) -> str:
    if line.system:
        del saved[:len(line.attachments)]  # keep later "saved as" labels in step
        return (f'<div class="system">{_text(line.content, names)}'
                f' · {_when(line.created_at)}</div>')
    parts = []
    if line.content:
        parts.append(f'<div class="body">{_text(line.content, names)}</div>')
    for title, description, fields in line.embeds:
        inner = f"<b>{_text(title, names)}</b>" if title else ""
        if description:
            inner += f'<div class="body">{_text(description, names)}</div>'
        for fname, fvalue in fields:
            inner += (f'<div class="field"><i>{_text(fname, names)}</i>'
                      f'<span class="body">{_text(fvalue, names)}</span></div>')
        parts.append(f'<div class="embed">{inner}</div>')
    for filename, url, size in line.attachments:
        label = f"{html.escape(filename)} ({_size(size)})"
        if url.startswith("https://"):
            label = f'<a href="{html.escape(url, quote=True)}" rel="noreferrer">{label}</a>'
        copy = f' <span class="time">saved as {html.escape(saved.pop(0))}</span>' if saved else ""
        parts.append(f'<div class="file">📎 {label}{copy}</div>')
    initial = html.escape((line.author[:1] or "?").upper())
    tag = '<span class="tag">BOT</span>' if line.bot else ""
    return (
        f'<div class="msg{" bot" if line.bot else ""}"><div class="avatar">{initial}</div><div>'
        f'<span class="name">{html.escape(line.author)}</span>{tag}'
        f'<span class="time">{_when(line.created_at)}</span>{"".join(parts)}</div></div>'
    )


def render_transcript(
    *, ticket: dict, thread_name: str, guild_name: str, lines: list[Line],
    total: int | None = None, capped: bool = False,
) -> bytes:
    """Render the thread. `capped` means the thread had more messages than were read."""
    names: dict[int, str] = {}
    for ln in lines:
        names.setdefault(ln.author_id, ln.author)
    total = len(lines) if total is None else total
    number = f"#{ticket['number']:04d}"
    category = html.escape(ticket["category"])
    closed_at = ticket["closed_at"]
    lasted = format_duration(closed_at - ticket["opened_at"]) if closed_at else "-"
    meta = [
        ("Category", category),
        ("Opened by", _who(ticket["user_id"], names)),
        ("Opened", _when(ticket["opened_at"])),
        ("Handled by", _who(ticket["claimed_by"], names) if ticket["claimed_by"] else "Nobody"),
        ("Closed by", _who(ticket["closed_by"], names)),
        ("Closed", _when(closed_at)),
        ("Open for", lasted),
        ("Messages", f"more than {total}" if capped else str(total)),
    ]
    if ticket.get("reason"):
        meta.append(("Reason", _text(ticket["reason"], names)))
    note = ""
    if capped:
        note = (f'<p class="note">Showing the first {len(lines)} messages: the thread had '
                f"more than {total}, so it was archived in Discord, not deleted.</p>")
    elif total > len(lines):
        note = (f'<p class="note">Showing the first {len(lines)} of {total} messages: '
                "the full thread was too large to attach, so it was archived in Discord, "
                "not deleted.</p>")
    saved = attachment_names(lines)
    body = "\n".join(_message(ln, names, saved) for ln in lines)
    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>Ticket {number} · {category}</title>
<style>{_CSS}</style>
</head>
<body>
<header>
<h1><span>Ticket {number}</span> · {category}</h1>
<p class="sub">{html.escape(guild_name)} · {html.escape(thread_name)}</p>
<dl>{"".join(f"<div><dt>{k}</dt><dd>{v}</dd></div>" for k, v in meta)}</dl>
</header>
<main>
{note}
{body}
</main>
<footer>Saved by Contain Support when the ticket closed. Staff only: do not share it outside
the team. If the thread was deleted, its files are in the ticket log under the "saved as"
names above. If it was archived, the links above still work.</footer>
</body>
</html>
"""
    return page.encode("utf-8")


def fit_transcript(
    *, ticket: dict, thread_name: str, guild_name: str, lines: list[Line], max_bytes: int,
    capped: bool = False,
) -> tuple[bytes, int]:
    """Render the thread, dropping the newest messages until it fits the upload limit.

    Returns the HTML and how many messages it holds; fewer than len(lines) means
    the copy is partial.
    """
    keep = len(lines)
    while True:
        data = render_transcript(ticket=ticket, thread_name=thread_name, guild_name=guild_name,
                                 lines=lines[:keep], total=len(lines), capped=capped)
        if len(data) <= max_bytes or keep == 0:
            return data, keep
        keep = int(keep * 0.8)
