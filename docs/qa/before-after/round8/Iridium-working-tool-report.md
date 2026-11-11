# Iridium 0.8.0: a working tool

What changed, how it was verified, and what is still open. Before and after screenshots and a playback capture of the intro are in `Iridium-before-after.zip` (folder `round8`) and `Iridium-reveal.gif`.

## 1. The overexplaining is gone

Every page, dialog, tooltip and empty state was read against one test: does this line change a decision? What stayed: labels, values, controls and the context that affects a decision (the price's freshness, the fee that is unknown, the cap that binds, the sample size). What went: repeated definitions, reassurance ("that is an honest state", "absence of a counter-signal is not confirmation"), obvious instructions ("click a bet for its context", "click a venue to see", "click a bar or point"), commentary on the interface ("Light communicates interaction and selection", the row explaining that text is selectable), the glossary paragraph under the Opportunities table, the demo paragraph repeated on every page, the Lens section subtitles, the paragraphs under the Performance tables, the Journal chart hint, the Record Bet form's preamble, and every visible policy identifier, scan id, decision id and file path.

Methodology lives in expandable details now: How A Stake Is Sized (Settings), Probability And Sizing and How This Was Built (drawer and Lens), Method (Performance, Model), Providers And Setup and Help (Settings), How To Read It (player insights). Definitions remain on demand through the "?" buttons, which work by keyboard, click and touch.

Empty states state the condition and offer the action. **No Eligible Bets** lists the most common blocking reasons counted from the board itself, so when the risk budget is spent it says "exposure limit (25)" rather than claiming a price test failed, and offers View Watch List. No Scan Yet offers Scan Now, No Bets Recorded offers Record Bet, an empty league offers Leagues To Scan.

## 2. Settings are compact and scannable

Four cards of label and value rows, rendered from the saved settings:

Profile: Name, Bankroll, 1u (with its share of bankroll), Monthly Goal, My Books (All Books when none are chosen).
Sizing And Limits: Kelly Fraction (0.25×), Max Bet (3% Of Bankroll), Total Exposure Limit (15% Of Bankroll), Per Game, Per Team, Per Venue, each as a percentage of bankroll, with How A Stake Is Sized underneath on demand.
Data Connections: Odds Feed, Mode, Credits (a genuine zero shows as 0; otherwise Not Reported), Push Alerts, Leagues To Scan, with Providers And Setup collapsed.
Display: Definitions, Glow, Motion, Density, Intro (Play On Launch, Replay), Forget Preferences.

Applies Next Scan appears only when the saved bankroll or books differ from the ones the last scan used. The privacy line and the per-league credit cost estimate are gone. Buttons are small, cards are short, and nothing wraps on a phone.

## 3. The reveal, repaired and kept

The logo, the diagonal trace, the moving light, the dot formation, the cyan to violet treatment, the wordmark and the composition are unchanged. What changed is playback:

Once per fresh launch (a new tab or window), never on reloads, navigation, filtering, scans or re-renders. Play On Launch can be turned off in Display; Replay is in Display and the command menu.
The sequence starts only once the overlay is visible and painted (two animation frames, after the wordmark's font is ready). Every animated element is reset, and the CSS keyframes and the SVG light start on one clock, on the first play and on every replay.
Repaced to about 3.7 seconds: glow 0.0 to 0.4 s; the light traces the bar 0.4 to 1.5 s with a short trail; the light settles into the detached point and the highlight sweeps 1.5 to 2.25 s; IRIDIUM rises 1.9 to 2.65 s; the finished composition holds to 3.3 s; a 0.4 s dissolve into the application, which has been loading underneath.
Dismissal is driven by the end of the last keyframe (the glow). A 5.2 s timeout exists only as a recovery. A tab that is hidden at start waits and plays from the beginning when shown; a tab hidden mid-play pauses and resumes. The app is inert under the overlay, the first-run dialog waits for it, and Skip is focused so Enter, Space or Escape skips. Motion set to Reduced shows the finished composition with a gentle fade. Timers and listeners are cleaned up at every end, so replay is consistent and the overlay cannot stick.

The earlier symptom (a half-second still, no movement) was the operating system's animation switch being honoured; the reveal now follows only Iridium's own Motion setting.

## 4. Language and quantitative meaning

Suggested Stake replaces Approved Stake everywhere. The sizing text reads the configured Kelly fraction and max bet from the configuration (0.25× Kelly, 3% by default) rather than claiming "fastest growth without wild swings".
1u ($) replaces Unit Size ($ Per Bet). Stake Ratio (recorded stake divided by suggested stake) replaces Fill Ratio, and Under · Zero Stake replaces Partial · Zero Fills; nothing implies verified execution.
Bet CLV (pp) on recorded bets is distinct from Signal CLV (pp) on the reference. EV (%), Edge (pp) and CLV (pp) keep their units in their labels.
The scan's actual age replaces Data Is Current.
Consequential labels stay beside the data: Research Only, stale or indicative prices, unknown fees, small samples, missing references, the binding cap.

## 5. Unfinished-product signs

Shared context is shown once. The environment, scan time and mode live in the top bar; the Journal's range and basis live in its context bar, not in every tile; Performance tiles carry only the sample and range that scope them.
Home leads with what is usable now (the eligible or research-only count, how many are watching a price, and the most common block), P&L this month, open exposure with risk left, and scan age. The streak and the monthly goal are secondary: a streak note and a thin goal line inside This Month. The Journal's sixth tile is units, with the streak as a note.
Passive cards are still; hover is reserved for controls; text is selectable.

## 6. Verification

Unit tests: `python -m pytest -q`, 102 passed.
Interaction checks: `docs/qa/interaction_qa.py`, 82 passed, including eight intro checks measured in real time (running at 1.0 s with the app inert and Skip focused; the composition complete at 3.0 s; dissolved and the app live by 4.4 s; no replay on reload; Replay restarts in sync; Escape skips; the still version with Motion set to Reduced leaves within 2.7 s; Play On Launch off shows nothing).
A separate real-time harness probed the bar's dash offset, the wordmark's opacity, the overlay's opacity and the app's inert state every 300 ms through: a fresh launch (gone at about 3.9 s), a reload (no replay), Replay, Skip with Escape, a startup with every API call delayed 1.5 s (unaffected), a background tab at start (waits, then plays from the beginning), a tab hidden mid-play (paused, bar frozen, resumed), Motion set to Reduced (gentle fade, gone by 2.4 s) and Play On Launch off.
Playback capture: `Iridium-reveal.gif`, 4.6 s at 20 fps from a recorded run.
Screens: every screen at 1440 and 390 on the demo database; the empty states (no scan, no bets, the first-run dialog) on a fresh database, desktop and phone. Live and demo are told apart by the DEMO or LIVE pill in the top bar and the Research Only labels on demo data.

## 7. Unresolved

The Kelly fraction is read from the configuration (.env, KELLY_FRACTION) and shown in Settings; it is not editable from the interface, by design.
Quote freshness is still judged from the feed's own update times; where a feed gives no update time the price is marked "no update time" and never carries a stake. Independent verification of a venue's availability remains limited to venues whose order book is read.
The demo data in the screenshots is synthetic, so the P&L, win rates and CLV figures shown are placeholders, not results.
