import asyncio

from contain.bot import handle_message
from contain.detector import SpamDetector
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
