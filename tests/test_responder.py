import asyncio

import pytest

from contain import responder
from contain.detector import Hit
from contain.messages import TIMEOUT_MINUTES, honeypot_dm, recovery_dm, scam_dm
from contain.responder import Power, is_exempt, respond, respond_honeypot
from contain.store import Store

HIT = Hit(9, 1, "abc", (1, 2, 3), ((1, 11), (2, 12), (3, 13)))
SERVER = "Contain | Support"
OWNER = 42
INVITE = "https://discord.gg/abc123"


class FakeActions:
    """Records each call. Messages are kept whole in `sent` and as plain text in `calls`."""

    def __init__(self, fail=(), *, bannable=True, kickable=True, bots=(), power=None, invite=None):
        self.fail = set(fail)
        self.calls, self.sent, self.invites = [], [], []
        self.link = invite
        self.bannable, self.kickable, self.bots = bannable, kickable, bots
        self.roles = power or Power(removable=(11, 12))

    async def _do(self, name, *args):
        self.calls.append((name, *args))
        if name in self.fail:
            raise RuntimeError(f"{name} failed")

    def server_name(self, guild_id):
        return SERVER

    async def timeout(self, guild_id, user_id, minutes):
        await self._do("timeout", guild_id, user_id, minutes)

    async def delete_message(self, channel_id, message_id):
        await self._do("delete", channel_id, message_id)

    async def dm(self, user_id, message):
        self.sent.append(message)
        await self._do("dm", user_id, message.plain())

    async def alert(self, guild_id, message):
        self.sent.append(message)
        await self._do("alert", guild_id, message.plain())

    async def invite(self, guild_id, *, avoid_channel_id):
        self.invites.append((guild_id, avoid_channel_id, names(self)))
        if isinstance(self.link, Exception):
            raise self.link
        return self.link

    async def kick(self, guild_id, user_id):
        await self._do("kick", guild_id, user_id)

    async def ban(self, guild_id, user_id, reason):
        await self._do("ban", guild_id, user_id)

    async def can_ban(self, guild_id, user_id):
        return self.bannable

    async def can_kick(self, guild_id, user_id):
        return self.kickable

    def owner_id(self, guild_id):
        return OWNER

    async def power(self, guild_id, user_id):
        await self._do("power", guild_id, user_id)
        return self.roles

    async def remove_roles(self, guild_id, user_id, role_ids):
        await self._do("remove_roles", guild_id, user_id, tuple(role_ids))

    async def is_bot(self, user_id):
        return user_id in self.bots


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
    assert ("dm", 1, recovery_dm(SERVER).plain()) in a.calls
    assert names(a)[-1] == "alert"
    assert store.list_incidents(9)[0]["action"] == "timeout+delete"


def test_forbidden_timeout_still_deletes_and_alerts():
    a = FakeActions(fail={"timeout"})
    label, _ = run(a)
    assert label == "partial"
    assert names(a).count("delete") == 3 and names(a)[-1] == "alert"
    did, did_not = a.calls[-1][2].split("What I couldn't do")
    assert "Time them out" in did_not and "timed them out" not in did.lower()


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
    text = recovery_dm(SERVER).plain().lower()
    assert "password" in text and "2fa" in text and "log out" in text


def test_is_exempt_truth_table():
    assert is_exempt(is_bot=True, is_webhook=False, can_moderate=False)
    assert is_exempt(is_bot=False, is_webhook=True, can_moderate=False)
    assert is_exempt(is_bot=False, is_webhook=False, can_moderate=True)
    assert not is_exempt(is_bot=False, is_webhook=False, can_moderate=False)


def test_scam_link_uses_its_own_dm_and_alert_text():
    a = FakeActions()
    hit = Hit(9, 1, "abc", (5,), ((5, 50),), reason="scam-link")
    asyncio.run(respond(hit, actions=a, store=Store(":memory:"), now=1.0))
    assert ("dm", 1, scam_dm(SERVER).plain()) in a.calls
    assert "scam link" in a.calls[-1][2].lower()


def test_honeypot_deletes_dms_then_kicks_and_records():
    a, store = FakeActions(), Store(":memory:")
    asyncio.run(respond_honeypot(9, 1, 5, 50, actions=a, store=store, now=2.0))
    names = [c[0] for c in a.calls]
    assert names == ["delete", "dm", "kick", "alert"]
    assert ("dm", 1, honeypot_dm(SERVER).plain()) in a.calls
    assert store.list_incidents(9)[0]["action"] == "honeypot-kick"


def test_honeypot_failed_kick_is_reported_not_fatal():
    a = FakeActions(fail={"kick"})
    label = asyncio.run(
        respond_honeypot(9, 1, 5, 50, actions=a, store=Store(":memory:"), now=2.0))
    assert label == "partial"
    assert "Kick them" in a.calls[-1][2].split("What I couldn't do")[1]


def test_timed_out_members_are_told_to_dm_a_moderator():
    for build in (recovery_dm, scam_dm):
        assert "direct message to a moderator" in build(SERVER).plain()
        assert "60 minutes" in build(SERVER).plain()


# --- the way back in after a kick ---

def trap(a):
    return asyncio.run(
        respond_honeypot(9, 1, 5, 50, actions=a, store=Store(":memory:"), now=2.0))


def test_the_kick_dm_brings_an_invite_made_before_the_kick():
    a = FakeActions(invite=INVITE)
    assert trap(a) == "honeypot-kick"
    assert a.invites == [(9, 5, ["delete"])], "never to the honeypot, and before the DM"
    assert INVITE in a.sent[0].content
    assert "one-use invite" in a.calls[-1][2] and INVITE not in a.calls[-1][2]


@pytest.mark.parametrize("link", [None, RuntimeError("no permission")], ids=["none", "error"])
def test_without_an_invite_the_kick_goes_on_as_usual(link):
    a = FakeActions(invite=link)
    assert trap(a) == "honeypot-kick"
    assert names(a) == ["delete", "dm", "kick", "alert"]
    assert "discord.gg" not in a.calls[1][2] and "invite" not in a.calls[-1][2]


def test_a_slow_invite_does_not_hold_up_the_kick(monkeypatch):
    monkeypatch.setattr(responder, "INVITE_SECONDS", 0.01)

    class Slow(FakeActions):
        async def invite(self, guild_id, *, avoid_channel_id):
            await asyncio.sleep(0.5)
            return INVITE

    a = Slow()
    assert trap(a) == "honeypot-kick" and "kick" in names(a)
    assert INVITE not in a.sent[0].content, "the invite came too late to be waited for"


def test_a_slow_permission_check_counts_against_the_same_limit(monkeypatch):
    monkeypatch.setattr(responder, "INVITE_SECONDS", 0.01)

    class Slow(FakeActions):
        async def can_kick(self, guild_id, user_id):
            await asyncio.sleep(0.5)
            return True

    a = Slow(invite=INVITE)
    assert trap(a) == "honeypot-kick" and a.invites == [] and "kick" in names(a)


def test_no_invite_for_someone_contain_cannot_kick():
    a, store = FakeActions(invite=INVITE, kickable=False, fail={"kick"}), Store(":memory:")
    for message_id in (50, 51, 52):
        asyncio.run(respond_honeypot(9, 1, 5, message_id, actions=a, store=store, now=2.0))
    assert a.invites == [] and names(a).count("kick") == 3
    assert all(INVITE not in message.content for message in a.sent)


def test_a_burst_in_the_honeypot_is_handled_once():
    class Yielding(FakeActions):
        async def invite(self, guild_id, *, avoid_channel_id):
            await asyncio.sleep(0.01)
            return await super().invite(guild_id, avoid_channel_id=avoid_channel_id)

    a, store = Yielding(invite=INVITE), Store(":memory:")

    async def burst():
        return await asyncio.gather(*(
            respond_honeypot(9, 1, 5, message_id, actions=a, store=store, now=2.0)
            for message_id in (50, 51, 52)))

    labels = asyncio.run(burst())
    assert sorted(labels) == ["honeypot-delete", "honeypot-delete", "honeypot-kick"]
    assert [c[2] for c in a.calls if c[0] == "delete"] == [50, 51, 52]
    assert len(a.invites) == 1
    assert names(a).count("dm") == names(a).count("kick") == names(a).count("alert") == 1
    assert names(a).index("dm") < names(a).index("kick")
    assert INVITE in a.sent[0].content
    assert len(store.list_incidents(9)) == 1


def test_after_a_flow_that_blew_up_the_next_message_is_handled_in_full():
    class Broken(FakeActions):
        broken = True

        def server_name(self, guild_id):
            if self.broken:
                raise RuntimeError("boom")
            return SERVER

    a, store = Broken(), Store(":memory:")
    with pytest.raises(RuntimeError):
        asyncio.run(respond_honeypot(9, 1, 5, 50, actions=a, store=store, now=2.0))
    a.broken = False
    assert asyncio.run(
        respond_honeypot(9, 1, 5, 51, actions=a, store=store, now=3.0)) == "honeypot-kick"


def test_the_alert_does_not_claim_an_invite_that_was_not_delivered():
    a = FakeActions(fail={"dm"}, invite=INVITE)
    trap(a)
    assert "one-use invite" not in a.calls[-1][2]
