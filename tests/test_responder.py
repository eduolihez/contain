import asyncio

from contain.detector import Hit
from contain.responder import RECOVERY_DM, TIMEOUT_MINUTES, is_exempt, respond
from contain.store import Store

HIT = Hit(9, 1, "abc", (1, 2, 3), ((1, 11), (2, 12), (3, 13)))


class FakeActions:
    def __init__(self, fail=()):
        self.fail = set(fail)
        self.calls = []

    async def _do(self, name, *args):
        self.calls.append((name, *args))
        if name in self.fail:
            raise RuntimeError(f"{name} failed")

    async def timeout(self, guild_id, user_id, minutes):
        await self._do("timeout", guild_id, user_id, minutes)

    async def delete_message(self, channel_id, message_id):
        await self._do("delete", channel_id, message_id)

    async def dm(self, user_id, text):
        await self._do("dm", user_id, text)

    async def alert(self, guild_id, text):
        await self._do("alert", guild_id, text)

    async def kick(self, guild_id, user_id):
        await self._do("kick", guild_id, user_id)


def run(actions, store=None):
    store = store or Store(":memory:")
    label = asyncio.run(respond(HIT, actions=actions, store=store, now=1.0))
    return label, store


def names(a):
    return [c[0] for c in a.calls]


def test_full_response_calls_everything():
    a = FakeActions()
    label, store = run(a)
    assert label == "timeout+delete"
    assert ("timeout", 9, 1, TIMEOUT_MINUTES) in a.calls and TIMEOUT_MINUTES == 60
    assert names(a).count("delete") == 3
    assert ("dm", 1, RECOVERY_DM) in a.calls
    assert names(a)[-1] == "alert"
    assert store.list_incidents(9)[0]["action"] == "timeout+delete"


def test_forbidden_timeout_still_deletes_and_alerts():
    a = FakeActions(fail={"timeout"})
    label, _ = run(a)
    assert label == "partial"
    assert names(a).count("delete") == 3 and names(a)[-1] == "alert"
    assert "timeout" in a.calls[-1][2]


def test_already_deleted_message_does_not_abort():
    a = FakeActions(fail={"delete"})
    label, _ = run(a)
    assert label == "partial" and "dm" in names(a) and names(a)[-1] == "alert"


def test_dm_closed_does_not_abort():
    a = FakeActions(fail={"dm"})
    label, store = run(a)
    assert label == "partial" and names(a)[-1] == "alert"
    assert len(store.list_incidents(9)) == 1


def test_recovery_dm_mentions_password_2fa_and_logout():
    text = RECOVERY_DM.lower()
    assert "password" in text and "2fa" in text and "log out" in text


def test_is_exempt_truth_table():
    assert is_exempt(is_bot=True, is_webhook=False, can_moderate=False)
    assert is_exempt(is_bot=False, is_webhook=True, can_moderate=False)
    assert is_exempt(is_bot=False, is_webhook=False, can_moderate=True)
    assert not is_exempt(is_bot=False, is_webhook=False, can_moderate=False)


def test_scam_link_uses_its_own_dm_and_alert_text():
    from contain.responder import SCAM_DM

    a = FakeActions()
    hit = Hit(9, 1, "abc", (5,), ((5, 50),), reason="scam-link")
    asyncio.run(respond(hit, actions=a, store=Store(":memory:"), now=1.0))
    assert ("dm", 1, SCAM_DM) in a.calls
    assert "scam link" in a.calls[-1][2].lower()
    assert "link" in SCAM_DM.lower() and "password" in SCAM_DM.lower()


def test_honeypot_deletes_dms_then_kicks_and_records():
    from contain.responder import HONEYPOT_DM, respond_honeypot

    a, store = FakeActions(), Store(":memory:")
    asyncio.run(respond_honeypot(9, 1, 5, 50, actions=a, store=store, now=2.0))
    names = [c[0] for c in a.calls]
    assert names == ["delete", "dm", "kick", "alert"]
    assert ("dm", 1, HONEYPOT_DM) in a.calls
    assert store.list_incidents(9)[0]["action"] == "honeypot-kick"


def test_honeypot_failed_kick_is_reported_not_fatal():
    from contain.responder import respond_honeypot

    a = FakeActions(fail={"kick"})
    label = asyncio.run(
        respond_honeypot(9, 1, 5, 50, actions=a, store=Store(":memory:"), now=2.0))
    assert label == "partial" and "kick" in a.calls[-1][2]
