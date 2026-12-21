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
