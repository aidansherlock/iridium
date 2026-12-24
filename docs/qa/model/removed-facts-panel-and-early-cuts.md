# Facts removed from view by the earlier commits, and where each one lives now

This covers the earlier commits on `desk/model-not-explain-1223` only (the later screen commits are in `removed-facts.md`). Every "where it lives now" was read from the files at HEAD on 24 December 2026, not from the commit that moved it. "(touch: no tooltip)" marks a fact whose only home is a `title` attribute, which a phone cannot open. A fact that was only reworded with nothing lost is left out.

## Markets: Score Parts block (5ef95cf)

| Screen | The fact as it read before | Where it lives now | Commit |
|---|---|---|---|
| Markets, open row | "Score parts (They overlap)" | no home found. No screen says the parts overlap. | 5ef95cf |
| Markets, open row | Nine bars with a figure each: "Magnitude 18 / 25", "Velocity / 15", "Consistency / 10", "Consensus lean / 15", "Value available / 15", "Key number / 10", "Timing / 10", "Cross market / 10", "Reference divergence / 8" | no home found on any screen. The total stays: the Score column, and "Score N / 100" inside the row's closed "Path" disclosure. The parts are still computed (`iridium/signals/pinnacle.py`, `evidence.components`) and sent to the browser, but nothing draws them. | 5ef95cf |

## Settings: helper texts (c4bdd22)

"Help" below means the closed "Help" disclosure at the foot of Settings (`pages/settings.js`).

| Screen | The fact as it read before | Where it lives now | Commit |
|---|---|---|---|
| Settings, Odds API key | "Saved only in the .env file on this computer. Sent only to the Odds API, to check it." | Help, the "Your API key" sentence. Also still under the key field in the first-run setup dialog (`newuser/apikey.js`). | c4bdd22 |
| Settings, Odds API key | "A key is saved." | removed: a repeat. The chip "Licensed feed configured" in the same card's heading says it. | c4bdd22 |
| Settings, AI Explanations | "Evidence packet sent to api.anthropic.com · never your stake or bankroll" | The row keeps "Sent to api.anthropic.com". "Evidence packet" and "never your stake or bankroll" are in Help, the "AI explanations" sentence. | c4bdd22 |
| Settings, Secondary leagues | "Thinner markets. Each league you add costs credits on every scan." | The row (now "More leagues") keeps "Each league costs credits". "Thinner markets" and "on every scan" are in Help, the "Secondary leagues" sentence. | c4bdd22 |
| Settings, Backup | "Also before each schema upgrade" | Help: "a backup is also taken before each schema upgrade". | c4bdd22 |
| Settings, Diagnostics | "No bankroll, Stakes or profit" | Help, the "Diagnostics" sentence. Also the first line of the dialog the View button opens. The row keeps "Credentials redacted". | c4bdd22 |
| Settings, Feedback | "Nothing is sent automatically" | Help, the "Feedback" sentence. | c4bdd22 |
| Settings, Feedback | "post them in the beta Discord" | (touch: no tooltip) `title` of the Send button: "Copies diagnostics for Discord". Help says only "copies the diagnostics" and does not name Discord. | c4bdd22 |
| Settings, Feedback | "No contact address configured (CONTACT_EMAIL)" | The Send button's `title` says "No contact address set". The setting's name, CONTACT_EMAIL: no home found. | c4bdd22 |
| Settings, UI Preferences | "density, columns, Lens size, pins, saved views" | Help, the "Resetting UI preferences" sentence. | c4bdd22 |
| Settings, Health check | "Files, data folder, database, your key and the stats source" | Help, last sentence. | c4bdd22 |
| Settings, Venues | "Saving re-reads the board from the last scan." | Only after saving: the toast "Saved. The board is re-read for your venues and limits; no credits used." Nothing says it before the save. | c4bdd22 |
| Settings, Kalshi order book logger | "Places nothing" | The row keeps "Public data, paper only". The nearest statement is Help: "Iridium never places bets". | c4bdd22 |
| Settings, Player props | "per game: NBA 3 · NFL 2" (credits per game, by league) | (touch: no tooltip) `title` of the small text beside Player props (`features/props.js`). | c4bdd22 |
| Settings, Player props | "last call estimated 6, actual 6 (time)" | Data health card, "Credits" row: "estimated X, actual Y over the last N calls". The time of the last call is only in the same `title` as the row above. | c4bdd22 |

## Desk table: one bold line and one sub-line (aa97776)

| Screen | The fact as it read before | Where it lives now | Commit |
|---|---|---|---|
| Desk table, Contract cell | The league in the sub-line: "· NBA ·" | On the table: `title` of the Contract cell only. Once the row is opened: the first line of the contract panel's head ("NBA · time"). | aa97776 |
| Desk table, Contract cell | The scope in the sub-line: "· Full game, Tie pushes" | On the table: `title` of the Contract cell only. In the panel: Details (closed) > Prices > Price details > "Contract" row. | aa97776 |
| Desk table, simple view, Price cell | The venue's full name: "DraftKings · 45 min" | The cell shows the code ("DK · 45m"). Full name: `title` of that sub-line, and the Verdict block of the contract panel when the row is opened. | aa97776 |
| Desk table, full view, Stake cell | The stake as a share of bankroll when a cap binds: "0.5u · 1.20% · total cap" | The cell now shows the cap and drops the percent. Percent: contract panel > Details > Risk > "Suggested stake" row. With no cap binding the cell still shows it. | aa97776 |

## Navigation rail (a356c3b)

No text was removed. The commit changes sizes and spacing only. No rows.

## Line movement chart: the small chart in an open Markets row (3fa178b)

| Screen | The fact as it read before | Where it lives now | Commit |
|---|---|---|---|
| Markets, open row, chart legend | "12 observations · start time to end time" | The count as a number: no home found. The chart's "Table" button lists every observation with its time, and the time axis shows the span. | 3fa178b |
| Markets, open row, chart legend | "up = shorter price" | no home found. The axis is now labelled in the unit the reader picks (American, Decimal, %). | 3fa178b |
| Markets, open row, chart | "First observed" label on the first point | The mark "first" on the new chart. | 3fa178b |
| Markets, open row, chart hover box | "Pinnacle −110" (Pinnacle's own price at each observation) | no home found. The new chart draws Pinnacle's no-vig probability only. Pinnacle's current price is in Research > game > Markets table, "Pinnacle" column. | 3fa178b |
| Markets, open row, chart hover box | "Implied 52.4%" (what Pinnacle's price implied, margin included) | no home found. | 3fa178b |
| Markets, open row, chart hover box | "Fair 51.0%" | The crosshair readout above the chart ("Pinnacle" value) and the "Table" button's Pinnacle column. | 3fa178b |
| Markets, open row, chart hover box | "Soft 50.2%" (soft-book consensus at each observation) | Over time: no home found. Current value: Research > game > Markets table, "Soft average" column. | 3fa178b |
| Markets, open row, chart | Violet "Line changed" markers | Not on the chart, which draws one line only. Markets row > closed "Path" disclosure > "Line" fact ("−3 to −3.5"). | 3fa178b |
| Markets, open row | "Enhance chart" button | removed: not a fact. The window it opened is the next table. | 3fa178b |

## The "Enhance chart" window and Research > game > Markets "Price history" (file deleted in 8e4fc11, button and callers removed in 3fa178b)

The old chart (`pricepath.js`, on ECharts) had two plots. The new one (`linechart.js`) has one.

| Screen | The fact as it read before | Where it lives now | Commit |
|---|---|---|---|
| Enhance chart window | Head: league, market, start time, teams, side | removed: a repeat of the row or game page it was opened from. | 3fa178b |
| Enhance chart, Research Price history | "Sportsbook" chooser: any book that had quoted the selection | Contract panel only: the four-row venue ladder switches the chart's venue. On Markets and Research the chart draws one venue (the best soft book, or the best price for the side): no home found for choosing another. | 8e4fc11, 3fa178b |
| Enhance chart, Research Price history | "Exact line" selector and "Each line is a different bet with its own history." | no home found. The chart draws the row's line, or the default line in Research. | 8e4fc11, 3fa178b |
| Enhance chart, Research Price history | Series "Iridium model · Win probability" (the forecast over time) | Over time: no home found. Current model estimate: contract panel > Details > Evidence > "Model". | 8e4fc11, 3fa178b |
| Enhance chart, Research Price history | "Forecast 12 min old at the cursor · issued (time) · version · basis" | no home found. | 8e4fc11, 3fa178b |
| Enhance chart, Research Price history | Lower plot "Estimated EV per $100 Staked" over time, and "EV Per $100" in the hover box | Over time: no home found. Current net EV: contract panel, Verdict block. The crosshair gives the gap to the reference in percentage points, not EV. | 8e4fc11, 3fa178b |
| Enhance chart, Research Price history | Hover box "Odds", "Break-Even" for the book at a moment | Crosshair readout above the chart (the venue's value in the chosen unit) and the "Table" button. | 8e4fc11, 3fa178b |
| Enhance chart, Research Price history | Hover box "Edge" | Crosshair "gap ±x pp" and the Table's "Gap" column. | 8e4fc11, 3fa178b |
| Enhance chart, Research Price history | "View observations (N)" table | The "Table" button on the chart. Its columns are Observed, one per series, and Gap. | 8e4fc11, 3fa178b |
| Enhance chart, Research Price history | Table columns "Changed", "Quote age", "Forecast age", "Notes" (including "EV unavailable: reason") | no home found. | 8e4fc11, 3fa178b |
| Enhance chart, Research Price history | "EV basis. $100 × (forecast × payout − 1) at the (fee); (push rule)." | On the chart: no home found. For one contract, the fee and the tie rule are in the contract panel > Details > Prices > "Fee" and "Contract" rows. | 8e4fc11, 3fa178b |
| Enhance chart, Research Price history | "Model history. N forecasts recorded, the first available (time). Before that no forecast was recorded" | no home found. | 8e4fc11, 3fa178b |
| Enhance chart, Research Price history | Benchmark note: "Method: power de-vig of Pinnacle's own two-sided price at this line" | Contract panel: Details > Prices > "Reference" row ("power devig"), and the Probability spectrum block's "Devig methods" range. On the Markets and Research charts: no home found. | 8e4fc11, 3fa178b |
| Enhance chart, Research Price history | "No Pinnacle no-vig benchmark. Pinnacle did not quote both sides of this market at this line" | The chart leaves the Pinnacle line out. The contract panel says "No Pinnacle observation on this line yet." The reason (both sides not quoted): no home found. | 8e4fc11, 3fa178b |
| Enhance chart, Research Price history | Legend "stale quote": a ring on each stale observation | On the chart: no home found. Whether the quote is stale now is on the Desk row and in the contract panel's Verdict block. | 8e4fc11, 3fa178b |
| Enhance chart, Research Price history | Legend "Saved decision": a marker per saved decision | Not on the chart. Contract panel > Details > History > "Your record on this selection". | 8e4fc11, 3fa178b |
| Enhance chart, Research Price history | Legend "Journal entry": a marker per bet | The mark "entry" on the chart. The price and stake are in contract panel > Details > History. | 8e4fc11, 3fa178b |
| Enhance chart, Research Price history | Gap labels "Suspended" and "Not quoted" | The line stops; a suspension has the mark "off". The Table's cells read "suspended" or "no observation". | 8e4fc11, 3fa178b |
| Enhance chart, Research Price history | Gap label "Line −3.5" (the book was quoting a different line then) | no home found. The Table reads "no observation" there. | 8e4fc11, 3fa178b |
| Enhance chart, Research Price history | Shaded band "No captures · 2h" | The lines stop across the silence. The Table has a row "No observation for 2.0 h". | 8e4fc11, 3fa178b |
| Enhance chart, Research Price history | "Zoom in", "Zoom out", "Reset zoom", and "Drag to pan · Ctrl + scroll or pinch to zoom · arrow keys step through observations" | The time window buttons 1H, 6H, 24H, All. Drag, pinch and arrow keys no longer act on the chart, so the hint is removed with them. | 8e4fc11, 3fa178b |
| Enhance chart, Research Price history | "Worked example": "A labelled fixture with a constant 51% forecast, for checking the arithmetic." | no home found. Nearest: Settings > Help > "Learn" > Open lessons (EV after fees). | 8e4fc11, 3fa178b |
| Enhance chart, Research Price history | Data label on the chart: "Fixture", "Demo", "Replay", "Live" | The Table's caption says "(demo data)" for demo only. Otherwise the mode pill in the top bar. | 8e4fc11, 3fa178b |

Note, not a removed fact: on the new chart the dotted "Other side" line is drawn on its own scale, so the printed axis does not apply to it. That is said only in the `title` of the "Other side" legend entry.

## Contract panel: what was visible when it opened (d99057d)

Before, the panel opened on a head, a brief of labelled lines (five figures, then Signal, Supports, Against), a notice, and a "View calculation" disclosure. Now it opens on five blocks: Verdict, Probability spectrum, Line movement, Venues, Price sensitivity (and Execution where an order book was read). "Details" below is the one closed disclosure under the blocks, with its tabs Prices, Evidence, Risk, History.

| Screen | The fact as it read before | Where it lives now | Commit |
|---|---|---|---|
| Contract panel, head | "· Full game, Overtime counts" after the teams | `title` of the teams line, and Details > Prices > Price details > "Contract" row. | d99057d |
| Contract panel, head | Buttons "Copy order details", "Copy summary", "＋ Compare" | Behind Details, at its top. | d99057d |
| Contract panel, brief | Venue and price: "DraftKings −108" | Verdict block: price, venue name, quote age. | d99057d |
| Contract panel, brief | "available price" or "last observed" under the price | Details > Prices > Price details: the row is named "Quoted price" or "Last observed price". Also the Desk full table's Price cell ("· last observed"). | d99057d |
| Contract panel, brief | "· yours" beside the venue | Details > Prices > Price details > "Quote venue" row. Also the Desk full table's Venue cell. | d99057d |
| Contract panel, brief | "Estimated fair probability 54.2% · Pinnacle no-vig" | Probability spectrum block: "Pinnacle no-vig 54.2%". When the reference is not Pinnacle its name is in Details > Prices > "Reference" row; the spectrum's label is fixed text and says "Pinnacle no-vig" either way, which is worth a look. | d99057d |
| Contract panel, brief | "Cost after fees 52.3¢" | Probability spectrum block: "Offered 52.3%" (the same figure as a percent). In cents: Details > Prices > "Quoted price" row. | d99057d |
| Contract panel, brief | "no separate fee" (a sportsbook) | removed: it said nothing is charged. The Verdict block says "after fees". The Details "Fee" row now shows on exchange contracts only. | d99057d |
| Contract panel, brief | "includes $0.35 fee" (an exchange) | Details > Prices > Price details > "Fee" row. | d99057d |
| Contract panel, brief | "fee not confirmed" | Verdict block reads "EV unknown"; Price sensitivity block reads "Fee unknown, so no price steps."; Details > Prices > "Fee" row; Details > Evidence > "Still unknown". | d99057d |
| Contract panel, brief | "Difference +1.90 pp" | As a number: Details > Prices > "Net EV" row ("edge") and Details > Risk > "Now" row. The Probability spectrum block draws the gap without the number. | d99057d |
| Contract panel, brief | "net EV +3.6% of the stake" | Verdict block (the large figure, "after fees"). | d99057d |
| Contract panel, brief | "Suggested stake $25 · 0.5u · 1.20% of bankroll · total cap" | Not in the five blocks. Details > Risk > "Suggested stake" and "Exposure limit" rows. Also the Desk table's Stake cell. | d99057d |
| Contract panel, brief | "Signal: Price is 1.90 points below the benchmark after fees." | removed: a repeat of the Difference line above it. The Probability spectrum block shows the same gap. | d99057d |
| Contract panel, brief | "Supports": the two strongest signals, each with its first reason | Details > Evidence > "Supports the thesis" column (all of them, with source, period and sample). | d99057d |
| Contract panel, brief | "Quote verified 2 min ago." | Verdict block (the age after the venue name). Details > Prices > "Availability verified" row. | d99057d |
| Contract panel, brief | "No signal on this side. The price alone is not evidence." | Details > Evidence > "Supports the thesis" column, when it is empty. | d99057d |
| Contract panel, brief | "Against": signals favouring the other side | Details > Evidence > "Challenges the thesis" column. | d99057d |
| Contract panel, brief | "Model estimate 51% is below the no-vig 54%." | Details > Evidence > "Challenges the thesis" column. | d99057d |
| Contract panel, brief | "Quote is stale." | Verdict block and each Venues row: the word follows the age. The head's status chip. | d99057d |
| Contract panel, brief | "Order book not read. Size at this price is unknown." | Details > Evidence > "Still unknown"; Details > Prices > "Side and size" row ("size not read"). On the opening view the only sign is that no Execution block appears. | d99057d |
| Contract panel, brief | "Only 40 contracts are available at this price." | Details > Prices > "Side and size" row ("40 shares on the book · fills a of b"). The Execution block where the book was read. | d99057d |
| Contract panel, brief | "No counter-signal recorded." | Details > Evidence > "Challenges the thesis" column, when it is empty. | d99057d |
| Contract panel, brief | "Stake unavailable. (the reason in a sentence)" | The sentence: Details > Prices > "Status" row and Details > Risk, the constraint list. On the opening view only the head's status chip, which gives the state in a word or two. The Desk row's Stake cell gives a short reason. | d99057d |
| Contract panel, notice | "Research only, not a recommendation." | Left the panel in d99057d. Back in 1881d00, beside the buttons at the foot. | d99057d, 1881d00 |
| Contract panel, notice | "You place the order yourself. Iridium never places orders." | Left the panel in d99057d. Back in 1881d00, beside the buttons at the foot. | d99057d, 1881d00 |
| Contract panel, notice | "Synthetic demo data." | Did not come back to the panel. The mode pill in the top bar ("DEMO"). Details > Prices > "Status" row ("Demo data: research only, never a recommendation.") on a research-only row. The chart's Table caption ("demo data"). | d99057d |
| Contract panel, notice | "Status refresh failed." | Left the panel in d99057d. Back in 1881d00, beside the buttons. Also the banner at the top of the page. | d99057d, 1881d00 |
| Contract panel | "View calculation" stayed open or closed as the reader left it | removed: a remembered setting, not a fact. The disclosure is now "Details" and is closed every time a panel opens. | d99057d |
| Contract panel, History tab | "Pinnacle price path" chart with a marker per saved decision and journal entry | The Line movement block (third of the five), with the mark "entry" for a bet. Saved decisions are listed in Details > History only. | d99057d |
| Contract panel, Prices tab | For a sportsbook: "Side and size · Size not published by sportsbooks" and "Fee · None charged apart from the price (Sportsbook)" | removed: both said that something does not exist. The rows now show on exchange contracts only. | d99057d |
| Contract panel, Prices tab | "Depth at the ask" whenever any venue on the contract was an exchange | Shown only when the panel's own venue is an exchange. For a sportsbook row with an exchange alternative: pick the exchange in the Venues block and the Execution block appears if its book was read; otherwise no home found. | d99057d |

## Contract panel: what came back, and one more cut (1881d00)

Came back beside the buttons: "Research only, not a recommendation.", "You place the order yourself. Iridium never places orders." and "Status refresh failed." (the three rows marked 1881d00 above). "Synthetic demo data." did not.

| Screen | The fact as it read before | Where it lives now | Commit |
|---|---|---|---|
| Contract panel and Markets, chart | The suspension mark read "susp." | The mark reads "off". The word "suspended" is in the chart's Table. | 1881d00 |

## Record (b60fbc4)

Performance lost no text in this commit; it gained two charts. All rows are the Record page.

| Screen | The fact as it read before | Where it lives now | Commit |
|---|---|---|---|
| Record, "Graded" tile | The dates the record covers: "· 3 Nov to 20 Dec" | (touch: no tooltip) `title` of the tile's sub-line. Each call's own date is in the table's "Signal time" column. | b60fbc4 |
| Record, "Average CLV" tile | "Close minus the price paid, After fees" | (touch: no tooltip) `title` of the tile's sub-line. | b60fbc4 |
| Record, "Average CLV" tile | "2.33 Is the usual bar" (for the t figure) | (touch: no tooltip) same `title`. | b60fbc4 |
| Record, "Brier score" tile | "Lower is closer" | (touch: no tooltip) `title` of the tile's sub-line. | b60fbc4 |
| Record, "Brier score" tile | "7 wins against 6.40 The prices called for (n 12)" | (touch: no tooltip) same `title`. | b60fbc4 |
| Record, "Brier score" tile | "Pinnacle close on the same 12 games: 0.2301" | The tile keeps "close 0.2301, n 12". That it is Pinnacle's close on the same games: no home found. | b60fbc4 |
| Record table, heading | "Implied" under "Venue price" | (touch: no tooltip) `title` of the column heading. | b60fbc4 |
| Record table, heading | "At the call" under "Pinnacle no-vig" | (touch: no tooltip) `title` of the column heading. | b60fbc4 |
| Record table, heading | "No-Vig" under "Pinnacle close" | (touch: no tooltip) `title` of the column heading. | b60fbc4 |

## Intro (f825579)

| Screen | The fact as it read before | Where it lives now | Commit |
|---|---|---|---|
| Intro | Tagline: "Cross-venue sports price research against Pinnacle no-vig, after fees." | no home found in the desk app. Nearest: the landing page's first lines, in other words ("Check any sports price after fees", "Compare any venue with Pinnacle's no-vig price and see the math."). | f825579 |
| Intro | The word "IRIDIUM" under the mark | In the video itself (`static/video/intro.mp4`); the frame in `docs/qa/model/intro/intro-390.png` shows the mark and "Iridium". | f825579 |
| Intro | Button "Enter desk · Esc" | The button reads "Skip". Escape still skips, but nothing says so: no home found for the Esc hint. Enter and Space no longer skip. | f825579 |
| Intro | "The desk did not finish loading. Reload to try again." with a Reload button, shown on the intro when a script failed | The same sentence and button, now on the page itself as an alert (`loadguard.js`). | f825579 |

Notes, not removed facts: the line "Ready · N contracts across NBA and NFL · Press Enter" was already not shown before this commit (taken out on 2 December 2026); only its dead code went. The startup sound file was deleted; the video carries its own sound.

## Count

99 rows.

### No home found (whole fact, or the named part of it)

1. Markets: "Score parts (They overlap)".
2. Markets: the nine score-part bars and their figures.
3. Settings, Feedback: the setting's name, CONTACT_EMAIL.
4. Markets chart: the number of observations.
5. Markets chart: "up = shorter price".
6. Markets chart: Pinnacle's own price at each observation.
7. Markets chart: what Pinnacle's price implied at each observation.
8. Markets chart: soft-book consensus over time.
9. Old price chart: choosing another sportsbook on Markets and Research.
10. Old price chart: the exact line selector and "Each line is a different bet with its own history."
11. Old price chart: the model's win probability over time.
12. Old price chart: the forecast's age, issue time, version and basis.
13. Old price chart: EV per $100 over time.
14. Old price chart: table columns Changed, Quote age, Forecast age, Notes.
15. Old price chart: the "EV basis" note, on the chart.
16. Old price chart: the "Model history" note.
17. Old price chart: the devig method note, on the Markets and Research charts.
18. Old price chart: why there is no Pinnacle benchmark (both sides not quoted).
19. Old price chart: stale-quote rings on past observations.
20. Old price chart: the gap label for a book quoting a different line.
21. Old price chart: the worked example with a constant 51% forecast.
22. Contract panel: "Depth at the ask" for an exchange alternative whose book was not read.
23. Record, Brier tile: that the comparison figure is Pinnacle's close on the same games.
24. Intro: the tagline, in the desk app.
25. Intro: the hint that Escape skips.

Close to this list, for the owner to judge: "Saving re-reads the board from the last scan" is now said only after the save; "Places nothing" on the order book logger now rests on the general "Iridium never places bets" in Help; "Synthetic demo data." is no longer in the contract panel's opening view.

### Tooltip only (touch: no tooltip)

1. Settings, Feedback: that the diagnostics are for Discord.
2. Settings, Player props: credits per game by league.
3. Settings, Player props: the time of the last prop call.
4. Record, Graded tile: the dates the record covers.
5. Record, Average CLV tile: "Close minus the price paid, after fees".
6. Record, Average CLV tile: "2.33 is the usual bar".
7. Record, Brier tile: "Lower is closer".
8. Record, Brier tile: wins against the wins the prices called for.
9. Record table: "Implied" for Venue price.
10. Record table: "At the call" for Pinnacle no-vig.
11. Record table: "No-Vig" for Pinnacle close.

Tooltip only on the screen where it was, with a second home one tap away: the Desk table's league and scope (Contract cell `title`; then the open panel), the Desk simple view's full venue name (sub-line `title`; then the panel's Verdict block), and the panel head's "Full game, Overtime counts" (`title`; then Details > Prices > Contract).
