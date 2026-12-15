"""The landing page (/landing): every link leads somewhere, the worked example is the app's own arithmetic, and the copy
keeps the house rules (no tout words, no em dash, no checkout, no colour or font of its own, nothing that follows the pointer)."""
import re
from pathlib import Path

from iridium.config import Settings
from iridium.core import devig, ev, odds
from iridium.dashboard.server import create_app

STATIC = Path(__file__).resolve().parents[1] / "dashboard" / "static"
HTML = (STATIC / "landing.html").read_text(encoding="utf-8")
CSS = (STATIC / "css" / "landing.css").read_text(encoding="utf-8")
JS = (STATIC / "js" / "landing.js").read_text(encoding="utf-8")
TOUT = re.compile(r"guaranteed|sharp money|verified picks|winning|\blocks?\b|risk-free|make money", re.I)


def get(app, path):
    return app.handle("GET", path, {}, None)


def body(app, path):
    raw = get(app, path).raw
    assert raw is not None, path
    return raw.decode("utf-8")


def test_the_route_serves_the_page_and_every_link_on_it_leads_somewhere(tmp_path):
    app = create_app(Settings(db_path=tmp_path / "iridium.sqlite", contact_email=""))
    page = body(app, "/landing")
    assert "{{" not in page and "Beta contact: not configured" in page and "mailto:" not in page
    ids = set(re.findall(r'\bid="([^"]+)"', page))
    for href in set(re.findall(r'<a\b[^>]*\bhref="([^"]+)"', page)):
        if href.startswith("#"):
            assert href[1:] in ids, href
        else:
            assert get(app, href).status == 200, href
    # the four tabs, in the bar and again in the phone menu; Investors is in the footer only
    for label in ("Price Receipt", "How It Is Calculated", "Access", "Questions"):
        assert page.count(">%s</a>" % label) == 2, label
    assert ">Live Demo</a>" not in page and page.count(">Claim Founder Seat</a>") == 2 and "See how it prices" not in page and "Pause motion" not in page
    assert page.count(">Investors</a>") == 1 and 'href="/sign-in"' in page
    with_contact = create_app(Settings(db_path=tmp_path / "b.sqlite", contact_email="beta@example.test"))
    mailed = body(with_contact, "/landing")
    assert 'href="mailto:beta@example.test?subject=' in mailed and "Opens your mail app" not in mailed


def test_the_worked_example_is_the_apps_own_arithmetic():
    a, b = devig.devig([odds.american_to_implied(-120), odds.american_to_implied(102)])
    assert (round(a * 100, 2), round(b * 100, 2)) == (52.57, 47.43)
    fee = ev.kalshi_fee(0.49, 100)
    assert fee == 1.75 == ev.kalshi_fee(0.51, 100)
    assert round(52.57 - (49 + 1.75), 2) == 1.82 and round(52.57 - (51 + 1.75), 2) == -0.18 and round(53.40 - 50.75, 2) == 2.65
    for figure in ("54.55%", "49.50%", "104.05%", "<b>52.57%</b>", "<b>47.43%</b>", "$1.75", "50.75¢", "<b>+1.82¢</b>", "<b>−0.18¢</b>", "+2.65 points"):
        assert figure in HTML, figure
    # the script's demo uses the same reference and the same fee rule
    assert "REF = 52.57" in JS and "Math.ceil(0.07 * n * p * (1 - p) * 100 - 1e-9) / 100" in JS


def test_the_copy_keeps_the_house_rules():
    for name, text in (("landing.html", HTML), ("landing.js", JS), ("landing.css", CSS)):
        assert not TOUT.findall(text), (name, TOUT.findall(text))
        assert "—" not in text, name
    # an exclamation point in anything a person reads: the page text, and the strings the script writes
    assert "!" not in re.sub(r"<!--|<!doctype", "", HTML) and not [s for s in re.findall(r'"[^"\n]*"', JS) if "!" in s]
    assert "Synthetic Demo Data" in HTML
    assert "Iridium is an informational market-analytics tool. It does not place trades and does not provide financial, investment, or legal advice." in HTML
    assert "<form" not in HTML and "checkout" not in JS.lower() and 'type="password"' not in HTML
    # plan data lives in one object, and every plan button goes to the beta invite
    assert JS.count("var PLANS = [") == 1 and all(p in JS for p in ('"Hydrogen"', '"$0"', '"Iridium"', '"$25"', '"Osmium"', '"$50"', "first 50 seats $35/mo for 12 months.", "15 minutes"))
    assert '"Alloy"' not in JS and JS.count("href:") == 3 and 'href: "#beta"' in JS and HTML.count('id="beta"') == 1 and HTML.count("{{BETA_ACTION}}") == 1     # three tier cards, one seat action under them


def test_the_page_brings_no_colour_of_its_own_uses_one_family_and_follows_the_motion_setting():
    raw = re.compile(r"#(?:[0-9a-fA-F]{3,4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})\b|\b(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch)\(|@font-face")
    assert not raw.findall(CSS), raw.findall(CSS)
    # one family, the app's own: IBM Plex Sans through --font-ui. No display face, no monospace (owner, 8 December 2026)
    assert sorted(set(re.findall(r"font-family:([^;}]+)", CSS))) == ["var(--font-ui)"]
    assert "lining-nums tabular-nums" in CSS and "capitalize" not in CSS
    assert CSS.count("color:var(--volt-ink)") == 1 and ".lp-signin{" in CSS.split("color:var(--volt-ink)")[0].splitlines()[-1]     # Sign in is the one lime control
    for token in ("var(--acc3)", "var(--acc2)", "var(--volt)", "var(--bg0)"):
        assert token in CSS, token
    # the three lights drift around their places and do not breathe; below the hero nothing waits for a scroll (15 December 2026)
    assert "lpPulse" not in CSS and CSS.count("lpWanderA") == 3 and CSS.count("lpWanderB") == 2
    assert '".lp-hero > *"' in JS and ".lp-sec:not(#faq) > h2" not in JS and JS.count("new IntersectionObserver") == 1 and "seen.observe(receipt)" in JS
    # motion follows the app's own Motion setting; when it is reduced the light is still and nothing rises
    assert "lp-rv" not in CSS + JS     # no block is ever hidden, on screen or on paper
    assert "html.lp-still .lp-g i{animation:none !important}" in CSS and "html.lp-still body{transition:none}" in CSS
    assert 'prefs.motion === "reduced" || (prefs.motion === "auto" && window.matchMedia("(prefers-reduced-motion: reduce)").matches)' in JS
    assert "<script src=\"/static/js/landing.js\" defer></script>" in HTML and HTML.count("<script") == 1     # no inline script: the CSP would refuse it


def test_landing_text_is_not_selectable_but_the_contact_address_is(tmp_path):
    css = (STATIC / "css" / "landing.css").read_text(encoding="utf-8")
    assert "html.lp body{-webkit-user-select:none;user-select:none}" in css
    assert "html.lp .lp-copy,html.lp .lp-foot .lp-fine{-webkit-user-select:text;user-select:text}" in css
    app = create_app(Settings(db_path=tmp_path / "iridium.sqlite", contact_email="beta@example.test"))
    page = body(app, "/landing")
    assert '<p class="lp-fine lp-copy">Or write to <a href="mailto:beta@example.test?subject=' in page     # the address is a mail link
    assert 'href="https://mail.google.com/mail/?view=cm&amp;to=beta@example.test&amp;su=' in page and 'href="https://outlook.live.com/mail/0/deeplink/compose?to=beta@example.test&amp;subject=' in page


def test_plan_cards_glow_in_their_own_colour_and_sign_in_glows_near_the_pointer():
    """Owner, 13 December 2026: the tier cards are back with their colour and glow (the lift left on 15 December 2026: the card is not a link), the section is centred, and the lime Sign in glows again."""
    assert "--pc:var(--acc3)" in CSS and '.lp-plan[data-plan="iridium"]{--pc:var(--volt)' in CSS and '.lp-plan[data-plan="osmium"]{--pc:var(--acc2)' in CSS and "scale(1.015)" not in CSS and ".lp-plan:hover::after" in CSS
    assert "#plans{text-align:center}" in CSS and ".lp-beta{flex-direction:column;align-items:center" in CSS
    assert "opacity:calc(.6*var(--near))" in CSS and 'setProperty("--near"' in JS and "if (queued || still) return;" in JS
    assert "html.lp-still .lp-plan::after{transition:none}" in CSS     # the Motion setting still stops the fade
    # no badge and no chip anywhere on the page
    assert "Recommended" not in JS and "feat: true" not in JS and "chip" not in HTML + JS and "lp-kicker" not in HTML + CSS
    # labels are written in the case they are shown in
    assert "lp-trust" not in HTML + CSS and "lp-eyebrow" not in HTML + CSS     # the hero is one sentence and two blue buttons
    for label in ("Open Live Demo", "Claim Founder Seat", ">Sign In<", "In the Desk Now", "In Testing", "Work in Progress", "Access and Price", "How the Receipt Is Calculated"):
        assert label in HTML, label
