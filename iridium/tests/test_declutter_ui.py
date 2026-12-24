"""
The declutter pass of 22 December 2026: layout, navigation and wording. No colour, font, animation or calculation changed.
These are static checks on the files the browser is served; the rendered checks are in docs/qa/declutter/check.mjs.
"""
from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "dashboard" / "static"


def read(rel: str) -> str:
    return (STATIC / rel).read_text(encoding="utf-8")


def test_price_ruler_labels_each_have_their_own_lane():
    # Quote 63.7c and no-vig 63.9% used to share one height and print over each other. A label's height now comes from
    # its place in the list, never from how far apart the prices are, and the mark's x is still the price itself.
    lens = read("js/lens.js")
    assert "ly = 12 + 16 * i" in lens and "marks.map(mark)" in lens
    assert "same ? 14 : 30" not in lens
    assert 'x1="${x.toFixed(1)}"' in lens and "const x = X(c)" in lens      # the mark is drawn at the value
    assert "y + 32" not in lens                                             # no text below the viewBox any more
    css = read("css/app.css")
    assert "@container (max-width:26rem){.ruler svg .k,.ruler svg .kd{display:none}}" in css   # narrow: the legend carries the figures


def test_the_workspace_is_not_held_to_a_1600px_column():
    css = read("css/app.css")
    last = css.split("/* Declutter, 22 December 2026.")[-1]
    assert ".content{max-width:none}" in last                                # an ultrawide window was 53% empty
    assert "#page>:not(.lens-layout,.grid,.tiles){max-width:120rem}" in last   # a row is still read in one look
    assert "minmax(24rem,min(calc(100% - var(--lensw,46%)),56rem))" in last   # the panel stays a readable width; the drag still sets it
    # the page never hides sideways overflow to look tidy
    for rule in ("html{overflow-x:hidden", "body{overflow-x:hidden", ".content{overflow:hidden"):
        assert rule not in css


def test_the_panels_venue_table_follows_the_panel_width():
    css = read("css/app.css")
    assert ".lens .lbody{container-type:inline-size}" in css
    assert "@container (max-width:44rem){.ladder .lrow,.ladder .lhead{" in css and "@container (max-width:30rem){.ladder .lrow,.ladder .lhead{" in css


def test_a_figure_that_is_only_read_has_no_box():
    css = read("css/app.css")
    last = css.split("/* No box around a figure that is only read.")[-1]
    for rule in (".price{background:none;border:0;padding:0}", ".cell{background:none}", ".tbl tr.sel td,.tbl tr.hl td{box-shadow:none}",
                 ".ladder .lrow,.ladder .lrow.best{border:0;border-bottom:1px solid var(--line);border-radius:0;background:none}"):
        assert rule in last, rule
    # a control a keyboard reaches keeps its ring: none of the focus rules was taken out, and no outline is switched off for everything
    for ring in (".tbl tr.clickable:focus-visible{outline:2px solid var(--acc);outline-offset:-2px}",):
        assert ring in css
    assert "*{outline:none" not in css and "*:focus{outline:none" not in css
    assert css.count(":focus-visible") >= 15


def test_the_pick_panel_leads_with_its_five_blocks_and_keeps_the_calculation_one_action_away():
    # the brief of labelled sentences gave way to five blocks drawn from /api/panel (brief of 23 December 2026); the numbers are pinned in test_panel.py
    js = (STATIC / "js" / "lens.js").read_text(encoding="utf-8")
    assert "export function lensBrief" not in js
    blocks = [js.index(f'data-block="{b}"') for b in ("verdict", "spectrum", "movement", "ladder", "sensitivity")]
    assert blocks == sorted(blocks)                           # in reading order: is it good, where it sits, what it did, where else, how easily it goes
    assert "m.execution ? executionBlock(" in js              # execution takes the place of the price steps where an order book was read
    # unknown stays unknown: no EV, no price and no age is ever printed as a number it does not have
    for word in ("EV unknown", "Unavailable", "no price", "age unknown", "Iridium never places orders."):
        assert word in js, word
    assert '<details class="lcalc"' in js and "<summary>Details</summary>" in js
    assert 'class="lbody in" role="tabpanel"' in js           # the tab body keeps its animation hook


def test_a_net_ev_the_engine_did_not_work_out_is_not_shown_as_zero():
    core = (STATIC / "js" / "core.js").read_text(encoding="utf-8")
    assert "export const priced = p =>" in core
    board = (STATIC / "js" / "pages" / "opportunities.js").read_text(encoding="utf-8")
    assert "p.best_venue ? minus(evPct(p.ev))" not in board and board.count("priced(p) ? minus(evPct(p.ev))") == 3


def test_old_addresses_still_open_and_every_page_has_one_name():
    app = (STATIC / "js" / "app.js").read_text(encoding="utf-8")
    core = (STATIC / "js" / "core.js").read_text(encoding="utf-8")
    assert 'tracker: "journal", reports: "performance", clv: "record"' in core
    for page in ("home", "opportunities", "markets", "research", "performance", "journal", "settings", "autopsy", "record", "guard"):
        assert f'{page}: "' in app.split("const PAGES = {")[1].split("}")[0], page
    assert "(group ? group.label : PAGES[page])" not in app          # the header reads the page's name, not its section's


def test_the_board_remembers_its_filter_and_sort():
    opp = (STATIC / "js" / "pages" / "opportunities.js").read_text(encoding="utf-8")
    assert "at: {filter: O.filter, sort: O.sort, dir: O.dir, market: O.market, venue: O.venue}" in opp and "saved.at || {}" in opp


def test_performance_opens_on_your_own_bets():
    perf = (STATIC / "js" / "pages" / "performance.js").read_text(encoding="utf-8")
    assert 'export const P = {scope: "journal",' in perf and perf.index('["journal", "Your bets"]') < perf.index('["signals", "Signals"]')


def test_the_sidebar_grows_with_a_landscape_desktop_and_keeps_its_size_on_a_portrait_one():
    css = (STATIC / "css" / "app.css").read_text(encoding="utf-8")
    block = css[css.index("/* Sidebar by screen shape."):]
    assert "(orientation:landscape)" in block and "(orientation:portrait)" not in block
    assert 'html[data-nav="wide"]{--nav-w:clamp(13rem,' in block and 'html:not([data-nav="wide"]){--nav-w:clamp(4.5rem,' in block
