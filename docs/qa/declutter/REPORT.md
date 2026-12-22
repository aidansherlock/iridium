# Declutter pass: registers

Branch `redesign/declutter-1222`, off `quant-desk` (`d70c84c`). Checked on a private demo copy (scratch data folder,
`IRIDIUM_DEMO=1`, no key, port 18766). Rerun the browser checks with `node docs/qa/declutter/check.mjs <port> <outdir>`.

## Navigation

Before

    Desk     Contracts, Markets, Research, Session Guard
    Record   Bets, Bankroll, Autopsy, Track Record
    Settings

After (every address is the same; `#/tracker`, `#/reports` and `#/clv` still open their pages)

    Market desk   Opportunities (#/opportunities), All markets (#/markets), Research (#/research)
    My bets       Bets (#/journal), Session Guard (#/guard)
    Performance   Overview (#/performance), Closing line value (#/record), Execution review (#/autopsy)
    Settings      (#/settings)
    Record bet    a button in the header on every page; the centre button of the phone bar

The header reads the page's own name, not its section's.

## Removed-element register

Nothing was deleted from the stylesheet (0 removed lines). Each removal below is an override at the end of `app.css` or a
change to what a script writes, and each is its own commit.

| Removed | Where | Why | What carries the meaning now |
|---|---|---|---|
| Border and fill around every price | Research price cells (`.price`, `.cell`) | A figure that is only read does not need a box | Column alignment and the row line |
| Glow on a "hot" cell | Research (`.cell.hot`) | It was a box by another name | The cell's colour only. This one now relies on colour alone: see Limits |
| Card border on each venue row | Venue table in the pick panel | Seven boxes for seven rows | One row line; the open row keeps a left bar |
| Per-cell "Net EV / Edge / Fee" captions | Venue table rows | The column heads already say it | The column heads |
| Ring on every cell of a hovered or selected row | Tables (`tr.sel`, `tr.hl`) | One ring per cell reads as a grid of boxes | A left bar on the first cell and a row tint |
| Six summary tiles (price, EV, stake, exposure, verified, plan) | Top of the pick panel | The same figures appeared again in the ticket, the receipt, the ruler and the venue table | The brief: five lines, signal, supports, against. Exposure and verification are in Risk |
| Tabs in the panel head | Pick panel | They page through the calculation, not the brief | The same tabs, inside "View calculation" |
| Text inside the ruler drawing (scale note, break-even note) | Price ruler | It collided with the axis labels | The legend and one caption under the drawing |
| 1600 px page cap | Every app page | 53% of a 3440 px screen was empty | A 120 rem cap on single blocks of prose only |
| "+0.00%" for a net EV that was not worked out | Board, pick panel, Research, Overview | Unknown is not zero | "Unavailable" / "not priced" |
| An after-fee cost and difference when the fee is unknown | Pick panel brief | Same rule | "Unavailable · fee not confirmed" |

Kept on purpose: the selection chip in the header (it is the route from one selection to its other views, not a second
nav), the Simple and Pro switch, the venue scope, every focus ring, every animation.

## Copy register

`copy-register.json` (732 phrases, app) and `copy-register-landing.json` (56, landing): old wording, new wording, count.
A second pass lowered 58 words that follow a value mid-sentence ("0 Of 3", "Nov 10 To Nov 20"). Names keep their capitals:
teams, venues, Pinnacle, Kelly, Brier, Session Guard, Bet Ticket, The Odds API, key names.

## Tests whose expected wording changed (wording only, one commit per file)

`test_three_hubs` (nav labels, 4 lines), `test_maker_ui` (10), `test_autopsy` (1), `test_fill_receipt` (1),
`test_paper_clv` (3), `test_tester_walkthrough` (1), `test_landing_page` (4). No brand-lock, money-math, privacy or
sealing test was touched.

## Animation and brand

- `flow.js` untouched; `motion.js` and `intro.js` changed in a comment and a label only. No keyframe, duration or easing edited.
- Browser check: every keyframe set is in the stylesheet, `#flow` is on the page, and its pixels change over time.
- `test_brand_colors_and_fonts_unchanged.py` passes: no new raw colour, no new font rule, `:root` word for word.

## Limits

- A line that carries a raw colour could not be edited without failing the brand lock, so a few labels on those lines
  keep their old capitals.
- Missing values read "Unavailable" (172 places, were "N/A"), still dimmed by the same rule in `app.js`. Text the server
  writes (a fill receipt's "fee N/A") and the "N/A" tier choice in the record-bet form are unchanged.
- `.cell.hot` on Research now marks itself by colour alone.
- Contrast was measured against the nearest solid background, not against the moving backdrop.
- Not measured: load speed, layout shift, real touch input. The demo scan's quotes are all stale, so priced picks were
  checked by rewriting the board in the browser.
- Pyright was not run (not installed here; installing needs approval). No Python outside the tests changed.
- `docs/qa/signature/features.mjs` (an older QA script, not part of the suite) taps a tab in the panel head on a phone;
  the tabs now sit inside the calculation, so that step needs updating before the script is used again.
- The main folder's uncommitted Live Research tab is not in this branch.
- One test fails on this branch and on its base alike:
  `test_security_audit.py::test_the_standard_librarys_own_refusals_carry_the_same_headers`.

## Proposed CLAUDE.md rules (not applied)

1. **A zero the engine did not work out is not shown.** The board payload sends `ev` and `edge` as 0 for a stale or unusable
   quote. Screens go through `priced(p)` in `core.js` before printing either. The cleaner fix is for the engine to send
   `null`; that changes the API and needs Aidan.
2. **Sentence case.** Labels are written in sentence case. Names keep their capitals. `text-transform: capitalize` stays banned.
3. **No box around a figure that is only read.** Borders are for things that are pressed or typed into.
4. **One name per page.** The header shows the page's name. A section name is never reused as a page name or an action.
5. **Never edit a line that carries a raw colour.** Add an override at the end of `app.css` with tokens instead; the brand
   lock treats an edited line as new.
6. **The pick panel opens on the brief.** Price, benchmark, cost after fees, difference, stake, signal, up to three
   supports, up to three against. Anything else goes inside "View calculation".
