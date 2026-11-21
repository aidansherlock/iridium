"""PROP_PRICING=display: the fair-probability source order and the field devig, checked on hand-built prices.

Source order at one line, both sides required: Pinnacle, then exchanges (Novig, ProphetX), then the consensus of
3 or more sportsbooks. First / last scorer markets are devigged across the whole field, "No Touchdown" included.
A one-sided price gets no fair price. Every expected value here is computed by hand with core.devig.devig.
"""
import pytest

from iridium.core.devig import devig
from iridium.engine import proppipe as pp

M = "multiplicative"


def two_way(o, u):
    return devig([1 / o, 1 / u], M)[0]


SOFT = {"draftkings": {"over": 1.80, "under": 2.02}, "fanduel": {"over": 1.83, "under": 2.00}, "betmgm": {"over": 1.85, "under": 1.97}}


def test_pinnacle_first_even_with_exchanges_and_books():
    pairs = {**SOFT, "pinnacle": {"over": 1.90, "under": 1.95}, "novig": {"over": 1.95, "under": 1.93}}
    ref = pp.reference_fair(pairs, "over", M)
    assert ref["books"] == ["pinnacle"] and ref["source"] == "Pinnacle, vig removed"
    assert ref["prob"] == pytest.approx(two_way(1.90, 1.95), abs=1e-12)


def test_exchange_before_consensus_when_pinnacle_is_one_sided():
    pairs = {**SOFT, "pinnacle": {"over": 1.90}, "novig": {"over": 1.95, "under": 1.93}, "prophetx": {"over": 1.96, "under": 1.92}}
    ref = pp.reference_fair(pairs, "over", M)
    assert ref["books"] == ["novig", "prophetx"] and ref["source"].startswith("exchange (")
    assert ref["prob"] == pytest.approx((two_way(1.95, 1.93) + two_way(1.96, 1.92)) / 2, abs=1e-12)


def test_consensus_needs_three_two_sided_books():
    ref = pp.reference_fair(SOFT, "over", M)
    assert ref["source"].startswith("consensus of 3 books") and len(ref["books"]) == 3
    assert ref["prob"] == pytest.approx(sum(two_way(s["over"], s["under"]) for s in SOFT.values()) / 3, abs=1e-12)
    two = {k: v for k, v in SOFT.items() if k != "betmgm"}
    assert pp.reference_fair(two, "over", M) is None
    # a DFS app and an indicative venue never count toward the three
    assert pp.reference_fair({**two, "prizepicks": {"over": 1.85, "under": 1.97}}, "over", M) is None
    assert pp.reference_fair({**two, "kalshi": {"over": 1.85, "under": 1.97}}, "over", M) is None


def test_under_side_is_the_complement():
    over, under = pp.reference_fair(SOFT, "over", M), pp.reference_fair(SOFT, "under", M)
    assert over["prob"] + under["prob"] == pytest.approx(1.0, abs=1e-12)


def test_one_sided_gives_no_fair_price():
    yes_only = {"draftkings": {"yes": 1.60}, "fanduel": {"yes": 1.65}, "betmgm": {"yes": 1.62}, "pinnacle": {"yes": 1.70}}
    assert pp.reference_fair(yes_only, "yes", M) is None


def test_yes_no_pair_devig():
    ref = pp.reference_fair({"novig": {"yes": 2.40, "no": 1.62}}, "yes", M)
    assert ref["prob"] == pytest.approx((1 / 2.40) / (1 / 2.40 + 1 / 1.62), abs=1e-12)


@pytest.mark.parametrize("method", ["multiplicative", "power", "shin", "additive"])
def test_first_and_last_scorer_field_devig_sums_to_one(method):
    field = {"Devon Ruiz": 6.0, "Marcus Hale": 8.5, "Tre Wallace": 11.0, "Ike Boone": 15.0, "Sam Ortiz": 21.0, "No Touchdown": 34.0}
    legs = [{"participant": n, "outcome": "yes", "decimal": d, "flags": None} for n, d in field.items()]
    fair = pp.field_fair(legs, method)
    assert set(fair) == set(field) and sum(fair.values()) == pytest.approx(1.0, abs=1e-9)
    want = devig([1 / d for d in field.values()], method)
    assert [fair[n] for n in field] == pytest.approx(want, abs=1e-12)


def test_field_devig_refuses_a_duplicated_leg():
    legs = [{"participant": "Devon Ruiz", "outcome": "yes", "decimal": 6.0, "flags": None},
            {"participant": "Devon Ruiz", "outcome": "yes", "decimal": 6.5, "flags": "duplicate_leg"},
            {"participant": "No Touchdown", "outcome": "yes", "decimal": 30.0, "flags": None}]
    assert pp.field_fair(legs, M) == {}


def test_pricing_flag_defaults():
    class S:
        def __init__(self, **kw):
            self.__dict__.update(kw)
    assert pp.pricing_mode(S(license_mode="personal")) == "display"
    assert pp.pricing_mode(S(license_mode="commercial")) == "off"
    assert pp.pricing_mode(S(license_mode="commercial", prop_pricing="display")) == "display"
    assert pp.pricing_mode(S(license_mode="personal", prop_pricing="off")) == "off"
