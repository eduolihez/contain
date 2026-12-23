"""Input, permission and load limits."""

import asyncio
import datetime as dt
from types import SimpleNamespace as NS

import discord
import pytest

from contain import bot
from contain.bot import DiscordActions
from contain.detector import SpamDetector
from contain.fingerprint import extract_domains
from contain.messages import alert
from contain.responder import respond, respond_honeypot
from contain.store import Store
from tests.test_bot_wiring import send
from tests.test_responder import HIT, FakeActions, names

ODD = "http://a\u2100b.example"  # urlsplit refuses this host


def test_an_unreadable_link_is_skipped_and_the_others_are_kept():
    assert extract_domains(f"{ODD} https://dlscord.gift/x") == ["dlscord.gift"]


def test_an_unreadable_link_does_not_skip_the_repeat_check():
    det, store, actions = SpamDetector(), Store(":memory:"), FakeActions()
    hits = [send(det, store, actions, ch=c, msg=c, t=c, content=f"join {ODD}") for c in (1, 2, 3)]
    assert hits[-1] is not None and names(actions).count("delete") == 3


def test_a_failing_scam_check_does_not_skip_the_repeat_check(monkeypatch, caplog):
    def broken(text):
        raise RuntimeError("secret words from the message")

    monkeypatch.setattr(bot, "scam_domains_in", broken)
    det, store, actions = SpamDetector(), Store(":memory:"), FakeActions()
    hits = [send(det, store, actions, ch=c, msg=c, t=c) for c in (1, 2, 3)]
    assert hits[-1] is not None and "secret words" not in caplog.text


def test_each_server_has_a_limit_on_remembered_messages():
    det = SpamDetector(max_per_guild=2)

    def see(guild, fp, ch, t):
        return det.observe(guild_id=guild, user_id=1, channel_id=ch, message_id=ch,
                           fingerprint=fp, now=t)

    see(1, "kept", 1, 0), see(2, "other", 1, 0)
    for i in range(5):
        see(1, f"noise{i}", 1, i)
    assert len(det) == 3  # two for the noisy server, one for the quiet one
    see(2, "other", 2, 6)
    assert see(2, "other", 3, 7) is not None


# --- repeated failures ---

def spring(actions, store, message, now):
    return asyncio.run(respond_honeypot(9, 1, 5, message, actions=actions, store=store, now=now))


def test_when_the_kick_fails_the_dm_and_alert_are_not_repeated_at_once():
    a, store = FakeActions(fail={"kick"}), Store(":memory:")
    spring(a, store, 50, 1.0)
    spring(a, store, 51, 2.0)
    assert names(a).count("delete") == names(a).count("kick") == 2
    assert names(a).count("dm") == names(a).count("alert") == 1
    spring(a, store, 52, 62.0)
    assert names(a).count("dm") == names(a).count("alert") == 2


def test_once_the_kick_works_again_moderators_are_told():
    a, store = FakeActions(fail={"kick"}), Store(":memory:")
    spring(a, store, 50, 1.0)
    a.fail = set()
    assert spring(a, store, 51, 2.0) == "honeypot-kick"
    assert names(a).count("alert") == 2


def test_someone_kicked_who_comes_back_gets_the_full_treatment_again():
    a, store = FakeActions(), Store(":memory:")
    spring(a, store, 50, 1.0)
    spring(a, store, 51, 2.0)
    assert names(a).count("dm") == names(a).count("kick") == names(a).count("alert") == 2


def test_a_second_spam_burst_from_someone_still_here_is_deleted_quietly():
    a, store = FakeActions(fail={"timeout"}), Store(":memory:")
    for now in (1.0, 2.0):
        asyncio.run(respond(HIT, actions=a, store=store, now=now))
    assert names(a).count("delete") == 6
    assert names(a).count("dm") == names(a).count("alert") == 1
    assert len(store.list_incidents(9)) == 1


# --- no calls Discord is sure to refuse ---

def forbidden():
    return discord.Forbidden(NS(status=403, reason="Forbidden"), "no")


def discord_with(*, rank=1, refuse=False, **permissions):
    calls = []

    async def record(name):
        calls.append(name)
        if refuse:
            raise forbidden()

    member = NS(id=1, top_role=rank, guild_permissions=discord.Permissions.none(),
                kick=lambda **_: record("kick"), timeout=lambda *_, **__: record("timeout"),
                edit=lambda **_: record("edit"), roles=[])

    async def fetch_member(user_id):
        return member

    mine = discord.Permissions(**permissions)
    me = NS(top_role=5, guild_permissions=mine)
    guild = NS(id=9, owner_id=42, me=me, fetch_member=fetch_member,
               get_member=lambda uid: None, ban=lambda *_, **__: record("ban"))
    channel = NS(guild=guild, permissions_for=lambda who: mine,
                 send=lambda *_, **__: record("send"),
                 get_partial_message=lambda mid: NS(delete=lambda: record("delete")))
    client = NS(get_guild=lambda gid: guild, get_channel=lambda cid: channel)
    return DiscordActions(client, 3, Store(":memory:")), calls


def every_action(actions):
    return [lambda: actions.timeout(9, 1, 5), lambda: actions.kick(9, 1),
            lambda: actions.ban(9, 1, "why"), lambda: actions.remove_roles(9, 1, (2,)),
            lambda: actions.delete_message(3, 4)]


def attempt(call):
    try:
        asyncio.run(call())
    except Exception:  # noqa: BLE001
        return False
    return True


def test_without_permissions_nothing_is_sent_to_discord():
    actions, calls = discord_with()
    assert not any(attempt(call) for call in every_action(actions))
    attempt(lambda: actions.alert(9, alert("t", 1, "did")))
    assert calls == []


def test_with_permissions_everything_is_sent():
    actions, calls = discord_with(
        view_channel=True, send_messages=True, manage_messages=True, moderate_members=True,
        kick_members=True, ban_members=True, manage_roles=True)
    assert all(attempt(call) for call in every_action(actions))
    attempt(lambda: actions.alert(9, alert("t", 1, "did")))
    assert calls == ["timeout", "kick", "ban", "edit", "delete", "send"]


def test_someone_ranked_above_contain_is_not_tried():
    actions, calls = discord_with(rank=5, moderate_members=True, kick_members=True)
    assert not attempt(lambda: actions.timeout(9, 1, 5))
    assert not attempt(lambda: actions.kick(9, 1))
    assert calls == []


def test_after_discord_refuses_contain_waits_before_asking_again(monkeypatch):
    actions, calls = discord_with(refuse=True, ban_members=True)
    clock = [100.0]
    monkeypatch.setattr(bot.time, "monotonic", lambda: clock[0])
    for _ in range(3):
        attempt(lambda: actions.ban(9, 1, "why"))
    assert calls == ["ban"]
    clock[0] += 61
    attempt(lambda: actions.ban(9, 1, "why"))
    assert calls == ["ban", "ban"]


# --- who may use the commands ---

def command_reply(path, tmp_path, monkeypatch, *args, **permissions):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "data").mkdir()
    replies, done = [], []

    async def change(*_, **__):
        done.append("changed")
        return NS(mention="<#5>")

    async def nothing(*_, **__):
        return None

    async def send(**kw):
        replies.append(kw)

    async def audit_logs(*, limit):
        done.append("audit")
        yield NS(target=NS(id=7), action=NS(name="ban"), reason=None,
                 created_at=dt.datetime(2026, 1, 1, tzinfo=dt.UTC))

    monkeypatch.setattr(bot, "create_honeypot", change)
    monkeypatch.setattr(bot, "remove_honeypot", change)
    monkeypatch.setattr(bot, "notify_owner", nothing)
    client = bot.build_client(NS(mod_log_channel_id=None, retention_days=30, panel_url=None))
    command = client._connection._command_tree.get_command(path[0])
    for name in path[1:]:
        command = command.get_command(name)
    user = NS(id=8, guild_permissions=discord.Permissions(**permissions))
    asyncio.run(command.callback(
        NS(guild=NS(id=9, owner_id=42, audit_logs=audit_logs), user=user,
           response=NS(defer=nothing), followup=NS(send=send)), *args))
    return replies[0]["embed"], done


@pytest.mark.parametrize("path", [("honeypot", "set"), ("honeypot", "off")])
def test_only_an_administrator_can_change_the_honeypot(path, tmp_path, monkeypatch):
    embed, done = command_reply(path, tmp_path, monkeypatch, manage_guild=True)
    assert done == [] and "administrator" in embed.description


@pytest.mark.parametrize("allowed", [False, True])
def test_the_audit_log_is_shown_only_to_those_who_can_read_it(allowed, tmp_path, monkeypatch):
    member = NS(id=7, display_name="someone")
    embed, done = command_reply(("incident",), tmp_path, monkeypatch, member,
                                moderate_members=True, view_audit_log=allowed)
    assert done == (["audit"] if allowed else [])
    assert ("ban" in embed.description) is allowed


def test_a_failed_timeout_does_not_silence_the_honeypot():
    a, store = FakeActions(fail={"timeout"}, invite="https://discord.gg/x"), Store(":memory:")
    asyncio.run(respond(HIT, actions=a, store=store, now=1.0))
    assert asyncio.run(respond_honeypot(9, 1, 5, 50, actions=a, store=store, now=2.0)) == "honeypot-kick"
    assert names(a).count("dm") == 2 and len(a.invites) == 1


def test_a_failed_honeypot_kick_does_not_silence_the_spam_report():
    a, store = FakeActions(fail={"kick", "timeout"}), Store(":memory:")
    spring(a, store, 50, 1.0)
    asyncio.run(respond(HIT, actions=a, store=store, now=2.0))
    assert names(a).count("alert") == 2 and len(store.list_incidents(9)) == 2
