import asyncio

from contain.detector import Hit
from contain.responder import (
    TIMEOUT_MINUTES,
    Power,
    honeypot_dm,
    is_exempt,
    recovery_dm,
    respond,
    scam_dm,
)
from contain.store import Store

HIT = Hit(9, 1, "abc", (1, 2, 3), ((1, 11), (2, 12), (3, 13)))
SERVER = "Contain | Support"
OWNER = 42
BUILDERS = (recovery_dm, scam_dm, honeypot_dm)


class FakeActions:
    def __init__(self, fail=(), *, bannable=True, bots=(), power=None):
        self.fail = set(fail)
        self.calls = []
        self.bannable, self.bots = bannable, bots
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

    async def dm(self, user_id, text):
        await self._do("dm", user_id, text)

    async def alert(self, guild_id, text):
        await self._do("alert", guild_id, text)

    async def kick(self, guild_id, user_id):
        await self._do("kick", guild_id, user_id)

    async def ban(self, guild_id, user_id, reason):
        await self._do("ban", guild_id, user_id)

    async def can_ban(self, guild_id, user_id):
        return self.bannable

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
    assert ("dm", 1, recovery_dm(SERVER)) in a.calls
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
    text = recovery_dm(SERVER).lower()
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
    assert ("dm", 1, scam_dm(SERVER)) in a.calls
    assert "scam link" in a.calls[-1][2].lower()
    assert "link" in scam_dm(SERVER).lower() and "password" in scam_dm(SERVER).lower()


def test_honeypot_deletes_dms_then_kicks_and_records():
    from contain.responder import respond_honeypot

    a, store = FakeActions(), Store(":memory:")
    asyncio.run(respond_honeypot(9, 1, 5, 50, actions=a, store=store, now=2.0))
    names = [c[0] for c in a.calls]
    assert names == ["delete", "dm", "kick", "alert"]
    assert ("dm", 1, honeypot_dm(SERVER)) in a.calls
    assert store.list_incidents(9)[0]["action"] == "honeypot-kick"


def test_honeypot_failed_kick_is_reported_not_fatal():
    from contain.responder import respond_honeypot

    a = FakeActions(fail={"kick"})
    label = asyncio.run(
        respond_honeypot(9, 1, 5, 50, actions=a, store=Store(":memory:"), now=2.0))
    assert label == "partial" and "kick" in a.calls[-1][2]


def test_every_dm_names_the_server():
    for build in BUILDERS:
        assert "Contain \\| Support" in build(SERVER)  # "|" escaped: Discord shows it as is


def test_server_name_cannot_inject_formatting_links_or_mentions():
    for build in BUILDERS:
        text = build("**free** [nitro](https://evil.example) @everyone")
        assert "**free**" not in text
        assert "\\[nitro]" in text  # escaped "[" means Discord will not build the link
        assert "@everyone" not in text
        assert "https://evil.example" not in text  # Discord auto-links bare URLs


def test_dm_still_reads_right_when_the_server_name_is_unknown():
    for build in BUILDERS:
        text = build(None)
        assert "None" not in text and "a server you are in" in text


def test_dms_fit_in_one_discord_message():
    for build in BUILDERS:
        assert len(build("*" * 100)) <= 2000


def test_timed_out_members_are_told_to_dm_a_moderator():
    for build in (recovery_dm, scam_dm):
        assert "direct message to a moderator" in build(SERVER)
        assert "60 minutes" in build(SERVER)
