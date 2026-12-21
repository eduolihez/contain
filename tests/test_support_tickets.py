import pytest

from contain_support.tickets import (
    CATEGORIES,
    COOLDOWN_SECONDS,
    clean_subject,
    open_refusal,
    parse_category,
    thread_name,
)


def test_categories_are_the_five_from_the_faq():
    assert CATEGORIES == ("Setup", "Permissions", "AutoMod", "Incidents", "Other")


def test_parse_category_is_case_insensitive_and_returns_canonical_name():
    assert parse_category("automod") == "AutoMod"
    assert parse_category("  SETUP ") == "Setup"


def test_parse_category_rejects_unknown_values():
    with pytest.raises(ValueError):
        parse_category("billing")


def test_clean_subject_collapses_whitespace_and_trims():
    assert clean_subject("  Bot   can't\n kick  ") == "Bot can't kick"


def test_clean_subject_caps_length_at_100():
    assert len(clean_subject("x" * 500)) == 100


def test_clean_subject_rejects_empty_text():
    with pytest.raises(ValueError):
        clean_subject("   \n ")


def test_thread_name_is_numbered_and_lowercase():
    assert thread_name(7, "Edu Olivares") == "ticket-0007-edu-olivares"


def test_thread_name_strips_mentions_and_symbols():
    name = thread_name(12, "@everyone <script>!!")
    assert name == "ticket-0012-everyone-script"
    assert "@" not in name


def test_thread_name_falls_back_when_username_has_no_safe_characters():
    assert thread_name(3, "🔥🔥") == "ticket-0003-user"


def test_thread_name_fits_discord_limit():
    assert len(thread_name(1, "a" * 300)) <= 100


def test_open_refusal_none_when_nothing_open_and_no_recent_attempt():
    assert open_refusal(has_open=False, last_opened_at=None, now=1000.0) is None


def test_open_refusal_when_user_already_has_an_open_ticket():
    reason = open_refusal(has_open=True, last_opened_at=None, now=1000.0)
    assert reason is not None and "already" in reason.lower()


def test_open_refusal_during_cooldown_and_free_after_it():
    now = 1000.0
    assert open_refusal(has_open=False, last_opened_at=now - 5, now=now) is not None
    assert open_refusal(
        has_open=False, last_opened_at=now - COOLDOWN_SECONDS - 1, now=now
    ) is None
