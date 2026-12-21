from contain.detector import Hit
from contain.fingerprint import fingerprint
from contain.store import Store

DAY = 86400.0


def make_hit(fp="abc", user=1):
    return Hit(
        guild_id=9, user_id=user, fingerprint=fp, channel_ids=(1, 2, 3),
        message_ids=((1, 11), (2, 12), (3, 13)),
    )


def test_record_and_list_roundtrip():
    s = Store(":memory:")
    rid = s.record_incident(make_hit(), action="timeout+delete", created_at=5.0)
    rows = s.list_incidents(9)
    assert rows == [{
        "id": rid, "guild_id": 9, "user_id": 1, "fingerprint": "abc",
        "channel_ids": "1,2,3", "action": "timeout+delete", "created_at": 5.0,
    }]


def test_schema_has_no_content_column():
    assert set(Store(":memory:").columns()) == {
        "id", "guild_id", "user_id", "fingerprint", "channel_ids", "action", "created_at",
    }


def test_no_row_contains_original_text():
    text = "free nitro at evil.com"
    s = Store(":memory:")
    s.record_incident(make_hit(fp=fingerprint(text)), action="timeout+delete", created_at=1.0)
    dump = "\n".join(s.dump())
    assert text not in dump
    assert "evil.com" not in dump


def test_purge_removes_only_old_rows():
    s = Store(":memory:")
    s.record_incident(make_hit(user=1), action="a", created_at=0.0)
    s.record_incident(make_hit(user=2), action="a", created_at=29 * DAY)
    assert s.purge_older_than(now=31 * DAY, retention_days=30) == 1
    assert [r["user_id"] for r in s.list_incidents(9)] == [2]


def test_purge_with_retention_1_keeps_today():
    s = Store(":memory:")
    s.record_incident(make_hit(), action="a", created_at=10 * DAY)
    assert s.purge_older_than(now=10 * DAY + 3600, retention_days=1) == 0


def test_honeypot_channels_are_per_guild_and_removable():
    s = Store(":memory:")
    assert s.honeypot_channel(1) is None
    s.set_honeypot(1, 55)
    s.set_honeypot(1, 56)
    assert s.honeypot_channel(1) == 56 and s.honeypot_channel(2) is None
    s.clear_honeypot(1)
    assert s.honeypot_channel(1) is None
