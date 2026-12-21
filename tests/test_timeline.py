from contain.detector import Hit
from contain.store import Store
from contain.timeline import Event, build_timeline, incident_events, render


def test_build_timeline_merges_and_sorts_newest_first():
    a = [Event(100.0, "contain", "timeout+delete")]
    b = [Event(300.0, "audit", "Role removed"), Event(200.0, "audit", "Timed out")]
    assert [e.ts for e in build_timeline(a, b)] == [300.0, 200.0, 100.0]


def test_build_timeline_limits_to_most_recent():
    ev = [Event(float(i), "audit", f"e{i}") for i in range(40)]
    out = build_timeline(ev, [], limit=25)
    assert len(out) == 25 and out[0].ts == 39.0 and out[-1].ts == 15.0


def test_render_uses_discord_timestamps_and_source_labels():
    text = render([Event(1700000000.0, "contain", "timeout+delete")])
    assert "<t:1700000000:R>" in text and "Contain" in text and "timeout+delete" in text


def test_render_empty_says_nothing_found():
    assert "No events" in render([])


def test_render_never_exceeds_embed_limit():
    ev = [Event(float(i), "audit", "x" * 200) for i in range(25)]
    assert len(render(ev)) <= 4000


def test_incident_events_only_for_that_user():
    s = Store(":memory:")
    s.record_incident(Hit(1, 10, "f", (5, 6), ((5, 1),)), action="timeout+delete", created_at=50.0)
    s.record_incident(Hit(1, 11, "f", (5,), ((5, 2),)), action="partial", created_at=60.0)
    ev = incident_events(s.list_incidents(1), user_id=10)
    assert len(ev) == 1 and ev[0].ts == 50.0 and "2 channels" in ev[0].text
