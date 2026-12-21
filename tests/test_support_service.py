import asyncio
import io
from datetime import UTC, datetime
from types import SimpleNamespace

import discord
import pytest

from contain.config import ConfigError
from contain_support.config import load_config
from contain_support.service import (
    add_member,
    claim_ticket,
    close_ticket,
    open_ticket,
    remove_member,
)
from contain_support.store import TicketStore
from contain_support.tickets import format_duration

BOT = SimpleNamespace(display_name="Contain Support", id=1, bot=True)
WHEN = datetime(2026, 12, 21, 23, 0, tzinfo=UTC)


def fake_message(author, content="", embeds=(), attachments=()):
    return SimpleNamespace(
        type=discord.MessageType.default, created_at=WHEN, clean_content=content,
        system_content="", author=author, attachments=list(attachments), embeds=list(embeds),
    )


def forbidden():
    return discord.Forbidden(SimpleNamespace(status=403, reason="Forbidden"), "no")


class FakeAttachment:
    def __init__(self, filename, size=100, fail=False):
        self.filename, self.size, self.fail = filename, size, fail
        self.url = f"https://cdn.discordapp.com/attachments/1/2/{filename}"

    async def to_file(self, *, filename=None):
        if self.fail:
            raise discord.NotFound(SimpleNamespace(status=404, reason="Not Found"), "gone")
        return discord.File(io.BytesIO(b"x" * self.size), filename=filename or self.filename)


class FakeThread:
    def __init__(self, id):
        self.id = id
        self.name = ""
        self.sent = []
        self.added = []
        self.removed = []
        self.edits = []
        self.messages = []
        self.deleted = False

    async def send(self, content=None, **kwargs):
        self.sent.append((content, kwargs))
        embeds = [kwargs["embed"]] if "embed" in kwargs else []
        self.messages.append(fake_message(BOT, content or "", embeds))

    def said(self, user, text, attachments=()):
        author = SimpleNamespace(display_name=user.name, id=user.id, bot=False)
        self.messages.append(fake_message(author, text, attachments=attachments))

    async def history(self, *, limit=None, oldest_first=None):
        for message in list(self.messages)[:limit]:
            yield message

    async def delete(self, reason=None):
        self.deleted = True

    async def add_user(self, user):
        self.added.append(user.id)

    async def remove_user(self, user):
        self.removed.append(user.id)

    async def edit(self, **kwargs):
        self.edits.append(kwargs)


class FakeChannel:
    def __init__(self, fail=False):
        self.fail = fail
        self.threads = []

    async def create_thread(self, *, name, type, invitable, reason=None):
        if self.fail:
            raise discord.Forbidden(SimpleNamespace(status=403, reason="Forbidden"), "no")
        thread = FakeThread(900 + len(self.threads))
        thread.name = name
        thread.kind = type
        thread.invitable = invitable
        self.threads.append(thread)
        return thread


class FakeUser:
    def __init__(self, id, name="Edu"):
        self.id = id
        self.name = name
        self.mention = f"<@{id}>"


def run(coro):
    return asyncio.run(coro)


def do_open(store, channel, user, *, now=1000.0, category="setup", subject="Bot is silent",
            details="It does nothing.", roles=(5,)):
    return run(open_ticket(
        store=store, channel=channel, guild_id=1, user=user, category=category,
        subject=subject, details=details, now=now, staff_role_ids=roles,
    ))


def test_open_creates_a_private_uninvitable_numbered_thread():
    store, channel = TicketStore(":memory:"), FakeChannel()
    thread, refusal = do_open(store, channel, FakeUser(10, "Edu Olivares"))
    assert refusal is None
    assert thread.name == "ticket-0001-edu-olivares"
    assert thread.kind == discord.ChannelType.private_thread and thread.invitable is False
    assert thread.added == [10]
    assert store.by_thread(thread.id)["category"] == "Setup"


def test_opening_message_mentions_only_the_user_and_staff_roles():
    store, channel = TicketStore(":memory:"), FakeChannel()
    thread, _ = do_open(store, channel, FakeUser(10), subject="@everyone help")
    content, kwargs = thread.sent[0]
    assert "<@10>" in content and "<@&5>" in content
    embed = kwargs["embed"]
    assert embed.title == "Ticket #0001 · Setup"
    assert embed.colour.value == 0xFBBF24
    assert "help" in embed.description and "It does nothing." in embed.description
    assert {f.name for f in embed.fields} >= {"Opened by", "What happens next", "Security"}
    allowed = kwargs["allowed_mentions"]
    assert allowed.everyone is False
    assert [u.id for u in allowed.users] == [10]
    assert [r.id for r in allowed.roles] == [5]


def test_second_open_is_refused_while_one_is_open():
    store, channel = TicketStore(":memory:"), FakeChannel()
    do_open(store, channel, FakeUser(10))
    thread, refusal = do_open(store, channel, FakeUser(10), now=5000.0)
    assert thread is None and "already" in refusal.lower()
    assert len(channel.threads) == 1


def test_cooldown_applies_after_closing_a_ticket():
    store, channel = TicketStore(":memory:"), FakeChannel()
    thread, _ = do_open(store, channel, FakeUser(10), now=1000.0)
    run(close_ticket(store=store, thread=thread, closed_by=FakeUser(77), now=1010.0,
                     log_channel=None))
    again, refusal = do_open(store, channel, FakeUser(10), now=1030.0)
    assert again is None and refusal
    again, refusal = do_open(store, channel, FakeUser(10), now=1100.0)
    assert refusal is None and again is not None


def test_bad_category_or_empty_subject_is_refused_without_creating_anything():
    store, channel = TicketStore(":memory:"), FakeChannel()
    assert do_open(store, channel, FakeUser(10), category="billing")[0] is None
    assert do_open(store, channel, FakeUser(10), subject="   ")[0] is None
    assert channel.threads == [] and store.open_for_user(1, 10) is None


def test_forbidden_thread_creation_leaves_no_ticket_behind():
    store, channel = TicketStore(":memory:"), FakeChannel(fail=True)
    thread, refusal = do_open(store, channel, FakeUser(10))
    assert thread is None and "thread" in refusal.lower()
    assert store.open_for_user(1, 10) is None
    ok, _ = do_open(store, FakeChannel(), FakeUser(10), now=2000.0)
    assert store.by_thread(ok.id)["number"] == 1


def close(store, thread, log, *, reason=None, now=2000.0):
    return run(close_ticket(store=store, thread=thread, closed_by=FakeUser(77, "Staffer"),
                            now=now, log_channel=log, reason=reason, delete_delay=0))


def test_close_sends_the_html_copy_to_the_log_and_deletes_the_thread():
    store, channel, log = TicketStore(":memory:"), FakeChannel(), FakeThread(1)
    thread, _ = do_open(store, channel, FakeUser(10), subject="secret subject",
                        details="private details", now=1000.0)
    thread.said(FakeUser(10), "my <b>bot</b> is offline")
    assert close(store, thread, log, reason="solved", now=1000.0 + 3 * 3600) == "deleted"
    assert thread.deleted and thread.edits == [{"locked": True}]

    _, kwargs = log.sent[0]
    entry = kwargs["embed"]
    values = {f.name: f.value for f in entry.fields}
    assert entry.title == "Ticket #0001 closed"
    assert values["Category"] == "Setup" and values["Opened by"] == "<@10>"
    assert values["Closed by"] == "<@77>" and values["Open for"] == "3h"
    assert values["Reason"] == "solved"
    assert kwargs["allowed_mentions"].users is False

    file = kwargs["file"]
    assert file.filename == "ticket-0001-edu.html"
    page = file.fp.getvalue().decode()
    assert "secret subject" in page and "private details" in page and "solved" in page
    assert "my &lt;b&gt;bot&lt;/b&gt; is offline" in page

    notice = thread.sent[-1][1]["embed"]
    assert "deleted" in notice.description
    assert {f.name: f.value for f in notice.fields}["Reason"] == "solved"


def test_close_without_a_log_channel_keeps_the_thread_archived():
    store, channel = TicketStore(":memory:"), FakeChannel()
    thread, _ = do_open(store, channel, FakeUser(10))
    assert close(store, thread, None) == "archived"
    assert not thread.deleted
    assert thread.edits == [{"archived": True, "locked": True}]
    assert "archived" in thread.sent[-1][1]["embed"].description


def test_close_keeps_the_thread_when_the_history_cannot_be_read():
    store, channel, log = TicketStore(":memory:"), FakeChannel(), FakeThread(1)
    thread, _ = do_open(store, channel, FakeUser(10))

    async def history(**kwargs):
        raise discord.Forbidden(SimpleNamespace(status=403, reason="Forbidden"), "no")
        yield  # pragma: no cover

    thread.history = history
    assert close(store, thread, log) == "archived"
    assert not thread.deleted
    _, kwargs = log.sent[0]
    assert "file" not in kwargs and kwargs["embed"].title == "Ticket #0001 closed"
    assert kwargs["embed"].footer.text.startswith("No transcript: the thread could not be read")


def test_close_archives_when_deleting_the_thread_is_refused():
    store, channel, log = TicketStore(":memory:"), FakeChannel(), FakeThread(1)
    thread, _ = do_open(store, channel, FakeUser(10))

    async def delete(reason=None):
        raise forbidden()

    thread.delete = delete
    assert close(store, thread, log) == "archived"
    assert "file" in log.sent[0][1]
    assert thread.edits == [{"locked": True}, {"archived": True, "locked": True}]


def test_close_locks_the_thread_before_reading_it():
    store, channel, log = TicketStore(":memory:"), FakeChannel(), FakeThread(1)
    thread, _ = do_open(store, channel, FakeUser(10))
    seen, read = [], thread.history

    def history(**kwargs):
        seen.append(list(thread.edits))
        return read(**kwargs)

    thread.history = history
    close(store, thread, log)
    assert seen == [[{"locked": True}]]


def test_close_copies_attachments_to_the_log_then_deletes():
    store, channel, log = TicketStore(":memory:"), FakeChannel(), FakeThread(1)
    thread, _ = do_open(store, channel, FakeUser(10))
    thread.said(FakeUser(10), "see logs", [FakeAttachment("shot.png"), FakeAttachment("a b.txt")])
    assert close(store, thread, log) == "deleted"

    entry = log.sent[0][1]
    assert entry["embed"].footer.text.startswith("HTML transcript attached, with 2 attachments")
    page = entry["file"].fp.getvalue().decode()
    assert "saved as 01-shot.png" in page and "saved as 02-a_b.txt" in page

    content, kwargs = log.sent[1]
    assert content == "Attachments from ticket #0001 (1/1)"
    assert [f.filename for f in kwargs["files"]] == ["01-shot.png", "02-a_b.txt"]


def test_close_archives_when_an_attachment_cannot_be_copied():
    store, channel, log = TicketStore(":memory:"), FakeChannel(), FakeThread(1)
    thread, _ = do_open(store, channel, FakeUser(10))
    thread.said(FakeUser(10), "see logs", [FakeAttachment("gone.png", fail=True)])
    assert close(store, thread, log) == "archived"
    assert not thread.deleted
    assert "could not be copied" in log.sent[-1][0]
    assert "archived" in thread.sent[-1][1]["embed"].description


def test_close_archives_when_an_attachment_is_too_large():
    store, channel, log = TicketStore(":memory:"), FakeChannel(), FakeThread(1)
    thread, _ = do_open(store, channel, FakeUser(10))
    thread.said(FakeUser(10), "huge", [FakeAttachment("dump.zip", size=50 * 1024 * 1024)])
    assert close(store, thread, log) == "archived"
    assert not thread.deleted and len(log.sent) == 1
    footer = log.sent[0][1]["embed"].footer.text
    assert footer.startswith("Partial transcript attached: some attachments are too large")


def test_close_archives_a_thread_too_long_for_one_file(monkeypatch):
    monkeypatch.setattr("contain_support.service.UPLOAD_LIMIT", 30_000)
    store, channel, log = TicketStore(":memory:"), FakeChannel(), FakeThread(1)
    thread, _ = do_open(store, channel, FakeUser(10))
    for _ in range(60):
        thread.said(FakeUser(10), "x" * 1000)
    assert close(store, thread, log) == "archived"
    assert not thread.deleted
    kwargs = log.sent[0][1]
    assert kwargs["embed"].footer.text.startswith("Partial transcript attached: the thread was")
    assert b"Showing the first" in kwargs["file"].fp.getvalue()


def test_close_archives_a_thread_over_the_message_cap(monkeypatch):
    monkeypatch.setattr("contain_support.service.MAX_MESSAGES", 2)
    store, channel, log = TicketStore(":memory:"), FakeChannel(), FakeThread(1)
    thread, _ = do_open(store, channel, FakeUser(10))
    thread.said(FakeUser(10), "one")
    thread.said(FakeUser(10), "two")
    assert close(store, thread, log) == "archived"
    assert not thread.deleted
    assert b"more than 2" in log.sent[0][1]["file"].fp.getvalue()


def test_close_logs_the_embed_alone_when_the_file_upload_is_refused():
    class NoFilesLog(FakeThread):
        async def send(self, content=None, **kwargs):
            if "file" in kwargs or "files" in kwargs:
                raise forbidden()
            await super().send(content, **kwargs)

    store, channel, log = TicketStore(":memory:"), FakeChannel(), NoFilesLog(1)
    thread, _ = do_open(store, channel, FakeUser(10))
    assert close(store, thread, log) == "archived"
    assert not thread.deleted and len(log.sent) == 1
    kwargs = log.sent[0][1]
    assert "file" not in kwargs
    assert kwargs["embed"].footer.text.startswith("No transcript: it could not be uploaded")


def test_close_twice_is_a_no_op():
    store, channel = TicketStore(":memory:"), FakeChannel()
    thread, _ = do_open(store, channel, FakeUser(10))
    assert run(close_ticket(store=store, thread=thread, closed_by=FakeUser(77), now=2.0,
                            log_channel=None))
    assert not run(close_ticket(store=store, thread=thread, closed_by=FakeUser(77), now=3.0,
                                log_channel=None))


def test_close_unknown_thread_returns_false():
    store = TicketStore(":memory:")
    assert not run(close_ticket(store=store, thread=FakeThread(1), closed_by=FakeUser(1),
                                now=1.0, log_channel=None))


def test_claim_records_staff_and_announces_it():
    store, channel = TicketStore(":memory:"), FakeChannel()
    thread, _ = do_open(store, channel, FakeUser(10))
    assert run(claim_ticket(store=store, thread=thread, staff=FakeUser(77)))
    assert store.by_thread(thread.id)["claimed_by"] == 77
    assert "<@77>" in thread.sent[-1][1]["embed"].description
    assert not run(claim_ticket(store=store, thread=FakeThread(1), staff=FakeUser(77)))


def test_add_and_remove_member_only_work_on_open_tickets():
    store, channel = TicketStore(":memory:"), FakeChannel()
    thread, _ = do_open(store, channel, FakeUser(10))
    assert run(add_member(store=store, thread=thread, user=FakeUser(20)))
    assert run(remove_member(store=store, thread=thread, user=FakeUser(20)))
    assert thread.added[-1] == 20 and thread.removed == [20]
    other = FakeThread(1)
    assert not run(add_member(store=store, thread=other, user=FakeUser(20)))


def test_format_duration():
    assert format_duration(30) == "under a minute"
    assert format_duration(5 * 60) == "5m"
    assert format_duration(2 * 3600 + 10 * 60) == "2h 10m"
    assert format_duration(26 * 3600) == "1d 2h"


def test_config_requires_token_and_parses_lists():
    with pytest.raises(ConfigError):
        load_config({})
    cfg = load_config({
        "SUPPORT_DISCORD_TOKEN": "t", "SUPPORT_STAFF_ROLE_IDS": "5, 6",
        "TICKET_LOG_CHANNEL_ID": "99",
    })
    assert cfg.staff_role_ids == (5, 6) and cfg.log_channel_id == 99
    assert cfg.retention_days == 30
    assert load_config({"SUPPORT_DISCORD_TOKEN": "t"}).staff_role_ids == ()
    with pytest.raises(ConfigError):
        load_config({"SUPPORT_DISCORD_TOKEN": "t", "SUPPORT_STAFF_ROLE_IDS": "a"})


class BoomChannel(FakeChannel):
    async def create_thread(self, **kwargs):
        raise RuntimeError("network down")


class NoThreadsChannel:
    """Like a voice channel's chat or a thread: it has no create_thread."""


class AddFailsChannel(FakeChannel):
    async def create_thread(self, **kwargs):
        thread = await super().create_thread(**kwargs)

        async def boom(user):
            raise discord.Forbidden(SimpleNamespace(status=403, reason="Forbidden"), "no")

        thread.add_user = boom
        thread.deleted = False

        async def delete():
            thread.deleted = True

        thread.delete = delete
        return thread


def test_unexpected_error_leaves_no_open_row():
    store = TicketStore(":memory:")
    thread, refusal = do_open(store, BoomChannel(), FakeUser(10))
    assert thread is None and refusal
    assert store.open_for_user(1, 10) is None


def test_channel_without_threads_is_refused_without_a_row():
    store = TicketStore(":memory:")
    thread, refusal = do_open(store, NoThreadsChannel(), FakeUser(10))
    assert thread is None and refusal
    assert store.open_for_user(1, 10) is None


def test_failed_add_user_deletes_the_orphan_thread():
    store, channel = TicketStore(":memory:"), AddFailsChannel()
    thread, refusal = do_open(store, channel, FakeUser(10))
    assert thread is None and refusal
    assert channel.threads[0].deleted and store.open_for_user(1, 10) is None


def test_close_still_archives_when_the_log_channel_fails():
    store, channel = TicketStore(":memory:"), FakeChannel()
    thread, _ = do_open(store, channel, FakeUser(10))

    class BadLog:
        async def send(self, *a, **k):
            raise discord.Forbidden(SimpleNamespace(status=403, reason="Forbidden"), "no")

    assert run(close_ticket(store=store, thread=thread, closed_by=FakeUser(5), now=2000.0,
                            log_channel=BadLog())) == "archived"
    assert not thread.deleted
    assert thread.edits == [{"locked": True}, {"archived": True, "locked": True}]


def test_deleted_thread_closes_the_row():
    store, channel = TicketStore(":memory:"), FakeChannel()
    thread, _ = do_open(store, channel, FakeUser(10))
    assert store.close_ticket(thread.id, closed_by=0, closed_at=2000.0) is not None
    assert store.open_for_user(1, 10) is None


class FakeMessage:
    def __init__(self, embed):
        self.embeds = [embed]
        self.edits = []

    async def edit(self, **kwargs):
        self.edits.append(kwargs)


def test_close_updates_the_opening_message_and_removes_its_buttons():
    store, channel = TicketStore(":memory:"), FakeChannel()
    thread, _ = do_open(store, channel, FakeUser(10))
    opening = FakeMessage(thread.sent[0][1]["embed"])
    run(close_ticket(store=store, thread=thread, closed_by=FakeUser(5), now=2000.0,
                     log_channel=None, opening_message=opening))
    edit = opening.edits[0]
    assert edit["view"] is None
    assert {f.name: f.value for f in edit["embed"].fields}["Status"] == "Closed"


def test_claim_updates_the_status_on_the_opening_message():
    store, channel = TicketStore(":memory:"), FakeChannel()
    thread, _ = do_open(store, channel, FakeUser(10))
    opening = FakeMessage(thread.sent[0][1]["embed"])
    run(claim_ticket(store=store, thread=thread, staff=FakeUser(77), opening_message=opening))
    edit = opening.edits[0]
    assert "view" not in edit
    assert {f.name: f.value for f in edit["embed"].fields}["Status"] == "Claimed by <@77>"


def test_close_falls_back_to_archive_only_when_locking_is_refused():
    store, channel = TicketStore(":memory:"), FakeChannel()
    thread, _ = do_open(store, channel, FakeUser(10))

    async def edit(**kwargs):
        thread.edits.append(kwargs)
        if kwargs.get("locked"):
            raise discord.Forbidden(SimpleNamespace(status=403, reason="Forbidden"), "no")

    thread.edit = edit
    assert run(close_ticket(store=store, thread=thread, closed_by=FakeUser(5), now=2000.0,
                            log_channel=None))
    assert thread.edits == [{"archived": True, "locked": True}, {"archived": True}]
