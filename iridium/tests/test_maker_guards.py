"""Cancel guards: a resting bid the trader told Iridium about, watched against Pinnacle's no-vig price and the clock.
A guard never places or cancels anything; it changes its own status and, when asked, sends one alert."""
from datetime import datetime, timedelta, timezone

import pytest

from iridium.alerts.push import Notifier
from iridium.config import Settings
from iridium.data.store import Store
from iridium.engine import maker_guards as mg
from iridium.models import Event, Quote, Snapshot

A = pytest.approx
NOW = datetime(2026, 11, 30, 18, 0, tzinfo=timezone.utc)
HOME, AWAY = "Boston Celtics", "Los Angeles Lakers"


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "guards.sqlite")
    yield s
    s.close()


def game(store, start=NOW + timedelta(hours=6), event_id="ev1"):
    ev = Event(event_id, "nba", "basketball_nba", HOME, AWAY, start)
    store.upsert_event(ev)
    return ev


def pinnacle(store, ev, home, age_min=1.0):
    """Pinnacle near `home` for the home side, last changed `age_min` minutes before NOW."""
    t = NOW - timedelta(minutes=age_min)
    store.save_snapshot(Snapshot(ev, t, [Quote("pinnacle", "h2h", ev.home, 1.0 / (home + 0.02), None, t, t), Quote("pinnacle", "h2h", ev.away, 1.0 / (1.0 - home + 0.02), None, t, t)]))


def guard(store, ev, trigger=0.59, cents=59, **kw):
    return mg.create_guard(store, ev.id, "h2h", HOME, cents, 100.0, trigger, event_label=f"{AWAY} @ {HOME}", sport=ev.sport, commence=ev.commence.isoformat(), **kw)


def one(store, settings=None, notify=False, now=NOW):
    out = mg.evaluate_guards(store, settings or Settings(), now=now, notify=notify)
    assert len(out) == 1
    return out[0]


# ---- keeping guards ---------------------------------------------------------------------------------------------------
def test_create_list_cancel_and_fill(store):
    ev = game(store)
    g = guard(store, ev, notes="resting since lunch")
    assert (g["status"], g["environment"], g["event_id"], g["market"], g["side"], g["limit_price_cents"], g["contracts"]) == ("active", "live", "ev1", "h2h", HOME, 59, 100.0)
    assert (g["cancel_trigger_prob"], g["maker_mult"], g["pre_tipoff_cancel_min"], g["tie_rule"], g["notes"]) == (0.59, 0.0, 10.0, None, "resting since lunch")
    assert g["event_label"] == f"{AWAY} @ {HOME}" and g["created_at"] and g["triggered_at"] is None and g["alert_sent_at"] is None
    h = guard(store, ev, cents=58, trigger=0.58)
    assert [x["id"] for x in mg.list_guards(store, status="active")] == [h["id"], g["id"]]          # newest first
    assert mg.cancel_guard(store, g["id"])["status"] == "cancelled" and mg.mark_filled(store, h["id"])["status"] == "filled"
    assert mg.list_guards(store, status="active") == [] and len(mg.list_guards(store)) == 2
    assert mg.cancel_guard(store, h["id"])["status"] == "filled"                                    # a closed guard stays as it was closed
    assert mg.cancel_guard(store, 999) == {}


@pytest.mark.parametrize("kw", [dict(cents=0), dict(cents=100), dict(trigger=0.0), dict(trigger=1.0), dict(pre_tipoff_cancel_min=-1.0), dict(maker_mult=-0.5)])
def test_a_guard_that_makes_no_sense_is_refused(store, kw):
    with pytest.raises(ValueError):
        guard(store, game(store), **kw)
    with pytest.raises(ValueError):
        mg.create_guard(store, "ev1", "h2h", HOME, 59, 0.0, 0.59)


# ---- watching them ----------------------------------------------------------------------------------------------------
def test_a_bid_above_its_trigger_is_safe_and_stays_active(store):
    ev = game(store)
    pinnacle(store, ev, 0.60)
    g = guard(store, ev)
    r = one(store)
    assert (r["display_status"], r["triggered"], r["status"], r["reference_status"]) == ("safe", False, "active", "fresh")
    assert r["pinnacle_prob"] == A(0.60, abs=0.01) and r["minutes_to_commence"] == A(360.0)
    row = mg.get_guard(store, g["id"])
    assert row["last_pinnacle_prob"] == r["pinnacle_prob"] and row["last_checked_at"] == NOW.isoformat() and row["triggered_at"] is None


def test_pinnacle_at_or_under_the_trigger_says_cancel_once(store):
    ev = game(store)
    pinnacle(store, ev, 0.60, age_min=20)
    g = guard(store, ev)
    assert one(store)["triggered"] is False
    pinnacle(store, ev, 0.57)                                              # Pinnacle moved through the 59% trigger
    r = one(store)
    assert (r["display_status"], r["triggered"], r["status"]) == ("cancel_now", True, "triggered")
    assert r["pinnacle_prob"] == A(0.57, abs=0.01) and "Pinnacle" in r["trigger_reason"] and "59.0%" in r["trigger_reason"]
    row = mg.get_guard(store, g["id"])
    assert (row["status"], row["triggered_at"], row["last_pinnacle_prob"]) == ("triggered", NOW.isoformat(), r["pinnacle_prob"])
    assert mg.evaluate_guards(store, Settings(), now=NOW) == []            # it is no longer active: nothing is checked twice


def test_a_start_inside_the_window_says_cancel_whatever_the_price(store):
    ev = game(store, start=NOW + timedelta(minutes=8))
    pinnacle(store, ev, 0.66)
    guard(store, ev)
    r = one(store)
    assert (r["display_status"], r["triggered"], r["status"]) == ("tipoff_soon", True, "triggered")
    assert "8 minutes" in r["trigger_reason"] and r["minutes_to_commence"] == A(8.0)


def test_a_wider_window_is_respected(store):
    ev = game(store, start=NOW + timedelta(minutes=25))
    pinnacle(store, ev, 0.66)
    guard(store, ev, pre_tipoff_cancel_min=30.0)
    assert one(store)["display_status"] == "tipoff_soon"


@pytest.mark.parametrize("age_min", [600.0, None])
def test_a_stale_or_missing_reference_is_a_warning_never_a_number(store, age_min):
    ev = game(store)
    if age_min is not None:
        pinnacle(store, ev, 0.50, age_min=age_min)                         # ten hours old and under the trigger: still not acted on
    g = guard(store, ev)
    r = one(store)
    assert (r["display_status"], r["triggered"], r["status"], r["pinnacle_prob"]) == ("warning_stale_ref", False, "active", None)
    assert r["reference_status"] in ("expired", "stale", "missing")
    assert mg.get_guard(store, g["id"])["last_pinnacle_prob"] is None


def test_a_guard_on_another_line_than_pinnacles_has_no_reference(store):
    ev = game(store)
    t = NOW - timedelta(minutes=1)
    store.save_snapshot(Snapshot(ev, t, [Quote("pinnacle", "spreads", HOME, 1.91, -4.5, t, t), Quote("pinnacle", "spreads", AWAY, 1.91, 4.5, t, t)]))
    mg.create_guard(store, ev.id, "spreads", HOME, 50, 100.0, 0.50, point=-3.5, commence=ev.commence.isoformat())
    r = one(store)
    assert (r["display_status"], r["pinnacle_prob"], r["reference_status"]) == ("warning_stale_ref", None, "line_moved")


# ---- the alert --------------------------------------------------------------------------------------------------------
@pytest.fixture
def sent(monkeypatch):
    box = []
    monkeypatch.setattr(Notifier, "send", lambda self, title, body, priority="default": box.append((title, body)) or {"ntfy": "200"})
    return box


def test_one_plain_alert_per_trigger(store, sent):
    ev = game(store)
    pinnacle(store, ev, 0.57)
    g = guard(store, ev)
    r = one(store, Settings(ntfy_topic="my-topic"), notify=True)
    assert len(sent) == 1
    title, body = sent[0]
    assert title == "Iridium cancel guard: 1 triggered"
    assert body.split("\n")[0] == f"Cancel resting bid on {AWAY} @ {HOME} {HOME} @ 59c: {r['trigger_reason']}"
    assert "never places or cancels an order" in body
    assert mg.get_guard(store, g["id"])["alert_sent_at"] == NOW.isoformat()
    mg.evaluate_guards(store, Settings(ntfy_topic="my-topic"), now=NOW + timedelta(minutes=5), notify=True)
    assert len(sent) == 1                                                  # the same trigger is never sent again


def test_no_alert_unless_asked_and_none_without_a_channel(store, sent):
    ev = game(store)
    pinnacle(store, ev, 0.57)
    g = guard(store, ev)
    h = guard(store, ev, cents=58, trigger=0.58)
    out = mg.evaluate_guards(store, Settings(), now=NOW, notify=True)      # triggered, but no channel is set up
    assert [x["triggered"] for x in out] == [True, True] and sent == []
    assert mg.get_guard(store, g["id"])["alert_sent_at"] is None and mg.get_guard(store, h["id"])["alert_sent_at"] is None
    k = guard(store, ev, cents=57, trigger=0.575)
    mg.evaluate_guards(store, Settings(ntfy_topic="my-topic"), now=NOW, notify=False)
    assert sent == [] and mg.get_guard(store, k["id"])["status"] == "triggered"


# ---- the scan checks them, as it checks watches --------------------------------------------------------------------
def test_a_scan_evaluates_the_guards(monkeypatch):
    from iridium.dashboard.server import create_app
    app = create_app(Settings())
    seen = []
    monkeypatch.setattr(mg, "evaluate_guards", lambda store, settings, now=None, notify=False: seen.append(notify) or [{"id": 1, "triggered": True}])
    c = app.client()
    r = c.post("/api/scan?sports=nba&mode=demo")
    assert r.status_code == 200 and r.json()["maker_guards"] == [{"id": 1, "triggered": True}] and seen == [False]
    assert c.post("/api/scan?sports=nba&mode=demo&alert=1").json()["maker_guards"] and seen == [False, True]
    app.settings.auto_horizon_hours = 10_000                               # the timed refresh only re-scans games inside its horizon
    assert app.auto_refresh_once().get("maker_guards") == [{"id": 1, "triggered": True}] and seen[-1] is True
