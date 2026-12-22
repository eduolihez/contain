"""When a moderator's account looks hacked: take its power away, tell the owner, allow undo."""

import asyncio
import datetime as dt
from types import SimpleNamespace as NS

import discord
import pytest

from contain.auditwatch import handle_audit_entry
from contain.bot import DiscordActions, handle_message
from contain.detector import SpamDetector
from contain.responder import Power
from contain.restore import restore
from contain.settings import GuildSettings
from contain.settings_commands import build_settings_group, change_settings
from contain.store import Store
from contain.timeline import incident_events
from tests.test_responder import OWNER, FakeActions, names

ON = GuildSettings(mod_watch=True)
BOT, MOD, GUILD = 1000, 50, 9
Action = discord.AuditLogAction


def server(settings=ON):
    store = Store(":memory:")
    store.save_settings(GUILD, settings)
    return store


def entry(eid, action=Action.ban, *, at=0.0, actor=MOD):
    return NS(id=eid, action=action, guild=NS(id=GUILD), user_id=actor, target=NS(id=eid + 500),
              created_at=dt.datetime.fromtimestamp(at, dt.UTC))


def happen(store, actions, *entries, watch=None):
    watch = watch or SpamDetector()
    for e in entries:
        asyncio.run(handle_audit_entry(
            e, store=store, actions=actions, bot_id=BOT, watch=watch))
    return watch


def three(**kw):
    return [entry(i, at=i, **kw) for i in (1, 2, 3)]


# --- deleting and banning too fast ---

def test_contain_never_acts_against_itself():
    store, a = server(), FakeActions()
    happen(store, a, *three(action=Action.kick, actor=BOT))
    assert a.calls == []


def test_three_destructive_actions_in_a_minute_lock_the_account():
    store, a = server(), FakeActions()
    happen(store, a, entry(1), entry(2, Action.channel_delete, at=5))
    assert a.calls == []
    happen_again = happen(store, a, entry(1), entry(2, Action.channel_delete, at=5),
                          entry(3, Action.role_delete, at=9))
    assert names(a) == ["power", "remove_roles", "timeout", "dm", "alert", "dm"]
    assert a.calls[1] == ("remove_roles", GUILD, MOD, (11, 12))
    assert a.calls[2] == ("timeout", GUILD, MOD, 60)
    assert store.saved_roles(GUILD, MOD) == (11, 12)
    assert [c[1] for c in a.calls if c[0] == "dm"] == [MOD, OWNER]
    a.calls.clear()
    happen(store, a, entry(4, at=10), entry(5, at=11), watch=happen_again)
    assert a.calls == [], "one response per burst"


def test_it_is_off_by_default():
    store, a = Store(":memory:"), FakeActions()
    happen(store, a, *three())
    assert a.calls == []


@pytest.mark.parametrize("entries", [
    [entry(1), entry(2, at=50), entry(3, at=120)],
    [entry(1), entry(1), entry(1)],
    [entry(1, actor=51), entry(2, actor=52), entry(3, actor=53)],
    three(action=Action.channel_update),
    three(actor=None),
], ids=["slowly", "same entry replayed", "different people", "harmless", "unknown author"])
def test_these_do_not_lock_anyone(entries):
    store, a = server(), FakeActions()
    happen(store, a, *entries)
    assert a.calls == []


def test_other_bots_are_left_alone():
    store, a = server(), FakeActions(power=Power(is_bot=True, removable=(11,)))
    happen(store, a, *three())
    assert names(a) == ["power"] and store.list_incidents(GUILD) == []


def test_limit_and_window_come_from_the_server():
    store = server(GuildSettings(mod_watch=True, mod_action_limit=5, mod_window_seconds=600))
    a = FakeActions()
    watch = happen(store, a, *[entry(i, at=i * 100) for i in range(1, 5)])
    assert a.calls == []
    happen(store, a, entry(5, at=500), watch=watch)
    assert "5 bans, kicks or deletions within 10 minutes" in a.calls[-1][2]


# --- the owner and people above Contain ---

def test_for_the_owner_it_only_alerts():
    store, a = server(), FakeActions()
    happen(store, a, *three(actor=OWNER))
    assert names(a) == ["alert", "dm"] and a.calls[1][1] == OWNER
    assert "server owner" in a.calls[0][2]


def test_the_alert_names_the_roles_it_could_not_remove():
    store = server()
    a = FakeActions(power=Power(removable=(11,), kept=("Admin",)), fail={"timeout"})
    happen(store, a, *three())
    alert = next(c[2] for c in a.calls if c[0] == "alert")
    assert "Admin" in alert and "still" in alert and "timeout" in alert
    assert store.list_incidents(GUILD)[0]["action"] == "partial"


def test_the_moderator_is_only_told_what_really_happened():
    store, a = server(), FakeActions(fail={"remove_roles", "timeout"})
    happen(store, a, *three())
    dm = next(c[2] for c in a.calls if c[0] == "dm" and c[1] == MOD)
    assert "removed your roles" not in dm and "timed you out" not in dm
    store, a = server(), FakeActions()
    happen(store, a, *three())
    dm = next(c[2] for c in a.calls if c[0] == "dm" and c[1] == MOD)
    assert "removed your roles" in dm and "timed you out for 60 minutes" in dm


def test_everything_failing_still_reaches_the_owner():
    store = server()
    a = FakeActions(fail={"power", "remove_roles", "timeout", "alert"})
    happen(store, a, *three())
    assert a.calls[-1][:2] == ("dm", OWNER)
    assert store.list_incidents(GUILD)[0]["action"] == "partial"


# --- messages from a moderator's account ---

def say(store, a, ch, *, det, user=MOD, content="free nitro at evil.com now", mod=True):
    return asyncio.run(handle_message(
        detector=det, store=store, actions=a, now=float(ch), guild_id=GUILD, channel_id=ch,
        message_id=ch * 10, user_id=user, content=content, is_bot=False, is_webhook=False,
        can_moderate=mod))


def test_a_moderator_spamming_loses_the_roles_and_the_messages():
    store, a, det = server(), FakeActions(), SpamDetector()
    for ch in (1, 2, 3):
        say(store, a, ch, det=det)
    assert names(a) == ["power", "remove_roles", "timeout", *["delete"] * 3, "dm", "alert", "dm"]
    assert "same message in 3 channels" in a.calls[-2][2]


def test_moderators_stay_exempt_while_it_is_off():
    store, a, det = Store(":memory:"), FakeActions(), SpamDetector()
    for ch in (1, 2, 3):
        assert say(store, a, ch, det=det) is None
    assert a.calls == []


def test_ordinary_members_get_the_ordinary_response():
    store, a, det = server(), FakeActions(), SpamDetector()
    for ch in (1, 2, 3):
        say(store, a, ch, det=det, mod=False)
    assert names(a) == ["timeout", "delete", "delete", "delete", "dm", "alert"]


def test_the_owners_spam_is_deleted_but_nothing_else():
    store, a, det = server(), FakeActions(), SpamDetector()
    for ch in (1, 2, 3):
        say(store, a, ch, det=det, user=OWNER)
    assert names(a) == ["delete"] * 3 + ["alert", "dm"]


# --- saved roles ---

def test_a_second_lock_adds_to_the_saved_roles():
    store = server()
    store.save_roles(GUILD, MOD, (11, 12), now=1.0)
    store.save_roles(GUILD, MOD, (12, 13), now=2.0)
    store.save_roles(GUILD, MOD, (), now=3.0)
    assert store.saved_roles(GUILD, MOD) == (11, 12, 13)
    assert store.saved_roles(8, MOD) == ()


def test_saved_roles_survive_turning_it_off_but_not_the_retention():
    store = server()
    store.save_roles(GUILD, MOD, (11,), now=1.0)
    store.save_settings(GUILD, GuildSettings())
    assert store.saved_roles(GUILD, MOD) == (11,)
    store.purge_older_than(now=31 * 86400.0, retention_days=30)
    assert store.saved_roles(GUILD, MOD) == ()


# --- /restore ---

class Role:
    def __init__(self, rid, position, assignable=True):
        self.id, self.position, self.name = rid, position, f"role{rid}"
        self.is_assignable = lambda: assignable

    def __lt__(self, other):
        return self.position < other.position


class Member:
    def __init__(self, roles=(), fail=()):
        self.roles, self.fail, self.calls = list(roles), fail, []

    async def add_roles(self, *roles, reason, atomic):
        self.calls.append(("add", [r.id for r in roles]))
        if "add" in self.fail:
            raise forbidden()

    async def timeout(self, until, *, reason):
        self.calls.append(("timeout", until))
        if "timeout" in self.fail:
            raise forbidden()


def forbidden(cls=discord.Forbidden, status=403):
    return cls(NS(status=status, reason="no"), "no")


def guild_with(member, *roles):
    async def fetch_member(uid):
        if member is None:
            raise forbidden(discord.NotFound, 404)
        return member

    by_id = {r.id: r for r in roles}
    return NS(id=GUILD, owner_id=OWNER, get_role=by_id.get, fetch_member=fetch_member)


def user(uid, *, admin=False, top=0):
    return NS(id=uid, top_role=Role(0, top), guild_permissions=NS(administrator=admin))


def bring_back(store, guild, actor, target=MOD):
    return asyncio.run(restore(store, guild, actor, target))


def test_restore_gives_the_roles_back_and_ends_the_timeout():
    store, m = server(), Member()
    store.save_roles(GUILD, MOD, (11, 12), now=1.0)
    reply = bring_back(store, guild_with(m, Role(11, 1), Role(12, 2)), user(OWNER))
    assert m.calls == [("timeout", None), ("add", [11, 12])]
    assert "role11" in reply and store.saved_roles(GUILD, MOD) == ()


@pytest.mark.parametrize("actor", [user(7), user(MOD, admin=True, top=9)],
                         ids=["not an admin", "their own roles"])
def test_restore_refuses(actor):
    store, m = server(), Member()
    store.save_roles(GUILD, MOD, (11,), now=1.0)
    bring_back(store, guild_with(m, Role(11, 1)), actor)
    assert m.calls == [] and store.saved_roles(GUILD, MOD) == (11,)


def test_restore_keeps_what_it_could_not_give_back():
    store, m = server(), Member()
    store.save_roles(GUILD, MOD, (11, 12, 13), now=1.0)
    guild = guild_with(m, Role(11, 1), Role(12, 2, assignable=False))
    reply = bring_back(store, guild, user(OWNER))
    assert m.calls[-1] == ("add", [11])
    assert store.saved_roles(GUILD, MOD) == (12,), "13 no longer exists"
    assert "role12" in reply


def test_an_admin_cannot_give_back_roles_at_or_above_their_own():
    store, m = server(), Member()
    store.save_roles(GUILD, MOD, (11, 12), now=1.0)
    bring_back(store, guild_with(m, Role(11, 1), Role(12, 5)), user(7, admin=True, top=5))
    assert m.calls[-1] == ("add", [11]) and store.saved_roles(GUILD, MOD) == (12,)


def test_restore_keeps_everything_when_discord_refuses():
    store, m = server(), Member(fail=("add",))
    store.save_roles(GUILD, MOD, (11,), now=1.0)
    reply = bring_back(store, guild_with(m, Role(11, 1)), user(OWNER))
    assert store.saved_roles(GUILD, MOD) == (11,) and "Manage Roles" in reply


def test_restore_when_there_is_nothing_saved_or_they_left():
    store = server()
    assert "no saved roles" in bring_back(store, guild_with(Member()), user(OWNER)).lower()
    store.save_roles(GUILD, MOD, (11,), now=1.0)
    assert "not in the server" in bring_back(store, guild_with(None), user(OWNER))
    assert store.saved_roles(GUILD, MOD) == (11,)


# --- settings ---

ME = NS(guild_permissions=discord.Permissions.none())


def test_only_the_owner_can_change_how_moderators_are_watched():
    store, guild = server(), NS(id=GUILD, owner_id=OWNER, me=ME)
    admin = user(7, admin=True)
    assert "owner" in change_settings(store, guild, admin, mod_watch=False)
    assert store.settings(GUILD).mod_watch
    change_settings(store, guild, admin, timeout_minutes=5)
    assert store.settings(GUILD).timeout_minutes == 5
    change_settings(store, guild, user(OWNER), mod_watch=False)
    assert not store.settings(GUILD).mod_watch


def test_turning_it_on_says_which_permissions_are_missing():
    store, guild = Store(":memory:"), NS(id=GUILD, owner_id=OWNER, me=ME)
    reply = change_settings(store, guild, user(OWNER), mod_watch=True)
    assert "Manage Roles" in reply and "View Audit Log" in reply


@pytest.mark.parametrize("bad", [
    {"mod_watch": 1}, {"mod_action_limit": 1}, {"mod_action_limit": 11},
    {"mod_window_seconds": 9}, {"mod_window_seconds": 601},
])
def test_limits(bad):
    with pytest.raises(ValueError):
        GuildSettings(**bad)


def test_the_command_exists():
    assert build_settings_group(Store(":memory:")).get_command("moderators")


# --- Discord calls and timeline ---

def real_role(rid, *, assignable=True, default=False, **perms):
    return NS(id=rid, name=f"role{rid}", is_assignable=lambda: assignable,
              is_default=lambda: default, permissions=discord.Permissions(**perms))


def actions_for(member):
    edits = []

    async def edit(*, roles, reason):
        edits.append([r.id for r in roles])

    async def fetch_member(uid):
        return member

    member.edit = edit
    guild = NS(owner_id=OWNER, fetch_member=fetch_member)
    return DiscordActions(NS(get_guild=lambda gid: guild), None), edits


def test_power_tells_removable_roles_from_the_dangerous_ones_it_must_leave():
    member = NS(bot=False, roles=[
        real_role(1, assignable=False, default=True), real_role(11, ban_members=True),
        real_role(12), real_role(13, assignable=False, administrator=True),
        real_role(14, assignable=False)])
    actions, _ = actions_for(member)
    assert asyncio.run(actions.power(GUILD, MOD)) == Power(removable=(11, 12), kept=("role13",))


def test_roles_go_in_a_single_request_that_leaves_the_rest():
    member = NS(bot=False, roles=[real_role(1, default=True), real_role(11), real_role(14)])
    actions, edits = actions_for(member)
    asyncio.run(actions.remove_roles(GUILD, MOD, (11,)))
    assert edits == [[14]]


def test_the_timeline_says_it_was_a_moderator():
    store, a = server(), FakeActions()
    happen(store, a, *three())
    text = incident_events(store.list_incidents(GUILD), user_id=MOD)[0].text
    assert "oderator" in text and "channels" not in text


# --- edge cases ---

class PruneEntry:
    """discord.py cannot always build the target of an entry; reading it then raises."""

    def __init__(self, eid):
        self.id, self.action, self.guild, self.user_id = eid, Action.member_prune, NS(id=GUILD), MOD
        self.created_at = dt.datetime.fromtimestamp(eid, dt.UTC)

    @property
    def target(self):
        raise TypeError("no target")


def test_member_prunes_count_even_without_a_target():
    store, a = server(), FakeActions()
    happen(store, a, PruneEntry(1), PruneEntry(2), PruneEntry(3))
    assert "remove_roles" in names(a)


def test_the_owner_is_told_which_server_and_how_to_undo_it():
    store, a = server(), FakeActions()
    happen(store, a, *three())
    assert "Support**" in a.calls[-1][2] and "/restore" in a.calls[-1][2]


def test_a_locked_owner_account_gets_recovery_steps():
    store, a = server(), FakeActions()
    happen(store, a, *three(actor=OWNER))
    assert "Change your Discord password" in a.calls[-1][2]


def test_restore_gives_the_roles_back_even_if_the_timeout_stays():
    store, m = server(), Member(fail=("timeout",))
    store.save_roles(GUILD, MOD, (11,), now=1.0)
    reply = bring_back(store, guild_with(m, Role(11, 1)), user(OWNER))
    assert m.calls[-1] == ("add", [11]) and "timeout" in reply
    assert store.saved_roles(GUILD, MOD) == ()
