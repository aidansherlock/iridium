"""The desk has three places to go, old addresses still open, and the contracts table defaults to Simple."""
import pathlib

STATIC = pathlib.Path(__file__).resolve().parents[1] / "dashboard" / "static"
read = lambda rel: (STATIC / rel).read_text(encoding="utf-8")


def test_three_hubs_and_old_addresses():
    app, core = read("js/app.js"), read("js/core.js")
    assert 'label: "Market desk", short: "Desk", pages' in app and 'label: "My bets", short: "Bets", pages' in app and 'label: "Performance", pages' in app
    assert '["home", "Overview", true]' in app and "listed(g).map(row)" in app          # Overview keeps its address but is off the lists
    assert '["journal", "Bets"], ["guard", "Session Guard"]' in app and '["performance", "Overview"], ["record", "Closing line value"], ["autopsy", "Execution review"]' in app
    for page in ("opportunities", "markets", "research", "home", "journal", "performance", "autopsy"):
        assert f'["{page}", "' in app, page            # every page sits in a hub
    assert '["record", "Closing line value"]' in app and 'tracker: "journal", reports: "performance", clv: "record"' in core and '|| "opportunities"' in core
    assert 'id="subnav"' in read("index.html") and 'id="top-settings"' not in read("index.html")      # Settings has one home per layout: the rail, or the phone bar
    home, sett = read("js/pages/home.js"), read("js/pages/settings.js")              # repeated buttons stay out (docs/qa/buttons/judge.mjs is the browser judge)
    for gone in ('aria-label="Open journal"', 'aria-label="All bets"', 'aria-label="Open opportunities"', 'aria-label="Record bet"', "Scan now</button></div>`,"):
        assert gone not in home, gone
    css = read("css/app.css")                                      # the History links and the strip swap at one width, so neither route loses its control
    assert "@media (max-width:1179px){ .selchip{display:none} }" in css and "@media (min-width:1180px){ .lhist-go{display:none} }" in css and 'class="flex lhist-go"' in read("js/lens.js")
    assert 'class="btn sm hide-m" ${act("log.open"' in read("js/pages/journal.js") and "prop.reload" not in read("js/features/props.js")
    assert "mk.jump" not in read("js/pages/markets.js")            # the chip strip repeated the table rows under it
    assert "st.alertTest" not in sett and 'act("log.pick"' not in app.split("function focusChip")[1].split("\n}")[0]


def test_simple_is_the_default_and_blocked_rows_stay_plain():
    opp = read("js/pages/opportunities.js")
    assert '(prefs().deskMode || "simple") === "simple"' in opp
    assert 'setPref("deskMode", k)' in opp
    assert '<b class="${ok ? evCls : ""}">' in opp       # the edge is coloured only when a stake stands behind it


def test_receipt_and_audit_copy():
    lens, xa = read("js/lens.js"), read("js/pages/autopsy.js")
    assert "Copy order details" in lens and "Iridium never places orders." in lens
    assert xa.count('</h2><p class="muted small">') == 4
    every = "".join(p.read_text(encoding="utf-8") for p in (STATIC / "js").rglob("*.js"))
    assert "—" not in read("js/pages/autopsy.js") + read("js/lens.js") + read("js/app.js")
    for word in ("sharp money", "guaranteed", "crush"):
        assert word not in every.lower(), word
