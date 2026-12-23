"""When a moderator's account looks hacked: take its power away, tell the owner, allow undo."""

import asyncio
import datetime as dt
from types import SimpleNamespace as NS

import discord
import pytest

from contain import bot
from contain.auditwatch import handle_audit_entry
from contain.bot import DiscordActions, handle_message
from contain.detector import Hit, SpamDetector
from contain.responder import Power, respond_moderator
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
    assert "Admin" in alert and "still" in alert and "Time them out" in alert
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
    change_settings(store, guild, user(OWNER), mod_watch=False)
    assert not store.settings(GUILD).mod_watch
    change_settings(store, guild, admin, timeout_minutes=5)
    assert store.settings(GUILD).timeout_minutes == 5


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


def actions_for(member, everyone=None):
    edits = []

    async def edit(*, roles, reason):
        edits.append([r.id for r in roles])

    async def fetch_member(uid):
        return member

    member.edit = edit
    default_role = NS(permissions=everyone or discord.Permissions.none())
    guild = NS(owner_id=OWNER, fetch_member=fetch_member, default_role=default_role,
               me=NS(guild_permissions=discord.Permissions.all()))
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


# --- what the review found ---

@pytest.mark.parametrize("change", [
    {"spam_channels": 10}, {"spam_window_seconds": 10}, {"timeout_minutes": 1},
])
def test_while_watching_only_the_owner_can_loosen_detection(change):
    store, guild = server(), NS(id=GUILD, owner_id=OWNER, me=ME)
    assert "owner" in change_settings(store, guild, user(7, admin=True), **change)
    assert store.settings(GUILD) == ON


def slash(store, actor, sent):
    async def send_message(*, embed, ephemeral):
        sent.append(embed.description)

    guild = NS(id=GUILD, owner_id=OWNER, me=ME)
    return NS(guild=guild, user=actor, response=NS(send_message=send_message))


def run_show_or_change(store, a, actor, name, *args):
    group = build_settings_group(store, actions=a)
    asyncio.run(group.get_command(name).callback(slash(store, actor, []), *args))


def test_the_owner_hears_when_someone_else_changes_the_settings():
    store, a = Store(":memory:"), FakeActions()
    admin = user(7, admin=True)
    run_show_or_change(store, a, admin, "show")
    run_show_or_change(store, a, user(8), "kicks", True)
    run_show_or_change(store, a, user(OWNER), "kicks", True)
    assert a.calls == [], "looking, being refused and the owner's own changes are not news"
    run_show_or_change(store, a, admin, "kicks", False)
    assert names(a) == ["dm"] and a.calls[0][1] == OWNER and "<@7>" in a.calls[0][2]


def test_the_owner_hears_when_someone_else_restores_roles():
    store, a = server(), FakeActions()
    store.save_roles(GUILD, MOD, (11,), now=1.0)
    asyncio.run(restore(store, guild_with(Member(), Role(11, 1)), user(7, admin=True, top=9), MOD,
                        actions=a))
    assert names(a) == ["dm"] and a.calls[0][1] == OWNER and f"<@{MOD}>" in a.calls[0][2]


@pytest.mark.parametrize("sub", ["set", "off"])
def test_the_owner_hears_when_someone_else_moves_the_honeypot(sub, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "data").mkdir()
    told = []

    async def done(*args, **kwargs):
        return NS(mention="#trap")

    async def dm(self, user_id, text):
        told.append((user_id, text))

    async def nothing(*args, **kwargs):
        pass

    monkeypatch.setattr(bot, "create_honeypot", done)
    monkeypatch.setattr(bot, "remove_honeypot", done)
    monkeypatch.setattr(DiscordActions, "dm", dm)
    monkeypatch.setattr(DiscordActions, "owner_id", lambda self, gid: OWNER)
    monkeypatch.setattr(DiscordActions, "server_name", lambda self, gid: "S")
    client = bot.build_client(NS(mod_log_channel_id=None, retention_days=30, panel_url=None))
    command = client._connection._command_tree.get_command("honeypot").get_command(sub)
    interaction = NS(guild=NS(id=GUILD, owner_id=OWNER), user=user(7, admin=True),
                     response=NS(defer=nothing), followup=NS(send=nothing))
    asyncio.run(command.callback(interaction))
    assert [u for u, _ in told] == [OWNER]


def test_dangerous_permissions_on_everyone_are_reported():
    store, a = server(), FakeActions(power=Power(removable=(11,), everyone=("Ban Members",)))
    happen(store, a, *three())
    alert = next(c[2] for c in a.calls if c[0] == "alert")
    assert "@\u200beveryone" in alert and "Ban Members" in alert


def test_power_reads_what_everyone_may_do_but_not_mentions():
    member = NS(bot=False, roles=[real_role(1, default=True)])
    actions, _ = actions_for(
        member, everyone=discord.Permissions(ban_members=True, mention_everyone=True))
    assert asyncio.run(actions.power(GUILD, MOD)).everyone == ("Ban Members",)


def test_staff_who_can_only_kick_are_locked_like_moderators():
    for settings, expected in ((ON, "power"), (GuildSettings(), "timeout")):
        store, a, det = server(settings), FakeActions(), SpamDetector()
        for ch in (1, 2, 3):
            asyncio.run(handle_message(
                detector=det, store=store, actions=a, now=float(ch), guild_id=GUILD,
                channel_id=ch, message_id=ch, user_id=MOD, content="free nitro here now",
                is_bot=False, is_webhook=False, can_moderate=False, privileged=True))
        assert names(a)[0] == expected


def prune(eid, removed):
    e = entry(eid, Action.member_prune, at=eid)
    e.extra = NS(members_removed=removed)
    return e


def test_one_mass_prune_is_enough_and_an_empty_one_is_nothing():
    store, a = server(), FakeActions()
    happen(store, a, prune(1, 0), prune(2, 0), prune(3, 0))
    assert a.calls == []
    happen(store, a, prune(4, 200))
    assert "remove_roles" in names(a)


class SlowActions(FakeActions):
    """Every call gives other tasks a turn, and removed roles stay removed."""

    async def _do(self, name, *args):
        await asyncio.sleep(0)
        await super()._do(name, *args)

    async def remove_roles(self, guild_id, user_id, role_ids):
        await super().remove_roles(guild_id, user_id, role_ids)
        self.roles = Power()


def hit(i):
    return Hit(GUILD, MOD, "scam", (i,), ((i, i),), reason="scam-link")


def test_ten_links_at_once_make_one_response():
    store, a = server(), SlowActions()

    async def burst():
        await asyncio.gather(*(respond_moderator(
            hit(i), actions=a, store=store, now=1.0, settings=ON) for i in range(10)))

    asyncio.run(burst())
    assert names(a).count("delete") == 10 and names(a).count("alert") == 1
    assert names(a).count("timeout") == 1 and store.saved_roles(GUILD, MOD) == (11, 12)
    a.calls.clear()
    a.roles = Power(removable=(11,))  # someone gave a role back: that is a new lock
    asyncio.run(respond_moderator(hit(11), actions=a, store=store, now=2.0, settings=ON))
    assert "remove_roles" in names(a) and "alert" in names(a)


@pytest.mark.parametrize("fail", ["remove_roles", "timeout"])
def test_a_failed_lock_does_not_buy_a_quiet_window(fail):
    store, a = server(), FakeActions(fail={fail})
    watch = happen(store, a, *three())
    a.calls.clear()
    happen(store, a, *[entry(i, at=i) for i in (4, 5, 6)], watch=watch)
    assert "power" in names(a)


def test_after_restore_a_new_burst_is_caught():
    store, a = server(), FakeActions()
    watch = happen(store, a, *three())
    asyncio.run(restore(store, guild_with(Member(), Role(11, 1), Role(12, 2)), user(OWNER), MOD,
                        watch=watch))
    a.calls.clear()
    happen(store, a, *[entry(i, at=i) for i in (4, 5, 6)], watch=watch)
    assert "remove_roles" in names(a)


def test_old_saved_roles_are_replaced_not_merged():
    store = server()
    store.save_roles(GUILD, MOD, (11,), now=1.0)
    store.save_roles(GUILD, MOD, (12,), now=2.0 + 86400)
    assert store.saved_roles(GUILD, MOD) == (12,)


def test_an_alert_channel_contain_cannot_write_in_is_refused():
    store = server()
    closed = NS(permissions_for=lambda me: discord.Permissions(view_channel=True))
    guild = NS(id=GUILD, owner_id=OWNER, me=ME, get_channel=lambda cid: closed)
    reply = change_settings(store, guild, user(OWNER), mod_log_channel_id=5)
    assert "Nothing changed" in reply and store.settings(GUILD).mod_log_channel_id is None


def test_long_role_names_do_not_break_the_alert():
    kept = tuple(f"{i}" + "x" * 99 for i in range(40))
    store, a = server(), FakeActions(power=Power(removable=(11,), kept=kept))
    happen(store, a, *three())
    texts = [c[-1] for c in a.calls if c[0] in ("alert", "dm")]
    assert all(len(t) <= 2000 for t in texts) and "35 more" in texts[-1]


@pytest.mark.parametrize("broken", ["record_incident", "save_roles"])
def test_a_database_error_does_not_silence_the_alert(broken, monkeypatch):
    store, a = server(), FakeActions()

    def boom(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(store, broken, boom)
    happen(store, a, *three())
    assert "alert" in names(a) and a.calls[-1][1] == OWNER and "timeout" in names(a)
    assert ("remove_roles" in names(a)) == (broken != "save_roles")


@pytest.mark.parametrize(("power", "owner", "says"), [
    (Power(removable=(11,), kept=("Admin",)), False, "roles I can't remove"),
    (Power(removable=(11,)), True, "server owner"),
], ids=["kept roles", "the owner"])
def test_the_alert_says_outside_the_embed_that_the_account_keeps_power(power, owner, says):
    store, a = server(), FakeActions(power=power)
    actor = OWNER if owner else MOD
    happen(store, a, *three(actor=actor))
    alerted = [m for m in a.sent if "`" in m.content]
    assert alerted and all(says in m.content for m in alerted)
