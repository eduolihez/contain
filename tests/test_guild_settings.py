"""Per-server settings: defaults, limits, storage, and no crossover between servers."""

import asyncio
from types import SimpleNamespace as NS

import discord
import pytest

from contain.bot import DiscordActions, handle_message
from contain.detector import Hit, SpamDetector
from contain.messages import Message, reply, scam_dm, span
from contain.responder import respond
from contain.settings import GuildSettings
from contain.settings_commands import (
    OWNER_ONLY,
    apply_settings,
    build_settings_group,
    can_configure,
    change_settings,
    describe,
)
from contain.store import Store
from tests.test_responder import FakeActions

TEXT = "free nitro at evil.com now"


def say(det, store, actions, *, guild, ch, t=0.0, user=1, content=TEXT):
    return asyncio.run(handle_message(
        detector=det, store=store, actions=actions, now=t, guild_id=guild, channel_id=ch,
        message_id=ch, user_id=user, content=content, is_bot=False, is_webhook=False,
        can_moderate=False,
    ))


# --- values and limits ---

def test_defaults_are_the_behaviour_contain_had_before_settings():
    s = GuildSettings()
    assert (s.spam_channels, s.spam_window_seconds, s.timeout_minutes) == (3, 60, 60)
    assert s.mod_log_channel_id is None


@pytest.mark.parametrize("bad", [
    {"spam_channels": 1}, {"spam_channels": 11}, {"spam_channels": "3"}, {"spam_channels": True},
    {"spam_window_seconds": 9}, {"spam_window_seconds": 601},
    {"timeout_minutes": 0}, {"timeout_minutes": 28 * 24 * 60 + 1}, {"mod_log_channel_id": "x"},
])
def test_values_outside_the_limits_are_rejected(bad):
    with pytest.raises(ValueError):
        GuildSettings(**bad)


@pytest.mark.parametrize("text", ["", "not json", "[]", "null", '{"spam_channels": 999}'])
def test_unreadable_stored_settings_fall_back_to_defaults(text):
    assert GuildSettings.from_json(text) == GuildSettings()


def test_one_bad_stored_value_does_not_lose_the_good_ones():
    s = GuildSettings.from_json('{"spam_channels": 5, "timeout_minutes": -1, "from_the_future": 1}')
    assert s == GuildSettings(spam_channels=5)


def test_store_keeps_settings_per_server():
    store = Store(":memory:")
    store.save_settings(1, GuildSettings(spam_channels=5, mod_log_channel_id=77))
    store.save_settings(1, GuildSettings(spam_channels=6, mod_log_channel_id=77))
    assert store.settings(1) == GuildSettings(spam_channels=6, mod_log_channel_id=77)
    assert store.settings(2) == GuildSettings()


# --- detection and response ---

def test_two_servers_do_not_share_settings():
    det, store, actions = SpamDetector(), Store(":memory:"), FakeActions()
    store.save_settings(1, GuildSettings(spam_channels=2, timeout_minutes=5))
    assert say(det, store, actions, guild=1, ch=10) is None
    assert say(det, store, actions, guild=2, ch=20) is None
    assert say(det, store, actions, guild=1, ch=11, t=1) is not None
    assert say(det, store, actions, guild=2, ch=21, t=1) is None
    assert say(det, store, actions, guild=2, ch=22, t=2) is not None
    assert [c for c in actions.calls if c[0] == "timeout"] == [
        ("timeout", 1, 1, 5), ("timeout", 2, 1, 60)]


def test_a_quiet_server_with_a_short_window_does_not_shorten_another_ones():
    det, store, actions = SpamDetector(), Store(":memory:"), FakeActions()
    store.save_settings(1, GuildSettings(spam_window_seconds=600))
    store.save_settings(2, GuildSettings(spam_window_seconds=10))
    say(det, store, actions, guild=1, ch=1, t=0)
    say(det, store, actions, guild=1, ch=2, t=250)
    say(det, store, actions, guild=2, ch=9, t=300, user=2)
    assert say(det, store, actions, guild=1, ch=3, t=500) is not None


def test_shortening_the_window_applies_to_messages_already_seen():
    det, store, actions = SpamDetector(), Store(":memory:"), FakeActions()
    store.save_settings(1, GuildSettings(spam_window_seconds=600))
    say(det, store, actions, guild=1, ch=1, t=0)
    say(det, store, actions, guild=1, ch=2, t=1)
    store.save_settings(1, GuildSettings(spam_window_seconds=10))
    assert say(det, store, actions, guild=1, ch=3, t=100) is None


@pytest.mark.parametrize(("seconds", "text"), [
    (60, "60 seconds"), (90, "90 seconds"), (600, "10 minutes"), (3600, "60 minutes"),
    (7200, "2 hours"), (9000, "2 hours 30 minutes"), (86400, "24 hours"),
    (28 * 86400, "28 days"), (3 * 86400 + 3600, "3 days 1 hour"),
])
def test_spans_are_easy_to_read(seconds, text):
    assert span(seconds) == text


def test_dm_and_alert_say_the_configured_times():
    a = FakeActions()
    hit = Hit(9, 1, "abc", (1, 2), ((1, 11), (2, 12)))
    settings = GuildSettings(timeout_minutes=1440, spam_window_seconds=600)
    asyncio.run(respond(hit, actions=a, store=Store(":memory:"), now=1.0, settings=settings))
    dm = next(c[2] for c in a.calls if c[0] == "dm")
    assert "24 hours" in dm and "60 minutes" not in dm
    assert "2 channels within 10 minutes" in a.calls[-1][2]
    assert "24 hours" in scam_dm("S", 1440).content


# --- alerts ---

class Channel:
    def __init__(self, cid, guild_id):
        self.id, self.guild, self.sent = cid, NS(id=guild_id, me="me"), []

    def permissions_for(self, who):
        return discord.Permissions.all()

    async def send(self, text, **_):
        self.sent.append(text)


def said(text):
    return Message(text, reply("details"))


def alerts(store, env_channel, *channels):
    client = NS(get_channel=lambda cid: next((c for c in channels if c.id == cid), None))
    return DiscordActions(client, env_channel, store)


def test_alerts_stay_in_their_own_server():
    store, mine, other = Store(":memory:"), Channel(100, 1), Channel(200, 2)
    store.save_settings(2, GuildSettings(mod_log_channel_id=200))
    actions = alerts(store, 100, mine, other)
    for guild in (1, 2, 3):
        asyncio.run(actions.alert(guild, said(f"alert {guild}")))
    assert mine.sent == ["alert 1"] and other.sent == ["alert 2"]


def test_a_setting_that_points_at_another_servers_channel_is_ignored():
    store, mine = Store(":memory:"), Channel(100, 1)
    store.save_settings(2, GuildSettings(mod_log_channel_id=100))
    asyncio.run(alerts(store, None, mine).alert(2, said("leak")))
    assert mine.sent == []


def test_a_deleted_alert_channel_falls_back_to_the_environment_one():
    store, mine = Store(":memory:"), Channel(100, 1)
    store.save_settings(1, GuildSettings(mod_log_channel_id=999))
    asyncio.run(alerts(store, 100, mine).alert(1, said("hello")))
    assert mine.sent == ["hello"]


def test_the_longest_timeout_stays_under_discords_limit():
    import datetime as dt

    asked = []

    class Member:
        top_role = 1
        guild_permissions = discord.Permissions.none()

        async def timeout(self, length, *, reason):
            asked.append(length)

    async def fetch_member(uid):
        return Member()

    guild = NS(owner_id=42, fetch_member=fetch_member,
               me=NS(top_role=5, guild_permissions=discord.Permissions.all()))
    actions = DiscordActions(NS(get_guild=lambda gid: guild), None)
    asyncio.run(actions.timeout(1, 5, 28 * 24 * 60))
    assert dt.timedelta(days=27, hours=23) < asked[0] < dt.timedelta(days=28)


# --- /settings ---

def everything():
    return NS(guild_permissions=discord.Permissions.all())


def person(uid=5, *, admin=False):
    return NS(id=uid, guild_permissions=NS(administrator=admin))


GUILD = NS(id=1, owner_id=42, me=everything())


def test_only_the_owner_and_admins_can_configure():
    assert can_configure(person(42), GUILD) and can_configure(person(admin=True), GUILD)
    assert not can_configure(person(), GUILD)


def test_change_settings_saves_only_what_was_given():
    store = Store(":memory:")
    store.save_settings(1, GuildSettings(spam_channels=5))
    reply = change_settings(store, GUILD, person(admin=True), timeout_minutes=10,
                            spam_window_seconds=None)
    assert store.settings(1) == GuildSettings(spam_channels=5, timeout_minutes=10)
    assert "10 minutes" in reply


def test_change_settings_refuses_people_without_permission_and_bad_values():
    store = Store(":memory:")
    assert "administrator" in change_settings(store, GUILD, person(), timeout_minutes=10)
    assert "timeout" in change_settings(store, GUILD, person(42), timeout_minutes=0)
    assert store.settings(1) == GuildSettings()


def test_describe_lists_every_value():
    text = describe(GuildSettings(mod_log_channel_id=77))
    assert "3 channels" in text and "60 seconds" in text and "60 minutes" in text
    assert "<#77>" in text


def test_the_settings_command_builds_with_the_limits_discord_will_enforce():
    group = build_settings_group(Store(":memory:"))
    assert group.guild_only and group.default_permissions.administrator
    assert {c.name for c in group.commands} >= {"show", "detection", "alerts"}
    limits = {p.name: (p.min_value, p.max_value) for p in group.get_command("detection").parameters}
    assert limits == {"channels": (2, 10), "seconds": (10, 600), "timeout_minutes": (1, 40320)}


def test_apply_settings_reports_refusal():
    store = Store(":memory:")
    admin = NS(id=2, guild_permissions=discord.Permissions(administrator=True))
    guild = NS(id=1, owner_id=9, me=NS(guild_permissions=discord.Permissions.all()))
    assert apply_settings(store, guild, admin, mod_watch=True) == (False, OWNER_ONLY)
    assert store.settings(1) == GuildSettings()


def test_apply_settings_reports_success():
    store = Store(":memory:")
    owner = NS(id=9, guild_permissions=discord.Permissions.none())
    guild = NS(id=1, owner_id=9, me=NS(guild_permissions=discord.Permissions.all()))
    ok, text = apply_settings(store, guild, owner, spam_channels=4)
    assert ok and "4 channels" in text
    assert store.settings(1).spam_channels == 4
