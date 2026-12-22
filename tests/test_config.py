import pytest

from contain.config import ConfigError, load_config


def test_token_is_required():
    with pytest.raises(ConfigError):
        load_config({})


def test_defaults():
    cfg = load_config({"DISCORD_TOKEN": "x"})
    assert cfg.retention_days == 30
    assert cfg.mod_log_channel_id is None


def test_values_are_parsed():
    cfg = load_config({"DISCORD_TOKEN": "x", "MOD_LOG_CHANNEL_ID": "123", "RETENTION_DAYS": "7"})
    assert cfg.mod_log_channel_id == 123
    assert cfg.retention_days == 7


@pytest.mark.parametrize("days", ["0", "-3", "abc"])
def test_bad_retention_is_rejected(days):
    with pytest.raises(ConfigError):
        load_config({"DISCORD_TOKEN": "x", "RETENTION_DAYS": days})


KEY = "k" * 32


def test_panel_is_off_without_both_values():
    cfg = load_config({"DISCORD_TOKEN": "x"})
    assert cfg.panel_url is None and cfg.panel_key is None
    for half in ({"PANEL_URL": "https://example.com/app"}, {"BOT_API_KEY": KEY}):
        with pytest.raises(ConfigError):
            load_config({"DISCORD_TOKEN": "x", **half})


def test_panel_values_are_parsed():
    cfg = load_config(
        {"DISCORD_TOKEN": "x", "PANEL_URL": "https://example.com/app/", "BOT_API_KEY": KEY})
    assert (cfg.panel_url, cfg.panel_key) == ("https://example.com/app", KEY)


@pytest.mark.parametrize("url", ["http://example.com/app", "example.com", "https://"])
def test_panel_url_must_be_https(url):
    with pytest.raises(ConfigError):
        load_config({"DISCORD_TOKEN": "x", "PANEL_URL": url, "BOT_API_KEY": KEY})


def test_a_short_panel_key_is_rejected():
    with pytest.raises(ConfigError):
        load_config(
            {"DISCORD_TOKEN": "x", "PANEL_URL": "https://example.com", "BOT_API_KEY": "short"})
