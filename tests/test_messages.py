"""What Contain writes: one line of text plus an embed, never the embed alone."""

from pathlib import Path

import pytest

from contain import messages
from contain.messages import (
    HONEYPOT_NOTICE,
    MESSAGE_LIMIT,
    STEPS,
    alert,
    ban_dm,
    honeypot_dm,
    moderator_dm,
    owner_alert_dm,
    owner_notice_dm,
    recovery_dm,
    reply,
    scam_dm,
)
from contain.settings import GuildSettings

ROOT = Path(__file__).parent.parent
SERVER = "My_Server"
INVITE = "https://discord.gg/abc123"
ALERT = alert("This account may be hacked", 7, "made 3 bans within 60 seconds",
              done=["removed their roles"], failed=["timeout"], notes=["They still have Admin."])

DMS = {
    "recovery": recovery_dm,
    "scam": scam_dm,
    "honeypot": honeypot_dm,
    "honeypot with invite": lambda server: honeypot_dm(server, INVITE),
    "ban": lambda server: ban_dm(server, GuildSettings()),
    "moderator": lambda server: moderator_dm(
        server, "made 3 bans", ["removed your roles"], roles_removed=True),
    "owner notice": lambda server: owner_notice_dm(server, 7, "changed my settings"),
    "owner alert": lambda server: owner_alert_dm(server, ALERT, is_owner=True),
}
every_dm = pytest.mark.parametrize("build", DMS.values(), ids=DMS)


@every_dm
def test_a_dm_is_a_line_of_text_and_an_embed(build):
    message = build(SERVER)
    assert "Contain" in message.content and "My\\_Server" in message.content
    assert message.embed.title and len(message.embed) > 0


@every_dm
def test_the_server_name_is_raw_where_discord_shows_no_formatting(build):
    message = build(SERVER)
    assert message.embed.author.name == SERVER
    shown = [message.content, message.embed.description or "",
             *(f.value for f in message.embed.fields)]
    assert not any(SERVER in text for text in shown)


@every_dm
def test_a_server_name_cannot_inject_formatting_links_or_mentions(build):
    text = build("**free** [nitro](https://evil.example) @everyone").plain()
    assert "**free**" not in text and "\\[nitro]" in text
    assert "@everyone" not in text and "https://evil.example" not in text


@every_dm
def test_a_dm_still_reads_right_without_a_server_name(build):
    message = build(None)
    assert "None" not in message.plain() and "a server you are in" in message.content
    assert message.embed.author.name is None


@every_dm
def test_messages_respect_the_limits_of_discord(build):
    message = build("*" * 100)
    assert len(message.plain()) <= MESSAGE_LIMIT and len(message.embed) <= 6000
    assert len(message.content) <= MESSAGE_LIMIT


def test_plain_text_keeps_everything_the_embed_says():
    text = ALERT.plain()
    for part in ("This account may be hacked", "<@7>", "made 3 bans within 60 seconds",
                 "Removed their roles", "Time them out", "They still have Admin."):
        assert part in text


def test_an_alert_shows_the_mention_and_the_id_outside_the_embed():
    assert "<@7>" in ALERT.content and "`7`" in ALERT.content
    assert "made 3 bans within 60 seconds" in ALERT.content


def test_mentions_never_go_where_discord_would_not_render_them():
    for message in (ALERT, *(build(SERVER) for build in DMS.values())):
        assert "<@" not in message.embed.title + (message.embed.footer.text or "")


def test_long_values_are_cut_to_what_an_embed_takes():
    long = alert("Title", 7, "x", done=["a" * 3000], notes=["b" * 9000])
    assert len(long.embed.description) <= 4096
    assert all(len(f.value) <= 1024 for f in long.embed.fields)
    assert len(long.embed) <= 6000 and len(long.plain()) <= MESSAGE_LIMIT


def test_an_alert_has_no_empty_fields():
    message = alert("Title", 7, "did something")
    assert message.embed.fields == [] and message.embed.description is None


def test_the_kick_dm_carries_the_invite_in_the_text():
    message = honeypot_dm(SERVER, INVITE)
    assert INVITE in message.content and INVITE in message.plain()
    assert "once" in message.plain() and "7 days" in message.plain()


def test_the_kick_dm_does_not_promise_an_invite_it_does_not_have():
    message = honeypot_dm(SERVER)
    assert "http" not in message.content and "invite above" not in message.plain()
    assert "7 days" not in message.plain()


def test_the_ban_dm_has_no_invite():
    assert "discord.gg" not in ban_dm(SERVER, GuildSettings()).plain()


def test_the_owner_only_gets_recovery_steps_for_their_own_account():
    assert "password" in owner_alert_dm(SERVER, ALERT, is_owner=True).plain()
    assert "password" not in owner_alert_dm(SERVER, ALERT, is_owner=False).plain()


def test_the_honeypot_notice_works_without_its_embed():
    assert "DO NOT WRITE" in HONEYPOT_NOTICE.content and "kicked" in HONEYPOT_NOTICE.content
    assert HONEYPOT_NOTICE.embed.image.url.endswith("/brand/dm/honeypot.png")


def test_every_linked_image_is_in_the_repository():
    sent = [ALERT, HONEYPOT_NOTICE, *(build(SERVER) for build in DMS.values())]
    urls = {url for m in sent for url in (m.embed.image.url, m.embed.thumbnail.url) if url}
    assert len(urls) == 6
    for url in urls:
        assert url.startswith(messages.IMAGES)
        assert (ROOT / "brand" / url.removeprefix(messages.IMAGES)).is_file()


def test_a_reply_is_a_plain_box_without_images():
    embed = reply("Honeypot is off.")
    assert embed.description == "Honeypot is off." and embed.image.url is None
    assert reply("x" * 5000, title="Settings").title == "Settings"
    assert len(reply("x" * 5000).description) == 4096


@pytest.mark.parametrize("step", ["roles", "timeout", "kick", "ban"])
def test_an_alert_says_outside_the_embed_what_is_left_to_do(step):
    content = alert("x", 7, "did a thing", failed=[step]).content
    assert STEPS[step] in content and "by hand" in content


def test_an_alert_with_nothing_left_to_do_asks_for_nothing():
    assert "by hand" not in alert("x", 7, "did a thing", failed=["delete", "dm"]).content
