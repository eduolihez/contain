"""The web panel keeps its own copy of the limits: it must not drift from the bot's."""

import json
from pathlib import Path

from contain.settings import LIMITS, SWITCHES
from contain.settings_commands import OWNER_SETTINGS, WATCHED_SETTINGS

PANEL = Path(__file__).parents[1] / "dashboard" / "src" / "limits.json"


def test_panel_limits_match_the_bot():
    panel = json.loads(PANEL.read_text(encoding="utf-8"))
    assert {k: tuple(v) for k, v in panel["limits"].items()} == LIMITS
    assert tuple(panel["switches"]) == SWITCHES
    assert set(panel["owner"]) == OWNER_SETTINGS
    assert set(panel["watched"]) == WATCHED_SETTINGS
