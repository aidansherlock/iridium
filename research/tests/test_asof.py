"""The DuckDB as-of join against a plain Python loop, and against pairs worked out by hand."""
import random

import quotes_asof
from quotes_asof import asof_duckdb, asof_loop, check

# (id, event, book, market, outcome, decimal, point, time): time is any integer clock
Q = [
    (1, "e", "pinnacle", "h2h", "A", 2.00, None, 100),
    (2, "e", "pinnacle", "h2h", "A", 2.10, None, 200),
    (3, "e", "pinnacle", "h2h", "A", 2.20, None, 200),       # same instant as id 2: the higher id is the one kept
    (4, "e", "pinnacle", "h2h", "A", 2.30, None, 400),
    (5, "e", "pinnacle", "h2h", "B", 1.80, None, 100),       # another selection: never paired with A
    (10, "e", "kalshi", "h2h", "A", 1.95, None, 50),         # before any reference: unknown
    (11, "e", "kalshi", "h2h", "A", 1.96, None, 100),        # exactly at the first reference: id 1
    (12, "e", "kalshi", "h2h", "A", 1.97, None, 150),        # between: id 1
    (13, "e", "kalshi", "h2h", "A", 1.98, None, 399),        # just before id 4: id 3 (never the later id 4)
    (14, "e", "kalshi", "h2h", "A", 1.99, None, 400),        # id 4
    (15, "e", "polymarket", "h2h", "B", 1.75, None, 999),    # id 5
    (16, "e", "draftkings", "spreads", "A", 1.91, -3.5, 300),  # the reference never quoted this market: unknown
    (17, "f", "kalshi", "h2h", "A", 1.90, None, 300),        # another event: unknown
]
EXPECTED_REF = {10: None, 11: 1, 12: 1, 13: 3, 14: 4, 15: 5, 16: None, 17: None}


def test_hand_worked_pairs_use_no_future_quote():
    pairs = asof_duckdb(Q, "pinnacle")
    assert {p[0]: p[8] for p in pairs} == EXPECTED_REF
    for p in pairs:
        assert p[9] is None or p[9] <= p[5]                  # the reference time is never after the venue quote's
    by_id = {p[0]: p for p in pairs}
    assert by_id[13][10] == 2.20 and by_id[16][7] == -3.5 and by_id[10][8:] == (None, None, None, None)


def test_duckdb_equals_the_plain_loop_on_the_hand_case():
    assert asof_duckdb(Q, "pinnacle") == asof_loop(Q, "pinnacle")
    c = check(Q, asof_duckdb(Q, "pinnacle"), "pinnacle", sample=1000, seed=1)
    assert c["agree"] and c["n_differences"] == 0 and c["sample_size"] == c["population"] == 8


def test_duckdb_equals_the_plain_loop_on_random_quotes():
    rng = random.Random(20261223)
    books = ["pinnacle", "pinnacle", "kalshi", "polymarket", "draftkings"]
    quotes = [(i, rng.choice("xyz"), rng.choice(books), rng.choice(["h2h", "totals"]), rng.choice(["A", "B"]),
               round(rng.uniform(1.1, 5.0), 3), rng.choice([None, 2.5, 3.5]), rng.randrange(0, 60)) for i in range(1, 2001)]   # few instants: many ties
    duck, loop = asof_duckdb(quotes, "pinnacle"), asof_loop(quotes, "pinnacle")
    assert len(duck) == sum(1 for q in quotes if q[2] != "pinnacle") and duck == loop
    sampled = check(quotes, duck, "pinnacle", sample=300, seed=5)
    assert sampled["agree"] and sampled["sample_size"] == 300 and sampled["sampled"].startswith("random sample")


def test_check_reports_a_difference_when_there_is_one():
    wrong = [p if p[0] != 13 else p[:8] + (4, 400, 2.30, None) for p in asof_duckdb(Q, "pinnacle")]      # a pairing that used the future
    c = check(Q, wrong, "pinnacle", sample=1000, seed=1)
    assert not c["agree"] and c["n_differences"] == 1 and c["differences"][0]["venue_quote_id"] == 13


def test_build_from_a_ledger(db):
    import common
    path, con = db
    con.execute("INSERT INTO events VALUES ('e', 'nba', '2026-12-20T20:00:00+00:00', 'demo')")
    con.execute("INSERT INTO events VALUES ('live-e', 'nba', '2026-12-20T20:00:00+00:00', 'live')")
    t = lambda m: f"2026-12-20T18:{m:02d}:00+00:00"
    con.executemany("INSERT INTO quotes (id, event_id, ts, book, market, outcome, decimal, point) VALUES (?,?,?,?,?,?,?,?)", [
        (1, "e", t(0), "pinnacle", "h2h", "A", 1.90, None), (2, "e", t(0), "pinnacle", "h2h", "B", 2.00, None),
        (3, "e", t(5), "kalshi", "h2h", "A", 2.05, None), (4, "e", t(30), "pinnacle", "h2h", "A", 1.80, None),
        (5, "e", t(20), "kalshi", "h2h", "B", 2.10, None), (6, "live-e", t(1), "kalshi", "h2h", "A", 3.0, None),
        (7, "e", "not a time", "kalshi", "h2h", "A", 2.0, None)])
    con.commit()
    doc = quotes_asof.build(common.open_readonly(str(path)), "demo")
    assert doc["data"]["totals"] == {"quotes_read": 5, "reference_quotes": 3, "venue_quotes": 2, "paired": 2, "no_earlier_reference": 0, "same_line": 2,
                                     "different_line": 0, "unreadable_clock_or_price": 1, "selections": 2}
    assert doc["data"]["check"]["agree"] and doc["inputs"]["n"] == 5 and doc["inputs"]["source"] == "synthetic demo data"
    row = dict(zip(doc["data"]["series"][0]["columns"], doc["data"]["series"][0]["rows"][0]))
    # kalshi A at 18:05 sees pinnacle A from 18:00 (1.90), five minutes old, never the 18:30 quote.
    assert row["ref_decimal"] == 1.90 and row["ref_age_s"] == 300.0 and row["ref_t"] == t(0)
    # the reference's fair price then: power devig of 1.90 and 2.00, which must sit a little under 1/1.90 and above 0.5
    assert 0.5 < row["ref_fair"] < 1 / 1.90
