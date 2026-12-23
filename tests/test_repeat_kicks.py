"""Several kicks of the same account in a short time turn into a ban."""

import asyncio
import datetime as dt
from types import SimpleNamespace as NS

import discord
import pytest

from contain.auditwatch import handle_audit_entry
from contain.bot import DiscordActions, handle_honeypot
from contain.detector import SpamDetector
from contain.settings import GuildSettings
from contain.settings_commands import change_settings
from contain.store import Store
from contain.timeline import incident_events
from tests.test_responder import FakeActions, names

ON = GuildSettings(kick_ban=True)
HOUR = 3600
Action = discord.AuditLogAction


def server(settings=ON, guild=9):
    store = Store(":memory:")
    store.save_settings(guild, settings)
    return store


def entry(action=Action.kick, *, eid=1, at=0.0, guild=9, target=1, actor=50):
    return NS(id=eid, action=action, guild=NS(id=guild), user_id=actor, target=NS(id=target),
              created_at=dt.datetime.fromtimestamp(at, dt.UTC))


def happen(store, actions, *entries):
    for e in entries:
        asyncio.run(handle_audit_entry(e, store=store, actions=actions, bot_id=1000,
                                       watch=SpamDetector()))


def kicks(*times, **kw):
    return [entry(eid=i + 1, at=t, **kw) for i, t in enumerate(times)]


def test_the_third_kick_within_the_window_bans():
    store, a = server(), FakeActions()
    happen(store, a, *kicks(0, HOUR))
    assert a.calls == []
    happen(store, a, entry(eid=3, at=2 * HOUR))
    assert names(a) == ["ban", "dm", "alert"] and a.calls[0] == ("ban", 9, 1)
    assert "3 kicks within 24 hours" in a.calls[1][2] and "Support**" in a.calls[1][2]
    assert "<@1>" in a.calls[2][2] and "Banned them" in a.calls[2][2]


def test_it_is_off_by_default_and_then_stores_nothing():
    store, a = Store(":memory:"), FakeActions()
    happen(store, a, *kicks(0, 1, 2, 3))
    assert a.calls == [] and store.count_kicks(9, 1, since=0) == 0


@pytest.mark.parametrize("entries", [
    kicks(0, HOUR, 26 * HOUR),
    [entry(eid=1), entry(eid=1), entry(eid=1)],
    [entry(eid=1, target=1), entry(eid=2, target=2), entry(eid=3, target=3)],
    [entry(eid=i, action=Action.member_update) for i in range(5)],
], ids=["too old", "same entry replayed", "different people", "not kicks"])
def test_these_do_not_add_up(entries):
    store, a = server(), FakeActions()
    happen(store, a, *entries)
    assert a.calls == []


def test_kicks_in_another_server_do_not_count():
    store, a = server(), FakeActions()
    store.save_settings(8, ON)
    happen(store, a, *kicks(0, 1), entry(eid=3, at=2, guild=8))
    assert a.calls == []


def test_limit_and_window_come_from_the_server():
    store = server(GuildSettings(kick_ban=True, kick_limit=2, kick_window_minutes=10))
    a = FakeActions()
    happen(store, a, *kicks(0, 700))
    assert a.calls == []
    happen(store, a, entry(eid=3, at=900))
    assert "2 kicks within 10 minutes" in a.calls[1][2]


def test_bots_are_not_banned():
    store, a = server(), FakeActions(bots=(1,))
    happen(store, a, *kicks(0, 1, 2))
    assert a.calls == []


def test_the_count_starts_again_after_a_ban():
    store, a = server(), FakeActions()
    happen(store, a, *kicks(0, 1, 2))
    a.calls.clear()
    happen(store, a, entry(eid=4, at=3))
    assert a.calls == []


def test_a_manual_ban_also_clears_the_count():
    store, a = server(), FakeActions()
    happen(store, a, *kicks(0, 1), entry(Action.ban, eid=3, at=2), entry(eid=4, at=3))
    assert a.calls == []


def test_a_failed_ban_is_not_announced_to_the_member():
    store, a = server(), FakeActions(fail={"ban"})
    happen(store, a, *kicks(0, 1, 2))
    assert names(a) == ["ban", "alert"]
    assert "Ban Members" in a.calls[-1][2]
    assert store.list_incidents(9)[0]["action"] == "partial"


def test_an_undelivered_dm_does_not_look_like_a_failed_ban():
    store, a = server(), FakeActions(fail={"dm"})
    happen(store, a, *kicks(0, 1, 2))
    did, did_not = a.calls[-1][2].split("What I couldn't do")
    assert "Banned them" in did and "DM" in did_not and "Ban Members" not in did


# --- the honeypot, when its kick would be the last one ---

def trap(store, a, now=2.0):
    store.set_honeypot(9, 7)
    asyncio.run(handle_honeypot(
        store=store, actions=a, now=now, guild_id=9, channel_id=7, message_id=70, user_id=1,
        is_bot=False, is_webhook=False, can_moderate=False))


def test_the_honeypot_bans_when_its_kick_would_reach_the_limit():
    store, a = server(), FakeActions()
    happen(store, a, *kicks(0, 1))
    trap(store, a)
    assert names(a) == ["delete", "dm", "ban", "alert"]
    assert "This is not a ban" not in a.calls[1][2] and "3 kicks" in a.calls[1][2]
    assert a.invites == [], "no way back in for someone who is banned"
    assert store.list_incidents(9)[0]["action"] == "honeypot-ban"
    assert store.count_kicks(9, 1, since=0) == 0


@pytest.mark.parametrize(("settings", "bannable", "before"), [
    (GuildSettings(), True, 2), (ON, True, 1), (ON, False, 2),
], ids=["off", "not the last one", "cannot ban"])
def test_otherwise_the_honeypot_still_kicks(settings, bannable, before):
    store, a = server(settings), FakeActions(bannable=bannable)
    happen(store, a, *kicks(*range(before)))
    trap(store, a)
    assert names(a) == ["delete", "dm", "kick", "alert"]
    assert "This is not a ban" in a.calls[1][2]


def test_the_honeypot_kicks_if_the_ban_fails():
    store, a = server(), FakeActions(fail={"ban"})
    happen(store, a, *kicks(0, 1))
    trap(store, a)
    assert names(a) == ["delete", "dm", "ban", "kick", "alert"]
    assert "Ban them" in a.calls[-1][2].split("What I couldn't do")[1]


# --- storage and settings ---

def test_kicks_are_purged_and_turning_the_option_off_deletes_them():
    store, a = server(), FakeActions()
    happen(store, a, *kicks(0, 40 * 86400))
    store.purge_older_than(now=41 * 86400, retention_days=30)
    assert store.count_kicks(9, 1, since=0) == 1
    store.save_settings(9, GuildSettings())
    assert store.count_kicks(9, 1, since=0) == 0


@pytest.mark.parametrize("bad", [
    {"kick_ban": 1}, {"kick_limit": 1}, {"kick_limit": 11}, {"kick_window_minutes": 9},
    {"kick_window_minutes": 30 * 1440 + 1},
])
def test_limits(bad):
    with pytest.raises(ValueError):
        GuildSettings(**bad)


def guild_where_contain_has(**perms):
    return NS(id=9, owner_id=42, me=NS(guild_permissions=discord.Permissions(**perms)))


OWNER = NS(id=42, guild_permissions=discord.Permissions.none())


def test_turning_it_on_says_which_permissions_are_missing():
    store = Store(":memory:")
    reply = change_settings(store, guild_where_contain_has(view_audit_log=True), OWNER, kick_ban=True)
    assert "Ban Members" in reply and "View Audit Log" not in reply
    assert store.settings(9).kick_ban
    ready = guild_where_contain_has(view_audit_log=True, ban_members=True)
    assert "missing" not in change_settings(store, ready, OWNER)


def test_the_window_cannot_be_longer_than_the_kicks_are_kept():
    store, guild = Store(":memory:"), guild_where_contain_has()
    reply = change_settings(store, guild, OWNER, retention_days=7, kick_ban=True,
                            kick_window_minutes=8 * 1440)
    assert "7 days" in reply and not store.settings(9).kick_ban


# --- Discord calls and timeline ---

def test_ban_works_by_id_and_keeps_the_messages():
    seen = []

    async def ban(user, *, reason, delete_message_seconds):
        seen.append((user.id, delete_message_seconds))

    actions = DiscordActions(NS(get_guild=lambda gid: NS(
        ban=ban, me=NS(guild_permissions=NS(ban_members=True)))), None)
    asyncio.run(actions.ban(9, 1, "why"))
    assert seen == [(1, 0)]


@pytest.mark.parametrize(("has_permission", "member_role", "owner", "expected"), [
    (True, 1, 42, True), (False, 1, 42, False), (True, 5, 42, False), (True, 1, 1, False),
])
def test_can_ban_checks_permission_and_role_order(has_permission, member_role, owner, expected):
    guild = NS(
        owner_id=owner, get_member=lambda uid: NS(id=uid, top_role=member_role),
        me=NS(top_role=5, guild_permissions=NS(ban_members=has_permission)))
    actions = DiscordActions(NS(get_guild=lambda gid: guild), None)
    assert asyncio.run(actions.can_ban(9, 1)) is expected


def test_the_timeline_does_not_call_it_a_compromised_account():
    store, a = server(), FakeActions()
    happen(store, a, *kicks(0, 1, 2))
    text = incident_events(store.list_incidents(9), user_id=1)[0].text
    assert "kicks" in text and "channels" not in text
