# Round 11: supporting-text cleanup (0.10.0, 2026-11-04)

Scope: the small explanatory text under headings, metrics and controls across Home, Opportunities, Markets, Research, Performance, Journal, Settings, the Lens and the dialogs. Each line was judged by meaning: kept when it identifies the bet, qualifies a number, changes a decision, states a constraint or prevents a mistake; shortened to label + value where the sentence only carried a value; moved into the "?" help when it was a definition, formula, methodology or instruction; deleted when it repeated the heading, explained the obvious, reassured, or described the interface. Nothing was hidden with CSS; every removal is a template change.

## Removed

- Performance: "Peak To Trough" under Max Drawdown (now in the Max Drawdown definition). Same under the Journal scope and on the Journal page.
- Performance: the "Cumulative rows overlap…" / "Each band counts…" note under Rating Bands and Cumulative Thresholds (now the Rating Bands / Cumulative Thresholds definitions). Same note on the Markets hit-rate card and the Journal accuracy card.
- Performance: the Paper Orders explanation under the heading; the Bet CLV definition card on the execution scope; the sentence under Stress Scenarios; the "Vs Soft Books" sub-line on Markets.
- Markets: "Move observed; value no longer available" (the cell now reads "None Left"); the duplicated empty state on the hit-rate card (one "None Yet").
- Research: the Supporting Stats paragraph above the table; the FIP formula line; the L10 footnote under Players; the lineups disclaimer sentence.
- Settings: "Stops the local server" under Quit (the confirmation dialog still says it); the "estimate" qualifier on credit estimates; the reassurance sentences under Backup, Diagnostics, Feedback and the demo dataset; the "System: reduced" motion note unless the system actually reports reduced motion.
- Lens: the small note under the Actual Exposure constraint row; the Share Snapshot description sentence; the definitions modal footer "Definitions can be turned off in Settings".
- Home: the repeated "N watching price" count in the board sub-heading (the strip already shows it).

## Shortened to label + value

- Research Player Props: "34 Lines · Updated 9:30 PM · source", or "Props Not Loaded".
- Research Head-To-Head footer: "Effective Sample 5.4 Of 12 · Freshness Stale" (the decay method moved to help).
- Research lineups caption: "Starter: name | No Starter Listed · From Game Logs · Not A Confirmed Lineup"; Players heading "Players · N · L10 Averages"; zone cards "Batting Average By Zone · Statcast · N Pitches · Catcher's View".
- Performance: Signal CLV tile "N Qualified Closes"; Observations tile "N Games"; the model sample row "Holdout · method · note" with the full sample definition under a disclosure; "Not Qualified · N Bets · no Pinnacle close inside N min of the start".
- Lens: No-Vig "Pinnacle" (was "Pinnacle, margin removed"); exposure "left under total cap"; basis line "feed · Pinnacle reference, power devig · as of time · demo data"; evidence group notes cut to the reason ("one line of evidence", "never sizes a stake", "rest, travel, schedule"); "No Constraint Binding · Fresh Price"; "Different Line Or Settlement Rule · Not Comparable".
- Lens watch: "Target Price (American)" with "Fires Once · Expires At Kickoff · Alerts On | Alerts Off In Settings" (warning kept in amber). Snapshot: "Share Snapshot · As Of This Scan · Labelled Demo|Live" with "Include: Stake / Bankroll / Name" checkboxes (all off by default).
- Markets Enhance chart captions: "Pinnacle, this side · up = shorter price · dotted = other side"; "Pinnacle no-vig · dotted = soft-book consensus"; "Line over time · steps at each observation".
- Settings: Automation "Manual"; AI Explanations "Evidence packet sent to api.anthropic.com · never your stake or bankroll" / "Nothing leaves this machine"; Backup "To data/backups · also before each schema upgrade"; Diagnostics "Credentials redacted · no bankroll, stakes or profit"; Feedback "Opens your mail app · nothing is sent automatically" / "No contact address configured (CONTACT_EMAIL)"; Demo Dataset "Seeded when · synthetic"; credit estimate "… · blocked by the reserve" in amber when it applies.
- Journal edit dialog: "Logged in the audit trail with the old and new value."; Record Bet dialog: "A bet you placed yourself. Nothing is sent to a sportsbook."
- Home strip: "mostly no value at this price" (was "most common block: …").

## Moved into "?" help (keyboard, click and touch; shown when Definitions is on)

New definitions: Cumulative thresholds, Rating bands, Observations, Paper orders, Price drift, Stake ratio, Stress scenarios, Share snapshot, FIP, Line source, Zones, Divergence (column), Watch this contract, Evidence groups. Extended definitions: Max Drawdown (peak to trough), Actual Exposure (pending journal bets plus board stakes, paper kept apart, before / after), Head-To-Head (age decay, prior-season penalty, effective sample, freshness), Bet CLV (the close window in minutes from the quote policy, separate from Signal CLV). The automatic-rescan instruction moved into the Providers And Setup disclosure in Settings.

## Retained beside the affected information

Selection and line, market and period, venue, price, quote age and verification state (Fresh / Stale / Expired / Indicative / Unverified), settlement rules ("full game, overtime counts", tie rule), Net EV with edge and fees, suggested stake in dollars, units and percent of bankroll, available size or "limit not published", binding limits ("no cap binding · $162 budget left"), sample sizes and effective samples, uncertainty ranges on win rates, date scope on every performance and journal summary, settled and pending counts, missing-data states ("Props Not Loaded", "No Starter Listed", "score unavailable"), and the actual / paper / demo distinctions on every money figure. Shared context (environment, date scope, "rating as at placement") is shown once per card.

## Colour, size and spacing

- New token `--text-context: #A8C7E8` (ice blue) for every retained supporting line, mirrored as `C.context` for SVG captions. Labels stay `--t3`, values `--t1`, economic and status colours unchanged, cyan reserved for links, selection and actions.
- `.muted` now resolves to the context colour; the selected-row override that lightened it is gone (the context colour passes on the selected surface). Sizes: `.small` 13px / 1.5, `.xs` 12px / 1.45, tile and strip subs 12.5–13px, table subs 12.5px, legends 12px. Every former `xs` note that carries meaning was promoted to `small`.
- Reserved caption space removed (tile sub min-height, snapshot box padding); card grids unchanged.
- Contrast: `docs/qa/round11/contrast.md` (11.1:1 on canvas, 8.1:1 on the selected row, 5.4:1 or better on every 16% tinted chip).

## Verification

- Desktop 1440, phone 390 and 200% zoom sweeps (`docs/qa/shots.py`) with no console errors; empty database, 3-hour-stale quotes (every price "Expired", constraints "Offer Expired / Reference Expired") and the demo dataset checked by page walk.
- `python -m pytest -q`: 125 passed. `docs/qa/interaction_qa.py`: see `docs/qa/round11/verification.md`.
- Before / after composites: `docs/qa/before-after/round11/`.
