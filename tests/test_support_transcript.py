from datetime import UTC, datetime
from types import SimpleNamespace

import discord

from contain_support.transcript import (
    Line,
    attachment_names,
    fit_transcript,
    line_from_message,
    render_transcript,
)

T = datetime(2026, 12, 21, 23, 0, tzinfo=UTC)
TICKET = {
    "number": 1, "category": "Setup", "user_id": 10, "opened_at": T.timestamp(),
    "closed_at": T.timestamp() + 3600, "closed_by": 77, "claimed_by": 77,
}


def line(content="hi", **kw):
    base = {"author": "Edu", "author_id": 10, "bot": False, "created_at": T, "content": content}
    base.update(kw)
    return Line(**base)


def render(lines, **kw):
    return render_transcript(
        ticket=TICKET, thread_name="ticket-0001-edu", guild_name="Contain | Support",
        lines=lines, **kw,
    ).decode()


def test_transcript_escapes_html_in_messages_and_names():
    out = render([line("<script>alert(1)</script>", author="<b>x</b>")])
    assert "<script>alert(1)" not in out and "&lt;script&gt;alert(1)" in out
    assert "<b>x</b>" not in out


def test_transcript_blocks_scripts_and_remote_loads():
    out = render([line()])
    assert "Content-Security-Policy" in out and "default-src 'none'" in out
    assert "<script" not in out.lower()


def test_transcript_header_has_ticket_metadata():
    out = render([line(), line("on it", author="Staffer", author_id=77)])
    assert "Ticket #0001" in out and "Setup" in out and "Contain | Support" in out
    assert "1h" in out and "Staffer" in out and "2026-12-21 23:00 UTC" in out


def test_mentions_show_names_when_known():
    out = render([line("ping <@77> and <@!5>"), line("ok", author="Staffer", author_id=77)])
    assert "@Staffer" in out and "&lt;@!5&gt;" in out


def test_attachments_are_links_and_only_https():
    out = render([line("", attachments=(
        ("log.txt", "https://cdn.discordapp.com/a/log.txt", 2048),
        ("bad.txt", "javascript:alert(1)", 1),
    ))])
    assert 'href="https://cdn.discordapp.com/a/log.txt"' in out and "2.0 KB" in out
    assert "javascript:" not in out and "bad.txt" in out


def test_embeds_and_system_lines_are_rendered():
    out = render([
        line("", bot=True, embeds=(("Ticket #0001 · Setup", "Bot is silent", (("Status", "Open"),)),)),
        line("Edu joined the thread.", system=True),
    ])
    assert "Bot is silent" in out and "Status" in out and "Edu joined the thread." in out


def test_fit_truncates_to_the_size_limit_and_says_how_many_it_kept():
    lines = [line("x" * 1000) for _ in range(200)]
    data, kept = fit_transcript(ticket=TICKET, thread_name="t", guild_name="g", lines=lines,
                                max_bytes=50_000)
    assert len(data) <= 50_000 and 0 < kept < 200
    assert f"Showing the first {kept} of 200 messages".encode() in data


def test_fit_keeps_everything_that_fits():
    data, kept = fit_transcript(ticket=TICKET, thread_name="t", guild_name="g",
                                lines=[line(), line()], max_bytes=1_000_000)
    assert kept == 2 and b"Showing the first" not in data


def test_capped_transcript_says_the_thread_had_more():
    out = render([line(), line()], capped=True)
    assert "more than 2" in out and "archived" in out


def test_attachments_get_numbered_safe_names_shown_in_the_transcript():
    lines = [
        line("", attachments=(("my shot.png", "https://cdn/x", 5),)),
        line("", attachments=(("../../etc/passwd", "https://cdn/y", 5), ("😀", "https://cdn/z", 1))),
    ]
    assert attachment_names(lines) == ["01-my_shot.png", "02-etc_passwd", "03-file"]
    out = render(lines)
    assert "saved as 01-my_shot.png" in out and "saved as 03-file" in out


def test_system_message_attachments_do_not_shift_later_labels():
    lines = [
        line("joined", system=True, attachments=(("sys.png", "https://cdn/s", 1),)),
        line("", attachments=(("mine.png", "https://cdn/m", 1),)),
    ]
    out = render(lines)
    assert "saved as 01-sys.png" not in out and "saved as 02-mine.png" in out


def test_line_from_message_reads_discord_messages():
    embed = discord.Embed(title="T", description="D").add_field(name="F", value="V")
    msg = SimpleNamespace(
        type=discord.MessageType.default, created_at=T, clean_content="hello", system_content="",
        author=SimpleNamespace(display_name="Edu", id=10, bot=False),
        attachments=[SimpleNamespace(filename="a.png", url="https://cdn/a.png", size=10)],
        embeds=[embed],
    )
    ln = line_from_message(msg)
    assert ln.content == "hello" and not ln.system
    assert ln.attachments == (("a.png", "https://cdn/a.png", 10),)
    assert ln.embeds == (("T", "D", (("F", "V"),)),)
