from contain_support.store import TicketStore

DAY = 86400.0


def test_open_ticket_numbers_are_per_guild_and_sequential():
    s = TicketStore(":memory:")
    assert s.open_ticket(guild_id=1, user_id=10, category="Setup", opened_at=1.0) == 1
    assert s.open_ticket(guild_id=1, user_id=11, category="Other", opened_at=2.0) == 2
    assert s.open_ticket(guild_id=2, user_id=10, category="Setup", opened_at=3.0) == 1


def test_open_ticket_for_user_and_lookup_by_thread():
    s = TicketStore(":memory:")
    n = s.open_ticket(guild_id=1, user_id=10, category="Setup", opened_at=1.0)
    s.set_thread(1, n, thread_id=555)
    assert s.open_for_user(1, 10)["number"] == n
    assert s.by_thread(555)["user_id"] == 10
    assert s.open_for_user(1, 99) is None


def test_close_ticket_frees_the_user_and_records_who_closed_it():
    s = TicketStore(":memory:")
    n = s.open_ticket(guild_id=1, user_id=10, category="Setup", opened_at=1.0)
    s.set_thread(1, n, thread_id=555)
    row = s.close_ticket(555, closed_by=77, closed_at=61.0)
    assert row["closed_by"] == 77 and row["status"] == "closed"
    assert s.open_for_user(1, 10) is None
    assert s.close_ticket(555, closed_by=77, closed_at=62.0) is None


def test_claim_records_the_staff_member():
    s = TicketStore(":memory:")
    n = s.open_ticket(guild_id=1, user_id=10, category="Setup", opened_at=1.0)
    s.set_thread(1, n, thread_id=555)
    assert s.claim(555, staff_id=77) is True
    assert s.by_thread(555)["claimed_by"] == 77


def test_last_opened_at_returns_the_newest_attempt_of_the_user():
    s = TicketStore(":memory:")
    assert s.last_opened_at(1, 10) is None
    s.open_ticket(guild_id=1, user_id=10, category="Setup", opened_at=5.0)
    s.open_ticket(guild_id=1, user_id=10, category="Other", opened_at=9.0)
    assert s.last_opened_at(1, 10) == 9.0


def test_schema_has_no_content_column():
    assert set(TicketStore(":memory:").columns()) == {
        "id", "guild_id", "number", "user_id", "thread_id", "category", "status",
        "claimed_by", "closed_by", "opened_at", "closed_at",
    }


def test_purge_removes_only_closed_tickets_older_than_retention():
    s = TicketStore(":memory:")
    old = s.open_ticket(guild_id=1, user_id=10, category="Setup", opened_at=0.0)
    s.set_thread(1, old, thread_id=1)
    s.close_ticket(1, closed_by=7, closed_at=0.0)
    recent = s.open_ticket(guild_id=1, user_id=11, category="Setup", opened_at=0.0)
    s.set_thread(1, recent, thread_id=2)
    s.close_ticket(2, closed_by=7, closed_at=29 * DAY)
    still_open = s.open_ticket(guild_id=1, user_id=12, category="Setup", opened_at=0.0)
    s.set_thread(1, still_open, thread_id=3)

    removed = s.purge_closed_older_than(now=31 * DAY, retention_days=30)

    assert removed == 1
    assert s.by_thread(1) is None
    assert s.by_thread(2) is not None
    assert s.by_thread(3) is not None
