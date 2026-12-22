"""Changes asked for in the web panel: the bot checks and applies them."""

import asyncio
from types import SimpleNamespace as NS
from typing import ClassVar

import discord

from contain.settings import GuildSettings
from contain.store import Store
from contain.sync import apply_change, safe_sync, snapshot, sync_once
from tests.test_responder import FakeActions

GUILD, OWNER, ADMIN, MEMBER, CHANNEL = 1, 9, 5, 6, 77


class Actions(FakeActions):
    def owner_id(self, guild_id):
        return OWNER


class Channel:
    def __init__(self, id, name, writable=True):
        self.id, self.name, self.writable = id, name, writable

    def permissions_for(self, member):
        return discord.Permissions(view_channel=self.writable, send_messages=self.writable)


class Guild:
    id, name, owner_id = GUILD, "Test server", OWNER
    me = NS(guild_permissions=discord.Permissions.all())
    text_channels: ClassVar = [Channel(CHANNEL, "mod-log"), Channel(78, "secret", writable=False)]

    def get_channel(self, channel_id):
        return next((c for c in self.text_channels if c.id == channel_id), None)

    async def fetch_member(self, user_id):
        perms = discord.Permissions(administrator=user_id == ADMIN)
        if user_id not in (OWNER, ADMIN, MEMBER):
            raise discord.NotFound(NS(status=404, reason="Not Found"), "Unknown Member")
        return NS(id=user_id, guild_permissions=perms)


class Client:
    guilds: ClassVar = [Guild()]

    def get_guild(self, guild_id):
        return self.guilds[0] if guild_id == GUILD else None


def change(fields, *, id=1, actor=ADMIN, guild=GUILD):
    return {"id": id, "guild_id": str(guild), "actor_id": str(actor), "fields": fields}


def run(item, store, actions=None):
    return asyncio.run(apply_change(
        item, client=Client(), store=store, actions=actions or Actions(), retention_days=30))


def owner_messages(actions):
    return [c for c in actions.calls if c[0] == "dm" and c[1] == OWNER]


def test_applies_a_change_and_tells_the_owner():
    store, actions = Store(":memory:"), Actions()
    result = run(change({"spam_channels": 4, "mod_log_channel_id": str(CHANNEL)}), store, actions)
    assert result["id"] == 1 and result["status"] == "applied"
    assert store.settings(GUILD) == GuildSettings(spam_channels=4, mod_log_channel_id=CHANNEL)
    assert len(owner_messages(actions)) == 1


def test_owner_is_told_even_about_their_own_panel_change():
    store, actions = Store(":memory:"), Actions()
    run(change({"spam_channels": 4}, actor=OWNER), store, actions)
    assert len(owner_messages(actions)) == 1


def test_refuses_an_actor_who_is_not_admin():
    for actor in (MEMBER, 12345):
        store, actions = Store(":memory:"), Actions()
        assert run(change({"spam_channels": 4}, actor=actor), store, actions)["status"] == "refused"
        assert store.settings(GUILD) == GuildSettings() and not actions.calls


def test_refuses_unknown_or_mistyped_fields():
    bad = [{"nope": 1}, {"spam_channels": "4"}, {"spam_channels": 99}, {"kick_ban": "yes"},
           {"spam_channels": None}, {"mod_log_channel_id": "abc"}, {"mod_log_channel_id": "78"},
           {"mod_log_channel_id": "4040"}, {}, "not a dict",
           {"spam_channels": 4, "nope": 1}, {"mod_watch": True}]
    for number, fields in enumerate(bad, 1):
        store = Store(":memory:")
        assert run(change(fields, id=number), store)["status"] == "refused", fields
        assert store.settings(GUILD) == GuildSettings(), fields


def test_refuses_a_server_the_bot_is_not_in():
    assert run(change({"spam_channels": 4}, guild=2), Store(":memory:"))["status"] == "refused"


def test_same_change_id_is_not_applied_twice():
    store, actions = Store(":memory:"), Actions()
    first = run(change({"spam_channels": 4}), store, actions)
    store.save_settings(GUILD, GuildSettings(spam_channels=6))
    assert run(change({"spam_channels": 4}), store, actions) == first
    assert store.settings(GUILD).spam_channels == 6 and len(owner_messages(actions)) == 1


def test_a_reused_id_with_other_contents_is_a_new_change():
    store = Store(":memory:")
    run(change({"spam_channels": 4}), store)
    run(change({"spam_channels": 5}), store)
    assert store.settings(GUILD).spam_channels == 5


def sync(answers, store):
    sent, replies = [], iter(answers)

    async def post(body):
        sent.append(body)
        return next(replies)

    asyncio.run(sync_once(
        post=post, client=Client(), store=store, actions=Actions(), retention_days=30))
    return sent


def test_sync_reports_results_with_a_fresh_snapshot():
    store = Store(":memory:")
    sent = sync([{"changes": [change({"spam_channels": 4})]}, {"changes": []}], store)
    assert sent[0]["results"] == []
    assert [r["status"] for r in sent[1]["results"]] == ["applied"]
    assert sent[1]["guilds"][0]["settings"]["spam_channels"] == 4


def test_bad_panel_answer_changes_nothing():
    for answer in ([], {}, {"changes": 3}, {"changes": [1, {"id": "1"}, None]}, "<html>"):
        store = Store(":memory:")
        assert len(sync([answer], store)) == 1
        assert store.settings(GUILD) == GuildSettings()


def test_snapshot_uses_string_ids():
    store = Store(":memory:")
    store.save_settings(GUILD, GuildSettings(mod_log_channel_id=CHANNEL))
    data = snapshot(Guild(), store)
    assert (data["id"], data["owner_id"]) == ("1", "9")
    assert data["settings"]["mod_log_channel_id"] == "77"
    assert data["channels"] == [{"id": "77", "name": "mod-log"}]
    assert data["missing"] == []


def test_sync_loop_survives_an_error():
    async def post(body):
        raise OSError("panel is down")

    asyncio.run(safe_sync(
        post=post, client=Client(), store=Store(":memory:"), actions=Actions(), retention_days=30))
