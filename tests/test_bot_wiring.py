import asyncio
from types import SimpleNamespace as NS

import discord

from contain.bot import handle_message
from contain.detector import SpamDetector
from contain.messages import HONEYPOT_NOTICE, Message
from contain.store import Store
from tests.test_responder import FakeActions


def send(det, store, actions, *, ch, msg, content="free nitro at evil.com now", t=0.0,
         user=1, is_bot=False, can_moderate=False):
    return asyncio.run(handle_message(
        detector=det, store=store, actions=actions, now=t, guild_id=9, channel_id=ch,
        message_id=msg, user_id=user, content=content, is_bot=is_bot, is_webhook=False,
        can_moderate=can_moderate,
    ))


def burst(**kw):
    det, store, actions = SpamDetector(), Store(":memory:"), FakeActions()
    hits = [send(det, store, actions, ch=c, msg=c, t=c, **kw) for c in (1, 2, 3)]
    return hits, store, actions


def test_three_channel_burst_triggers_response():
    hits, store, actions = burst()
    assert hits[-1] is not None and hits[:2] == [None, None]
    assert len(store.list_incidents(9)) == 1
    assert [c[0] for c in actions.calls].count("delete") == 3


def test_bot_author_is_ignored():
    hits, store, _ = burst(is_bot=True)
    assert hits == [None] * 3 and store.list_incidents(9) == []


def test_moderator_author_is_ignored():
    hits, _, _ = burst(can_moderate=True)
    assert hits == [None] * 3


def test_short_message_is_ignored():
    hits, _, _ = burst(content="lol")
    assert hits == [None] * 3


def test_nothing_is_persisted_for_normal_messages():
    det, store, actions = SpamDetector(), Store(":memory:"), FakeActions()
    for i in range(20):
        send(det, store, actions, ch=i, msg=i, content=f"normal chat message number {i}", t=i * 100)
    assert store.list_incidents(9) == []
    assert "normal chat" not in "\n".join(store.dump())


def test_known_scam_link_triggers_immediately():
    det, store, actions = SpamDetector(), Store(":memory:"), FakeActions()
    hit = send(det, store, actions, ch=5, msg=50, content="free gift https://dlscord.gift/abc")
    assert hit is not None and hit.reason == "scam-link"
    names = [c[0] for c in actions.calls]
    assert names.count("timeout") == 1 and ("delete", 5, 50) in actions.calls
    assert "evil" not in "\n".join(store.dump()) and "dlscord" not in "\n".join(store.dump())


def test_scam_link_from_moderator_is_ignored():
    det, store, actions = SpamDetector(), Store(":memory:"), FakeActions()
    assert send(det, store, actions, ch=5, msg=50, content="https://dlscord.gift/abc",
                can_moderate=True) is None


def test_scam_link_short_message_still_caught():
    det, store, actions = SpamDetector(), Store(":memory:"), FakeActions()
    assert send(det, store, actions, ch=5, msg=50, content="dlscord.gift/a http://dlscord.gift") is not None


def test_audit_entries_are_filtered_to_the_target_and_named():
    import datetime as dt

    from contain.bot import audit_events

    when = dt.datetime(2026, 1, 1, tzinfo=dt.UTC)
    entries = [
        NS(target=NS(id=10), action=NS(name="member_update"), created_at=when, reason="spam"),
        NS(target=NS(id=99), action=NS(name="ban"), created_at=when, reason=None),
        NS(target=None, action=NS(name="kick"), created_at=when, reason=None),
    ]
    ev = audit_events(entries, user_id=10)
    assert len(ev) == 1 and ev[0].source == "audit"
    assert "member update" in ev[0].text and "spam" in ev[0].text


def test_message_in_honeypot_channel_is_kicked_even_if_short():
    import asyncio

    from contain.bot import handle_honeypot

    store, actions = Store(":memory:"), FakeActions()
    store.set_honeypot(1, 5)
    kw = {"store": store, "actions": actions, "now": 1.0, "guild_id": 1, "channel_id": 5,
          "message_id": 50, "user_id": 7, "is_bot": False, "is_webhook": False,
          "can_moderate": False}
    assert asyncio.run(handle_honeypot(**kw)) is True
    assert "kick" in [c[0] for c in actions.calls]


def test_honeypot_ignores_mods_bots_and_other_channels():
    import asyncio

    from contain.bot import handle_honeypot

    store, actions = Store(":memory:"), FakeActions()
    store.set_honeypot(1, 5)
    base = {"store": store, "actions": actions, "now": 1.0, "guild_id": 1, "channel_id": 5,
            "message_id": 50, "user_id": 7, "is_bot": False, "is_webhook": False,
            "can_moderate": False}
    assert asyncio.run(handle_honeypot(**{**base, "can_moderate": True})) is False
    assert asyncio.run(handle_honeypot(**{**base, "is_bot": True})) is False
    assert asyncio.run(handle_honeypot(**{**base, "channel_id": 6})) is False
    assert actions.calls == []


def test_only_the_message_content_intent_is_privileged():
    from contain.bot import build_intents

    i = build_intents()
    assert i.message_content and not i.members and not i.presences


def test_audit_entry_whose_target_cannot_be_resolved_is_skipped():
    import datetime as dt

    from contain.bot import audit_events

    class Broken:
        action = NS(name="role_update")
        created_at = dt.datetime(2026, 1, 1, tzinfo=dt.UTC)
        reason = None

        @property
        def target(self):
            raise TypeError("int() argument must be ... not 'NoneType'")

    assert audit_events([Broken()], user_id=10) == []


class FakeChannel:
    def __init__(self, cid, name):
        self.id, self.name, self.sent, self.deleted = cid, name, [], False
        self.guild = NS(me="me")

    def permissions_for(self, who):
        return discord.Permissions.all()

    async def send(self, text, *, embed=None, allowed_mentions=None):
        self.sent.append(Message(text, embed))

    async def delete(self, *, reason=None):
        self.deleted = True


class FakeGuild:
    def __init__(self):
        self.id, self.default_role, self.me, self.channels = 1, "everyone", "me", {}
        self.overwrites = None

    async def create_text_channel(self, name, *, overwrites=None, position=None, reason=None):
        self.overwrites = overwrites
        ch = FakeChannel(100 + len(self.channels), name)
        self.channels[ch.id] = ch
        return ch

    def get_channel(self, cid):
        return self.channels.get(cid)


def test_honeypot_set_creates_the_channel_and_posts_the_notice():
    from contain.bot import create_honeypot

    g, store = FakeGuild(), Store(":memory:")
    ch = asyncio.run(create_honeypot(g, store, name="honeypot"))
    assert ch.name == "honeypot" and ch.sent == [HONEYPOT_NOTICE]
    assert store.honeypot_channel(1) == ch.id
    assert g.overwrites["everyone"].send_messages is True
    assert g.overwrites["everyone"].view_channel is True


def test_honeypot_set_twice_reuses_the_existing_channel():
    from contain.bot import create_honeypot

    g, store = FakeGuild(), Store(":memory:")
    first = asyncio.run(create_honeypot(g, store, name="honeypot"))
    again = asyncio.run(create_honeypot(g, store, name="honeypot"))
    assert again is first and len(g.channels) == 1


def test_honeypot_off_deletes_the_channel_and_forgets_it():
    from contain.bot import create_honeypot, remove_honeypot

    g, store = FakeGuild(), Store(":memory:")
    ch = asyncio.run(create_honeypot(g, store, name="honeypot"))
    assert asyncio.run(remove_honeypot(g, store)) is True
    assert ch.deleted and store.honeypot_channel(1) is None


def test_honeypot_off_when_channel_was_already_deleted():
    from contain.bot import remove_honeypot

    g, store = FakeGuild(), Store(":memory:")
    store.set_honeypot(1, 555)
    assert asyncio.run(remove_honeypot(g, store)) is True
    assert store.honeypot_channel(1) is None
    assert asyncio.run(remove_honeypot(g, store)) is False


def test_bot_shows_a_watching_status():
    from contain.bot import build_presence

    a = build_presence()
    assert a.type is discord.ActivityType.watching and a.name == "for compromised accounts"


def test_server_name_comes_from_the_guild_cache():

    from contain.bot import DiscordActions

    client = NS(get_guild=lambda gid: NS(name="Contain | Support") if gid == 1 else None)
    actions = DiscordActions(client, None)
    assert actions.server_name(1) == "Contain | Support"
    assert actions.server_name(2) is None
