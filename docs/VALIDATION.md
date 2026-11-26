# Validation: how to check Iridium yourself

Everything below runs from the app folder with the Python that runs Iridium. The only extra package is `pytest` for the automated tests (`pip install pytest`). The automated tests live in the source repository (`iridium/tests/`); the release zip leaves them out, so section 1 runs from a source checkout, not from an extracted zip.

## 1. The automated suite (252 tests)

```
python -m pytest -q
```

`iridium/tests/test_p0_fixtures.py` reproduces every item on the audit's acceptance checklist that can be pinned with a deterministic fixture. Each test name says what it protects:

| Checklist item | Test |
|---|---|
| Timestamp round trip | `test_timestamp_round_trip_preserves_source_age` |
| Spread identity | `test_spread_identity_home_minus_and_plus_never_merge` |
| Away line | `test_away_spread_signal_uses_its_own_signed_line` |
| Economic eligibility, zero stake everywhere | `test_negative_ev_is_watch_price_with_zero_stake_everywhere`, `test_kelly_zero_is_preserved_by_bridge` |
| Expired quotes | `test_expired_quotes_are_not_usable` |
| Soccer result / two-way tie | `test_soccer_three_way_draw_is_a_loss_and_two_way_tie_is_a_push` |
| Integer total, probability structure | `test_integer_total_push_mass_and_monotonic_lines` |
| Tennis direction | `test_tennis_break_rate_direction` |
| Data origin | `test_environments_never_mix_in_ledger`, `test_live_scan_without_key_is_refused`, `test_demo_scan_publishes_decisions_and_settlement` |
| Replay boundary | `test_replay_excludes_events_without_pre_cutoff_history` |
| Closing data | `test_unqualified_close_is_recorded_with_reason` |
| Decision policy | `test_decision_policy_keeps_different_lines_apart` |
| Windows (L50) | `test_l50_window_reconciles_count_hits_bars_and_dates` |
| H2H / season | `test_h2h_and_prior_season_use_the_full_log` |
| Null measurements | `test_missing_pitch_count_stays_missing` |
| Missing model inputs | `test_model_missing_inputs_emit_no_signal` |
| Fee size | `test_fee_rounds_once_per_order` |
| Journal history, prop side | `test_journal_units_survive_unit_size_change_and_props_bind_side` |
| Prop selection (line change) | `test_prop_line_change_invalidates_the_quoted_price` |
| Cohort scope | `test_cohort_scope_is_shared_by_summary_curve_calendar_table_and_export` |
| Event identity (doubleheader) | `test_two_games_same_teams_keep_separate_profiles` |
| Provenance | `test_decision_snapshot_carries_its_provenance` |
| Text handling (storage) | `test_names_with_quotes_and_angle_brackets_round_trip_as_text` |
| Empty board | covered by `assemble` in `test_negative_ev_is_watch_price_with_zero_stake_everywhere` (no fill; note text) |

The remaining checklist items are interaction and layout checks; see section 3.

## 2. A demo run you can read end to end

```
set IRIDIUM_DB=%TEMP%\iridium-check.sqlite        (Windows)     export IRIDIUM_DB=/tmp/iridium-check.sqlite   (Mac/Linux)
python -m iridium scan --demo
python -m iridium board --explain
python -m iridium signals --sport mlb --explain
python -m iridium settle
python -m iridium ledger
python -m iridium backtest --hours 3 --sport mlb
python -m iridium doctor
```

Things to look for: every row of `board --explain` shows a stake of 0 when the price is at or below the fair price and says why; demo rows are `research_only`; `ledger` reports "qualified closes" separately from all closes; `backtest` prints how many events were excluded and why (`insufficient_history`, `no_result`, `other_environment`); `doctor` prints the schema version.

## 3. Interface checks (Playwright)

The audit's interaction items were verified with a headless Chromium script against the demo server. Reproduce with `pip install playwright && playwright install chromium`, start `python -m iridium serve --port 8791` on a fresh `IRIDIUM_DB`, run one demo scan, then run the two scripts kept in `docs/qa/`:

* `interaction_qa.py` also covers the October 2026 brief's workflow checks: Enter opens a row's drawer, the drawer's Game Research and Open in Markets links navigate (and close the drawer by the route change), beginner-mode definitions open from the keyboard, arrow keys move between tabs, muted text contrast is at least 4.5:1, the core review and logging flow works at 360 px with no sideways scroll, the game-research comparison stacks into cards on phones, and a 1440 screen at 200% zoom has no sideways scroll. A mutation without the session token is refused (403).
* `shots.py 1440 1024 768 390` captures every screen at the four viewports (intro, setup, Opportunities table and drawer, Markets with the evidence and the enhanced chart, Research list, game Overview / Markets / Stats / player / matchup / Lineups / History, Performance, Journal, log form, Settings) and prints every console or page error.
* `interaction_qa.py` checks: under reduced motion the intro is a still splash that is gone within 1.7 s, and a deep link lands with its league filter kept; the setup dialog and the drawer trap focus, the page behind is inert, Escape closes and focus returns to the row; tabs open by keyboard; names with apostrophes and angle brackets are stored and displayed as text; switching players while a request is pending shows the last selected player; a failing stats provider produces a panel error while the header stays; no JavaScript errors.

Results for this release: 18 of 18 interaction checks pass; the only console messages are the blocked crest downloads in the sandbox (the interface falls back to monograms, which is the intended offline behaviour).

### The design brief (0.5.0)

* `interaction_qa.py` adds 21 checks on a 1440 screen: the quick drawer offers Expand; the Lens shows the list left and the analysis right with the three questions; the price ruler carries the quote, the no-vig price and the break-even; the venue ladder is priced through the engine and a click explains the calculation; the evidence has supports, challenges and unknown; selecting another row updates the panel in place with the list's scroll position and the filters kept; the timeline enters a labelled historical mode with a readout that names the recorded eligibility, and Return to Latest clears it; the dock takes two pins and opens an aligned comparison, then clears; the Lens collapses back to the drawer; Ctrl+K opens the command menu and navigates; the Journal keeps its context bar; the Scan button reports the processing state and the since-your-last-scan summary appears; glow Off applies.
* `shots.py` adds the Lens, the Lens timeline, the comparison, the command menu, the phone filter sheet and the Journal bet context at every viewport it runs.
* `iridium/tests/test_lens.py`: the ladder reproduces the board's EV and edge for the best venue, lists same-contract quotes first and raises for an unknown selection; history is scoped to the environment and lists journal entries linked to decisions; a journal entry's context carries its decision (without the raw payload) and a closing-line status.

### The new-user, improvement and type rounds (0.11.0)

* `python -m pytest -q`: 252 tests pass on `overnight-fixes` after the `preclose-capture` merge (231 pass, 1 skipped on `2cc1e9e`).
* `docs/qa/interaction_qa.py`: 100 of 100. `newuser/check.mjs`: 90 of 90. `improve/check.mjs`: 118 of 118.

### Investors and the invite-only beta (0.10.0)

* `python -m pytest -q`: 125 tests pass; `iridium/tests/test_round10.py` holds the 23 regression tests named in `docs/CHANGES.md` (exposure scopes, calibration unit and frozen holdout, decided-basis probability and push payoff, settlement gate, chronological replay, quote at size, Kalshi books, Bet CLV qualification, backup before migration, interrupted migration, CLI backup, credit estimate and reserve, retained observations, unresolved states, diagnostics redaction, external packet, watches, snapshot, freeze and backup routes, presentation seed and reset, overview page).
* `docs/qa/interaction_qa.py`: 95 checks pass. Changed: the first reveal context runs without a system reduced-motion flag; two new checks assert that the system flag alone shows the still composition (Motion: System) and that Motion: Full overrides it; the research deep link uses `league=nba`.
* `docs/qa/shots.py` takes 1920, 1440, 1024, 768, 390, 360 and `zoom200` (a 1440 window at 200 % zoom) and honours `IRIDIUM_QA_BASE` / `IRIDIUM_QA_OUT`, so the pristine 0.9.0 tree can be shot on another port for the before / after composites in `docs/qa/before-after/round10/`.
* Round-10 feature smoke (43 checks) and timings: Home 0.14 s to a usable workspace with the intro off, Lens render 49 ms, filter 16–18 ms. Recordings: `docs/qa/round10/intro.webm`, `intro-reduced-motion.webm`, `lens-walkthrough.webm`.

### The connected workspace (0.9.0)

* `interaction_qa.py` now has 94 checks. The quick drawer is gone, so its focus-trap and inert checks were replaced by panel checks: Enter on a row opens the detail panel beside the list with no dialog, the row stays marked and keeps focus, ArrowDown moves to the next row and Enter updates the panel in place, ArrowRight moves across the panel's sections, Escape closes the panel and returns focus to the row. The connected-workspace checks follow one selection from the board to Research (On The Board marks it), to Markets through the top-bar chip (the row is selected), back to the board through Open On Board (same row, panel open), and out through History's Open In Markets; the chip clears. On 360 px the sheet carries price, no-vig, net EV, stake, exposure, verification and the price basis line, the same four sections, and Record Bet opens the form. The record form states that nothing is sent to a sportsbook and saves with Save To Journal.
* `shots.py 1440 390` captures the panel and each of its sections (`*_opportunity_panel`, `*_panel_evidence`, `*_panel_risk`, `*_panel_history`, `*_panel_timeline`, `*_panel_venue`) with no console errors. Before and after composites for this round are in `docs/qa/before-after/round9/`.

### A working tool (0.8.0)

* `interaction_qa.py` (82 checks) adds eight intro checks measured in real time: the reveal is running at 1.0 s with the bar mid-trace, the app inert and Skip focused; the operating system's reduced-motion flag alone does not stop it; the composition holds complete at 3.0 s; it has dissolved and the app is live by 4.4 s; a reload does not replay it; Replay restarts it in sync; Escape skips it; Motion set to Reduced shows the still version and leaves within 2.7 s; Play On Launch off shows nothing. Existing checks were updated for the new labels (Suggested Stake, Expected Return, the Home strip).
* A separate real-time harness exercised fresh launch, replay, Skip, a 1.5 s slow startup, a background tab at start (waits, then plays from the beginning) and mid-play (pauses and resumes), reduced motion and Play On Launch off, probing the bar's dash offset, the wordmark's opacity, the overlay's opacity and the app's inert state every 300 ms. A 4.6 s video capture of the reveal was converted to Iridium-reveal.gif.
* Screens were captured at 1440 and 390 on the demo database and, for the empty states, on a fresh database (no scan, no bets, the first-run dialog).
* The Home grid was measured at 1440, 1280, 1024, 768 and 390: at 1440 the header, the first card and the first panel share their left edge (128 px), This Month's right edge equals the second card's (758 px), Up Next's left edge equals the third card's (782 px), and the two panels of each row share their top and bottom; no width scrolls sideways.

### Home and the detail pass (0.7.0)

* `interaction_qa.py` adds 11 checks: Home is the first screen and shows P&L, the monthly goal, the risk budget and data status; Record Bet opens the form in the current environment; a board row opens that selection on Opportunities and the `open` parameter is consumed from the address; a recent bet opens its context drawer in place; the name saved in Settings heads the page with its initials; the phone has no sideways scroll on Home; the bottom navigation is five items with Record in the centre and the central button opens the form; Journal and More > Performance reach their destinations. `shots.py` captures Home at every viewport. The icon rail was checked at 700, 960 and 1400 px window heights: the tabs run from the avatar level to near the foot on a laptop window, close up on the short one and keep a capped spread on the tall one. Two intro checks were added: with Motion set to Reduced in the app the still splash shows and clears within 1.7 s; with only the operating system asking for reduced motion the reveal still traces the bar at 0.6 s and dissolves after its full length.

### The workspace brief (0.6.0)

* `interaction_qa.py` adds 14 checks: adaptive precision (+0.04%, $0.40, +0.004 pp) and age wording; selectable text; no "just now ago"; the record form's stake equals the approved stake while the suggestion is kept apart, and it is titled Record Bet with Save Bet; saving a bet updates the Journal immediately and Performance > Your Bets on its next render; the table count equals the CSV export for the same cohort; the context bar shows settled and pending; Performance tiles name sample, date range and basis; the phone's bottom navigation reaches Research and More > Performance; a scan re-renders the status.
* `iridium/tests/test_workspace.py`: a hand-recorded bet keeps the environment it was recorded in (and defaults to live only when none is given); the journal summary, the signal ledger and the paper report carry first and last dates.

## 4. The launcher

On Windows, after `install.py`:

```
Iridium.exe -c "import sqlite3, ssl, iridium; print('ok')"
```

prints nothing (pythonw has no console) but exits 0; `data\launcher.log` records every launch, the port used, when the browser was opened and why the process stopped. The same mechanism (a `._pth` next to a copied interpreter plus a `.pth` hook) was exercised on Linux with a copied `python3` binary: start, serve, Quit via `/api/shutdown`, and the idle stop all behaved as documented.

## 5. What is not validated, on purpose

* **No forward validation result is claimed.** The experimental models have not been compared against the market on real, chronological observations, because that requires time and live data. Until then the model is shown for research and never used for stakes (`unvalidated_model`).
* **No profitability claim.** The hit-rate tracker and beat-the-close rates are the instruments for measuring that later; on demo data they describe a synthetic world and say so.

## The October 2026 brief: acceptance checks

| # | Check | Where it is verified |
|---|---|---|
| 1 | Stale or unverifiable offer, expired reference, suspension or kickoff cannot stay actionable with a stake | `test_pricing_integrity.py` (stale, no clock, stale reference, suspended, kickoff, read-time projection) |
| 2 | A cached value never gets a fabricated clock; verified availability is recorded separately | `test_pricing_integrity.py::test_cached_list_price_is_indicative_and_keeps_the_list_clock`, `test_store_round_trips_verification...` |
| 3 | Two dates or a doubleheader bind to separate contracts or stay unbound | `test_pricing_integrity.py::test_two_dates_or_a_doubleheader_do_not_bind` |
| 4 | NO Team A equals Team B only when every settlement state agrees | `test_pricing_integrity.py::test_no_share_equals_opponent_only_without_a_tie_state` |
| 5 | Economics use available asks and the intended quantity; insufficient depth is explicit | `test_pricing_integrity.py::test_fill_walks_the_book_and_reports_insufficient_depth` |
| 6 | Fee rounding at one and many contracts; no silent zero fee | `test_pricing_integrity.py::test_fee_rounds_once_per_order_and_unknown_fee_is_not_zero` |
| 7 | A $1 all-in cost yields a negative return | `test_pricing_integrity.py::test_all_in_cost_of_a_dollar_is_negative_not_repaired` |
| 8 | (0.50, 0.40, 0.10) gives 55.56% decided-win and +10% even-money EV | `test_risk_evidence.py::test_triple_gives_decided_probability_and_full_cash_flow_ev` |
| 9 | Different signed lines never share evidence or a dedup key | `test_risk_evidence.py::test_lines_never_share_evidence_or_dedup_key` |
| 10 | Open positions plus planned stakes respect the limits with conservative correlation | `test_risk_evidence.py::test_portfolio_limits_respect_open_positions_and_shared_event_cap` |
| 11 | Replay leaves live grades unchanged; future observations cannot change an earlier decision | `test_risk_evidence.py::test_replay_is_isolated_and_reliability_is_as_of` |
| 12 | Repeated scans create no extra fills | `test_risk_evidence.py::test_repeated_scans_create_one_paper_order_per_selection` |
| 13 | Journal summaries, charts, tables, accuracy and CSV share one cohort and an explicit date basis | `test_record_workflow.py::test_journal_views_share_one_cohort_and_basis` |
| 14 | Saving a bet updates dependent views at once; every financial correction is auditable | `test_record_workflow.py::test_stake_is_what_the_user_entered_and_corrections_are_audited`; the page invalidates its journal and performance caches after every save (interaction QA) |
| 15 | Game Research, Open in Markets and mobile More links navigate normally and support modified clicks | `interaction_qa.py` (navigation checks); plain anchors, no `preventDefault` on modified clicks |
| 16 | Provider failures stay visible beside retained data; new research data never mixes with an older cached body | `test_record_workflow.py::test_fetch_failures_are_not_reported_as_no_games`; research caches are keyed by scan id; the degraded banner shows the last failure next to retained data |
| 17 | Core review and logging work with a keyboard, at 360 px and at 200% zoom; contract, venue, price, net EV and freshness are in one panel | `interaction_qa.py` (keyboard, 360 px, 200% zoom, decision summary) |
| 18 | Web Vitals targets (LCP ≤ 2.5 s, INP ≤ 200 ms, CLS ≤ 0.1) | Targets, not measurements: the app is a local single page with no field data. Nothing here claims them met. |
