# Change report: Iridium 0.11 (the type round, the improvement round, the new-user round), 0.10 (the investor and invite-only beta brief), 0.9 (the connected workspace), 0.8 (a working tool: less copy, compact Settings, the reveal repaired), 0.7 (Home and the interface detail pass), 0.6 (the workspace brief), 0.5 (the design brief), 0.4 (the October 2026 brief) and 0.3

This release works through the audit brief (`Iridium_Quant_Product_Audit_AI_Brief.md`) in its own order, engineering corrections first, then measured models, then the interface, and then the user's own interface list. Each stage below says what changed, why, what verifies it, and what is still limited. Test names refer to `iridium/tests/` in the source repository (the release zip does not include the tests); run `python -m pytest -q` from a source checkout (125 tests passed on 0.10.0; the current count is in the line below).

* **Tests at release (`overnight-fixes`):** 256 pass.

---

## Session Guard (15 December 2026, branch `feat/edge-guard-1215`)

Edge Guard, phase 3. Your own rules, read against the day so far, while it is happening. It advises. It never places, changes or cancels anything, and every rule can be gone past with a typed reason.

| Change | What it does | Where |
|---|---|---|
| The day | Bets, money risked, result, deposits, time since the last result and your usual stake, from the journal and any imported trades. A bet in both is counted once. Days run 6 AM to 6 AM Eastern. | `engine/guard.py` |
| Nine rules | Three bets a day; an hour's pause after a win over 5% of bankroll; stop at 5% down; a stake over twice your 30-day median asks why; none after the start; 6 AM to midnight; parlays off; crypto markets under an hour off; a second deposit closes the day. Each is editable. | `engine/guard.py`, `pages/guard.js` |
| A closed day | The board, the ticket, the parlay check and the phone alert suggest no stake, and say which rule and why. | `server.py`, `engine/ticket.py`, `engine/scan.py` |
| Going past a rule | Record Bet names the rule and asks why. The bet is kept once a reason is typed, or Do Not Place It notes that you walked away. Loosening a rule also takes a reason. | `server.py`, `logform.js` |
| The log | What you did with each ticket (took, posted, skipped, stopped) and each changed rule, in a sealed `guard_log` table (schema 9). | `data/store.py` |
| This Week | What the stopped and skipped tickets would have returned, what the overrides did return, the week's tickets against Pinnacle's close, and the costliest pattern. It can go to your phone, with counts only. | `engine/guard.py` |
| One set of rules | The Report Card's what-if table now asks the same rules the live day does. Its figures did not change. | `engine/reportcard.py` |

**What is not true yet.** No ticket has been blocked, skipped or overridden on live data, so the rules have no forward record. The history under the rules is hindsight: it assumes every other bet would have been the same. The 50 settled live bets that the After The Start switch needs is a stated number, not a fitted one. A ticket nobody acted on counts as skipped once its game starts. The costliest pattern is read by the default rules, whatever yours are set to. The two bankroll rules cannot be read without a bankroll, and they say so. Only Kalshi exports a cash record, so over a history those two rules leave Polymarket US bets out.

---

## The Bet Ticket (15 December 2026, branch `feat/edge-guard-1215`)

Edge Guard, phase 2. Price Details opens on a ticket: is this contract still worth taking, up to what price, and for how much.

| Change | What it does | Where |
|---|---|---|
| Ticket | The fill for your size walked through the stored order book, the fee, the edge after both, and the break-even price. It says "not eligible" and why when the reference is stale, the book is thin or unread, the fee is unknown or the game has started. | `engine/ticket.py`, `features/ticket.js` |
| Resting price | The highest whole-cent bid that is still positive, and the fee it saves. For Kalshi it also gives the bid for a series that charges makers. | `engine/ticket.py` |
| Score | Six checks, counted, with no weights. An unknown is not a pass. "Unproven" until its band has 200 graded tickets. | `engine/ticket.py` |
| Stake | Quarter Kelly on the edge after costs, shrunk by the doubt in the reference, under your max bet and exposure limits. The bankroll is read at 6 AM Eastern, so a win today cannot raise the next stake today. | `engine/ticket.py`, `journal.py` |
| Saved tickets | The first ticket of every contract a scan finds worth taking, in a sealed `tickets` table (schema 8). | `data/store.py`, `engine/scan.py` |
| Ticket Score Bands | Tickets, the share that beat Pinnacle's close after the fee, and the average with its range, by band. Posted bids sit beside prices taken. | `pages/performance.js` |
| Parlay Check | The legs multiplied beside the quote. No stake when legs share a game. | `engine/ticket.py` |
| Max bet above 5% | Takes the word RAISE, and each raise is logged. | `server.py`, `newuser/sizing.js` |

**One stake on screen.** The board, the panel and the phone alert show the ticket's stake. Saved decisions and paper orders keep the stake their own policy gave, so the record before and after this change is comparable.

**What is not true yet.** No ticket has been graded. The age allowance (half a point at the reference's age limit) and the six score limits are stated choices, not fitted ones. The doubt is small near an even price, because the power and Shin methods agree there. A bid counts as reached only when a later scan recorded an ask at or below it, so sparse scans miss some fills. Polymarket parlay ids do not name their legs, so those are chosen by hand.

---

## The Report Card (15 December 2026, branch `feat/edge-guard-1215`)

Edge Guard, phase 1. Drop in a Kalshi or Polymarket US export and the Autopsy page opens on a Report Card of the whole history.

| Change | What it does | Where |
|---|---|---|
| One trade table | Both venues' exports read into `trade_fills`, `trade_cash` and `trade_markets` (schema 7). Safe to import again. | `engine/tradehistory.py`, `data/store.py` |
| Results and closes | How each market settled, when the game began, and the venue's last price at least one minute before. Personal mode only. | `data/kalshi.py`, `data/polymarket_us.py` |
| Grades | Price against the venue's close and against Pinnacle's, before and after the fee; profit by nine groupings. Each with its count and range. | `engine/reportcard.py` |
| Three tests | Luck or edge (2,000 replays at the price paid), one rule on (hindsight), and how many bets until we know. | `engine/reportcard.py` |
| What cost you most | The five dearest of eleven patterns, with the evidence and a rule for each. They overlap. | `engine/reportcard.py` |
| Cash check | What the Kalshi balance should be from deposits, withdrawals, fees and trades, beside the balance you type. It is not stored. | `pages/reportcard.js` |
| Real Kalshi layout | The Recent Activity CSV is read as Kalshi writes it. Before, its Order rows were counted as trades and its times were lost. | `engine/autopsy.py` |
| Polymarket US fee | Priced as a prediction market with its published taker fee. Before, it was treated as a sportsbook with none. | `markets/fees.py` |

**What is not true yet.** A betting day runs from 6 AM to 6 AM Eastern. Pinnacle closes cover only games Iridium recorded, moneylines on Kalshi. A bet with no known start or close is left ungraded. The two venues' terms have not been read for this use: see the open question in `DATA_LICENSES.md`.

---

## The plain landing page and three finishing features (13 December 2026, branch `redesign/landing-declutter`)

Two briefs from Aidan of 13 December 2026, one commit per section or feature.

| Change | What it does | Where |
|---|---|---|
| Landing page | One sentence, one button and one link in the hero. The demo is a plain list beside one bordered receipt, with the three calculation steps as its notes. One Access and price section holds both tiers, the terms at reading size and the one seat button. What is built is a plain list under three headings. No chip, no kicker, no card grid. Sign in is a plain link. | `landing.html`, `landing.css`, `landing.js` |
| Landing fixes | A printed page shows every block. The phone menu scrolls on a short screen and closes on a tap outside it. The footer lines up with the page. | `landing.css`, `landing.js` |
| Desk | The logo no longer answers the pointer. On a phone the Track Record's export button keeps its width, fields are 16 px, keyboard focus clears the bottom bar and Settings fits a 320 px screen. The button reads Export CSV. | `app.css`, `app.js`, `pages/record.js` |
| Fill receipt | Each graded fill in the Trade History Autopsy has Copy Receipt: price, fee per contract, all-in price, Pinnacle at the fill and at the close, and the gap to the close. It carries no contract count, no dollars, no fill id and no time of day. Unknown reads N/A. | `engine/autopsy.py`, `pages/autopsy.js` |
| Sample record | An empty demo ledger shows six made-up calls under Synthetic demo data, with no export. They are a constant in the code and are never written to the sealed decisions table. | `engine/audit_ledger.py`, `server.py`, `pages/record.js` |
| `record-publish` | Writes the live record as `iridium-record.csv` with its SHA-256 in `iridium-record.json`. It publishes nothing. Demo data is refused. `--clv-only` leaves the odds feed's prices out. | `cli.py`, `engine/audit_ledger.py` |

**What is not true yet.** Nothing publishes the record: the command writes two local files and posting them is a decision for Aidan each time. Whether the odds feed's terms allow its prices to be reposted has not been read, which is why `--clv-only` exists. The fill import has still not been checked against a real Kalshi export. An export holds no order book, so the fill receipt says nothing about depth. Alerts, sizing and the maker plan have not been reviewed by counsel. The desk's Title Case sentences, its three navigation systems and the Settings venue list are unchanged.

**Later the same day, at the owner's word.** The price section shows three tier cards again: Hydrogen ($0, blue), Iridium ($25 a month, green) and Osmium ($50 a month, purple, founder seats at $35 for 12 months). Each card lifts and glows in its own colour under the pointer or keyboard focus, and its button carries the colour. The section is centred. Both hero buttons are blue and glow on hover. Sign in is lime again and glows as the pointer nears it. The three names and the $25 tier exist on this page only: the desk's own tier setting still knows two levels, the delayed one and the real-time one, and nothing separates Iridium from Osmium yet. The prices are proposals, not tested pricing. The two wall lights no longer pulse: they hold their brightness and drift about 80 px on 72 and 88 second loops, and the light behind the mark is a still, cool halo with no lime in it. A device that asks for less motion still sees the drift unless the desk's Motion setting is saved as reduced; that default is unchanged.

**Owner notes, the same evening.** Landing: the three lights pulse again (the slow drift is gone) and the lime one behind the mark is stronger at its centre; the Iridium tier is lime; tabs, buttons and section titles are in title case; the hero is one short title and one short sentence, with no line under the buttons; the seat address is a mail link with Gmail and Outlook options; each built item opens with a plus, like a question. Desk: the sidebar is a labelled list of every page under its hub, so the page strip is hidden beside it on a wide screen; individual venues are rows with a tick, a two-letter mark and the name, A to Z down each column; the "Your history is yours" line, the tail after What To Expect, the venue notes, the Last Settlement row and the Quit card are gone. Venue marks are letters drawn from the name: the app ships no sportsbook logo and loads none, and a test holds that.

**Audit fixes and owner notes, later the same night.** An axe-core and Lighthouse pass over the landing page and every desk page at 1440 and 390 wide now reports no failure. Desk: Markets rows, scrolling tables, the search button, the intro button and the league bar carry correct roles and names; labels are shown as written, with no forced capitals or added tracking; the welcome dialog drops its three statements and lists venues as rows; Simple view hides the two dropdowns and saved views on a wide screen unless one is filtering; the Last Scan cell is gone from the Contracts strip; the sidebar is icons only until its Expand button opens the labelled list, and the choice is kept in the browser; the page is titled Contracts. Landing: the hero fills the first screen so the receipt starts below it; the lime light sits on the mark; the seat button is centred with the address under it; Hosted Accounts opens with Work in Progress in lime in place of the Not Built Yet heading; the questions and footer stay once shown. Light: on the landing page and in the intro each hue carries a second, softer cloud on its own clock and leans slightly off its spot, so no two pulses look alike; the pulse itself and its timings are unchanged. Unused rules and five unused exports were removed, and three helpers repeated across files now live once in core.js. The sidebar then opens and closes as one movement over 0.28 s (column, icons and labels together) instead of snapping.

**Clarity redesign, area 1: the landing page (branch `redesign/clarity-1214`, 14 December 2026).** Spacing and alignment only; no colour, font or animation changed. The hero's mark, headline and buttons now sit in the middle of the first screen (241 px above and below at 1440 by 900, where it was 216 and 266), on a phone as well. Every section starts 96 px after the one before (the calculation section was 72). The Access and Price heading starts on the same left edge as the other four, and the three tiers span the full column. The two lists (what is built, and the questions) are the same width, 820 px.

**Clarity redesign, areas 2 and 3: the shell and its navigation.** The sidebar has three areas: Desk (Contracts, Markets, Research), Record (Bets, Bankroll, Autopsy, Track Record) and Settings. The Record pages were Active Logged Bets, Bankroll & ROI and Trade History Autopsy; browser tab titles and the command menu use the same short names. Overview is off the sidebar and the phone strip; its address, the command menu and G then H still open it. Track Record has its own icon, so the plus sign means only "record a bet". The live demo draws its navigation from the same script, so it follows with no change to its page.

**Clarity redesign, area 4: Contracts.** The data starts sooner: the first table row sits at 410 px at 1440 by 900 (it was 467) and the first phone card at 338 px (it was 432). The venue scope and the filters share one row on a wide screen; on a phone the scope is in the Filters sheet. In Simple, the Best Price cell now says how old the quote is in words ("stale, 1.3 h", or "age unknown", never a zero). The strip has three figures that fill its width; the suggested-stakes total moved into the table's caption, and is said only when there is one. The time of the scan is said once, by Last Scan in the top bar: the caption no longer repeats it, and the Synced note shows only when a re-read did not get through. Leagues with no games sit behind one More button. On a phone the scan line shows only when there is something to act on, and a card drops its status chip where the filter above already says it.

**Clarity redesign, area 5: the price receipt panel.** Nothing was removed from the receipt. The venue list now carries the reference as one line ("Pinnacle no-vig 49.2% · break-even +103"): the venues above it beat the no-vig price after fees, the ones below do not. The plan sentence sits inside the panel's margins. The focus strip in the top bar says Contracts and Record Bet (it said Board and Record). Four accessibility faults that axe-core found inside the panel are corrected: a copy button's name is the words on it, the tab list holds only tabs, the resize handle reports its value, and the phone sheet is a plain dialog.

**Clarity redesign, area 6: Settings and the welcome dialog.** Settings opens with a jump list, one link for each of its seven sections; a link moves to the section's heading and puts the keyboard there. The list of individual venues stays shut until it is asked for, and its heading says how many are ticked ("Individual Venues · 3 Selected"); choosing Custom Venues still opens it. The page is 5,631 px tall on a 390 px phone (it was 8,192) and 3,173 px at 1440 (it was 3,555). Help uses the names the sidebar uses: Contracts, Bankroll, Bets. The welcome dialog was measured and left as it is: it fits one screen at both sizes and axe-core reports nothing.

**Clarity redesign, after review (14 December 2026).** Settings is two columns that each stack on their own, so the short Venues card no longer leaves a hole beside Bankroll: Venues, Bankroll and Display on the left, Data Feed and Data And Workspace on the right. The page is 2,946 px tall at 1440 (it was 3,173). On a touch screen every field on Settings is 16 px (it was 14), so a phone does not zoom when one is tapped; Aidan approved this size change. Names: the first area is Desk everywhere (the page title said Market Desk), and the phone bar reads Desk, Add Bet, Record, Settings (it read Market Desk, Record, Tracker, Settings). Overview's month figure stays on Bankroll. Lighthouse 13.8 scores accessibility 100 on the landing page, Contracts, Settings and Bets, desktop and mobile; the one name it flagged, the intro's skip button, now carries its visible words.

**Settings tidy, at Aidan's word (14 December 2026).** Rows removed from Settings, each because it repeated something or was a count nobody acts on: in Data Health, Last Scan (the top bar says it), the order book logger's Unmatched Games, Today (UTC) and File, and the props feed's Books And Markets, Came And Went, Rows Dropped and Unmatched Players; in Data And Workspace, Notice (the same words stay in Credits And Data Sources) and Beta Discord (still offered by Send Feedback and on an error); in Display, the Intro and Intro Audio rows, and the card is now Display And Motion with its rows ordered from the smallest control to the widest. In Data And Workspace the words come first and the button closes each row, at its own width, on the right edge. Its rows run from the narrowest button at the top to the widest at the bottom. Data Feed And API Keys is three groups: the feed (key, mode, credits left, next scan, player props), the leagues to scan, and alerts, where the two alert switches now sit with the alert addresses. Its Odds Feed, Price, Free Odds Plan, Licence and Scan Scope rows are gone (the header chip, the welcome dialog, the Credits row and the league boxes say the same); Automation and AI Explanations show only when automation is on or explanations leave the machine. The note under Max Bet that began "You start at half size" is gone from Settings and the welcome dialog; the starter sizing itself is unchanged. The data behind every removed row is still collected and still served.

**Second tidy, at Aidan's word (14 December 2026).** The sidebar opens and closes as one movement: its rows, icons, group headings and rules keep one height and one place in both states (40 px rows, 20 px icons), so only the column's width and the labels' fade change. Settings: each card's title is larger with a rule under it, each group inside has a heavier label, the Bankroll card is four groups (Bankroll, Stake Size, Exposure Caps, Profile), and three notes are gone (the exposure caps sentence, "Good to know" about limited books, also gone from the welcome dialog, and the paragraph above the alert addresses). Track Record: the name under each figure is heavier, and the signal time shows the date with the time on its own line. Bets: By Sport reads a league name for a feed key (`americanfootball_nfl` reads NFL; `sportName` in `core.js`). Markets: the chart is taller, its hover box is four figures (Pinnacle, Implied, Fair, Soft) and fades in, the movement sentence under the facts is gone, and the panel beside the chart is the score with a bar, five facts and each part of the score as a bar. Contracts: the list beside an open receipt is wider by default (46%) and never narrower than its Status column needs. Record Bet opened from a contract asks only for odds, stake, units and sportsbook; the game, line and other details are already filled in and sit folded under one line. Iridium still records nothing by itself: it cannot see a bet placed at a venue.

**Capital letters, at Aidan's word (14 December 2026).** Short labels on the landing page and the desk now start every word with a capital (small words included, as he asked): column units, the lines under figures, receipt rows, legends, tier names and bullets, placeholders. About 150 phrases in 22 files, each changed where it is written, because a capitalize style is still refused by the tests. Left as written: sentences, relative times ("just now"), brand spellings (bet365, ntfy), status words that are also data values (fresh, unknown), and the price path's marker legend, whose line carries a colour and is protected by the brand test.

**Stock effects removed, at Aidan's word (15 December 2026).** The landing page and the desk were read against a catalog of patterns that make a site look generated. Removed: the 3D tilt of game cards, the spot of light that followed the pointer inside buttons and round card borders, figures counting up from zero, the calendar's bounce, the title's wipe, the second rise of every row and chip inside a card, every block waiting for a scroll, the breathing of the landing page's lights, the lift of the tier cards, and the coloured stripe on messages. Kept: the opening mark, the drifting lights, the flowing background, the hero's arrival, the receipt filling in (now also the first time it is seen), the questions unrolling, the cross-fade between pages, each page's cards arriving together, the glow on the tiers, Scan and Sign In. No colour, font or wording changed. Five commits, each able to revert alone.

**Tests.** `test_fill_receipt.py` (6), `test_demo_record_sample.py` (3), `test_record_publish.py` (5), and the landing pins in `test_landing_page.py`.

---

## The record, alerts and tiers (8 December 2026, branch `feat/landing-page`)

Six changes, one commit each, from Aidan's brief of 8 December 2026.

| Change | What it does | Where |
|---|---|---|
| Scan scope | A new desk scans NBA and NFL (22 credits a scan). The other seven leagues sit under Secondary Leagues (Advanced) in Settings. | `config.py`, `pages/settings.js` |
| Track Record | Every call made before a game, with the venue price, the Pinnacle no-vig reference, the Pinnacle close, the sealed CLV and the result. A call is the first eligible decision for a selection. An unqualified close reads Unavailable. `GET /api/public-record`, `GET /api/public-record.csv`, page `#/record` (also `#/clv`). | `engine/audit_ledger.py`, `pages/record.js` |
| Alerts | Your own Discord webhook and ntfy topic, typed in Settings. A selection alerts once when it is eligible with a movement score of 75 or more and a net edge at or above your minimum (2.0% by default). A Kalshi resting bid alerts when it keeps 3% and sits within two cents of the ask. `POST /api/alerts/test`. | `alerts/push.py` |
| Tracker | A bankroll line over the logged bets: starting bankroll, current balance, open risk, all-time ROI and your CLV. The hub's tabs are Active Logged Bets, Bankroll & ROI, Trade History Autopsy, Track Record. | `pages/journal.js`, `app.js` |
| Tier | `IRIDIUM_TIER=trace` leaves a signal off the board until 15 minutes after its first sealed call. The default is the full desk, and the demo is never delayed. | `engine/tier.py` |
| Plans | Two tiers on the landing page: Trace ($0, 15 minutes behind) and Core Desk ($50 a month planned, first 50 founder seats $35 a month for 12 months). The seat claim is an email. No payment is taken. | `landing.html`, `landing.js` |

**What is not true yet.** The record is local: nothing publishes it. The demo seeds no graded calls, so the page is empty until a real game is graded. The tier is a switch on your own machine and enforces nothing until hosted accounts exist. Whether a Kalshi series charges a maker fee is not known to the desk, and the maker alert says so. The two-cent distance and the 3% bar are first values, not tested ones.

**Tests.** `iridium/tests/test_monetization_features.py`, 13 tests: the record's arithmetic by hand, the CSV, the webhook rule, the embed's six fields, the once-only alert, the maker bid, the 15-minute hold and the seat email.

---

## The intro wordmark (1 December 2026, branch `feat/intro-wordmark-reveal`)

One thing changes: the word IRIDIUM in the opening reveal. Aidan chose the uppercase option (Option B of the brief) after seeing both rendered.

| | Before | After |
|---|---|---|
| Face | Geist 800 | Outfit 520 |
| Size | 40 px (30 px on a phone) | 38 px (29 px under 1024 px wide) |
| Tracking | .27em | .13em |
| How it arrives | one mask opening from the centre at 2.12 s | letter by letter from 1.52 s, 32 ms apart, each 520 ms: 10 px up, out of a 5 px blur |
| Lighting at 2.9 s | `irWordLit` | the same keyframe, untouched |

**What did not change.** The mark, the point of light, the glow, the cue, the two lines under the word, the controls, the word in the top bar (Geist 800), the SVG logos, every interface font and every colour. The mark sits where it sat, within a quarter of a pixel (the word's box is 39.5 px tall where it was 40).

**The font.** `outfit-variable.woff2`, 45,064 bytes, as its authors publish it (SIL OFL 1.1, `LICENSE-outfit.txt` beside it), served from this machine and preloaded. No request goes to another host.

**The guard.** `test_brand_colors_and_fonts_unchanged.py` lets through exactly two stylesheet lines, word for word (the face and the word's rule), pins the font file by its SHA-256, and fails if any other rule, script or page line names the face.

**Where the build differs from the brief, and why.**
- The letters fade to full inside a word box held at .82, where the brief had each letter stop at .88. This lets the existing lighting keyframe run unchanged, so no colour value was written anew.
- A landed letter keeps no transform and no filter (the animation fills backwards only), so the finished word is plain text.
- No pair-by-pair spacing was added around the I stems. Measured at 38 px, the gaps between letters are 9.2 px after a straight stem, 8.1 px after the D and 6.9 px after the R: the tighter gaps are the round and the open letters, which is the font's own spacing. Giving each letter its own box turns off the font's pair adjustments, which for this word come to about half a pixel in all.
- `font-kerning` and `font-feature-settings` were left out: with one letter per box they do nothing.

**Judge.** `python -m pytest -q`: 751 passed. On a private demo copy (port 18765, Edge): 29 checks, all passing, covering the stagger, the six frames the brief names at 1440 x 900 and 390 x 844, the font and its source, the screen-reader name, the top bar word, the mark's place against `master`, the Reduced motion still, and the reveal ending by itself.

**What it does not do.** The checks ran in Edge only. Sound was off in every run.

---

## The maker desk and the execution autopsy (1 December 2026, branch `maker-desk`)

Two tools for someone who rests limit orders on Kalshi, built from the brief of 1 December 2026 in six commits, one per layer. Iridium still places no order. Nothing here calls Kalshi, Polymarket, ESPN or a league API: live prices are the Pinnacle quotes Iridium already holds, and fill history is a file the user exports from Kalshi and drops on the page.

**The math** (`iridium/core/ev.py`). The Kalshi maker fee, a reader that says whether a fee on a fill matches the taker schedule, the maker schedule, no fee, or none of them ("unknown"), the highest bid that still clears a minimum edge against a no-vig probability, the Pinnacle probability at which a resting bid stops being worth holding (the cancel trigger), and an illustrative after-tax breakeven for a sportsbook price. Ties and pushes follow the contract's declared tie rule; a line that can tie with no declared rule gets no plan.

**The plan and the warnings** (`iridium/markets/bridge.py`, `iridium/markets/contracts.py`). Each Kalshi price on the board carries a maker plan, or the reason there is none (no Pinnacle reference, a reference that is stale, expired or has no clock, an undeclared tie rule). Each also carries settlement warnings where a venue and a sportsbook can settle the same game differently. Every warning says it is a general summary and that the full rulebook decides.

**The autopsy** (`iridium/engine/autopsy.py`, page "Execution Autopsy"). Reads four Kalshi export layouts (the activity CSV, the 2026 and 2025 positions CSVs, the fills JSON), keeps the batch in three new tables that are not sealed (`import_batches`, `imported_fills`, `maker_guards`), and sorts fills into taker, maker with a fee, maker with no fee, and unknown. Where Iridium holds Pinnacle prices for the game it reports CLV after fees and flags a fill as picked off (stale at fill, moved against within 15 minutes, or after the start). Without those prices the fill reads unknown, never zero. A demo batch, labelled DEMO DATA, shows the page with no file.

**The guards** (`iridium/engine/maker_guards.py`). A user records a resting bid; each scan compares Pinnacle's no-vig price with the bid's cancel trigger and the time to the start, and sends one alert through the user's own ntfy, Pushover or Telegram channel when it is time to cancel. Opening the page never fires a guard.

**The routes.** `POST /api/autopsy/import`, `POST /api/autopsy/demo`, `GET /api/autopsy`, `GET` and `POST /api/maker-guards`, `POST /api/maker-guards/{id}/dismiss`. The import route alone accepts a body up to 10 MB; every other route keeps 1 MB. `test_security_pass.py` item 8 used to say no import route exists and now names this one route.

**What it does not do.** The export layouts come from the header names in the brief and have not been read against a real Kalshi export. The settlement warnings are general wording, not checked against the exchange rulebook. A fill binds to a game only through a contract Iridium stored a price for, or a ticker that names both teams of a game it holds; real tickers that use short codes may read unknown. The after-tax line refers to 26 U.S.C. § 165(d) as general information, not tax or legal advice, and is off unless switched on in Settings.

**Judge.** 145 new tests: `test_money_math.py` (the golden answers), `test_maker_desk.py`, `test_autopsy.py`, `test_maker_guards.py`, `test_monopoly_api.py`, `test_maker_ui.py`, and `test_maker_offline.py`, which runs the four entry points in commercial mode and records no request (one, to the user's own ntfy topic, when an alert channel is set). Full suite: 750 passed, replayed on `master` after the props line, the desk upgrade and the spacing pass. Pyright: 0 errors in `iridium/core` and in the app outside the tests. In a browser on a private demo copy, at 1440 and 375 wide: no console errors and no text wider than its box on Home, the board with a receipt open, and the autopsy page.
## The spacing pass: intro, first run and Opportunities (1 December 2026, branch `desk-spacing`)

From the second version of the brief ("Master Claude Code Prompt + Skills & Plugins Setup"). Most of that brief was already on `master` from the desk upgrade below; this is what it added. Every change came from a measured audit of real screenshots at 1440x960 and 390x844 (a touch phone), taken on a scratch copy at port 18765. No colour and no font changed, and the guard now also holds the colour map in `core.js`.

| Where | Before | After |
|---|---|---|
| Intro: under the wordmark, between its two lines | 18 px, 5 px | 12 px, 6 px |
| Intro: buttons on a phone | 36.6 px | 44 px |
| First run, phone: content in a 774 px dialog | 1048 px, both actions below the fold | 972 px, both actions always in view |
| First run, phone: "Before You Start" | 354 px | 144 px (the three statements, without their explanations) |
| First run: between groups | 14, 14, 24, 20 px | 20 px each |
| First run, phone: bankroll text | 14 px | 16 px |
| Opportunities, 1440: between blocks | 16 px everywhere | 24 px between zones, 12 px between the two tiers of controls |
| Opportunities, 1440: table starts at | 443 px | 398 px (six rows above the fold, five before) |
| Risk strip | five figures of one size, one card on two lines | Risk Headroom Left leads at 20 px; every note on one line |
| Rows | 14 px above and below | 12 px |
| Opportunities, phone: first contract starts at | 641 px of 844 | 430 px |
| Opportunities, phone: Filters button | 32.6 px | 44 px |

**Words.** The intro line reads "Cross-venue sports price research against Pinnacle no-vig, after fees." The first-run presets are US Markets & Exchanges, US Sportsbooks + Markets and Custom Selection, and the second action is "Explore Desk With US Defaults". The strip names Risk Headroom Left, Actual Logged Risk and Simulated Board Plan; the card that repeated the filter counts is gone. The three first-visit steps are one quiet line. Under a zero stake the reasons read Stale Quote, Expired Quote and Indicative Feed. "yours" under a venue is left out in the reader's own venue scope, where it repeated on every row.

**Repaired.** `docs/qa/shots.py` filled the unit and ticked two books that the desk upgrade had put inside a closed section, so it would have timed out on a first run. It now opens that section first.

**Not built, on purpose.** The maker target, the Order View switch and the maker receipt (they wait for Aidan to say which maker design stays). The motion default stays Full. The detail panel's receipt still starts near the fold on a 960 px window.

**Also from this brief, outside the repository.** Three project skills in `.claude/skills/` (`breathing-room-auditor`, `iridium-sage-copy`, `vanilla-21st-adapter`), with `.claude/` and `.impeccable/` in `.git/info/exclude`. The Impeccable passes used its written layout and clarity guidance only; its program was not downloaded.

**Judge.** `python -m pytest -q`: 605 passed (604 before; the new one fails if one colour in the map changes by a digit). In a headless browser on a scratch copy: 38 of 38 checks of the intro, the first run, the scope bar, the strip, the sort and the keys; the desk edit's own `verify.mjs`, 37 of 37; `docs/qa/shots.py` at 1440 and 390 run through Edge, 59 pictures, 0 errors (Playwright's own browser is not installed on this machine).

---

## The desk upgrade: settlement guard, venue scope, intro and first run (1 December 2026, branch `desk-upgrade`, not committed)

From the brief "Website, #/opportunities & Intro Upgrade (v4.0 Platinum)". Built in the folder `iridium-desk-upgrade` and left uncommitted, as the brief asks, until Aidan has read the test output. No colour and no font changed: `iridium/tests/test_brand_colors_and_fonts_unchanged.py` is the guard, written before any other edit.

**A three-way line is not a two-way line** (`_book_markets` in `iridium/markets/view.py`). Pinnacle's NHL moneyline includes overtime. A European book's home, away and draw line settles at sixty minutes. The view took any book with two or more outcomes, so a regulation price of 2.95 sat beside a no-vig probability built from 2.18 and read as an edge of about thirty points, and took the 3% bet cap. A two-way market now takes exactly two outcomes, neither named Draw, Tie or X; a three-way market takes exactly three. Judge: `test_settlement_guard.py`, 4 tests, 3 failed before the change.

**Venue groups and the board re-read for a scope** (`iridium/markets/__init__.py`, `project_board_scope` in `iridium/engine/board.py`, `GET /api/board?scope=`). Every book has a group: US markets, US books, offshore, international (a key in no list is international). The stored board is re-read for a scope from its own stored prices: the best venue in scope, the stake at that price, the plan under the caps. Scopes: US Markets, US All, My Venues, All Global. With no scope named, the reader's own venues, or US All when they have none. Nothing is fetched, no credit is spent, and the sealed decisions are not touched. All Global is the board as the scan left it. Saving venues, bankroll or limits in Settings re-reads the board at once. A contract whose settlement the venue has not declared now stays Unverified when read later (it used to soften to Watch Price).

**Opportunities.** A Venue Scope bar above the filters. The risk strip names Actual Open Risk (pending bets in the journal) apart from Board Simulated Plan (the stakes the board suggests, added up). A notice when the simulated cap pauses rows, with a switch to show only the rows using it. The Contract column sorts by kickoff. A zero stake says why in two words under it (Cap Reached, Indicative Quote, No Edge, Under Minimum). Keys: J and K move between contracts, M pins or unpins one for comparison, R opens Record Bet from it.

**Intro and first run.** The stray closing tag after the intro is gone. The intro has a line that says what the product is and a line that says when the desk is ready. The startup sound is off until turned on with the control beside the way in, and the choice is remembered. The reveal plays once per tab session, so a refresh goes straight to the desk; Replay and `#intro=1` still play it. The first-run dialog shows a venue preset, the bankroll and the data feed; everything else is under one disclosure, the dialog can always be closed, and "Explore Board With Defaults" goes to the board. A desk with nothing in its journal opens on Opportunities, with three dismissible steps.

**Not built, on purpose.**

* The maker target bid (Phase 3 of the brief). Two unmerged branches, `maker-desk` and `execution-autopsy`, already compute a maker plan, with different rounding and a different minimum edge. A third version would put a second, different target bid beside the first. It waits for Aidan to name the branch that stays.
* The motion default. The brief changes it from Full to following the system. Aidan's own Windows has animation effects off, and on 13 November 2026 the default was set to Full because the reveal did not play for him. It is left at Full.
* The first-run venue preset defaults to US sportsbooks and markets together, not markets alone as the brief has it: with markets alone every demo row reads Indicative Quote and the plan is $0 until a maker target exists. One constant (`DEFAULT_PRESET` in `pages/settings.js`).

**Where the brief's facts were out of date.** The page files are in `static/js/pages/`, and `ev.py` is in `iridium/core/`. `barstool` was not in `POPULAR_BOOKS`. The interface font has been IBM Plex Sans since 30 November; the guard snapshots what is there (the two Geist faces and the three Plex faces). There is no `.callout` class; the notice uses `.warnbox`. `bridge.py` has no `same_contract` field: a venue contract on a line that can tie, with no declared tie rule, already gets `settlement_unknown` and no stake, and that was left as it is.

**Two existing tests changed, because what they pinned changed.** `test_tester_walkthrough.py` pinned the toast "Scan again to reprice the board"; the board is now re-read at once. `test_newuser_limits.py` expected a row to keep a limited book as its venue until the next scan; in the reader's scope it is now priced elsewhere at once, and the old assertions are kept for All Global. One check in `docs/qa/desk/verify.mjs` follows the two-word reason back under the stake.

**Still limited.** Home still counts from the board as scanned, so its figures can differ from a scoped Opportunities page. The explanation lines in the detail panel are the scan's own, less its stake and price notes. The demo slate has no row paused by the cap, so the cap notice was seen only in a unit test. Nothing here has run against a live feed.

**Judge.** `python -m pytest -q`: 604 passed (583 before; 21 new). Pyright: 0 errors in `iridium/core` and in the app outside the tests. In a headless browser on a private demo copy at port 18765: 38 of 38 checks (the intro, the first run, the scope bar, the strip, the sort, the keys, 1440 and 390 wide, no script error, no request to another host), and the desk edit's own `verify.mjs`, 37 of 37.

---

## The contracts list, tidied (1 December 2026, branch `contracts-tidy`)

Aidan's note: the contracts section of Opportunities looked messy and needed room, clear rules between rows, and less in it. One commit for the three views of the list: the full table, the narrow list beside an open contract, and the phone cards. No figure, rule, threshold or payload changed; every value shown was already on the board.

**The full table.** A row is two lines with 14 px of air above and below and a rule under it. What left the row, and where it still is:

* The words "sportsbook" under every sportsbook's name. A second line under the venue now appears only when it says something: "prediction market", "yours", "not at your books".
* The Size column, when no listed venue publishes a size (a sportsbook never does). It is back as soon as one listed row is a prediction-market quote. Price Details still says "size not published by sportsbooks".
* "limit 30 min" under every quote age. The limit is named in the row only when the quote is past it, and always in Price Details.
* The full team names in the event line, which wrapped to three lines. The line now uses the short codes the cards already use ("CAR @ BOS"), with the full names on hover and in the button's spoken name. The league, the start and the settlement scope stay, and the line wraps before it is ever cut short.

What moved: the sentence that explains a missing stake ("No edge at this price: needs +154 or better") sits under the status it explains, not squeezed under "$0" in a number column. Record sits level with the status at the right edge, not stacked under it. The "No-Vig Reference" heading reads "No-Vig", as the cards and the panel already call it; each cell still names its source.

**The narrow list beside an open contract.** One line for the name and one for the event, never wrapped. The Record button is gone from it, as a style rule had always meant it to be (the rule lost to a more specific one); the panel has its own Record Bet.

**The phone cards.** Record sits inside the card's bottom right corner. A button rule that sets `position:relative` had been pushing it out past the card's bottom left edge.

**What it does not do.** Between 1024 and about 1200 px wide the full table still scrolls sideways inside its frame, as before (it needs 1034 px, down from 1152). The phone cards are otherwise unchanged.

**Judge.** `docs/qa/desk/verify.mjs` against a private demo copy: 37 checks, all passing (one check's wording followed the reason to its new cell). Measured in a headless browser on demo data: at 1440 and 1280 wide the table fits with no sideways scroll, rows are 71 to 95 px tall (78 to 96 before at 1440, 78 to 117 at 1100); beside an open contract every row is 62 px (73 to 94 before).

---

## Round 17: the desk edit (30 November 2026, branch `ui-desk-receipt`)

A focused visual edit from the interface design brief of 30 November 2026: the desk should read as a compact sports-market research desk, where a reader can name the exact contract, tell where its price came from and explain a row with no stake or no grade. Three visible edits and the overview's first screen, one commit each. No model, eligibility rule, exposure cap, grading formula, licence rule or database table changed; every value shown was already in the board payload.

**D1, type.** One family, IBM Plex Sans 400 / 500 / 600, from the official unmodified WOFF2 files bundled in `static/fonts/` with their OFL text and copyright notice, `font-display:swap`, no outside host. Figures are the same face with lining tabular figures and are no longer monospaced. Nothing is under 12 px; metadata is 13 / 18, data 14 / 20, the desk page title 28 / 34. Column heads are in the case they are written in. The journal, Performance, Markets, Research, Home and Settings take the family and the scale through the tokens. `docs/BRAND.md` has the rules.

**D2, the contract table.** Opportunities is one continuous table with one matched contract per row. The first cell is the contract: selection and market, then event, league, start and settlement scope. Then the venue, the quoted price with what it implies on the reference's scale, the available size, the no-vig reference and its source, net EV, the suggested stake, the quote's age with the stored time and its zone, and the status. Each heading names its unit. A missing value reads "Unavailable" or "Not published", and a stake that cannot be worked out (a stale or unpriced quote) reads "Unavailable" with the reason, not 0. The table has a caption (count, scan time, "Sample data" on the demo), scoped headers, a row header per contract and `aria-sort` only on the columns that sort. A filtered list with nothing in it says "No contracts match these filters" with a working reset. The team monograms left this table.

**D3, the price receipt.** Each row's first cell holds a real button named for the contract. It opens the existing detail panel, reports `aria-expanded`, and closes it again. The Prices section of the panel now leads with Price Details: twelve label and value rows (contract, quote venue, quoted price, side and size, fee, net EV and its denominator, price changed, availability verified with the policy's limit, the reference with its method and age, event status, minimum price, status and blocking reason). The reference is labelled as the reference at this scan, not a closing price. In the journal, a bet without a qualified close reads "Ungraded" with the server's reason, and a graded one says how the close is defined.

**The overview's first screen** (`/overview`). It leads with what the product does, one filled action that works ("Open the desk"), and a real capture of the synthetic demo labelled "Sample data" with a caption that states the decision in the picture. The access request stays, as the quiet action.

**What it does not do.** Outside the scan table and the receipt, a negative figure shows the hyphen the data carries (the old Geist build drew it as a minus inside the font; an unmodified font cannot). The detail panel still opens with its six-figure summary above the receipt, so on a 900 px window the receipt starts near the fold. The public website repository was not touched and still uses Geist. `geist-mono-variable.woff2` is no longer loaded and can be deleted in a later pass.

**Judge.** `python -m pytest -q`: 403 passed (383 before the rebase onto Fix 6 and Fix 7). `docs/qa/desk/verify.mjs` against a private demo copy: 37 checks, all passing (the served font and its weights, tabular figures and right alignment at 100% and at 200% zoom, a long event name, negative, zero and unavailable figures, a stale quote with an unknown fee, the empty filtered list and its reset, tab order and focus rings, the disclosure's expanded state, table semantics, contrast of at least 4.5:1, every outside request blocked, the phone card and receipt). Not run: the older browser suites (`docs/qa/signature`, `interaction_qa.py`, `improve`, `newuser`, `type/shots.mjs`); their selectors (`tr[data-key]`, `aria-selected`, `.lq .facts`, the EV figure's weight) were kept, and `type/shots.mjs` will now report IBM Plex Sans where it expects Geist.

## The props line, replayed onto master: Phase 8 to the end (1 December 2026, branch `props-on-master`)

**What came over.** Data Health logging books and markets that come and go (`iridium/engine/feedpresence.py`); the end-to-end props scorecard; the props documents; the pricing asserts; and Kalshi fair-price journal bets settling as "Fair price". Every commit of the props line is now on this branch or was already on `master`.

**The fetch at start.** One commit of the props line moved the fetch of the nflverse player table from the prop click to a thread that ran when the app started. Aidan's decision: the app fetches it only when he asks. The click still makes its one planned call; the start-up thread was left out; `python -m iridium props-seed` fetches the table on request, and a prop sweep he has switched on still refreshes it once a day.

**A test that had aged out.** The last check in `test_feed_presence.py` read "the last 48 hours" from the real clock while its sweeps carry November dates, so it passed only near the day it was written. The clock is pinned inside that test.

**Judge.** `python -m pytest -q`: 583 passed; no test reached outside this machine. Pyright reports no errors in the app. `node docs/qa/props/check.mjs` on a private demo of this branch: 63 of 63, desktop and phone, no script error, and the demo server made no connection outside this machine. On a copy of a real database the upgrade to schema 6 adds seven tables, leaves every row count unchanged, passes the integrity check, and the seal holds. Against the original props line, the props files differ in four places only: the seal on prop prices, the type size tokens, and two sets of type annotations.

**Still limited.** Not merged. The browser check covers demo data only. NBA, WNBA, NHL and MLB props stay pending at grading for want of a licensed stat source. The fetch on request has a command and no button.

## The props line, replayed onto master: Phase 7, the props board (1 December 2026, branch `props-on-master`)

**What came over.** Demo Yes/No and venue rows through the real parser with three demo sweeps, so the demo has a line history; the props board on a game's Lineups tab (`iridium/engine/propboard.py`, `js/features/props.js`, `css/props.css`); and the browser check that judges it (`docs/qa/props/`).

**Where it met the interface work on master.** One line in `js/pages/research.js`: the props content (a hit rate always with its count) is kept, with master's type size tokens. The props styles had three sizes typed in by hand, two of them 11 px; they now use `--fs-14` and `--fs-11`, so the board follows the rule that nothing is under 12 px.

**Judge.** `python -m pytest -q`: 562 passed; no test reached outside this machine. Pyright reports no errors in the app; the board brought three, cleared in their own commit. `node docs/qa/props/check.mjs` on a private demo instance of this branch: 61 of 61 checks passed, desktop and phone, no script error. Measured on the board in the browser: the typeface is IBM Plex Sans, the smallest text is 12 px, and nothing overflows sideways at 1440 or 390 px wide. The demo server made no connection outside this machine.

**Still limited.** The check covers demo data only. On the demo board most sportsbook rows carry an "Unknown Rule" settlement chip: the registry has a rule for Kalshi and none it can confirm for those books. The two screenshots under `docs/qa/props/` are the ones recorded on 21 November, before the typeface changed.

## The props line, replayed onto master: Phases 4 to 6 (1 December 2026, branch `props-on-master`)

**Phase 4.** Yes/No props, scorer markets and ladders, each mapped to one canonical statement (`iridium/markets/propositions.py`, `iridium/markets/registry.py`). No conflict.

**Phase 5.** The market-type registry with its settlement rules, and the direct-venue bind correction for Kalshi and Polymarket. Two one-line conflicts. The three venue bind tests that had been expected failures since Phase 0 now pass.

**Phase 6.** Grading and settlement after games (`iridium/engine/propgrade.py`; tables `prop_results` and `prop_grades`). Stats come from licensed sources only; a player with no participation record is pending and never graded as zero. Two conflicts, both kept whole.

**The seal.** Grading writes to its own tables and to the journal, and changes nothing in a sealed table. The one write to `prop_quotes` is still the insert that leaves a repeated sweep as first recorded.

**Judge.** `python -m pytest -q`: 559 passed, run twice; no test reached outside this machine. Pyright reports no errors in the app; Phase 6 brought two, cleared by annotations in their own commit. On a copy of a real database the upgrade adds the six props tables, leaves every row count unchanged and passes the integrity check, and the seal still refuses a change in each of its original four tables.

**Still limited.** The props interface is not replayed yet, so none of this is visible in the app on this branch. NBA, WNBA, NHL and MLB props stay pending at grading: there is no licensed stat source for them.

## Prop prices are sealed (1 December 2026, branch `props-on-master`)

**What was open.** Prop prices went into `prop_quotes`, a table the ledger seal did not cover. A sweep sent again under the same id deleted its rows and wrote them again, so a recorded prop price could be replaced.

**What changed.** Aidan's decision: `prop_quotes` is under the same seal as `quotes`. No field of a recorded prop price can be changed and no row can be deleted. A sweep sent again under the same id is left as first recorded. A new sweep is added beside the old one, as before.

**Judge.** `iridium/tests/test_prop_quotes_sealed.py`, 12 tests; 11 failed before the change. Three deliberate breaks each make at least one test fail. The suite passes (532, 3 expected failures). On a copy of a real database the upgrade leaves every row count unchanged and the 8 seal triggers become 10.

**Still limited.** Sweep ids are written to the second, so two sweeps of one game inside the same second count as one and the second is not recorded.

## The props line, replayed onto master: Phase 2 and Phase 3 (1 December 2026, branch `props-on-master`)

**Phase 2.** The credit planner for every prop call (`iridium/engine/propcredits.py`): the estimate is shown before a click spends anything, a request below the credits reserve is refused, and automated sweeps stay off unless a daily budget is set.

**Phase 3.** Prop prices in their own table, `prop_quotes`, with the same clocks as `quotes`; the stale gate, the price history, the close and the bet CLV at the same line (`iridium/engine/proppipe.py`); `GET /api/props/{event_id}/history`.

**What starts by itself.** Nothing by default. The sweep thread starts only when both a sweep interval and a daily credit budget are set. The nflverse player table is fetched on a prop request for an NFL game or inside a sweep, at most once a day, and never when the app starts (Aidan's decision of 1 December 2026).

**Judge.** `python -m pytest -q`: 520 passed, 3 expected failures; no test reached outside this machine. Pyright reports no errors in the app. The upgrade from schema 5 to 6 was run again on a copy of a real database with all four new tables: row counts unchanged, the integrity check passes, and the ledger seal still refuses a change in each of its four tables.

**Still limited.** `prop_quotes` is outside the ledger seal: a replayed sweep deletes and rewrites its own rows. Thirteen commits of the props line are not replayed yet, and the interface for props is among them. One test that came with Phase 3 failed by chance about half the time (it compared a clock written to the second with one that was not); it now uses a whole second.

## The props line, replayed onto master: Phase 0 and Phase 1 (1 December 2026, branch `props-on-master`)

**Why a replay.** The props line (`ui-props-trust`, 22 commits from 20 to 25 November) and `master` had moved apart: a trial merge left 20 files in conflict, and resolving them all one way or the other left 35 or 49 tests failing. So the line is brought over one phase at a time, with the suite passing at each step.

**Phase 0.** The synthetic and recorded Odds API fixtures, the fixture recorder and the venue bind tests come over unchanged. Three venue bind tests are marked as expected failures until Phase 5.

**Phase 1.** Deterministic name matching and the player crosswalk (`iridium/data/players.py`, schema 6: `players`, `player_aliases`, `player_unmatched`; `GET /api/players/unmatched`, `GET /api/players/search`, `POST /api/players/link`). Three decisions were taken where the lines clashed. ESPN, MLB and NHL keep the exact-or-reviewed team-name rule; the props matcher reads venue titles only. The head-to-head split keeps the exact opponent rule, because the props rule counts "Kansas" as the Kansas State Wildcats. The table of venue spellings keeps the name `ALIASES`, and the stored list of reviewed aliases is reached through `REVIEWED`.

**Judge.** `python -m pytest -q`: 502 passed, 3 expected failures; no test reached outside this machine. Pyright reports no errors in the app. The upgrade from schema 5 to 6 was run on a copy of a real database: every row count unchanged, the integrity check passes, and the ledger seal still refuses a change in each of its four tables.

**Still limited.** Sixteen commits of the props line are not replayed yet. `normalize` now folds accents and drops apostrophes, so a cached team profile or a reviewed alias whose name has either is looked up under a new key and is rebuilt or asked about again. The first start on an existing database makes a full backup copy before the upgrade.

## The ledger merge names the file and line of a broken line (1 December 2026)

**What was wrong.** A tester's export file is one ledger row per line. A line cut off part way stopped the merge with a JSON error that named no file. A line holding a list or a number got past the reader and failed later with an unrelated error. A file that was not text gave a codec error. With dozens of export files, none of these said where to look.

**What changed.** The reader (`load` in `iridium/engine/ledger_merge.py`) stops at the first line that is not one JSON object and says which file and which line; a file that is not text is named too. `iridium ledger-merge` prints that one line, exits with code 2 and writes no file, the same way it already does for a row with no open or export time. Whole files load exactly as before.

**Judge.** `iridium/tests/test_ledger_merge_files.py`, 9 tests; 8 failed before the change. Seven deliberate breaks each make at least one test fail.

**Still limited.** A path that does not exist still ends in a traceback, though that one does name the path.

## A book list that is not a list is ignored (1 December 2026)

**What was wrong.** A user keeps two lists of sportsbooks: the ones they use and the ones that limited them. If one piece of text arrived where a list was expected, each was saved as single letters, so no real book matched any more. A number sent as the list of books in use failed the whole save, and the settings request answered with an error. The interface always sends lists, so neither happened in normal use.

**What changed.** Anything that is not a list is ignored for that setting and what was saved stays. The other settings in the same request are still saved. Sending nothing, or an empty list, still clears the list. `save_settings` in `iridium/journal.py` and `clean` in `iridium/newuser/limits.py`.

**Judge.** `iridium/tests/test_book_lists.py`, 19 tests; 15 failed before the change. Six deliberate breaks each make at least one test fail.

**Still limited.** The list of books that limited the user still accepts any text inside a list, where the list of books in use takes only text shaped like a book key.

## Type errors: the whole app at zero outside the tests (30 November 2026)

**What changed.** The last 46 type errors outside the tests are cleared. One was a real defect and has its own entry below (the empty Kalshi order book). The other 45 are places where the code already guards a value and the checker could not follow it: the demo provider is now declared as what `make_provider("demo", ...)` returns (8 of them), and the rest name a value once, state an existing guard in the condition itself, or correct an annotation. No result changes.

**Judge.** `pyright --pythonversion 3.10 iridium` reports 92 errors, all of them in `iridium/tests`. The suite passes (464). A private demo run on the code before and after gives identical numbers: all 6,119 numbers in a nine-sport scan, 72 team and player reports, the demo seed, the backtest, the execution and calibration reports, 25 what-if tables and 10 price paths.

**Still limited.** The 92 errors in the tests are not done. Two things were seen and left alone: a single piece of text sent as the list of sportsbooks is read letter by letter (`iridium/journal.py`), and pricing a side with no reference probability now stops with a sentence where it used to stop with a type error (`_ev_and_plan` in `iridium/markets/bridge.py`); neither state is reached by the app today.

## An empty Kalshi order book reads as no asks (30 November 2026)

**What was wrong.** `kalshi_asks` in `iridium/markets/contracts.py` reads a Kalshi order book. When Kalshi's reply held an empty book in its newer shape and nothing in the older one, the reader raised an error where its own description promises no asks. The type checker pointed at the line.

**What changed.** One line: an empty book is read as an empty book. Nothing else in the reader changed.

**Judge.** `iridium/tests/test_order_book_reading.py`, 8 tests: the price to buy YES is a dollar minus the NO bid in both payload shapes, a level that is not a price and a size is dropped, and six kinds of empty book yield no asks. One of the eight failed before the change. The reader had no tests before.

## The ledger merge names a damaged row and stops (30 November 2026)

**What was wrong.** The ledger merge combines testers' export files for the pre-registered test. A row with no open time, or no export time, stopped it with a Python `TypeError` that named nothing. A time that could not be read gave "Invalid isoformat string" with no row. An older copy with no export time was treated as the oldest and dropped without a word.

**What changed.** Aidan's decision: stop, and say which row. Every row, kept or not, must carry a readable `open_ts` and `exported_at` (`_when` in `iridium/engine/ledger_merge.py`). One that does not stops the merge with the install, the order and the field, and `iridium ledger-merge` prints that one line, exits with code 2 and writes no file. No row is dropped or guessed at. Rows that are in order are merged exactly as before: the 19 earlier merge tests are unchanged and pass.

**Judge.** `iridium/tests/test_ledger_merge.py`, 7 new tests (26 in the file); all 7 failed before the change. Eight deliberate breaks each make at least one test fail. This also clears the last 9 type errors in the engine: `pyright --pythonversion 3.10 iridium/core iridium/data iridium/engine` reports 0.

**Still limited.** The message names the install and the order, not the file the row came from. A line that is not valid JSON still stops the merge with a traceback.

## Type errors: the data modules at zero, the engine at nine (30 November 2026)

**What was wrong.** The type checker reported 471 errors across the app (338 outside the tests). About 270 of them came from one habit: dicts of mixed JSON values were annotated as holding bare objects, which forbids the indexing and arithmetic the code does on them. That noise hid the errors worth reading.

**What changed.** Three commits, none of which changes a result. The data modules: 8 small edits, 13 errors to 0. The annotation: 109 annotations in 23 files now say `Dict[str, Any]`. The engine: 43 places where the code already guards a value and the checker could not follow it, 52 errors to 9. The whole app is at 147 (92 of them in the tests).

**Judge.** `pyright --pythonversion 3.10 iridium/data iridium/core` reports 0. The suite passes (449) after each commit and with each commit reverted alone. The demo seed, the backtest, the execution and calibration reports, 25 what-if tables and 10 price paths give identical numbers on the code before and after the engine edits.

**Still limited.** The 9 errors left in the engine are all in `iridium/engine/ledger_merge.py` and they are real: a row with no open time or no export time stops the merge with a `TypeError`. That was reproduced and not changed, because what happens to such a row is a rule of the pre-registered test. The `Any` annotation removes noise; it does not prove those dicts are used correctly. The rest of the app (46) and the tests (92) are not done.

## Head-to-head: the opponent's own name, not a name that shares words (30 November 2026)

**What was wrong.** The head-to-head split on the player page and the team page counted a past game when the opponent's name and the logged name shared all the words of the shorter one. College sources log the other opponents by school, so for a game against the Kansas State Wildcats every past game against "Kansas" was counted as head-to-head too. The same went for "Ohio" and Ohio State, and for a bare "New York" and either New York team. An accented name ("Montréal") did not match its plain spelling at all.

**What changed.** `_same` in `iridium/stats/windows.py` now asks for the same name, case, punctuation and accents aside. That is the rule the signals already used (`head_to_head` in `iridium/stats/matchup.py`), and the data sources already write this game's opponent under its own name for it. The signals were not affected by the old check and are not changed.

**Judge.** `iridium/tests/test_h2h_opponent_names.py`, 7 tests; 5 failed before the change. Six deliberate breaks each make at least one test fail. A private demo scan of all nine sports (68 team profiles, 6,191 head-to-head games) counts exactly the same games under the old and the new rule, so nothing that was right is lost there.

**Still limited.** If a source names this game's opponent differently from the odds feed ("LA Clippers" against "Los Angeles Clippers"), the split shows no head-to-head games. That was already so before this change.

## Player names: the same name, or the one player it can mean (30 November 2026)

**What was wrong.** The player page looked a name up with the similar-name matcher: a shared surname was enough, so "Seth Curry" opened Stephen Curry's numbers and "Jalen Williams" opened Jaylin Williams's when only one of them had a game log. A prop price was bound to the first quoted player whose words fitted, so with "Michael Carter" and "Michael Carter II" both quoted, the second could be shown the first one's price. An accented name ("Jokić") did not bind to its plain spelling at all.

**What changed.** `iridium/data/players.py` holds one rule, `match_player`: the full name and suffix are equal (case, dots, apostrophes and accents aside), or exactly one player on the list fits as a subset (a surname, an initial, a dropped "Jr.") and the suffixes do not conflict. Two possible players match nobody. `_find_player` and `_prop_for` in `iridium/stats/windows.py` use it. The rule and those two functions are taken from the props line (`ui-props-trust`, commit `a56828a`) so the two lines agree; the crosswalk, its tables and its unmatched queue stay there.

**Judge.** `iridium/tests/test_player_names.py`, 10 tests. Before the change 9 of them failed. Twelve deliberate breaks of the rule each make at least one test fail.

**Still limited.** A short form of a first name ("Nic Claxton" for "Nicolas Claxton") used to match by similarity and now matches nobody: the price shows as not bound instead of risking the wrong player. There is no review list for players on this line. Opponent names in the head-to-head split still use the older subset check.

## Contract pricing pinned to hand-worked answers (30 November 2026)

**What was missing.** The 21 money-math tests covered the formulas in `iridium/core`. The code that prices a real Kalshi or Polymarket order (`iridium/markets/bridge.py`: walk the order book, charge the fee once for the order, re-price EV and the stake at the all-in cost, carry a tie or push as its own cash flow) had no test with an answer worked out by hand.

**What changed.** Tests only. No application code changed, and every hand-worked answer agreed with the code.

**Judge.** `iridium/tests/test_contract_pricing.py`, 29 tests. Examples: one 50c share costs 52c all-in; 120 contracts across three price levels average 43.75c with a 2.07 fee; a 55% estimate at a 50c ask settles on 34 contracts and a 16.77 stake after four rounds of fee and size; a 59c ask against a 60% estimate carries no stake because the fee makes it 61c; a 50.00 budget buys 111 contracts for 49.91. Seventeen deliberate breaks of `bridge.py` (the fee dropped, the fee charged per share, the book not walked, ties ignored, an unknown fee treated as known, the budget ignoring the fee, and others) each made at least one test fail.

**Still limited.** Three behaviours are now written down, not changed. The first stake buys contracts at the ask price, so the fee comes on top of it (30.00 buys 60 contracts for 31.05); the budget step (`quote_at_size`) is the one that fits the fee inside the money. On an order that crosses price levels the Kalshi fee is worked out at the average price (2.07 in the example; level by level it would be 2.06), which has not been checked against how Kalshi bills such an order. A tie that pays half is counted as half a win when sizing.

## The tests stay out of the data folder (30 November 2026)

**What was wrong.** `iridium/config.py` reads `.env` and picks the data folder once, when it is imported. Run in the owner's folder, the suite appended to `data/launcher.log`, could write `data/install_funnel.json`, and handed the owner's Odds API key to any test that built its settings without naming one. No test was seen to open the real database or call the odds service, but nothing stopped one.

**What changed.** One piece of test setup (`private_desk` in `iridium/tests/conftest.py`) gives every test its own empty data folder and blanks every credential, both in the environment and in the settings object built at import. No application code changed.

**Judge.** `iridium/tests/test_tests_stay_private.py`, 2 tests: every default path (the data folder, the database, the funnel file, the launcher log, the source cache) is inside the test run's own folder; no setting whose name ends in key, token, topic, user or chat id holds a value. Run with a made-up key in the environment, the full suite passes and the data folder is not written to.

## Team names: exact, or reviewed (30 November 2026)

**What was wrong.** When a stats source (ESPN, the MLB stats API, the NHL API) did not list a team under the name The Odds API uses, the matcher took the most similar name it could find. Sharing half the words was enough, so "Los Angeles Clippers" could be handed the Lakers' numbers and "New York Rangers" the Islanders'. The same matcher sat behind the lookup of a cached team profile.

**What changed.** A team lookup now matches the same name (case, punctuation and accents aside) or an alias a person accepted for that source, and nothing else (`match` in `iridium/data/names.py`). A near miss is not matched: it goes on a short review list with the old matcher's guess as the suggestion, and the team shows no stats from that source until someone settles it. `python -m iridium names` lists the names waiting; `--accept N` makes the suggestion an alias for that source, `--reject N` drops it for good. The cached-profile lookup takes a partial name only when exactly one team has every word of it.

**What it does not do.** There is no screen for the review list yet, only the command. No aliases ship with the app: the first scan on a machine that reads these sources (the owner's, in `personal` mode) will list a few names to accept once. Player names for props still accept a similar name (`_find_player` in `iridium/stats/windows.py`); that is a separate change. Kalshi and Polymarket binding was already stricter and is unchanged.

**Judge.** `iridium/tests/test_team_names.py`, 18 tests: same-city teams and near spellings do not match; a near miss is listed once; an accepted alias matches from then on, survives a restart, belongs to its source and never invents a team the source does not list; a rejected one is not listed again; ESPN, MLB and NHL lookups each return nothing for a missing team; a missing team's neighbour is not shown as its profile; the command lists, accepts and rejects by number.

## The daily ledger hash (30 November 2026)

**What it is.** `python -m iridium ledger-hash` writes one line for the last finished UTC day: the date, the environment, the scheme name, the number of records and a SHA-256 over the opening fields of every decision, signal and paper order of the main record opened up to the end of that day (`iridium/engine/ledger_hash.py`). Replays are left out: they have their own run id and can be re-run. Because those fields are sealed and rows are never deleted, a finished day's hash never changes. Each run also re-checks every line already in the file and exits with code 1, naming the days, if one no longer matches.

**Why.** The seal stops the app. A published hash is what shows a reader that nobody went around the seal: an edited price, a removed row, or a row added later with an old date all change the hash for that day.

**What it does not do.** It publishes nothing and nothing runs it each day yet. The lines are kept in `ledger-hashes.csv` in the data folder; publishing means committing that file somewhere public, which is the owner's step. The quotes table is not part of the hash (each decision already carries its price and both clocks). A day that is not over is refused, because its hash would still move as records open.

**Judge.** `iridium/tests/test_ledger_hash.py`, 8 tests: only sealed fields are hashed; the hash survives reopening and grading; a past day is not changed by later records; one edited opening price changes it; a line is written once and then checked; a mismatch is reported, the old line is kept and the command exits 1; an unfinished day is refused. Full suite: 383 passed. By hand on a private demo database: a line was written, a second run matched it.

## The ledger is sealed (30 November 2026)

**What was wrong.** The Phase 0 audit found that nothing in the database stopped a decision's opening price, time or stake from being changed, or a row from being removed. The record was append-only by habit, not by construction.

**What changed.** The database now refuses it. Triggers on `decisions`, `signal_ledger`, `paper_orders` and `quotes` reject any change to a field that is written when the row is opened, and any delete. The only fields that can be written afterwards are the grade: the close, the CLV, the result and its version (`GRADED` in `iridium/data/store.py`). A column added by a later version is sealed unless it is named there. An upgrade of an older database lifts the seal inside its own transaction, retags the old rows as before, and puts the seal back. Opening a sealed database writes nothing.

**What it does not do.** A trigger stops the app and a slip of the hand. It does not stop a person who opens the file with a database tool and removes the trigger first. That is what a published daily hash of the ledger is for, and that is not built yet. The journal is the user's own notebook: it stays editable, and every edit is still logged in `journal_corrections`.

**Judge.** `iridium/tests/test_ledger_sealed.py`, 23 tests: 15 opening fields refused across the four tables, deletes refused, the grade still written, the seal present after reopening and covering a column added later, an older database upgraded and sealed, and a scan, settle and second scan inside the seal. They could not run before the change (the seal did not exist). Full suite: 375 passed. By hand on a private demo database: every command ran, five direct edits and deletes were refused, a grade write was accepted.

## After Round 16: the websites take the type rules (2026-11-30)

**Asked:** apply the type round to the connected websites, then merge.

**The app needed nothing more.** Round 16 (`8f7e79d`, with `46007ce` and `521ad55`) had already done every numbered item of the brief. Re-measured on a private demo instance at this commit with `docs/qa/type/shots.mjs`: at most 7 sizes and 3 weights on Opportunities, Markets and Performance at 1440 and 390; no horizontal overflow and no clipped text; fonts in 2 requests, 71,912 bytes (it was 205,724); all 34 odds on Opportunities the same width (`+161` and `-149` differ by 0 em). The one header that wraps, Beat The Close on Markets at 390, took three lines before the round too. 310 tests pass.

**The websites** (the separate site repository, branch `type-pass`, commit `fd68614`; not pushed, so the live site is unchanged until it is). An earlier pass on 28 Nov had moved the home page and `/beta` from Inter to Geist and most sizes onto the scale, and was left uncommitted. This finishes it:

| Page | Text sizes at 1440 / 390, before | After | Fonts |
|---|---|---|---|
| Home | 19 / 24 | 5 / 7 | embedded, as before; Geist Mono added for the worked example |
| /beta | 7 / 8 | 5 / 6 | 2 files from the site, 54.9 KB; it called Google Fonts (3 requests) |
| /prereg | 4 / 4 (two off the scale) | 4 / 4 | 2 files from the site, 71.9 KB; it named Inter and loaded nothing |

Weights are 400 / 500 / 600 for all Geist text; tracking is 0, `.05em` on the ALL CAPS labels and `-.02em` on display lines; line heights are 1 / 1.2 / 1.5; no page overflows sideways. Overpass Black stays as the display face only (24 px and up): card titles, step headings and list numerals that were Overpass 900 are Geist 600. `/demo` is built from the app and already carried the round. `docs/BRAND.md` records the rule for the sites.

**Not touched:** the old local preview bundle in `../website` (Inter and Overpass; the built `/demo` replaced it) and the unpublished landing draft in `../Marketing`.

---

## Kalshi order-book and trade logger (`kalshi-orderbook-logger`, 2026-11-27)

Sportsbook tools price a bet against a line. On an exchange the price you get depends on the order book, and Kalshi's API returns only the book as it is now, so depth history has to be recorded as it happens. This adds a logger for it. It reads public market data only (no account, no key), writes its own file and contains no order code.

| Item | What changed | Evidence |
|---|---|---|
| Logger | `iridium/engine/orderbook.py`: finds the open game-winner markets of the configured leagues, stores each series' fee settings, takes a snapshot of every logged market's book (10 best bids per side as received, total resting size) and polls its public trades. Every 900 s; every 120 s inside 3 h of the start; it stops at the start. `python -m iridium orderbook-logger` runs it alone, and `serve` starts it in its own thread when `KALSHI_LOGGER_ENABLED` is true (the default) and the desk is live. | `test_one_pass_stores_the_book_as_received_and_a_failed_window_becomes_a_gap` |
| Its own file | `data/orderbook.db` (WAL), next to the main database. The main database is opened read-only, to learn which games are tracked. Nothing is deleted or thinned. | same test |
| Asks from bids | The book has bids only. Raw bids are stored; a YES ask at X is a NO bid at 1 - X with the same size, worked out when the data is read. | `test_asks_are_the_other_sides_bids_seen_from_across` |
| Matching | A Kalshi game is matched to a tracked game only when both sides name its two teams and its start is within 90 minutes of the start Kalshi publishes. Two candidates, or none, leave it unmatched with the reason; nothing is guessed. | `test_a_game_matches_only_when_both_teams_and_the_start_agree`, `test_kalshis_published_start_decides_the_match_and_a_stale_expiration_does_not` |
| Trades | Stored under Kalshi's trade id, so a repeated poll never stores one twice. | `test_a_trade_polled_twice_is_stored_once` |
| Gaps | A failed request, a rate limit that outlasted the retries, or time with the logger off is a row in `gaps`. | first test above |
| All open markets | `KALSHI_LOG_UNMATCHED=true` also logs games no scan has seen yet. When a scan later adds the game the market is matched, and what was logged before is kept. | `test_history_logged_before_a_game_is_tracked_is_kept_when_the_match_arrives` |
| Status | Settings, Data Health: running or not, the mode, last snapshot, markets logged and matched, unmatched games with the reason, today's snapshots, trades and gaps, and the file size. | `test_the_status_says_which_mode_is_on_and_why_nothing_is_logged`; viewed in the browser |
| A test that failed on this line | `test_the_starter_size_is_what_a_new_desks_scan_actually_stakes_with` compared stakes across two demo scans, whose prices tick between scans. It now asserts the share of full Kelly each row is sized at. No staking code changed. | `test_newuser_sizing.py` (12) |

**Checked against the live API (2026-11-27, read-only).** No key was needed. 370 of 370 open game events carried a published start. The 25 games tracked on 25 and 26 November all matched their Kalshi event, none on the wrong side. One hour of logging 734 markets wrote 4 snapshot passes and about 171,000 trades (most of them history from before the run) with 0 gaps.

**Still limited.** Pregame only. With the default mode nothing is logged until a live scan has seen a game. No college game was tracked, so the college match rate is unmeasured. Disk use and snapshot timing during a busy evening are unmeasured. The logger runs only while `serve` or the command is running. Kalshi's terms for use in a paid product have not been confirmed in writing.

---

## Install funnel (IRI-70, `2cc1e9e`)

`iridium/features/funnel.py` stamps install started, first launch and first scan in `data/install_funnel.json` and the store; the stamps ride along in redacted diagnostics. Nothing is sent. A launch that fails before the UI can speak writes `START_FAILED.txt` with the reason and the fix.

---

## Overnight 26 Nov (`overnight-fixes`, merging `preclose-capture`)

| Item | What changed | Evidence |
|---|---|---|
| UTF-8 stdout | Piped or redirected output (`python -m iridium ... > file` on Windows' cp1252 console) is written as UTF-8 instead of failing on characters such as `−` and `·`. `.gitignore` now covers the embedded Python runtime files. | `test_cli_utf8.py` |
| Paper CLV tile | Performance, Paper Orders shows mean paper CLV against the close, with n, the median, the share that beat it and a 95% bootstrap range (none below 30 closes). It reads "No Qualified Closes Yet" until a close is graded. | `test_paper_clv.py` (4) |
| Close capture | `python -m iridium close-capture [--window-min 60] [--every MIN] [--dry-run] [--max-credits N]` fetches Pinnacle plus each row's venue for games with open live decisions or paper orders starting within the window. It stores the prices as ordinary quotes with no duplicates. The demo environment never fetches. Without a key it says so and fetches nothing. With `--every`, a failing pass does not end the loop. | `test_close_capture.py` (4), `test_close_capture_review.py` |
| Decision close grading | Decisions are close-graded with the pre-registered formula `q_close + line_adj − 1/d_eff` (power devig, 60 min). `d_eff` is the stored fee-inclusive decimal. The fee had been charged twice for Kalshi and Polymarket. A close needs complete Pinnacle quotes with plausible clocks. A grade is provisional before the start. At the start it is final for that start time; a postponement grades it again. `--window-min` widens only the fetch. `settle` grades started decisions without fetching. Ledger rows stay on the app's own window and devig, so Signal CLV keeps one definition. New columns: `decisions.close_ts`, `close_reason`, `close_commence`. | `test_close_capture_review.py` (12; every test fails on `bf3a001`) |
| Same-scan rule | Neither the ledger nor decisions accept a close from the scan that opened the row. The ledger looks only at scans of its own environment. | `test_ledger_never_closes_on_the_scan_that_fired`, `test_ledger_opening_scan_ignores_other_environments` |
| Tester walkthrough (IRI-115/117) | README step 5 and the last line of `install.py` point at the Iridium shortcut, not one of the five files called Iridium. The install check prints one banner and one "Done.", and says "ODDS_API_KEY missing" means demo mode. The unit field is labelled "Unit: One Normal Bet ($)". The first save says to press Scan, not "Scan again". README step 7 no longer says the $30 plan is plenty for all-day scanning: 20,000 credits are about 20 default scans a day. | `test_tester_walkthrough.py` (4) |
| Docs refresh | Version, test count and setup time are refreshed. The zip is named `iridium-<version>.zip` everywhere, `START_FAILED.txt` included. A scan costs 33 credits (27 odds + 6 scores, `scan.estimate_credits`). The docs say the tests are in the source repository, not the zip. | `test_start_failed_names_the_real_zip_file` |

Full suite: 252 passed. The review behind the close-capture fixes is IRI-112.

---

## After Round 16: paper orders against the close (2026-11-25)

**Gap:** `paper.report()` never read the close, so a paper record could not show whether it beat it.

**Fix:** `paper.close_report()` joins `paper_orders.decision_id` to `decisions` and reports, per environment and run: orders, orders with a qualified close (`close_status='qualified'`, the ledger's meaning), mean and median CLV, share above zero, and a 95% bootstrap interval on the mean (2,000 resamples, set seed). Under 30 qualified closes the interval is "not enough data". Performance, Paper Orders shows it as one tile with n; the "?" help has one entry (`paper_clv`).

**Evidence:** `test_paper_clv.py` (3 tests; fail before, pass after). Full suite 234 passed (231 before). **Since corrected:** at this commit nothing wrote `decisions.close_fair`, `clv_points` or `close_status`. Close capture (the "Overnight 26 Nov" entry above) now writes them.

---

## Round 16: the type round (0.11.0, 2026-11-20)

The interface's typography, retuned as one system instead of 278 separate decisions. The face is Geist again, with Geist Mono for figures; the brief asked to "keep Geist", but the interface had been Source Sans 3 since Round 12, so this is a change of face as well as a tuning. Nothing in the engine, the server or the data changed. The rules are written down in `docs/BRAND.md` (Type), which had named Inter.

| # | Item | What changed |
|---|---|---|
| 1 | Fonts | Source Sans 3 (170 KB) and the one static Geist 800 file (36 KB) are replaced by two variable files, Geist 1.9 and Geist Mono 1.9 (`geist` npm 1.9.2), subset with pyftsubset (`--layout-features=*`; Latin and the interface's symbols) to 37.6 KB and 34.3 KB. One `@font-face` each, weights 100 to 900, `font-display:block`; `index.html` preloads the Geist file. `docs/qa/type/build_fonts.py` rebuilds them. `LICENSE-geist.txt` stays; the Source Sans licence left with its font. |
| 2 | Sizes | 25 text sizes (8 to 34 px, six of them half-pixels) are mapped onto eight: 11 / 12 / 13 / 14 / 16 / 20 / 24 / 32, as `--fs-*` tokens. The `font-size-adjust` that made Source Sans read like Geist is gone with it. Inline sizes in the page scripts were moved onto the same tokens. |
| 3 | Weights | 400, 500 and 600 only. Every 700 and 800 became 600, including the browser's own bold on `b`, `strong` and `th`. The hero tile is 600 like its neighbours and is set apart by its gradient, not by size or weight. |
| 4 | Tracking and capitals | 30 tracking values became three: 0, `.05em` with `font-feature-settings:"case"` on ALL CAPS, `-.02em` on figures of 20 px and more. All in em. Capitals are kept for table headers, the small labels over a group or a value, and book codes; form labels, venue-class chips and one sentence in the depth table are no longer capitals. |
| 5 | Figures | `tabular-nums` came off `body`. Number cells, odds, price chips, the odds grid, the ladder's prices and chart axes are Geist Mono, tabular, right-aligned, 13 px beside 14 px text, with the plain zero. Notes, chips and headings inside a number cell stay in Geist. A negative is drawn with the true minus sign by a rule added to both font files: the text stays `-110` (copy, parse, export and tests are untouched), the glyph is U+2212; dates, records and "No-Vig" keep their hyphens. EV is two decimals everywhere (`−1.00%`, not `−1.0%` beside `−0.08%`), so a column has one precision. |
| 6 | Body | `text-rendering:optimizeLegibility` removed; `font-synthesis:none` added; headings wrap balanced; 14 line heights became four (1, 1.2, 1.4, 1.5). Fallback stack: `Geist, "Segoe UI", -apple-system, Arial, sans-serif`. |
| 7 | The investor overview | `overview.html` uses the same Geist file and scale (it loaded the 170 KB Source Sans file for one page), with running text held to 72 characters a line. |

**What Geist cost, and where it was paid back.** Geist sets about a tenth wider than Source Sans did at the same x-height. Left alone that wrapped two table headers ("Beat The Close", "Avg. Signal CLV (pp)"), cut the phone's page title, truncated 23 of 24 team names on Research and made Markets 16% taller at 1024. Corrected by: compact tables at 8 px a side (was 10); the odds grid's cells at 4 px a side and 58 px minimum (was 8 and 64) with team names at 13 px; table text one step down the scale under 1280 px; the phone's page title at 16 px; rail labels at weight 500.

**Measured** (`docs/qa/type/shots.mjs`, before and after on the same private demo database: demo scan, presentation dataset; pictures and the full numbers are in `docs/qa/type/`).

| | Before | After |
|---|---|---|
| Font requests, bytes | 2, 205,724 | 2, 71,912 |
| Distinct sizes: Opportunities with the panel, Markets, Performance at 1440 | 12, 10, 13 | 6, 6, 7 |
| The same at 390 | 14, 10, 13 | 7, 5, 6 |
| Distinct weights on each of those pages | 5 | 3 |
| Most sizes on any of the seven pages, at 1440, 1024 and 390 | 14 | 7 |
| Width of `+150` against `-110` (31 odds on Opportunities) | differ | equal (0 px) |
| Signed figures of equal length in one column ("+0.50 pp", "-0.19 pp") | up to 2.9 px apart | 0 px |
| Table headers on two lines at 1440 (Performance) | 0 | 0 |
| Horizontal page overflow, seven pages at three widths | Opportunities at 1024 only (66 px) | the same one, unchanged |
| Team names cut on Research at 1440 / 1024 / 390 | 10 / 7 / 2 | 9 / 4 / 3 |

Every number column on the three pages is one family, one weight and one count of decimals, and ends at the same pixel.

**Not done, and why.**
* **The marketing site and the beta landing page** (`../website`, `../iridium-beta-landing.html`) are not on this computer, so they are untouched. The system is two files and the Type section of `docs/BRAND.md`; it carries over as written.
* **Title Case stays.** The brief asked for sentence case outside capitals. Title Case for short labels is the house style and lives in the copy itself, in the scripts and in the checks that read it; changing it is a copy round, not a type round.
* **Display values are not monospaced.** Tile values, Home's P&L and the panel's summary are Geist with tabular figures. Those slots also hold words ("9 Min Ago", "Fresh"), and a monospaced comma opens a hole in "$1,000" at 24 px. Mono is used where figures are compared: columns, odds and axes.
* **Geist's `case` feature is small.** It is switched on wherever capitals are, as asked, but in Geist 1.9 it only moves four glyphs; it does not raise hyphens or colons.
* **Percentages and probability points keep their precision rule** (a value that would round to zero gets the decimals it needs). Only EV was made uniform.
* **Costs.** One more calendar figure is cut on the phone Journal (4, was 3: the minus sign is wider than the hyphen), and Opportunities on a phone is 6% taller (the 11 px floor replaces 9.5 to 10.5 px labels).

### Evidence

* **Tests:** 227 pass, as before the round (run on the round's own commit plus only these files).
* **Fonts:** the minus rule was checked in HarfBuzz on 15 strings in each file, with and without `liga` / `calt` / `tnum` (30 of 30 as intended); in Geist Mono `+150` and `-110` have the same advance.
* **Browser:** `docs/qa/type/shots.mjs` (numbers above); a sweep of all seven pages at 1440, 1024 and 390 for overflow, clipped and truncated text; `signature/polish.mjs` 19 of 21, the two that fail being the two recorded in Round 15 (its two font checks now assert Geist and Geist Mono).
* **Changed outside the brief's list of files, each for a reason above:** `css/pricepath.css` (4 sizes), `overview.html`, eleven page scripts (inline sizes and weights, the chart's axis font, EV decimals: 32 lines in all), `docs/qa/signature/polish.mjs` (2 assertions).

---

## Beta Ledger export (IRI-69, 2026-11-21, branch `beta-ledger-export`)

- `iridium ledger-export`: an opt-in export, off by default, of every live paper order with the fields set by the pre-registration (`docs/prereg/CLV_PREREGISTRATION_2026-11-21.md` section 9). It writes `data/exports/*.jsonl`, uploads nothing, and runs weekly after a live scan once consent is on. Spec: `docs/LEDGER_EXPORT.md`; consent text: `docs/BETA_TESTERS.md`.
- Paper orders now keep the inputs behind their fee-inclusive price (`open_price_raw`, `contracts`, `fee_rate`, `fee_multiplier`, `venue_fee`) and the start time known at the open (`commence_at_open`). These are new columns, added by migration; older orders keep nulls and are never back-filled with guesses.
- `iridium ledger-merge`: turns testers' files into one row per distinct selection (`event_id|market|side`), pools the Pinnacle close across installs, qualifies it under the pre-registered rules and writes `ledger_selections.csv/.json`, the table the Ledger page reads.
- Verified by `test_ledger_export.py` (18 tests) and `test_ledger_merge.py` (19 tests), written before the code.

**Source cache check, brought over with the licence gate (written 2026-11-21 on the props line, where the sweep it describes was run).** One real sweep of the 10 NFL games of 22 November, in commercial mode, into a throwaway database: estimated 200 credits, billed 200. 30,964 prices stored from 13 books (9 sportsbooks and Kalshi, Polymarket, Novig and ProphetX through `us_ex`) across the 10 requested markets, every one with a book clock; staleness p50 105 s, p90 112 s. 297 of 297 player names bound (100%), none queued. The sweep also showed a defect the recorded tests could not: the on-disk source cache held a non-gzip body under `players.csv.gz` (written by a test with a stand-in network), so the league player table loaded empty and every player got a hashed ID. The cache now refuses a body that is not the file type its name says and never serves such a file, and the tests keep their source cache in a temporary folder (`test_a_body_that_is_not_the_named_file_type_is_never_cached_or_served`, `iridium/tests/conftest.py`). With the table loaded, the same 297 names bind 295 to a league ID (99.3%) and 2 to a hashed ID; every bound player's team is one of the two in the game, and 9 spelling variants ("Chris Godwin" / "Chris Godwin Jr.") join correctly. One player appears under two names at different books ("Zonovan Knight" and "Bam Knight") and is not joined: a nickname needs a hand link. 454 rows (1.4%) were dropped with the reason `price_not_above_1` and counted in Data Health; which books sent them was not recorded.

**Still limited.** Only the NFL has both a league player-ID table and a stat source this build may use; NBA, WNBA, NHL, MLB and soccer props are stored, shown and compared but stay "pending" after the game, and their players have hashed IDs. The college adapters follow the documentation and were not checked against a live response. Kalshi's own prop contracts (personal mode) were built against the documented shape and synthetic payloads; no real Kalshi payload was recorded. Venue rows from the feed are indicative, so they never feed a fair price. Most registry fields for sportsbooks, and several for venues, are "unknown" until the contract text is read. The chance that a player leaves a game early is not modelled, and there is no injury or lineup feed for did-not-play risk. Demo Over/Under props carry no book clock, so the demo board shows them as "no current line"; demo NBA has no Yes/No rows. The app version was not changed.


---

## Round 17: player props, Yes/No markets and grading (branch props-kalshi-coverage, 2026-11-21)

Props were a 12-hour blob per game with one fetch time, matched to players by name with a rule that depended on Python's hash seed, shown for Over/Under only, never graded, and fetched with no budget. This round puts props on the same footing as game prices: every quote stored with its clocks, every player bound to an ID, every price reduced to the exact statement it is a bet on, every finished proposition graded from a source whose terms allow it, and every credit planned before it is spent. The signal, devig, EV, Kelly, staking, board and ledger maths are unchanged, and props still get no stake, no Kelly size, no decision row and no paper order.

| What | Before | Now |
|---|---|---|
| Name matching | Team and player matching used set iteration, so the same input could bind differently from run to run; "Will Smith" and "Will Smith Jr." could merge. | One deterministic matcher (`iridium/data/names.py`, `players.py`): accents folded, shared place names and school phrases handled by rule, ties bind nothing. |
| Player IDs | None; a prop row carried a name. | A crosswalk (`players`, `player_aliases`, `player_unmatched`). NFL players get the league's own ID from nflverse; other leagues get a stable hashed ID. A name that cannot be bound with confidence goes to a review queue: Settings > Data Health shows how many are waiting, and `/api/players/unmatched` and `/api/players/link` list them and link one by hand (there is no screen for the linking step yet). |
| Prop credits | A click fetched whatever the button listed; nothing limited automated use. | One planner (`iridium/engine/propcredits.py`) prices every call first (markets × regions per game), refuses a call that would pass `CREDITS_RESERVE`, and runs an automated sweep only inside `PROP_DAILY_CREDITS` (default 0 = off). Estimated and billed credits are stored for every call. |
| Prop storage | One cached blob per game for 12 hours, with a single fetch time. | `prop_quotes`: one row per book, market, player, side and line per sweep, with the book's clock and the capture time. Freshness is worked out when read, with the function game quotes use. History and the close come from the record. |
| Yes/No props | Not shown. | Anytime / first / last touchdown, first basket, double-double, goal scorers: both sides shown, or "No side not offered at <book>". Alternate ladders are shown as ladders. |
| Comparing a book with a venue | By market name. | By canonical proposition (`iridium/markets/propositions.py`): Over 1.5 touchdowns equals "2+", a whole-number line is flagged "push state differs", a scalar or band contract is never matched to an over/under. |
| Venue rules | A fee model per venue. | A market-type registry (`iridium/markets/registry.py`): contract terms, settlement source, correction rule, did-not-play and early-exit rule, overtime, expiration, fee, per venue and market type. An unread field says "unknown". |
| Venue binding | The first market of a venue event stood for the game; a three-way soccer event could bind the wrong side. | The EVENT is bound by teams and start time, then each market is its own contract (moneyline, spread, total, draw), each with its own side. The three bind tests that were expected failures now pass. |
| Grading | None for props. | `prop_results` (official stat per player per game, versioned) and `prop_grades` (win / loss / push / void / fair price / pending with a reason, per venue). Kalshi rows grade on the stat at the venue's expiration and ignore later corrections; sportsbook rows are labelled "book rule unverified". A journal prop bet settles through the same grade. |
| Prop CLV | "unavailable" for every prop bet. | The last two-sided quotes before the start at the bet's own line, vig removed; otherwise a reason code (`no_close_at_line`, `one_sided_close`, `player_unbound`, ...). |
| The props board | An Over/Under table on the Lineups tab. | Over/Under and Yes/No sections with two clocks and a freshness mark on every price, the fee and rule on every venue row, line history, grades, the journal bets on the game, and hit rates written as "62% (5/8)". Works on a phone without sideways scrolling. |
| Data Health | Game-quote staleness and source failures. | Also prop staleness (p50 / p90), credits estimated against billed, dropped rows by reason, the unmatched-name queue, and a log of books and markets that left the feed ("suspended?" for 15 minutes, then "removed", or "returned") and markets seen for the first time. |
| Schema | Version 5. | Version 6: eight tables and two columns added, no existing row touched (see MIGRATION.md). |

**Verified by.** `test_props_end_to_end.py`: one NFL game replayed through the real planner, HTTP client, parser, crosswalk, board, journal and settlement job, with the network replaced by a recorder. Its scorecard: 7/7 synthetic players and 80/80 recorded names (100%) bound with no wrong bind; 56 prices each with two clocks and a status, 34 best prices all fresh, and three hours later all expired and none offered as best; 33 Yes/No entries, 3 two-sided and 30 saying the No side is not offered; every venue row with a fee and a rule; CLV for the journal bet at the closing line and `no_close_at_line` for the bet at another line; 54 propositions graded with source, version and rule, the Kalshi rows pending until the venue's expiration; 42 credits estimated and 42 billed inside the budget; matching identical for hash seeds 0 to 20; no request to a Kalshi or Polymarket host in commercial mode and none at all in demo mode. Per phase: `test_matching_determinism.py` (2), `test_crosswalk.py` (8), `test_prop_credits.py` (8), `test_props_pipeline.py` (10), `test_props_yes_no.py` (10), `test_registry.py` (8), `test_venue_bind.py` (3), `test_prop_grading.py` (6), `test_propboard.py` (3), `test_feed_presence.py` (5). In the browser: `docs/qa/props/check.mjs`, 63 of 63 checks on desktop and phone with no script errors.

**Still limited.** Only the NFL has both a league player-ID table and a stat source this build may use; NBA, WNBA, NHL, MLB and soccer props are stored, shown and compared but stay "pending" after the game, and their players have hashed IDs. The college adapters follow the documentation and were not checked against a live response. Kalshi's own prop contracts (personal mode) were built against the documented shape and synthetic payloads; no real Kalshi payload was recorded. Venue rows from the feed are indicative, so they never feed a fair price. Most registry fields for sportsbooks, and several for venues, are "unknown" until the contract text is read. The chance that a player leaves a game early is not modelled, and there is no injury or lineup feed for did-not-play risk. Demo Over/Under props carry no book clock, so the demo board shows them as "no current line"; demo NBA has no Yes/No rows. The app version was not changed.

---

## Round 16b: licence interface hardening (ui-props-trust, 2026-11-21)

Product review of Phase L items 4, 5, 7 and 8 on branch `ui-props-trust`. The backend gate in round 16 already returned no crest URLs; the interface could still emit an `<img>` if an old scan or a future regression put a URL in `/api/logos`.

| What | Before | Now |
|---|---|---|
| Crest / league mark rendering | `crest()` and the league bar still preferred a remote image when a URL was present. | Always the neutral monogram and plain league name. Settings league checkboxes are text only. |
| `/api/logos` | Could pass through `windows.*.logos` from a cached scan. | Monograms only; `url` and `urls` are always empty. |
| Providers copy | Settings still listed ESPN, MLB Stats API, NHL API and Baseball Savant as the game-log path. | Commercial wording: licensed adapters first; gated hosts named as not used. |
| Event trademark names | Already absent from interface copy. | Pinned by `test_no_league_event_trademark_names_in_interface_copy`. |

**Verified by.** `iridium/tests/test_licence.py` (extended): no `crest`/`lgimg` `<img>` in interface JS; `/api/logos` returns no URLs; no March Madness / Final Four / Sweet 16 / Super Bowl in interface copy or product docs.

---

## Round 16: the licence gate (0.11.0, 2026-11-20)

Iridium is about to be sold, and a terms review on 2026-11-19 found that several feeds it read forbid commercial use, gambling-related use or automated access. This round makes the paid build run only on sources whose terms allow it, and makes that provable in the code. It is engineering that follows a terms review; it is not legal clearance, and nothing in the code, the docs or the interface says a source is licensed.

| What | Before | Now |
|---|---|---|
| Source registry | Hosts were scattered across the adapters. | `iridium/data/sources.py` lists every host, what Iridium takes from it, its status, attribution text, retention rule and the date its terms were read. `docs/DATA_LICENSES.md` is the same table for people, generated from it. |
| `LICENSE_MODE` | none | `commercial` (the default, and what a release runs) or `personal` (the owner's machine). In commercial mode a source that is not allowed makes **no request at all**: the check runs inside the HTTP client before anything is sent, and a host that is not in the registry is refused in both modes. |
| Gated in commercial mode | ESPN, MLB Stats API, Baseball Savant, NHL API, and Kalshi's and Polymarket's own APIs were called on every live scan. | None of them is called. Kalshi and Polymarket prices still arrive through The Odds API (`us_ex`), labelled indicative. The adapters are kept, so each can return with one line if a licence or written permission arrives. |
| What a gated screen shows | n/a | One sentence in the game's coverage block and on the team page: what is missing and why, with the date the terms were read. No demo data, no padded sample, no silent fallback. |
| Allowed sources added | none | One adapter each: nflverse (NFL records with closing lines, every skill player's game log, player IDs), CollegeFootballData and CollegeBasketballData (need a free key each), Retrosheet (MLB past seasons, with its notice), Lahman (last season's team totals from a folder you supply), National Weather Service (forecast at open-air venues). |
| Crests, league marks, sportsbook logos | Loaded from ESPN's image host; one NCAA mark bundled. | None shown and none bundled. The neutral monogram and the plain-text name are used everywhere. |
| Credits and notices | A responsible-use paragraph in the README. | Settings > Credits And Data Sources prints every attribution line word for word and lists what this build does not use. The five notices (information only, age, 1-800-GAMBLER, unofficial and possibly delayed data, names used for identification only) are in the app and the README. |
| Connectivity checks | The doctor pinged ESPN and the MLB Stats API. | They ping a source the build may use (nflverse in commercial mode). |
| User-Agent | `Iridium/0.3 (...)` | The real version, what the app is, and your contact address when `CONTACT_EMAIL` is set. |

**Verified by.** `iridium/tests/test_licence.py` (9 tests): the network is replaced by a recorder, so a host is in the record only if Iridium really tried to reach it. A full four-league commercial scan reaches `api.the-odds-api.com` and no gated host; the same scan in personal mode reaches ESPN, the MLB Stats API, the NHL API, Kalshi and Polymarket, which shows the gate is what stops them. Every host named anywhere in the code has a registry row. Every attribution line is on the Credits screen word for word. None of the six words the copy rules ban appears in interface copy or docs. `iridium/tests/test_licensed_sources.py` (8 tests): nflverse against real files cut down to two teams; the other adapters against payloads in their published or documented layouts.

**What commercial mode loses.** NBA, WNBA, NHL and soccer have no team records, player game logs or hit rates, and the baseline models for those leagues have no inputs. MLB has past seasons only: no probable starters, pitcher patterns, batter logs or zone maps. Prediction-market order books (executable asks with size, the depth view) are off, so a venue price is indicative and never carries a stake. `docs/DATA_LICENSES.md` has the table by league and screen, and the paid vendors that could fill each gap (none is built until one is bought).

**Still limited.** The CollegeFootballData and CollegeBasketballData adapters follow the documentation; no key was available to check a live response. The Lahman licence name is the one in the database's readme and was not re-read. The optional AI explanation (your own Anthropic key) is left on in both modes and is listed as an open decision. A lawyer has not reviewed any of this.

---

## Round 15: the improvement round (0.11.0, 2026-11-19)

Ten numbered items from the improvement brief, each checked first against what Iridium already did. One commit per item; item 6 needed none.

| # | Item | What was there, and what is new | Commit |
|---|---|---|---|
| 1 | The 1-star method | **New.** `docs/COMPLAINTS.md`: 159 public negative reviews and complaints about OddsJam (82) and Outlier (77), read 2026-11-19, grouped and counted, with short excerpts in the reviewers' own words and what Iridium does about each, stated only where true. Top four: the picks lost (56), billing and refunds (50), price (28), support (28). The caveats lead: these are the unhappy few, nothing was verified, and the pooled ranking hides a split. The landing page lead and the Reddit hooks built from it are outside this repository (`../iridium-beta-landing.html`, `../launch/scan-drafts.md`) and are not published. | `8522e50` |
| 2 | Learn mode | **New.** Four lessons (no-vig, EV after fees, closing-line value, Kelly sizing), three short paragraphs and three questions each. Every answer is graded at once and the right one explained; the best score per lesson is kept in the browser. Offered once on Home after first-run setup (Start, Not Now) and always in Settings > Help. The examples are arithmetic; no lesson says a bet wins. | `ea37479` |
| 3 | Why testers stop | **New.** After 7 days without a scan the next launch asks once, one tap: too hard to set up, missing a feature, didn't find value, or other (one text line). Never before a first scan, never twice in 30 days, answered or not. Answers stay in the local database and ride along in the sanitized diagnostics a tester copies into feedback (`GET /api/away`, `POST /api/away`, `iridium/features/away.py`). | `b34c33d` |
| 4 | Pressure-test this bet | **Extended.** The detail panel's Explain (now Pressure-Test) leads with three parts in order: the thesis, the strongest counterargument, what would change the call. All three are built from the decision's own timestamped inputs and cite them. The counterargument is a recorded signal the other way, then the width of the edge ("if the true chance is 37.8% and not 40.2%, this price is worth nothing"); the last part gives the price and the reference level where the edge is gone, and what would lift each block. It never tells anyone to bet. | `cfd6731` |
| 5 | Depth view for Kalshi and Polymarket | **New.** In the detail panel under the venue ladder: the size at each price near the ask, the running total, and two EV figures after fees (the contracts at that price alone; the whole order filled down to it). The level where net EV turns negative is marked in words. Computed on the server from the asks stored with the scan, with the venue's own fee at that size (`GET /api/depth`, `iridium/features/depth.py`). A price that was only displayed has no depth and says so; an unknown fee shows no EV. The demo feed reads no order book, so in demo the section explains that and shows no invented sizes. | `2003490` |
| 6 | Expanding rail labels | **Already there; nothing changed.** The rail is not icon-only: every page's name is shown under its icon at all times, for every user, and the phone bar labels its items too. Hover-only labels would show less than this. | none |
| 7 | The last three UI tips | **Mostly there; finished.** Shortcut hints were already shown where they act (rail tooltips, command menu rows, the Undo message); new: `?` opens one list of every shortcut (also in Settings > Help and the command menu), and close buttons say Esc. Stale-while-revalidate already existed (a page draws its last copy at once and re-reads behind it); new: the top bar says Updated Just Now for eight seconds when that re-read changed what is on screen (ticking price ages do not count). Hit areas: touch screens already had 44 px; new: with a mouse, the 16 px ? beside a term and Copy get a margin. | `0c6fe09` |
| 8 | Stale help text | **Corrected.** Settings > Data Connections > Providers And Setup pointed to `.env` and a restart; it now points to the key field on the same card and says which two things are still set in `.env`. | `bde4018` |
| 9 | Security pass | **Checked against the ten-item list; five gaps corrected, each with a test.** (1) An id that is not a number (journal, watches) was a 500 quoting the failed `int()`; it is now simply not a route (404). (2) A stake, units or line of NaN, Infinity or 1e300 was stored and broke every total after it; refused now, with a ceiling on stake and line and notes cut to 2,000 characters. (3) A setting of Infinity was stored and NaN wiped the bankroll to 0; ignored now, amounts and exposure limits kept in range, My Books takes book keys only. (4) The language-model request now marks the packet as data and tells the model never to follow text inside it. (5) `.env` and `data/` were kept out of git by this clone's local exclude file only; the repository now has its own `.gitignore` (and the local rule `data/`, which would also have hidden new files in the code's own `iridium/data` package, is anchored). Already covered, now pinned: a script in a name is drawn as text on all 19 screens tried; unknown ids are 404; no admin page and no file by guessing; the key is in no answer; no upload exists; the release zip is an allow-list; no request text becomes SQL. | `f028fa5` |
| 10 | Visual hierarchy | **Changed (size, weight and tone only).** Home's This Month leads with P&L. A board row and a phone card lead with Net EV; the no-vig probability is set as the reference it is. On a phone card EV has its own line and the Record button no longer covers the end of the stake (a defect from Round 14). `docs/BRAND.md` names the voice archetype (the Sage), the font pairing (Overpass Black with Inter) and the one-number rule. | `946994f` |

**How it is built.** One module per item (`iridium/features/*.py`, `iridium/dashboard/static/js/features/*.js`), added by its own commit and reaching the pages through named slots or lines no other item touches. Each commit was trial-reverted alone on the finished branch: clean, the remaining tests passing, the app still starting and drawing all seven pages. Standard library only; no dependency was added.

**Rules kept.** Demo and live never mix. A stale, unverified or unknown-fee price still never gets a stake (the depth view shows no EV when the fee is unknown and no sizes when no book was read). Nothing claims the picks win. Iridium still never places a bet. Everything was tested on private demo instances; no real key or data folder was touched.

**Also done, outside this repository (not published).** The landing page (`../iridium-beta-landing.html`): the complaints lead, a section with the age statement, a privacy summary and the terms of the beta, and the version chip. The marketing site (`../website`): an 18+ line and one-sentence privacy and terms in the footer. Drafts in `../launch`: reels and Reddit posts ending "comment SCAN" (revised once after a six-reader skeptic panel) and a plan for a launch teaser video.

**Not built, and why.**
* **Live progress on open bets.** Iridium fetches final scores at scan time, not live scores, and no live player statistics at all, so a progress bar would read "no live data" for every prop and almost every total. Building it means a new live feed, not "the scores Iridium already fetches".
* **A board kept across reloads.** A board read back from disk could show a stake on a price that has since gone stale; the copy is kept in memory only.
* **Synthetic order books in demo.** The demo feed displays prediction-market prices without a book, exactly as a live feed without book access would; inventing sizes would break the rule that demo shows what the product really does.
* **A version bump.** Nobody has received 0.11.0 yet (no testers), so the number stays.

### Evidence

* **Tests:** 227 pass (105 before this round). New: `test_features_away` 16, `test_features_pressure` 13, `test_features_depth` 9, `test_security_pass` 84.
* **This round's browser checks:** `docs/qa/improve/check.mjs` on a fresh private demo instance, 118 of 118 (one file per item in `docs/qa/improve/checks`).
* **Older suites, each on its own private demo instance:** `newuser/check.mjs` 90 of 90, `flow/check.mjs` 7 of 7, `signature/features.mjs` 49 of 49, `signature/apple.mjs` 13 of 13, `signature/check.mjs` 68 of 68, `signature/stress.mjs` 0 findings in 45 states, `motion/check.mjs` 23 of 23, `restore/check.mjs` 33 of 33, `interaction_qa.py` 100 of 100, `pricepath/qa.js` 72 of 72. `signature/polish.mjs` 19 of 21: the two that fail (unavailable values drawn quietly on Performance; "No Closes Yet") fail the same way on master with the same setup, so they come from the test desk's thin history, not from this round. Three of these suites run on desks saved weeks ago; the new "why did you stop scanning" question opens on such a desk, as designed, so it was marked as already asked before they ran.
* **Before and after:** `docs/qa/improve/shots/hierarchy-*.png` (Home and Opportunities, desktop and phone).
* **Not verified:** a real key or a live scan (so the depth view has only been seen with a book supplied by the test, and the language-model path only with the request intercepted); a physical phone; the landing page in a browser other than Edge.

---

## After Round 14: the moving background no longer shows pixels (2026-11-16)

**Reported:** stairs along the edge of a form of light, and blocky grain, while the background moves.

**Cause:** `js/flow.js` drew the light at a quarter of the window size and let the browser stretch it. A form's edge can be three drawn pixels wide, and on a sharp (2x) display each drawn pixel covered an 8 by 8 block of screen pixels, so the edge showed as steps and the anti-banding grain as blocks. Measured on the steepest diagonal edge: a step of 8 brightness levels (of 74) between neighbouring drawn pixels.

**Fix:** drawn at half the window size (four times the drawn pixels; the same measurement gives a step of 4 over blocks a quarter the area). A very large window is capped at 600,000 drawn pixels and never goes below a quarter. A machine that keeps missing frames (gaps of 60 to 250 ms) drops back to a quarter by itself; a longer gap is the browser throttling a covered or background window and is not counted, or a hidden window would have lowered the quality for good.

**Evidence:** `docs/qa/flow/check.mjs` 7 of 7 (sizes at desktop, phone and a 2560 x 1440 window; the fallback; the throttled window), `docs/qa/motion/check.mjs` 23 of 23, unit tests 105 of 105. In the owner's preview the canvas holds at 512 x 384 for a 1024 x 768 window. **Not verified:** the cost on a weak integrated GPU (the fallback is the guard), and the look on a 1x display.

---

## Round 14: the new-user round (0.11.0, 2026-11-15)

Ten fixes for someone who has never used a betting tool, taken from the complaints in the 1- and 2-star reviews of four competing tools (the brief quotes the counts; the report it cites, `research/competitor-reviews/REPORT.md`, is not in this repository). Before anything was changed each item was checked against what Iridium already did; "already there" below means nothing was rebuilt, only made easier to find.

| # | Fix | What was there, and what is new | Commit |
|---|---|---|---|
| 1 | Honest expectations on first run | **New.** The first-run dialog opens with three plain points, shown once: a good bet still loses often; a short record (under a few hundred bets) proves little; beating the closing line is not profit. "What To Expect" on Performance and Journal opens the same three. The links follow the Definitions switch. | `7b514cd` |
| 2 | Sportsbook limits | **New.** A short note in setup and in the detail panel says books limit accounts that win, sometimes within days. Settings > Profile has **Limited Books**: a ticked book's rows lose their stake at once (the board's read-time overlay), the next scan never uses its price (`markets.bridge.allowed`), and the Lens's venue ladder leaves it out. Research still shows it: that page is the market, not a suggestion. | `a669839` |
| 3 | The cost, with no surprises | **Partly there** (the per-scan estimate and the reserve refusal existed). **New:** setup and Settings say Iridium is free in the beta with no subscription and no card on file; they show what a scan of the chosen leagues costs and how many scans the feed's free 500 a month cover; a live scan that needs more than is left, or would break the reserve, stops and says so before it starts. `GET /api/cost` is arithmetic: it makes no request and spends nothing (a test fails if it tries). | `80857a0` |
| 4 | Go live without editing a file | **New.** "Paste your Odds API key" in setup and Settings. `POST /api/key` refuses anything not key-shaped, checks the key with The Odds API (`GET /v4/sports`, which costs no credits), writes `ODDS_API_KEY` to `.env` leaving every other line as it was, and switches the running app to it. The key is never logged, echoed or put in an error, and goes nowhere but `api.the-odds-api.com`. The route needs the session token. `IRIDIUM_ENV_FILE` names the file to write, so tests and private instances cannot touch a real key. | `b40745a` |
| 5 | Your history is yours | **Already there:** Journal, history and CSV export worked with no key, in demo and live. **New:** `tests/test_newuser_history.py` pins it (75 bets over a year recorded, read and exported whole in both environments with no key; no journal route answers 401, 402 or 403; losing a key later loses nothing), and one line on the Journal says so. | `e669b8b` |
| 6 | Record a bet fast | **Partly there** (Record Bet was prefilled, in three taps). **New:** a Record button on every board row and phone card opens the form filled in from that row with the cursor in the stake: Record, the stake, Save. The form says Iridium never asks for a sportsbook login. | `79a950f` |
| 7 | Never a blank screen | **Partly there** (every page had an empty state; checked on a brand-new install). **New:** every error state says what to do next and has Copy Diagnostics; the install check runs on first launch and shows what is wrong in plain words with the fix (Settings has Run Check); "No Scan Yet" says what a scan is. **Bug found and corrected:** a prediction-market price with no published size carried an unbounded "available" amount, written as `Infinity`, which is not JSON, so the browser refused the whole board. Responses now send an unbounded or undefined number as null (`server.finite`). | `3c098a2` |
| 8 | Every zero stake explained | **Mostly there** (short reasons on rows, full sentences in the detail panel). **New:** with Definitions on, the row says it as a sentence with its own numbers ("Price is 47 min old, too stale to bet"; "No edge at this price: needs +124 or better"); a phone card, which said only "Stake 0", gets the same; the detail panel shows each constraint's reason code under its sentence. | `8651c3f` |
| 9 | A safer starting size | **New.** A desk that has never finished setup sizes with one-eighth Kelly and a 1.5% max bet, half the standard. The two numbers are fields in setup and Settings > Edit. Order, first match wins: the user's own; `.env` when it sets them; the starter size for a new desk; the standard size. A desk that finished setup before this version is not new and prices exactly as before. `.env.example` no longer sets the two values, or every new install would have counted as having chosen them. | `430383a` |
| 10 | Support in sight | **Partly there** (Feedback in Settings, a dead end with no contact address set). **New:** Send Feedback and the beta Discord link at the foot of Home, in every error state and in Settings, with one sentence: "A real person reads every message. Replies are not instant." Feedback copies the sanitized diagnostics and says where to post them. `DISCORD_URL` and `SUPPORT_NOTE` in `.env` change the link and the sentence. | `c129c3d` |

**How it is built.** One module per fix (`iridium/newuser/*.py`, `iridium/dashboard/static/js/newuser/*.js`), each added by its own commit. A fix reaches the pages only through named slots (`js/slots.js`), and the server only through `iridium/newuser/__init__.py`, so any one fix reverts by itself: each was trial-reverted alone on the finished branch (clean, the remaining tests passing, the app still starting, drawing all seven pages, saving setup and opening a pick). Standard library only; no dependency was added.

**A second bug found, in its own commit (`e2e2923`).** A request refused for a wrong session token was answered and closed with its body unread; on Windows that can reset the connection before the caller reads the refusal, so the caller saw "connection aborted" instead of the reason (two socket tests failed about one run in five, one of them older than this round). The body is now thrown away after the refusal is sent: at most 1 MB, for at most half a second, never parsed.

**Rules kept.** Demo and live never mix: saving a key does not relabel the demo data on screen, and a desk forced to demo stays demo. A stale, unverified or unknown-fee price still never gets a stake; the plain sentences are built from the same reason codes and ages, nothing is recomputed. Nothing claims the picks win. A missing value stays unknown. Iridium still never places a bet and never asks for a sportsbook login, and now says so on the form. Every piece of new-user help follows the Definitions switch except the settings themselves, so it is one click to turn off.

**Decisions taken** (asked first): the reply note promises no time; the Discord link is the beta's own invite; the starter size is half the standard; the version is 0.11.0 (the zip's folder is `iridium-0.11.0`).

**Not built.** A "remove key" button (paste another key to replace one; delete the `ODDS_API_KEY` line in `.env` to go back to demo). A separate click-through step for the expectations: they are the first thing in the first-run dialog instead, which is one less screen.

### Evidence

* **Tests:** 105 pass (26 before this round), the whole suite run twelve times in a row. New: `test_newuser_limits` 4, `_cost` 8, `_apikey` 20, `_history` 7, `_doctor` 7, `_blank` 3, `_sizing` 12, `_support` 17, and one in `test_security`. No test contacts The Odds API or touches the real `.env`; one proves the real file is byte-for-byte unchanged.
* **Browser checks:** `docs/qa/newuser/check.mjs` on a fresh private demo instance, 90 of 90 (one file per fix in `docs/qa/newuser/checks`). The pasted-key check answers the app's own request in the test browser, so no key reaches the server or the provider from it.
* **Older suites, unchanged from before this round:** `signature/features.mjs` 49 of 49, `signature/apple.mjs` 13 of 13, `signature/check.mjs` 66 of 66, `signature/polish.mjs` 21 of 21, `signature/stress.mjs` 0 findings in 45 states, `interaction_qa.py` 100 of 100, `pricepath/qa.js` 72 of 72, `motion/check.mjs` 22 of 23 and `restore/check.mjs` 29 of 32 (the same four date-dependent checks as before: the demo slate's games are in the past).
* **Before and after:** `docs/qa/newuser/before-*.png` and `after-*.png` (setup, Home, Opportunities, Journal, Settings; desktop and phone), taken in demo mode by `docs/qa/newuser/shots.mjs` on a fresh install each time.
* **Not verified:** a real key against the real provider (by design: the check is covered with the provider replaced); a physical phone.

---

## Round 12: the polish and performance pass, and the outlier colour (0.10.0, 2026-11-13)

A 21-item list of perceived-speed, power-user, motion, typography and mobile features was worked through against this codebase. The list assumed React and Tailwind with component libraries (Componentry, Skiper UI, Motion, GSAP). Iridium is a standard-library Python server with plain ES modules and CSS and no build step, so nothing was installed: every item is built on the browser's own features and a few lines of code, or was already here, or is skipped with the reason. **New dependencies: none.**

### Phase 1: perceived speed and data

* **Placeholders shaped like the page** (`core.js` `skel`, `.skl` in `app.css`). Home, Journal, Performance, Game Research and the first read of the board load as their own grids, tiles and rows instead of five grey bars; one "Loading" label for screen readers. "No Scan Yet" no longer flashes before the first read has answered.
* **Shown at once, re-read behind the page** (`app.js` `revalidate`, `research.js` `fullEvent`). A page that has been read is drawn from that copy the moment it is opened and read again behind it; it is redrawn only if something changed. The re-read also runs when the window comes back into view after half a minute. The top bar carries a quiet "Synced 12s ago" note (worded so it cannot be read as a price time; its tooltip says prices are as of the last scan). In memory only: nothing is written to browser storage.
* **Optimistic updates** (`core.js` `optimistic`). Marking a bet won, lost or pushed shows on the row before the server answers; Record Bet closes at once; the settings dialog and the two switches apply at once. A refusal puts the screen back and says why (Record Bet reopens with everything as typed).
* **One record per create** (`server.py` `App.once`, `core.js` `create` / `idemKey`). Record Bet and Save from Research send an `Idempotency-Key`; the server answers a repeated key with its first answer (header `Idempotent-Replayed: true`) instead of a second record. Refusals are not remembered. In memory (256 keys, 24 h): a retry across a server restart is not caught. Tests: three new ones in `test_security.py`.
* **Read ahead of the click** (`app.js` `warm`), in place of pre-rendering. Resting the pointer or keyboard focus on a page link or a game card reads that page's data from this machine's own record. Nothing that reaches a data provider is read ahead. Pre-rendering and the Speculation Rules API do not apply: the app is one document with a hash router, and `overview.html` is already a static page.
* **Blurhash: skipped.** The only images are 20 to 40 px team and league crests from a CDN. They already reserve their box and fall back to a monogram; a blur hash needs an image pipeline and a new dependency to produce and shows nothing useful at that size.

### Phase 2: power-user controls

* **Command menu: already here** (Ctrl/Cmd+K). Added: Tab stays inside it, and the Back button closes it.
* **Key hints** (`app.js` `keys`, `cmdk.js`). G then a letter goes to a page (H O M R P J S) and `/` opens the menu; the menu's page rows, the rail's tooltips and the search control show the keys. An Apple keyboard is shown the Command sign.
* **Undo instead of "are you sure?"** (`core.js` `undoable`). Deleting a journal entry and cancelling a watch happen on screen at once with a five-second Undo (the button, or Ctrl/Cmd+Z); the server is told only when the time is up, and the deletion is still written to the audit log.
* **Menu aim (safe triangle): skipped.** The app has no nested menus or hover submenus.

### Phase 3: motion and feel

* **View transitions** (`motion.js` `swap`). A change within a page (a tab, a league, a filter in the address) cross-fades with the browser's View Transitions API, 140 ms, with a plain redraw where the API is missing. A move between pages keeps the existing handoff: it can be redirected in the middle of its fade, which a view transition cannot.
* **Interruptible motion, springs for the interactive part** (`sheets.js`). Dialogs, drawers and sheets arrive and leave with Web Animations; a dialog is gone from the app the instant it is closed and what the eye follows is handed to a layer of its own. A sheet's release is a spring seeded with the finger's speed.
* **Sheets that follow the finger** (`sheets.js`). On a phone the pick detail, a bet's context and Filters are sheets with a grip: they follow the finger one for one from their header, dismiss on a pull past a third of their height or a downward flick, spring back otherwise, and can be caught mid-flight. Not tried on a physical phone: checked with emulated touch in Edge.
* **Reduced motion.** Everything above plays only when Settings > Motion resolves to Full; System follows the operating system and Reduced shows every state at once. The default stays Full by the owner's earlier decision (this machine has system animations off). The drag itself still works with Motion reduced: it is the control.

### Phase 4: typography and visual details

* **Tabular figures: already here** (set once on `body`).
* **Wrapping.** Headings balance their lines; running text avoids a last line of one word.
* **Continuous corners.** Cards, tiles, dialogs, buttons and fields use `corner-shape: squircle` where the browser draws it (radii enlarged so they read the same size); elsewhere they keep their round corners.

### Phase 5: mobile and input

* **Safe areas.** `viewport-fit=cover`; the top bar grows by the notch, sheets, the bottom bar, messages and the dock keep clear of the home indicator and the rounded corners.
* **Tap targets.** On a touch screen every small control answers across at least 44 x 44 px through an invisible area around it; it is not drawn larger.
* **One-time codes: skipped.** There is no sign-in.
* **Predictive back: adapted.** Iridium is not an installed app, so the Android gesture preview does not apply. The Back button now closes the open sheet, dialog or command menu first, one at a time, and leaves no dead step in history.

### The outlier colour

Volt, `#C6F432` (`docs/BRAND.md`). The Scan action, the where-you-are marks, keyboard focus and what is yours. It was also drawn in the page's light (first as a soft form, which read as olive, then as a thin thread along the line where cyan meets violet) and taken out again the same day at the owner's request: the light is cyan and violet only. In the same change the light was made slightly brighter: each colour's strength raised to just under its legibility limit (cyan 0.22 to 0.238, violet 0.28 to 0.288) and the foot of the page keeps 58% of the strength instead of 50%. **A surge on sidebar tabs (2026-11-14):** choosing a page in the rail (or the phone's bottom bar) sends the light's current ahead for a moment, up to twelve times its pace for about a second (`SURGE` in `js/flow.js`, triggered in `js/motion.js`); tabs inside a page, leagues, games, the command menu and the keyboard do not. `docs/qa/motion/check.mjs` is 23 of 23 with two checks for it.

The top bar's glass (its blur, and the tint it takes once the page scrolls) stopped at the rail's edge, which left a hard vertical line beside the logo and made that corner read as a box cut out of the light. It now runs the full width of the window, behind the logo and into the safe areas, so the light is only ever dimmed by a band with a soft lower edge (2026-11-14).

The intro's point of light (2026-11-14). It ran on the SVG's own animation clock while the slash it draws ran on the stylesheet's, and on a busy load the two started apart: the point showed lit at the corner of the mark before its motion began, and then travelled up to 40% of the slash's length ahead of or behind the line (measured: -61 to +67 units of 256 across four loads). The light now rests at the foot of the slash and is moved by the same keyframes as everything else (`irClimb`, `irAcross`, `irSwell` in `css/app.css`); `intro.js` no longer starts, pauses or resets a second clock. The aura now builds as the point climbs: the glow behind the mark rises from 0.1 to 0.5 on the point's own curve (it used to sit at 0.3 throughout), and the point's halo brightens from 0.3 to 0.9 and widens from 24 to 58. The flash that follows is unchanged. Two checks added to `docs/qa/restore/check.mjs`.

Round 13, the Apple-style polish pass (2026-11-14, branch `apple-polish`): press feedback on every control, a faster page change, the top bar as clear glass that takes a material only when content is under it, sizes in rem, phone sheets decided by flick projection on one spring, dialogs that grow from what opened them, a non-blocking Journal side panel on desktop, a low-credits warning, inline form validation, and reduced-motion, reduced-transparency and increased-contrast modes. One commit per section, each revertible alone. The audit, the decisions taken, the changelog and the revert commands are in `docs/APPLE_POLISH_AUDIT.md`.

### Found by worst-case data (`docs/qa/signature/stress.mjs`)

Long team names, missing prices, sixty picks, seven-figure money, a count of one and nothing at all, at 1440, 390 and 320 px. Corrected: the top bar wrapped onto two rows when every pill and a selection chip were present (it now stays on one row and the chip gives way); at 320 px the title was cut to "Ho…" and a button ran to its card's edge; units lacked a thousands separator; a truncated team name now carries its full text as a tooltip.

### Verification

`python -m pytest -q` 26 passed. `docs/qa/signature/features.mjs` (new) 45 of 45. `docs/qa/signature/stress.mjs` (new) 0 findings in 45 page states. `docs/qa/interaction_qa.py` 100 of 100 (one check now accepts "Last Observed Price" as well as "Available Price": the label depends on whether the game has started). `docs/qa/motion/check.mjs` 21 of 21 (one check added: no accent in the light). `docs/qa/signature/check.mjs` 68 of 68, `polish.mjs` 21 of 21, `docs/qa/restore/check.mjs --scan` 31 of 31, `docs/qa/pricepath/qa.js` 72 and 71. All on private demo instances; nothing was run against live feeds.

---

## Round 11: the supporting-text cleanup (0.10.0, 2026-11-04)

**2026-11-10 (health check) fixes:** `python -m iridium backup FILE` is the form the README and DATA_SOURCES give, but the command only accepted `--dest` and exited with a usage error; it now takes the file either way. `python -m iridium ledger` always read the live record, so it printed "0 signals fired" for anyone in demo mode; it now reports the environment that was last scanned (the rule `settle` already used) and names it in the first line. One new test covers both (`test_cli_backup_takes_the_file_as_written_in_the_readme_and_ledger_reads_the_scanned_environment`); 126 pass. DATA_SOURCES said schema version 3; the file is version 5. Checked the same day: the project database passes SQLite's integrity check and upgrades from schema 4 to 5 with its automatic backup; every CLI command exits cleanly on it; 95 browser interaction checks pass and the desktop and phone sweeps show no page errors.

**2026-11-04 (demo video) fix:** the Bet CLV table on Performance printed the internal selection key (`event|market|side|line`); it now shows the selection and the matchup like every other table (`engine/research.py` passes side, market, point, event label and sport; `pages/performance.js` renders them). The 0.10.0 release zip predates this change.

The small explanatory text under headings, metrics and controls was reviewed line by line across Home, Opportunities, Markets, Research, Performance, Journal, Settings, the Lens and the dialogs. Lines that identify the bet, qualify a number, change a decision, state a constraint or prevent a mistake stay; lines that only carried a value became label + value; definitions, formulas and methodology moved behind the "?" help next to the metric name; repeated headings, obvious explanations, reassurance and interface commentary were deleted. Nothing is hidden with CSS. The full removed / shortened / moved / retained list is `docs/qa/round11/text-cleanup.md`.

* **Colour.** A new semantic token `--text-context` (`#A8C7E8`, ice blue) carries every retained supporting line, mirrored as `C.context` for SVG captions; `.muted` resolves to it. Values stay near-white (`--t1`), labels muted (`--t3`), economic and status colours unchanged, cyan reserved for links, selection and actions. Contrast on every surface, the selected row and 16% tinted chips: `docs/qa/round11/contrast.md` (lowest pair 5.4:1).
* **Size and spacing.** Retained descriptive text sits at 12.5–13px with 1.45–1.5 line height; former `xs` notes that carry meaning were promoted to `small`; reserved caption space (tile sub min-height, snapshot padding) removed; card grids unchanged.
* **Specific edits from the brief.** "Peak To Trough" moved into the Max Drawdown definition; Player Props reads "34 Lines · Updated 9:30 PM" or "Props Not Loaded"; the age-decayed Head-To-Head method moved into its definition with the effective sample, total sample and freshness still visible; the "cumulative rows overlap" note moved into the Cumulative and Rating Bands definitions; No-Vig reads "Pinnacle"; "Stops the local server" left the Quit card (the confirmation keeps it); watch and snapshot explanations condensed to labels that keep the expiry, the alerts-off warning and the export privacy choices; dynamic captions follow the same rules.
* **Help access.** Fourteen new definitions and four extended ones (Max Drawdown, Actual Exposure, Head-To-Head, Bet CLV); the "?" buttons work by keyboard, click and touch and appear when Definitions is on in Settings.
* **Fixes found on the way.** The "( pp )" spacing in `T()` labels (the term wrapper is inline-flex, so the text is now one child); the duplicated empty state on the Markets hit-rate card; a corrupted assertion line in `docs/qa/interaction_qa.py` that stopped the script from compiling.
* **Verification.** 125 unit tests pass; desktop, phone and 200% zoom sweeps show no console errors; empty, stale (3-hour-old quotes) and demo states checked; before / after composites in `docs/qa/before-after/round11/`; interaction QA notes in `docs/qa/round11/verification.md`.

---

## Round 10: investors and the invite-only beta (0.10.0)

The brief (`Iridium: Complete Investor And Invite-Only Beta Brief`, October 31, 2026) asked for the financial and analytical findings in its audit to be corrected with regression tests, a brighter coherent colour system, the Lens as the centrepiece of a Discover → Inspect → Compare → Review Risk → Record → Evaluate workflow, an honest investor presentation, and the operations a small local beta needs. Every finding was re-checked against the 0.9.0 source first; the reproductions below are the tests that now guard them (`iridium/tests/test_round10.py`, 23 tests).

### Financial and analytical corrections

* **Exposure scopes** (`engine/portfolio.py`). Open risk is kept in three scopes that are never added: `actual` (pending journal bets), `paper` (open simulated orders) and `planned` (this board's stakes). Allocation draws on `actual` only, so a scan never consumes real risk capacity, and a $20 journal bet linked to a $20 paper order is $20 of actual exposure (`test_exposure_scopes_do_not_double_count`). The Lens and the board show exposure before and after each stake from this same allocation.
* **Calibration with a declared unit** (`engine/research.py`). One paired observation per decided game (the last decision per selection with both a model and a market probability), the horizon stated, repeated scans never inflate the sample, and the holdout is **frozen and versioned** in `meta` (`POST /api/calibration/freeze`); later games join the next version. Promotion needs a frozen holdout of at least 200 distinct games with better log loss than the no-vig reference (`test_calibration_counts_games_not_scans`).
* **Probability and settlement basis** (`markets/bridge.py`, `markets/contracts.py`). Model probabilities are on the decided basis (win .50 / loss .40 / push .10 → 55.56 %); win, loss, tie, push and void payouts are mapped per venue contract; an unknown settlement rule blocks the stake with `settlement_unknown`; the integer-line contract whose push state loses is −4.81 %, not +5.77 % (`test_conditional_probability_and_push_payoff`, `test_unknown_settlement_blocks_stake`).
* **Chronological paper replay** (`engine/paper.py`). A single timeline of decisions and settlements (start + 3.5 h); overlapping games share capital, a result can never influence an earlier allocation (`test_replay_is_chronological`).
* **One reconciled quote at the final size** (`bridge.quote_at_size`, `portfolio._requote`). Quantity, average fill, the venue fee at that quantity (Kalshi's rounded-up schedule, Polymarket's rate), total debit, net EV and the venue chosen at that size; depth, minimums and rounding respected (`test_quote_at_size_depth_fee_and_minimums`, `test_allocation_requotes_and_may_change_venue`).
* **Kalshi order books**: `orderbook_fp.yes_dollars` / `no_dollars` and the legacy cent arrays; a NO bid of .56 × 17 is a YES ask of .44 × 17; fractional quantities and sub-penny prices (`test_kalshi_fp_and_legacy_books`).
* **Qualified Bet CLV** (`research.qualified_close`). Reference source (Pinnacle), source timestamp, the exact signed line and period, a comparable settlement and fee basis; every unavailable row says why (eleven reason codes with text); Signal CLV and Bet CLV stay separate (`test_bet_clv_qualification`).
* **Backup before migration** (`data/store.py`). The unmodified file is copied with SQLite's online backup to `data/backups/pre-migrate-v{n}-{ts}.sqlite` before any schema statement; the migration is one transaction and rolls back whole; restore from an older schema upgrades (and backs up) again (`test_upgrade_makes_backup_before_migration`, `test_interrupted_migration_is_all_or_nothing`, `test_cli_backup`).

### Stage 1 operations

* Default scan scope **NFL, NBA, NHL**; `GET /api/scan/estimate` prices the next scan (leagues × regions × markets + 2 per league for scores) and a live scan under the reserve is refused with 409 and the estimate; automatic refreshes never override it; `/api/health` reports credits used (`test_estimate_and_reserve_block_scan`). The documentation's arithmetic is corrected (126 × 48 × 30 = 181,440 credits a month, not 20,000).
* Upstream failure keeps the **last valid observations**: stale, no stake, `source_failed`; a failed feed and an empty one are reported differently (`test_retained_observations_on_provider_failure`).
* Settlement catches up after offline days (scores fetched up to three days back); unresolved bets are `awaiting_score` or `score_unavailable`, surfaced in `/api/health`; manual corrections stay audited (`test_unresolved_states`).
* `GET /api/diagnostics` redacts credentials and omits bankroll, stakes and profit; `GET /api/feedback` builds a mail draft with the version and the sanitized bundle and sends nothing; `engine/analyst.py` names the external host and strips stake items from the packet it sends, and the UI discloses whether explanations are local or external (`test_diagnostics_redaction`, `test_external_packet_omits_stake`).
* 2026-11-02 fix: the first 0.10.0 archive left out the `iridium/data` package (the `data` deny rule meant to skip the top-level databases folder matched it too), so the launcher failed on import and nothing opened. The deny rule is now top-level only, the build fails if `iridium/data/store.py` is missing, and the archive was rebuilt (new SHA-256 in `dist/`).
* `make_release.py` builds an allowlisted archive with a SHA-256; `docs/BETA_RELEASE.md` is the checklist with owners and unresolved requirements; the version is 0.10.0 everywhere.

### Colour system and type

* One token set (`--bg0 #0A0D13`, `--bg1 #11161F`, `--bg2/--bg3 #182030/#212B3D`, the original dark surfaces restored at the owner's request after review, `--line #395574`, `--t1/--t2/--t3 #F5F9FF/#BBCADD/#8FA7C4`, cyan `#38DDF8`, blue `#5C9DFF`, violet `#B29AFF`, positive `#3CE1AF`, warning `#FFD166`, negative `#FF7E97`, `--on-bright #07111F`) in `app.css` and `core.js` (`C`); every chart and SVG colour reads from it. Cyan marks selection and primary navigation, violet the secondary analytical series, green and red carry economic meaning only. Muted text is promoted on selected rows; 58 pairs are checked in `docs/qa/round10/contrast.md`.
* The global `text-transform: capitalize` is replaced by a selector list: Title Case for short headings, buttons, chips and labels; sentence case for help, notes, table cells and inputs. New reason texts for `settlement_unknown`, `source_failed` and `venue_minimum`.

### The Lens as the centrepiece

* The ladder, the constraints, the watches and the history load **independently**; a failed part shows its error with a Retry that re-requests only that part, and "pricing…" appears only while a request is in flight (`/tmp` smoke: a 500 on `/api/whatif` leaves History usable and Retry fills the ladder).
* **Exposure before / after** in the summary and the Risk tab from the same allocation as the board; the scope is named (pending journal bets; paper excluded).
* **Watches** (`engine/watch.py`, `/api/watches`): target price (decimal threshold, optionally one venue) or eligibility change, pinned to the exact contract; one target per contract and venue (a new target replaces the stored one); fires once with a payload that records `stake_placed: false`; expires at kickoff; notifies through the user's channels only when the `notify_watches` setting is on; checked after every scan and automatic refresh (`test_watch_dedupe_trigger_once_and_expiry`, `test_watch_notification_respects_setting`).
* **Decision snapshot** (`GET /api/snapshot`): timestamp, selection, price with both clocks, reference, assessment, assumptions and the data mode label (Demo / Replay / Paper / Live); bankroll, name and stake are omitted unless included; Copy Text and Download JSON in the Risk tab (`test_snapshot_omits_private_fields_by_default`).
* Roving tabindex on the Lens and Performance tablists; the Lens tab regains focus after a re-render.

### Screens

* **Home** leads with the strip (usable now, P&L This Month · Journal, Actual Exposure, freshness) and a compact profile line below it; View Watch List opens the board's watch filter directly; monetary scopes are labelled. On phones the four cards are a grid, so risk and refresh failures are never behind a swipe, and status badges stay visible.
* **Opportunities** honours `?filter=`, the sort is a total order (the list never shuffles), the strip says Actual Exposure with the paper scope apart.
* **Performance**: tabs Signals / Paper Orders / Your Bets / Model (Experimental) / Bet CLV / Portfolio; a date range for your bets; the Model tab states the observation unit, horizon, cohort and threshold, the frozen holdout version and a Freeze button; the Bet CLV tab explains qualification and lists the unavailable reasons with counts; chart colours come from the tokens. A `scope` deep link is consumed once so a tab click afterwards wins.
* **Settings**: Next Scan estimate and reserve, scan scope, automation state, credits used, watch alerts, AI explanations (local or external), Motion as System / Full / Reduced, Back Up Now, Diagnostics, Send Feedback, version and schema, and in demo mode Seed / Reset for the presentation dataset.
* **Logo reveal**: follows the system motion preference by default (the still composition under reduced motion) unless Settings overrides it; the recovery timer counts visible time only, so a tab hidden mid-reveal resumes where it paused.

### Investor demo

* `engine/presentation.py` and `python -m iridium presentation seed|reset` build a deterministic synthetic dataset in the `demo` environment only: fourteen settled bets with six losses and a three-loss drawdown, recorded prices that beat the Pinnacle close on three of four bets (qualified Bet CLV), three pending bets that make the per-game cap bind on the board, a target-price watch and an eligibility watch. Every row carries the `presentation` flag and reset removes exactly those rows; a live journal row is untouched (`test_presentation_seed_is_isolated_and_resettable`). The stale-quote example depends on the demo world's clock and is reported in the seed summary (`stale_quotes`).
* `/overview` is the investor page, served apart from the workspace, with Implemented / Measured / Hypotheses / Roadmap kept separate and one contact action built from `CONTACT_EMAIL` (or "not configured"); `docs/INVESTOR_OVERVIEW.md` is rewritten without exclusivity, regulatory or promised-improvement claims; `docs/COMPETITORS.md` is dated 2026-10-31 and quotes official pages only; `docs/qa/round10/lens-walkthrough.md` is the ninety-second script.

### Verification

* `python -m pytest -q`: **125 passed** (0.9.0 had 102).
* `docs/qa/interaction_qa.py`: **95 of 95** checks pass (the intro checks now assert that the system's reduced-motion flag is respected by default and that Motion: Full overrides it; the research deep link uses NBA because the default scope no longer includes MLB).
* Round-10 feature smoke (43 checks, Chromium 1440 and 390): Home scopes and links, the filter deep link, Lens render, exposure before / after, independent loads with a targeted Retry under an injected 500, watches (add, replace, dedupe), snapshot omissions, Performance definitions and roving tabs, every new Settings row, redacted diagnostics, the backup toast, the overview page, phone strip and badges, 44 px targets, no page errors.
* Measured in the QA container (Chromium, demo dataset): first usable Home render **0.14 s** with the intro off; Lens panel render **49 ms**; status filter **16–18 ms**; back navigation returns to Opportunities with the list intact. No polling was added: the one-minute status refresh is unchanged and automation stays off by default.
* Screenshots at 1920, 1440, 1024, 768, 390 and 360 px and at 200 % zoom, before and after composites in `docs/qa/before-after/round10/`; recordings of the full reveal, the reduced-motion alternative and the Lens workflow in `docs/qa/round10/`.

### Remaining blockers (owners in `docs/BETA_RELEASE.md`)

* `CONTACT_EMAIL` is empty in the repository; the overview page and Feedback say "not configured" until the release build sets it.
* No live calibration, CLV or return figure exists; the demo is labelled synthetic.
* The regulatory and data-licensing position for a hosted Stage 2 is unassessed.
* The demo world does not reliably produce a stale quote at seed time; the seed summary reports whether one exists.

---

## Round 9: the connected workspace (0.9.0)

The brief: keep Iridium's identity and move it toward the precision of Anduril's and Palantir's interfaces. Make the views feel like one application, put the decision first, keep the layout still while data arrives, and make every figure verifiable. The two-step inspection (a quick drawer, then Expand into the Lens) was the largest cost in the previous build, so it went first.

### One detail panel

* Selecting a row on Opportunities opens **one detail panel beside the list** (a full-screen sheet under 1024 px). The quick drawer and the Expand step are gone. The list, its filters, sort, search, league and scroll position all stay; the inspected row stays marked; selecting another row updates the panel in place; Close or Escape returns to the plain list with focus on the row.
* The panel opens on the decision: **Available Price** (venue, whether it is one of yours), **No-Vig** (Pinnacle with the margin removed), **Net EV** (edge in points, after fees), **Suggested Stake** (units, share of bankroll, the binding cap, or the blocking reason), **Exposure** (open risk and what is left after this stake) and **Verified** (age against the staleness limit). One **price basis** line follows: the venue and provider, whether the price is a displayed quote without size or an executable read, the reference and devig method, the as-of time and the environment.
* Four sections, as underline tabs: **Prices** (contract, published size, fee, when the price changed, availability verified, minimum price for +EV, the price ruler, the venue ladder priced through the engine with a per-venue explanation), **Evidence** (no-vig vs model, confluence, movement score, what supports and challenges the thesis and what is unknown), **Risk** (constraints, sizing inputs, how this was built) and **History** (the Pinnacle price path with the timeline, your recorded decisions and bets on this selection, Open In Markets, Game Markets). The open section is kept across selections and sessions.
* Engine data (the ladder, the constraints, the history) arrives after the panel is shown and replaces only its own region; the body reserves its height so nothing jumps. A section or selection change settles with one 150 ms fade. The minute refresh and New Ranking Available keep the inspected row and the open section.
* Record Bet, Explain and Game Research stay pinned at the foot of the panel; Copy Price, Copy Summary and Compare sit in the section bar. Definitions (?) stay on demand in beginner mode.

### The views connect

* **The selection in focus**: opening a row, a Markets row or a game on Research puts that selection in a chip in the top bar (desktops 1180 px and wider) with one-step routes: **Board** (the same row, panel open), **Markets** (the same selection's move), **Research** (the game), **Record**, and a clear. It persists for the tab.
* Research > a game shows **On The Board**: the board's selections for that game with net EV and status, each returning to its row in the panel; the one in focus is marked.
* Markets' evidence offers **Open On Board** when the selection is on the board. The Journal's context drawer and the comparison view say Open On Board (was Open In Lens).
* **Scroll memory**: returning to a page restores where you were; tab and filter changes on a page keep the scroll; deep links start at the top. The `open` and `sel` parameters still select a row and are consumed from the address.
* **Keyboard**: ArrowUp and ArrowDown move between board rows; Enter opens or updates the panel and keeps focus on the row; ArrowLeft and ArrowRight move across the panel's sections; Escape closes the panel, and a dialog's own Escape closes only the dialog. Ctrl+K remains the command menu.

### Recording, not ordering

* The Record Bet dialog is titled Record Bet with the line "A bet you placed yourself, at the price you took. Nothing is sent to a sportsbook." The save button is **Save To Journal**. Every Record Bet button carries the same note as its tooltip. Nothing in the interface resembles an order ticket.

### Quieter surfaces

* One radius scale (6, 8, 10, 14 px) and one card shadow. Focus rings, the navigation, the league tabs and the panel lose their outer glow; the Scan button keeps a toned one. League tabs are quiet tabs (transparent at rest, filled when pressed, no gradient border, small square counts). Status pills, chips and copy buttons are small rectangles, not capsules. Buttons brighten on hover and no longer lift.
* The portfolio strip is one container with hairline dividers (two columns under 1024 px). Cohort bars are unboxed. Table headers sit on the base surface; table sublines are one step brighter. Passive cards do not react to hover.
* **Tabular numerals** at the body level, so prices, percentages, stakes, counts and timestamps align in every column.
* Nothing decorative was added: no radar, no terminal output, no extra glow or motion. The intro and its playback rules from round 8 are untouched.

### Title Case

* Every word of rendered interface text starts with a capital: labels, buttons, headings, tabs, table cells, status lines, sublines, tooltips, dialogs and explanations alike (one rule on the body, `text-transform: capitalize`, so new copy follows it without being rewritten). Typed values in inputs keep their own case, and the probability-points unit stays `pp` (templates render it through `ptsH()` / `PP`). Clipboard text and exports are unchanged.

### Verification

* `python -m pytest -q`: 102 tests pass. `interaction_qa.py`: 94 checks pass; the drawer and Lens checks were rewritten around the single panel (Enter opens it beside the list with no dialog, the row stays marked and focused, ArrowDown moves, Enter updates in place, ArrowRight moves to Evidence, Escape closes and returns focus; the chip routes to Research where On The Board marks the selection, to Markets where the row is selected, and Open On Board returns to the same row with the panel open; History's Open In Markets navigates; the chip clears; the 360 px sheet carries the summary, the basis line and the four sections and Record Bet opens the form; the ladder, the venue explanation, the evidence columns, the Risk details and the timeline all work in their sections; the open section survives a selection change; Close returns to the list with focus on the row; the record form says nothing is sent to a sportsbook and saves with Save To Journal). `shots.py 1440 390`: no console errors.
* Before and after screenshots at 1440 and 390 px are in `docs/qa/before-after/round9/` (board, detail panel, evidence, home, markets, research game, journal context, record bet, performance; phone board, detail, home, markets).

---

## Round 8: a working tool (0.8.0)

The brief: Iridium should read like a tool for someone who understands betting. Remove the overexplaining, make Settings scannable, repair the intro's playback without replacing it, tighten the quantitative language, and remove the signs of an unfinished product.

### Less copy, same information

* Every page, dialog, tooltip and empty state was read against one test: does this line change a decision? Repeated definitions, reassurance, obvious instructions ("click a bet", "click a venue", "click a bar"), commentary on how the interface works ("Light communicates interaction", the row explaining that text is selectable), the glossary paragraph under the Opportunities table, the per-page demo paragraph, the Lens section subtitles, the Performance paragraphs under the tables and the Journal's chart hint are gone. Demo status is the DEMO pill in the top bar and the Research Only labels on the data.
* Methodology moved into expandable details where it belongs: How A Stake Is Sized (Settings), Probability And Sizing and How This Was Built (drawer and Lens), Method (Performance > Model), Providers And Setup (Settings), Help (Settings), How To Read It (player insights). Definitions stay on demand through the "?" buttons (keyboard, click and touch).
* No visible policy identifiers, scan or decision ids, or file paths (docs/... references, pricing engine versions) anywhere in the interface.
* Empty states state the condition and the real block, then offer the useful action: **No Eligible Bets** names the most common blocking reasons from the board (exposure limit, not at your books, price stale, no value at this price) and offers View Watch List; No Scan Yet offers Scan Now; No Bets Recorded offers Record Bet; an empty league offers Leagues To Scan.

### Settings

* Four compact cards of label and value rows read from the saved settings: **Profile** (name, bankroll, 1u with its share of bankroll, monthly goal, my books), **Sizing And Limits** (Kelly fraction, max bet, total exposure limit, per game, per team, per venue, every limit stated as a percentage of bankroll), **Data Connections** (odds feed, mode, credits, push alerts, leagues to scan) and **Display** (definitions, glow, motion, density, intro Play On Launch and Replay, forget preferences). Data Health and Quit follow; Help is collapsed.
* Applies Next Scan appears only when the saved bankroll or books differ from the last scan's. Credits show the reported number (a genuine zero is 0) or Not Reported. No privacy or API-cost promises. Smaller buttons and cards.

### The Iridium Reveal, repaired

* Plays **once per fresh launch** of the app (a new tab or window), never on reloads, navigation, filtering, scans or re-renders. Play On Launch can be turned off in Display; Replay is there and in the command menu.
* The sequence starts only once the overlay is visible and painted (two animation frames, after the wordmark's font is ready); every animated element is reset and the CSS keyframes and the SVG light start on one clock, on the first play and on every replay.
* Repaced to about 3.7 s: glow 0.0 to 0.4 s, the light traces the bar 0.4 to 1.5 s with its trail dissipating, the light settles into the detached point and the highlight sweeps 1.5 to 2.25 s, IRIDIUM rises 1.9 to 2.65 s, the finished composition holds to 3.3 s, then a 0.4 s dissolve into the application, which has been loading underneath the whole time.
* Dismissal is triggered by the end of the last keyframe (the glow); a 5.2 s timeout exists only as a recovery. A hidden tab does not start the reveal until it is shown, and a tab hidden mid-play pauses and resumes. The app is inert under the overlay and the first-run dialog waits for it; Skip is focused, so Enter, Space or Escape skips. Motion set to Reduced shows the finished composition with a gentle fade. Timers and listeners are cleaned up on every end, so replay is consistent and the overlay cannot stick.

### Language and quantitative meaning

* **Suggested Stake** replaces Approved Stake everywhere (column, drawer, Lens, compare, journal context). The sizing text describes the configured Kelly fraction and cap read from the configuration (0.25× Kelly, 3% max bet by default), never "fastest growth without wild swings".
* **1u ($)** replaces Unit Size ($ Per Bet). **Stake Ratio** (recorded stake ÷ suggested stake) replaces Fill Ratio; Under · Zero Stake replaces Partial · Zero Fills. **Bet CLV (pp)** on recorded bets is distinct from **Signal CLV (pp)** on the reference. EV (%), Edge (pp) and CLV (pp) keep their units in their labels.
* The scan's actual age replaces Data Is Current (Home, Opportunities strip, phone strip).
* Consequential labels stay beside the data: Research Only, stale or indicative prices, unknown fees, small samples, missing references, the binding cap.

### Unfinished-product signs

* Shared context is shown once: the environment, scan time and mode live in the top bar; the Journal's range and basis live in its context bar, not in every tile; Performance tiles carry only the sample and range that scope them.
* Home leads with what is usable now (eligible or research-only count, watching count and the most common block), P&L this month, open exposure with risk left, and scan age. The streak and the monthly goal are secondary (a streak note and a thin goal line inside This Month); the Journal's sixth tile is units rather than the streak.
* Passive cards stay still; hover is reserved for controls; text stays selectable.

### One shared grid

* Home is laid out on one four-column CSS grid: the header spans all four columns, the four metric cards take one each, and the lower panels take two columns each (This Month beside Up Next, Today's Board beside Recent Bets), so the central divider falls between the second and third card and each pair of panels shares its top and bottom edges. Rows size to their content; panels in a row stretch to the same height with their lists anchored at the top; the cards' actions sit on one bottom line. When there are no upcoming games Recent Bets moves up beside This Month and Today's Board spans the width.
* One spacing rule everywhere: 28 px outer gutters after the rail and along the right edge (the top bar, the league bar and the page share them), 24 px between cards and 24 px inside them, on Home and across the other pages' cards, tiles and grids; 16 px on phones. Panel headers are separated from their content by a hairline; list rows have 14 px of vertical padding.
* Settings is two by two (Profile and Sizing And Limits above Data Connections and Display), the cards in each row stretched to share edges.
* Narrower desktops (under 1280 px) use two metric columns with the panels stacked; under 1024 px the cards become the swipe strip and everything is one column. No horizontal overflow at 1440, 1280, 1024, 768 or 390.

### Verification

* `python -m pytest -q`: 102 tests pass. `interaction_qa.py`: 82 checks pass, including eight new intro checks measured in real time (running at 1.0 s with the app inert and Skip focused; complete at 3.0 s; dissolved by 4.4 s; no replay on reload; Replay restarts in sync; Escape skips; the still version with Motion set to Reduced; Play On Launch off). A separate real-time harness measured fresh launch, replay, Skip, a 1.5 s slow startup, a background tab at start and mid-play, reduced motion and Play On Launch off; a 4.6 s capture of the reveal is included (Iridium-reveal.gif). Screenshots at 1440 and 390 for every screen, plus the empty states on a fresh database.

---

## Round 7: Home and the interface detail pass (0.7.0)

The request: keep the colours, restructure the details after Apple Music, Strava, Copilot (dark) and Uber, and give every user a Strava-style profile screen that opens with their P&L, profit goal and whatever else matters. It is on the desktop as well as the phone, because the same answer ("where do I stand today, what is on, what did I bet") is the first thing a desk wants after launch, and the desktop had no screen that said it in one glance.

### Home (the first screen)

* **Profile header**: your name (set in Settings; the avatar shows your initials, the Iridium mark when no name is set), the environment, the last scan, how many games are in view, bankroll, unit and the books you use. Edit opens the settings dialog.
* **The card strip** (a four-up row on the desktop, a swipe carousel with dots on the phone): the streak (wins or losses in a row, the all-time record, Record Bet), the monthly goal (profit this month against the goal, a progress bar, settled and pending counts), the risk budget (what is left of the exposure cap, open and planned stakes) and data status (current, ageing, or no scan yet, with Scan Now).
* **This Month**: Total P&L, ROI, Win Rate and Open Exposure for the month by placement date, the units won or lost in a medal, the best and worst day, the max drawdown, and a cumulative profit curve across the month.
* **Today's Board**: the four best playable contracts from the last scan, each opening the Lens or drawer on Opportunities (`#/opportunities?open=<selection>`); when nothing passes the price test the top of the watch list is shown instead, labelled as such.
* **Up Next**: the games starting soonest with their signal count and best movement score, opening the game's research. **Recent Bets**: the latest six, each opening its context drawer in place (price, stake, outcome, closing-line comparison, decision context, audit trail, Edit).
* Served by `GET /api/home?environment=`; the page re-reads itself after every scan and after every bet saved or edited. Demo data is labelled on the screen. Nothing on Home is a recommendation and nothing on it changes a stake.

### The detail pass (colours unchanged)

* Pill buttons and pill segmented controls, rounded inputs, 20 px cards and 14 px tiles with the same hairline borders, round icon controls in the top bar, bolder page titles on the phone, divider lists (no boxes inside boxes) on Home. Tiles stay still; hover is reserved for controls.
* **Phone navigation** is five items with a raised central **Record** button (Home, Board, Record, Journal, More), after the pattern the Strava screenshot showed; More holds Markets, Research, Performance and Settings. Home is the first item on the desktop sidebar and the default route.
* Settings gains **Your Name** (shown on Home; stored locally, never sent anywhere). The command menu lists Home. The top bar's search control is a 300 px field on the desktop (a round button on the phone), set apart from Scan.
* **One surface.** The sidebar, the top bar and the page share the same background and the same ambient light, with no lines and no brightness steps between them: the sidebar has no panel and no edge, the top bar has no line and no tint at rest (its blurred tint appears only once content scrolls under it, so the title and controls stay clear), and the page is the same surface. On the phone the bar's title matches the bottom-bar label (Board for Opportunities).
* **The sidebar is an icon rail.** A narrow column (100 px) with the mark at the top and the seven tabs as a 28 px icon over a short label, spread from the level of the page's first element (Home sits beside the profile avatar) down to near the foot of the window, with Settings after a short divider; the spread is capped on a very tall monitor and closes up on a short window. It never runs blank, the pages gain the width, and it sits on the same surface as everything else.

### The Iridium Reveal plays to its end

* The dissolve into the application now starts only once the full 2.2 s sequence has completed (the hold included) and takes 0.4 s, so nothing in the reveal is cut short; previously the dissolve began at 1.85 s, inside the hold. The wordmark's font is preloaded so IRIDIUM is crisp from its first frame on a first launch.
* The reveal now follows only the app's own Motion switch (Display Preferences). It no longer consults the operating system's animation setting, which Windows often has turned off for performance and which made the intro appear as a 0.9 s still splash with no movement. With Motion set to Reduced in the app the still splash is kept.

### Verification

* `interaction_qa.py` adds 11 checks (Home is the first screen; it shows P&L, goal, risk budget and data status; Record Bet opens the form in the current environment; a board row opens that selection on Opportunities and the `open` parameter is consumed; a recent bet opens its context drawer in place; the name saved in Settings heads the page; no sideways scroll on the phone; the five-item bottom navigation with Record in the centre; the central Record button; Journal and More > Performance reach their destinations). `shots.py` captures Home at every viewport. 102 unit tests pass unchanged.

---

## Round 6: the workspace brief and the Iridium Reveal (0.6.0)

The brief asked for a credible, advanced research workspace organised around Find → Compare → Research → Size → Review → Record → Evaluate, with the previous audit's findings verified against the current build. Most of the audit's interface items were already corrected in rounds 4 and 5 (metric tiles still, badges removed, pp units, Title Case tiles, no-vig wording, Avg. Signal CLV); this round covers what was left, in the brief's order: confirmed data and calculation defects, workflow reliability, content hierarchy, responsive layout, then polish.

### Confirmed defects corrected

* **A bet recorded by hand landed in the wrong environment.** Recording a bet that is not tied to a scanned game stored it as `live` even while the app ran in demo, so it vanished from the Journal's demo cohort and Performance did not reflect it. The record form now carries the environment you are working in (`logform.js`, `journal.add` honours it); `test_workspace.py` pins the behaviour. Saving a bet now updates the Journal and Performance > Your Bets at once (verified in `interaction_qa.py`).
* **Precision could hide a meaningful value.** `signed`, `pct`, `pts` and `money` now add decimals only when a nonzero value would otherwise round to zero: +0.04% is never shown as +0.0%, $0.40 never as $0, +0.004 pp never as +0.00 pp. Zero stays zero; nothing is rounded upward.
* **"just now ago."** One helper (`ago()`) writes every age: "just now", "7 min ago", "age unknown".
* **Raw venue keys** in the Performance tables (paper orders, observations, execution) are now venue names.

### Workflow and hierarchy

* **Record Bet** everywhere a bet is written down (the drawer, the Lens, Markets, Research props, the Journal); the form is titled Record Bet and saves with **Save Bet**. Iridium never places bets, and no label suggests it does. The form records the stake you actually risked and keeps Iridium's suggestion apart (`suggested_stake`, shown exactly, never used as a default when the suggestion was no stake).
* **Performance** tiles name their sample, date range and calculation basis: Beat The Close Rate (qualified closes, share whose side closed better), Avg. Signal CLV (mean over qualified closes, reference movement, not a price taken), Win Rate (decided games, pushes excluded), Signals Fired (environment and first-to-last date), Net ROI (Paper) (settled orders, fees in the all-in price), Unique Orders (first-to-last order date), and under Your Bets: Total P&L (settled of recorded, date range, placement basis), ROI, Win Rate with its 95% interval, Max Drawdown (peak to trough of cumulative profit), Open Exposure (stake at risk). The ledger, the paper report and the journal summary now return `first_*` / `last_*` dates.
* **Research**: the team Stats tab states games logged, source, data as-of time and season beside the records, and flags small samples; the game Overview names the no-vig probability as the market reference, states the model's status and completeness with its missing inputs, and warns when player logs are missing for a team.
* **Settings** reorganised into Data Connections (odds feed state, mode, credits, push alerts, leagues to scan, sources), Sportsbooks And Venues, Bankroll And Units, Exposure Limits, Display Preferences (beginner definitions, glow, motion, density, intro replay, selectable text, workspace memory) and Data Health, each with a plain-language line on what the setting does.
* **Copy**: Title Case for navigation, headings, buttons, field labels, metric titles and short subtitles across every page and dialog (Open Exposure, Risk Budget Left, Actionable Now, Data Status, What Is Available?, Supports The Thesis, Price History And Timeline, Open In Markets, Return To Latest, Save View, Scan Now, Max Per Game (%), and so on); sentence case for explanations; P&L, ROI, CLV, EV, +EV, N/A, pp and league names preserved.
* **Text is selectable** everywhere (text, odds, probabilities, explanations) with a brand-coloured selection; only controls and the brand mark opt out. The explicit Copy buttons stay.

### The Iridium Reveal (loading screen)

* Rebuilt from `Iridium.ico` measured pixel by pixel (256 px frame): the rounded plate (radius 52), the bar from (91.2, 210.6) to (127.4, 58.7) at width 58.4 with round caps, the horizontal cyan → blue → violet gradient across x 62 → 156, and the detached white point at (181.5, 69.5), radius 24.5. The sidebar mark, the phone header mark, the favicon and the empty-state mark share the same geometry.
* About 2.2 s on a charcoal background: 0.00–0.25 a concentrated glow forms where the mark will be; 0.25–0.95 a point of light traces the bar from foot to head (SVG SMIL motion, cubic-bezier .45 0 .2 1), revealing the mark behind it with a short trail that dissipates; 0.95–1.35 the light settles into the detached point and grows into it, one restrained highlight sweeps the completed mark (masked to the bar), the glow softens; 1.15–1.65 IRIDIUM rises 10 px into place with its letter spacing resolving from 0.22 em to 0.34 em; 1.65–2.20 hold, then a 350 ms dissolve into the application. First launch only; Skip while it plays; replay from Display Preferences or the command menu; reduced motion (system or the switch) shows the finished composition still.

**Regression checks**: `test_workspace.py` (2 tests), the suite (102), `interaction_qa.py` (65 checks: adds precision and age wording, selectable text, no "just now ago", stake consistency between the recommendation and the record form, Record Bet / Save Bet labels, saving a bet updates the Journal and Performance at once, table count equals the CSV export of the same cohort, context bar counts, Performance tiles name sample and basis, mobile nav to Research and More > Performance, a scan re-rendering the research status), `shots.py` at 1440 / 1024 / 768 / 390 with no JavaScript errors.

**Limitations**: Net ROI is labelled on the paper record (its prices are all-in); the Journal's ROI stays ROI because a hand-typed price may or may not include venue fees; pitch mix and velocity remain unavailable (DATA_SOURCES.md); the reveal's SMIL light needs a browser with SVG animation (every current browser has it; with it unavailable the mark still draws and the wordmark still rises).

## Round 5: the design brief (0.5.0)

The brief asked for a distinctive, premium research application built on the existing one, in a set order: lighting, typography, spacing and the phone hierarchy first; then Iridium Lens and the visual price comparison; then the historical timeline, the comparison dock and the connected Journal. Every number on the new surfaces comes from the existing engine or from stored records; nothing here changes a stake, a decision or a record.

### 1. The lighting system

* Three coordinated layers, all drawn behind content. **Ambient light**: a stationary cyan-violet glow around the upper edges (`body::before`, plus a one-pixel illuminated top edge). **Selection light**: a fine illuminated border on the active nav item, the active tab, the selected row or card, the open Lens panel. **Interaction light**: a restrained ring that follows the pointer along the border of hovered or selected surfaces (`.lit`, a masked pseudo-element, `--mx/--my` set from `pointermove`; off for touch). The logo's proximity glow and the Scan button's reactive lighting are unchanged.
* Keyboard focus is as clear as the selection light: a cyan outline plus a soft glow (`:focus-visible`).
* Transitions run at 150 / 180 / 220 ms; decorative glow fades over 650 ms. **Appearance** (Settings, and the command menu): glow Standard / Subtle / Off, Reduce motion (also follows the system setting), density Comfortable / Compact. Stored in this browser as `iridium.prefs`, applied as `data-glow / data-motion / data-density` on `<html>` before the first paint.
* Light communicates interaction and selection only. Results (green / red), eligibility and quote freshness keep their explicit labels and semantic colours whatever the glow setting.

### 2. The visual signature

* The mark's rising stroke and detached white point reappear as small details: the active navigation indicator (a tilted gradient stroke with a white point), section markers before every `h3`, the last observation on every price chart (a white point with a faint halo) and the latest point of the cumulative P&L line.
* Deep graphite surfaces (`#0A0D13` / `#11161F`), slightly raised panels with a fine illuminated top edge, translucent floating controls (top bar, action bars, dock, bottom nav, command menu) with backdrop blur. The brightest treatment is reserved for the focused workspace (the open Lens).
* Geist stays. Decision-critical numbers are larger and heavier (tile values 27 px / 800), supporting labels quieter, numeric columns aligned with tabular figures. The Lens uses sectioned layout with hairlines instead of a stack of identical cards.

### 3. Iridium Lens

* The quick drawer stays. **Expand** turns it into the Lens: on wide screens the opportunity list (a compact four-column version) stays on the left and the selected contract's analysis fills the right; on phones the Lens is a full-screen sheet with a persistent selection header and a reachable action bar. Filters, the selection and the list's own scroll position survive every selection change; selecting another row updates the panel in place. The split is resizable (drag the separator or use the arrow keys) and remembered.
* Three questions. **What is available?** the exact selection, line and settlement rule, venue, price (with the after-fee price for prediction markets), size, fee, when the price last changed and when availability was verified. **Why investigate it?** the no-vig probability with its source, the model estimate, confluence and movement score, then the evidence. **What changes the decision?** the minimum price for +EV, the break-even cost at the venue, the current price and EV, offer and reference freshness with their limits, kickoff, the approved stake and the binding exposure cap.
* Calculations and source records sit behind deliberate expansion: price history with the timeline, price validity, how this was built (policy, scan and decision ids). Copy controls for the price line and the decision summary; a Compare pin; Explain, Journal and Game Research in the action bar.

### 4. The price ruler and the venue ladder

* **Price ruler**: the available quote, the no-vig price and the break-even threshold on one labelled scale, the cost per $1 of payout (the implied chance). The band between quote and no-vig is the edge (green) or the overpayment (red). At sportsbooks break-even equals the no-vig price and the ruler says so; at venues with fees the break-even mark moves.
* **Venue ladder**: every quote the board saw for the same exact contract, re-priced through the board's own pricing engine (`GET /api/whatif?selection_key=`, `markets.bridge._ev_and_plan`): price and all-in cost, net EV, edge, fee, verification age and status, size. Quotes for a different line or settlement rule are listed apart and labelled. Missing values are written out: fee unknown, size not read, no update time. Clicking a venue explains how its price changes the calculation (edge, net EV, the unconstrained quarter-Kelly, the break-even cost and, for prediction markets, the break-even ask before the fee).

### 5. The explorable price history

* Every price chart can carry a **timeline scrubber** (the Lens and the Markets chart do). It moves through the stored observations only: at each one the readout shows the capture time, the Pinnacle update time, the Pinnacle price and implied chance, the no-vig and soft-consensus probabilities, the line, the best book then, and the **recorded eligibility** of the latest decision saved at or before that observation (never a later one). Lane markers show observations, saved decisions, journal entries and gaps in coverage (two hours or more). The selected observation gets a crisp white point with a halo; the mode is labelled **Historical** with an obvious **Return to Latest**. `GET /api/history?selection_key=` returns the decisions and journal entries behind the markers.

### 6. Balanced evidence

* **Supports the thesis / Challenges the thesis / Still unknown**, in aligned rows. Each supporting item carries its source (Pinnacle price feed, books' prices, team game logs, head-to-head and starter logs, the baseline model), the period it covers (price history since first observation, or the freshness-weighted window of a trend) and the sample size where the signal reports one (effective n, observations) or "sample size not reported". Overlapping statistical windows are grouped (L5 / L10 / L20 share games; price movement and book prices share the same price data) and counted as one line of evidence. Clicking an item opens the underlying research (Markets for price evidence, the game's Stats or Overview for the rest).
* Challenges list the signals on the other side and a price at or below the no-vig price. Unknowns (no usable price, order book not read, fee unknown, no player logs, no model reading, injuries and lineups) are amber and sit beside the evidence so they affect the reading.

### 7. The comparison dock

* Pin two or three opportunities, players or pitchers from the Lens, the quick drawer, a starter card or a player page; the dock is persistent (remembered as a workspace preference) and inert behind dialogs. **Open comparison** aligns shared rows: for opportunities the game, status, best usable price, no-vig probability, net EV, edge, approved stake, movement score, confluence, signals, conflicts, verification age and model estimate, with the better comparable value marked and every missing value written as missing. For players, the same windows (L5 / L10 / L20 / season) and rates against each player's own line. For pitchers: handedness, ERA (season, last 5, home, away), FIP or K-BB proxy, strikeouts, walks and hits per start, pitch counts, rest pattern, strikeouts over the last ten starts on one shared scale, and verified prior starts against the opponent with the final score where the team log holds it. **Pitch mix and velocity are listed as not available**: they need Statcast pitch-level data, which the current sources do not supply (see DATA_SOURCES.md). No similarity rating is computed.

### 8. Since your last scan

* After a scan, the Opportunities page shows a compact summary derived from the actual differences between the previous and the new board and event lists: prices that changed, selections that became eligible or ineligible, quotes that went stale, newly available research (new games, new signals, player logs or props now loaded), plus new and departed selections. Each item opens in context; changed values flash briefly and settle. The no-reorder protection stays: while a drawer or the Lens is open the list keeps its order and the "new ranking available" control applies the refreshed ranking deliberately. The Scan button reports the real processing state (`aria-busy`, "Scanning…", "Loading…", and it follows the server's `running` flag), and completion is announced with the counts.

### 9. The connected Journal

* A sticky context bar keeps the active range, date basis, environment, sport and counts visible. Click a calendar day or a P&L bar / point and the table shows that day's or period's bets; the calendar highlights the days in the chosen period and a chip clears the selection. Pointer or keyboard focus cross-highlights the matching day, bar and rows. Settled days are green or red, pending days dashed, days with no activity dimmed, with a legend.
* Click a bet for its context (`GET /api/journal/{id}/context`): the recorded price and implied chance, the stake in units, the outcome, the saved decision it came from (price, no-vig, EV, approved stake, policy, price drift), the closing-line comparison for the exact contract and the price taken (or the reason it is unavailable), notes with a copy control, the audit trail, and Open in Lens when the selection is on the current board. Result colours stay green and red, never the brand gradient.

### 10. The phone

* The opening area is compressed: a concise environment and data-status strip (mode, scan age, warnings, Scan now when the scan is stale), the portfolio metrics in an expandable summary (with the "settings changed, re-scan" warning inside it, next to the stakes it affects), the status filter in the toolbar and the secondary filters (search, market, venue, saved views) in a labelled bottom sheet with a count badge. Cards keep the price, no-vig, EV, stake in units and the quote age visible. The Lens is a full-screen sheet with a persistent selection header; the bottom nav, the dock and sticky action bars respect the safe area, and every hover interaction has a tap or keyboard equivalent (chart points by keyboard, cross-highlighting on focus).

### 11. Daily-use details

* **Command menu** (Ctrl/Cmd+K or the Search control): pages, leagues, teams and games on the board, players (indexed once their team's research was opened), saved views, recent research, opportunities on the board, appearance settings and intro replay. Arrow keys, Enter, Escape.
* Remembered preferences: density, visible columns, Lens mode and size, comparison pins, saved views, recent research, players index. Settings > Appearance can forget them.
* Copy controls for the price line, the decision summary, the analyst's text and journal notes. Stale state: the data-status card and the phone strip turn amber with a Scan now action when the last scan is more than two hours old; empty, loading and error states keep their next action.
* The cinematic intro is unchanged, plays on the first launch only, has a **Skip** control, and can be replayed from Settings > Appearance or the command menu.

**Regression checks**: `iridium/tests/test_lens.py` (3 tests: the ladder reproduces the board's pricing, history is environment-scoped, journal context carries the decision and close), the whole suite (100), `docs/qa/interaction_qa.py` (51 checks: Lens, ruler, ladder explanation, evidence columns, in-place selection with scroll kept, timeline historical mode and readout, dock and comparison, collapse, command menu, scan button state, since-scan summary, appearance), `docs/qa/shots.py` at 1440 / 390 (no JavaScript errors; the only console messages are the sandbox's blocked crest downloads).

**Limitations**: pitch mix and velocity are not available from the current data sources; the timeline shows what the scans stored, so a thinly observed game has a thin timeline; the comparison marks a better value only where higher or lower is unambiguous; preferences live in the browser profile, not in the database.

## Round 4: the October 2026 audit brief (0.4.0)

The brief was applied as written, in its five phases. Three of its interface points reversed earlier requests; the owner chose to apply two (the launch animation plays on the first launch only; the metric tiles stay still) and to keep the third (the page remains uncopyable with the mouse). Every finding in the brief was reproduced on this revision before it was corrected (the 120-minute-old offer, the clock-less offer and the 500-minute-old reference all stayed eligible with a stake; the $1 all-in cost showed +0.05%; the Kalshi fee scaled from one contract).

### Phase 1: pricing integrity

**Changed behaviour**

* Freshness on both sides. Every offer and the reference estimate are checked on two clocks (when the price last changed, when its availability was last verified) against limits that depend on the feed and the time to start: base 30 / 90 minutes (`QUOTE_STALE_MIN` / `QUOTE_EXPIRE_MIN`), halved for prediction markets and inside the last two hours, doubled a day out. Stale, expired, suspended, unverified or clock-less prices never carry a stake; the eligibility states `stale` and `unverified` were added. The stored decision is immutable; `/api/board` overlays `current` (ages, kickoff, actionable) on every read and the page re-reads it each minute, so pregame guidance expires at kickoff on its own. The drawer keeps a visible "not actionable right now" warning above the frozen snapshot.
* Contract registry (`markets/contracts.py`): venue contract id, canonical game, participants, start, doubleheader number, market, side, signed line, period, tie rule, overtime, resolution source, fee rate, tick, minimum. Binding to a Kalshi or Polymarket market needs both team names and agreement on the start time; two dates or a doubleheader stay unbound ("ambiguous"). NO shares are their own proposition ("not Eagles") unless the sport has no tie state; a declared venue tie rule (YES loses, 50-50) is a separate cash flow in EV and Kelly, shown in the drawer with `rules_verified=False` until checked per contract.
* Executable offers. Prediction-market prices from a feed or a market list are `indicative`; the venue's order book is read for the bound contract (Kalshi bids mirrored into asks; Polymarket CLOB asks with the book's own timestamp, tick size and minimum). A fill is walked across the asks for the intended quantity; a book that cannot cover 75% of it is `insufficient_depth`. Cached list prices keep the list's fetch time and are never stamped "now".
* Costs at size: Kelly proposes a stake, the stake becomes a quantity, the quantity is filled, the fee is charged once for that order (Kalshi: 7% x P x (1 - P) per order rounded up to the cent; Polymarket: the published rate, else `POLYMARKET_FEE_RATE`, else UNKNOWN, never zero), the all-in cost re-prices EV and Kelly; the loop repeats until the quantity settles. `contract_ev` no longer clamps a cost of $1 or more: the return is negative and stays negative. A stake under `MIN_STAKE` ($1) is not a genuine order.
* Arbitrage is execution-aware (`core/arbitrage.py`): legs are fee-inclusive executable prices at venues you can use, every settlement state is priced (a tie that refunds is neutral, a leg that loses on a tie makes the set non-exhaustive), capacity limits the total, and anything indicative or incomplete is a `potential_arbitrage` research signal, never a locked profit. Two 49-cent shares with fees are not an arbitrage.

**Regression checks**: `iridium/tests/test_pricing_integrity.py` (15 tests). **Views**: `docs/qa/before-after/desktop-opportunities-*.jpg`, `desktop-decision-drawer-*.jpg`. **Limitations**: venue rule text is declared, not fetched; Polymarket's fee formula is applied as notional x rate x (1 - price) rounded to five decimals and should be confirmed against the venue's current documentation before trading; order-book reads need the venue APIs reachable (otherwise the price stays indicative and unstaked).

### Phase 2: risk and evidence

* Portfolio allocation (`engine/portfolio.py`) runs on every board: pending journal bets and open paper orders count as open risk; limits for total open risk, per game, per team and per venue (Settings); bets on one game or one team share a cap, stated as a conservative assumption. Each pick keeps the unconstrained Kelly stake, the approved stake, the binding cap and the budget left; the Opportunities page carries a portfolio strip.
* Exact-line identity everywhere: confluence pools evidence by market, side AND signed line (Home -3.5 and Home -7.5 never share a pool; Away +3.5 opposes Home -3.5 only); line-less leans are bound to the main line explicitly; the board deduplicates by the home-signed line (never |point|); picks only take signals at their own line.
* Push-aware definitions: model legs are compared with the sportsbook reference as P(win | decided); the full triple travels in the evidence; integer-line EV is scaled by the estimated push mass; Kelly keeps the decided formulation (the standard result for refunded stakes).
* Replay isolation: the ledger, decisions and paper orders carry a `run_id`; uniqueness is per (environment, run); every backtest or simulation gets its own run and can never touch or be counted with live evidence; reliability can be computed as of a moment (only games that had started), and several signals from one game count as one observation. The signal replay is labelled as signal grading only; `python -m iridium simulate` (and `POST /api/simulate`) is the chronological paper-trading replay of the whole price-evidence policy.
* Score corrections are versioned (`results_history`) and re-graded with an audit (`engine/settle.regrade_event`, `POST /api/regrade/{event}`): ledger rows, decisions, paper orders and journal entries graded under an older score version are graded again, the previous outcomes kept.

**Regression checks**: `iridium/tests/test_risk_evidence.py` (8 tests). **Limitations**: dependence between bets is assumed, not estimated; the simulation replays price evidence only (stats-based evidence is not stored historically).

### Phase 3: record and workflow

* Paper orders (`engine/paper.py`): one order per selection the first time it is eligible (`first_eligible/1`), unique per (environment, run, selection); repeated scans add observations, never fills; Performance reports unique orders and games, with observations listed separately. Venue contracts settle by their declared tie rule.
* Journal cohorts: one server-side cohort with an explicit date basis (placed / settled) feeds the tiles, chart, calendar, accuracy, table and CSV; the chart says which basis it uses. The log form records the stake you actually entered, keeps Iridium's exact suggestion separately (`suggested_stake`), gives a pass no default, and reloads the journal and performance records after every save. Create and edit share one validation; an edit rebuilds the selection key and the derived numbers; every settlement and every profit change is written to the corrections log in the same transaction.
* Caches and failures: research payloads are keyed by scan id and dropped on a new scan (a stale body is labelled when it slips through); a failed refresh keeps the last data on screen with a "live status unavailable since" box and marks every status unknown, so retained data never hides a later failure. Provider fetches report `ok | partial | healthy_empty | unavailable | rate_limited | schema_error` per league, surfaced in Data Health and the scan warnings; a failed fetch is never "no games".
* Navigation: the drawer's Game Research and Open in Markets links and the mobile More menu are plain anchors (the route change closes the dialog); modified clicks keep native behaviour. Clear in Leagues keeps an intentionally empty list (the Scan button then asks for a league).
* Local-server protections: the server listens on 127.0.0.1 only (`IRIDIUM_ALLOW_REMOTE=1` to override), refuses foreign Host and Origin headers, and requires a per-process session token (served in the page) on every mutation.

**Regression checks**: `iridium/tests/test_record_workflow.py` (5 tests) and `docs/qa/interaction_qa.py` (30 checks). **Limitations**: a hosted release still needs accounts, per-user isolation and server-side secrets; none of that is claimed.

### Phase 4: design

* Calmer hierarchy: tiles are still (no hover motion), descriptive scores are neutral (no glow or gradient), the brand gradient is confined to brand and action elements, signed P&L keeps its colour even on a hero tile, table text is 14 px with 12 px secondary text.
* Opportunities is the decision workspace: a portfolio strip (bankroll, open exposure, risk budget left, actionable count, data status), search, market and venue filters, saved views, columns ordered around the decision (selection, venue and price, reference, net EV with the edge in points, available size, approved stake, verification age, status) with Tier and Move as optional columns, full venue codes with accessible names (no `BETRIVER`), selection width before scores, finer precision for small values, and the demo filter labelled Research Only.
* One drawer with a six-point decision summary (proposition and settlement rules; available price, size and fee; reference and model estimates; net return and worst case at the approved size; approved stake, binding cap and budget left; thesis, counterargument and invalidation), a persistent action area that distinguishes reviewing a prospective position from recording a bet already placed, and provenance, calculation chains and evidence in expandable details.
* Phones: the game-research comparison stacks into cards (selection, offered price, net EV and freshness together); the drawer is full-screen with a reachable action bar; filter state lives in the module or the URL and keyboard focus moves to the new page's heading.
* Accessibility: definitions on demand through a focusable "?" in beginner mode (click, tap or keyboard; nothing on hover), arrow-key tabs, `aria-sort` on headers, inert background including the mobile nav during dialogs, a dedicated live region for short announcements instead of a live main area, 44 px targets on touch, contrast at least 4.5:1 (checked), 360 px and 200% zoom checked.

**Views**: `docs/qa/before-after/*.jpg` (desktop Opportunities, decision drawer, Journal, Performance; phone Opportunities and game-research Markets). **Limitations**: Web Vitals are targets, not measurements; text selection stays disabled by the owner's choice.

### Phase 5: advanced research

* Calibration (`/api/calibration`, Performance > Model): decision-time reference and model probabilities are scored once graded (Brier, log loss, ten reliability bins with Wilson ranges), split chronologically by game (earliest 70% train, last 30% untouched holdout); the model is promotable only if it beats the market baseline on holdout log loss with at least 200 decided games, and promotion is a deliberate step: nothing in the stake path reads a model probability.
* Execution (`/api/execution`, Performance > Execution): placed vs modelled price (drift), actual vs suggested stake (fill ratio, partial and zero fills), and wager CLV against the exact contract and the price taken, kept apart from signal movement.
* Portfolio (`/api/portfolio`, Performance > Portfolio): exposure by game, team and venue, capital tied up, drawdown, and conservative stress scenarios.
* Automation: `AUTO_RESCAN_MIN` re-scans only the leagues with games inside `AUTO_HORIZON_HOURS`, in the last scan's mode, while at least `CREDITS_RESERVE` credits remain; alerts fire on eligibility transitions only (new, materially changed, left), deduplicated and expired at kickoff; rankings are not redrawn while a drawer is open.
* The analyst (`/api/explain`, the Explain button in the drawer): a packet of timestamped inputs with ids (selection, reference, offer, EV, stake, signals, conflicts, reasons, current status, coverage, unknowns) is rendered deterministically, or by a language model when `ANTHROPIC_API_KEY` is set, under the rule that every claim cites an input id and nothing outside the packet exists. Probabilities, EV and sizing stay in the deterministic, versioned code.

**Regression checks**: `iridium/tests/test_advanced.py` (4 tests). **Limitations**: calibration needs graded live decisions to say anything; the language-model path is optional and its text is returned beside the packet so every claim can be checked.

### Metric cards and labels (0.4.1)

* Performance cohort bar: the `policy decision-policy/3` and `close window 180 min` badges are gone from the interface. The policy version and `CLOSE_WINDOW_MIN` are unchanged and still drive every calculation; the policy version stays in `/api/performance` and in the drawer's "How This Was Built" line, and the close window in `/api/status` (`quote_policy.close_window_min`) and `.env` (`CLOSE_WINDOW_MIN`).
* Title Case on metric tiles and their supporting text (the CSS uppercase treatment is removed); established abbreviations are preserved: P&L, ROI, CLV, EV, N/A. Every "n/a" placeholder became "N/A".
* Bettor terminology, checked against what each number measures: "No-Vig Probability" replaces "Reference" wherever a probability after removing the bookmaker margin is shown (Opportunities column, drawer, Research, Markets chart view); "Net EV" is explained as "+EV = positive expected value"; "Edge" is in probability points (pp); stakes are shown in "Units" (`1.5 Units`) next to the dollar amount; "CLV" keeps its definition button. The Signals tile that used to read "Avg CLV" measures how the no-vig reference moved after a signal fired (ledger: `close_fair minus pin_fair_at_fire`), not a price anyone took, so it is now "Avg. Signal CLV"; your own bets' closing value stays "Avg. Wager CLV" under Execution. Each term has a "?" definition button in beginner mode.
* Units: probability-point differences (Avg. Signal CLV, Avg. Wager CLV, Edge, Gap, Divergence, Value Left, net move) display as `+0.29 pp` with the subtitle "Probability Points"; only true percentages (win rate, beat-the-close rate, ROI, net EV as a share of money risked) use `%`. Values and definitions are unchanged; only the presentation moved.
* Tiles: supporting text wraps fully (no clamp, no ellipsis) and every tile in a row stretches to the same height; the Journal shows the full date basis ("October 2026 · By Placement Date"), bankroll and unit size ("Bankroll $1,500 · Unit $15"), "$0 Staked", "0 Settled · 0 Open", "0 Pending Bets" and "Peak To Trough, By Placement Date". The six Journal tiles use a wider headline tile on desktop, three columns from 1024 to 1279 px and two on phones. Cards inside a grid can no longer widen the page past the viewport on a phone.

**Regression checks**: `docs/qa/interaction_qa.py` (30 checks, the drawer check reads the new labels), `docs/qa/shots.py` at 1440/1024/768/390 (no JavaScript errors), `pytest` (97). **Limitations**: labels inside charts' SVG axes are unchanged; the API field names (`fair_prob`, `avg_clv_points`) keep their old names so saved exports and scripts still work.

## Stage 1: trustworthy identities and calculations

**What changed**

* Quotes carry three clocks (`source_ts`, `captured_ts`, `ingested_ts`) and a status; a missing source timestamp stays unknown. `Quote.age_minutes` and `markets/view.quote_status` mark quotes **stale** after 90 minutes and **expired** after 6 hours; expired quotes are never priced but keep their history. (`models.py`, `data/store.py`, `data/odds_api.py`, `markets/view.py`)
* One canonical selection key, `event | market | side | signed line`, with home-signed spread lines. Home -1.5 and Home +1.5 never merge; the away spread uses its own signed line in the signal, the card, the journal prefill and settlement. (`models.selection_key`, `markets/view.canonical_line`, `signals/stat_signals.py`, `signals/ledger.grade_side`)
* Win / loss / push triples (`core/prob.py`): normal and matrix distributions give `p_win + p_loss + p_push = 1`; whole-number lines carry real push mass; Under is its own leg; harder lines are monotonic. Settlement rules are versioned (`rules_version`): 1X2 home loses on a draw, two-way ties push, integer totals push.
* Tennis: serve strength is hold rate **plus** break rate; raising the break rate can no longer lower the win probability. (`sports/tennis.py`)
* Eligibility moved to the backend: `eligible`, `watch_price`, `watch_data`, `expired`, `research_only`, each with machine-readable reason codes and one-sentence texts (`models.REASON_TEXT`, `engine/board.build_picks`). Kelly zero stays zero in the API, the card, the drawer, the alert and the journal prefill. Grade B requires positive EV (`TIER_B_MIN_EV` cannot go below 0); there is no negative-EV tier and no minimum pick count.
* Fees: the Kalshi fee is rounded once per order, not per contract.
* Events carry `environment`, provider IDs and a game number; demo events are tagged `demo`; a live scan without a key is refused rather than falling back to synthetic data. (`data/providers.py`, `engine/scan.LiveUnavailable`, `cli --live`)
* Invented fallback odds removed: a prop price is bound to the exact line it was quoted at (`quoted`, `quoted_alt`, `no_quote_at_line`, `no_market`).

**Evidence**: `test_timestamp_round_trip_preserves_source_age`, `test_spread_identity_home_minus_and_plus_never_merge`, `test_away_spread_signal_uses_its_own_signed_line`, `test_negative_ev_is_watch_price_with_zero_stake_everywhere`, `test_kelly_zero_is_preserved_by_bridge`, `test_expired_quotes_are_not_usable`, `test_soccer_three_way_draw_is_a_loss_and_two_way_tie_is_a_push`, `test_integer_total_push_mass_and_monotonic_lines`, `test_tennis_break_rate_direction`, `test_fee_rounds_once_per_order`, `test_prop_line_change_invalidates_the_quoted_price`, `test_live_scan_without_key_is_refused`.

**Limitations**: quarter-line (Asian) markets are not supported and are not pretended to be; draw-no-bet is settled as a two-way market only where a book quotes it as such.

## Stage 2: performance evidence

**What changed**

* Every priced row of every scan is frozen as a **decision snapshot** (`decisions` table: quote with clocks, reference and model estimates, policy version `decision-policy/2`, net EV, eligibility and reasons, stake). Later scans add rows; they never rewrite earlier ones. Scans are recorded with status and counts and published atomically (`scans` table, `scan:{env}:last_json`).
* The ledger records environment, selection key, rules and score versions; reliability, hit rates and bands count **qualified closes** only (a close seen inside `CLOSE_WINDOW_MIN` = 180 minutes) and only in the same environment. Unqualified closes are stored with a reason. Rated picks are graded **as first fired, at their own line**; no maximum-score or cross-line merging. Cumulative rows are labelled as overlapping and disjoint bands are provided. Every rate carries a Wilson 95% range and a small-sample label. (`signals/ledger.py`)
* Settlement is an explicit, idempotent job (`engine/settle.py`: Run Settlement in Performance, `python -m iridium settle`, or at the end of a scan). Viewing a page never mutates the record; pages show the last settlement.
* Backtest uses a strict as-of rule (only observations at or before the cutoff), excludes events whose history begins after the cutoff, reports exclusions by reason, and runs in its own `replay` environment. (`engine/backtest.py`)
* The journal keeps `unit_size_at_placement`, the actual price and side of every contract (Under is its own contract), an audited corrections log for every edit / settlement / deletion, and one cohort function that drives the summary, curve, calendar, breakdown, table and CSV export. (`journal.py`)

**Evidence**: `test_environments_never_mix_in_ledger`, `test_replay_excludes_events_without_pre_cutoff_history`, `test_unqualified_close_is_recorded_with_reason`, `test_decision_policy_keeps_different_lines_apart`, `test_journal_units_survive_unit_size_change_and_props_bind_side`, `test_cohort_scope_is_shared_by_summary_curve_calendar_table_and_export`, `test_decision_snapshot_carries_its_provenance`, `test_demo_scan_publishes_decisions_and_settlement`, `test_ledger_grading_and_shrinkage`.

**Limitations**: the "paper" environment exists as a scope but no forward-paper run has been started; that needs live scans over time (Stage 5).

## Stage 3: statistics and MLB

**What changed**

* The backend owns sample selection: one pipeline (`stats/windows.select_window`, `select_team_window`) picks the games for H2H / L5 / L10 / L20 / L50 / this season / last season / home / away, and the same list feeds the record, the hit rate, the bars ("Showing N of M", paginated), the dates, the sample table and the CSV export. H2H and prior-season windows read the full log, not the latest 25 games.
* Missing measurements (a null pitch count) are excluded and counted as excluded, never zero-filled.
* MLB FIP uses the real formula when hits by pitch and home runs are known (`(13 HR + 3 (BB + HBP) minus 2 K) / IP + 3.15`); otherwise a labelled K/BB proxy (`sp_kbb_proxy`) is used and the stat catalog says which.
* Team profiles and caches are keyed by event, so two games between the same clubs on the same day keep separate starters, logs, prices, reports and settlements.
* Metric lineage: every stat definition names its source (`espn`, `mlb_statsapi`, `nhl_api`, `derived`, `external`); every game report carries `coverage` and `freshness`.
* Models track missing inputs and report a confidence; below `MODEL_MIN_CONFIDENCE` they emit no signal and the row is `watch_data`. The model is labelled experimental everywhere and never used for stakes.

**Evidence**: `test_l50_window_reconciles_count_hits_bars_and_dates`, `test_h2h_and_prior_season_use_the_full_log`, `test_missing_pitch_count_stays_missing`, `test_model_missing_inputs_emit_no_signal`, `test_two_games_same_teams_keep_separate_profiles`, `test_player_windows_and_default_line`, `test_demo_team_report_and_pitcher_patterns`.

**Limitations**: no fitted model has been validated against the market on real chronological data; a "simplest fitted model versus market baseline" report cannot be produced from synthetic data and is therefore not claimed (see VALIDATION.md, section 5).

## Stage 4: the interface

**What changed**

* Rebuilt as vanilla ES modules (`dashboard/static/js/`: `core.js`, `charts.js`, `intro.js`, `logform.js`, `app.js`, `pages/*`) on a design-token stylesheet (`css/app.css`): background #0B0E14 / #121722 / #192131, text #F2F5FA / #B4BECE / #929EB2, cyan-to-violet accent, 4 px spacing scale, 56 px rows, 120 to 180 ms motion, Geist (bundled, OFL) as the only typeface.
* Four primary destinations (Opportunities, Markets, Research, Performance) plus Journal and Settings; 224 px left navigation and 64 px top bar on desktop; a bottom bar (Opportunities / Research / Journal / More) and card layouts on phones; hash router with deep links for every filter, tab, team, player, stat, line and window.
* Opportunities: exact-contract table (desktop) and cards (mobile) with eligibility filters, sort, "new ranking available" when a scan lands while a drawer is open; the drawer shows price validity (three clocks and status), the probability chain, evidence for and against, and every book.
* Markets: the moves table (and phone cards), the evidence panel, the enhanced odds chart, and Hit Rate By Rating with cumulative and disjoint views.
* Research: all games regardless of signal strength, game pages with Overview / Markets / Stats / Lineups / History, the stat tracker, players, pitchers, props, zone maps.
* Safety and access: no inline JavaScript; every control is a delegated `data-act` with JSON arguments; all text is escaped; dialogs trap focus, mark the page `inert`, close on Escape and return focus; visible focus on rows and tabs; request versioning so an older response cannot overwrite a newer selection; per-panel skeleton and error states; empty and stale states written in plain words; the intro is about two seconds long on every launch, and reduced-motion users get a still splash of under a second instead of movement.
* Verified at 1440 / 1024 / 768 / 390 (screenshots in `docs/qa/shots/` are produced by `docs/qa/shots.py`); 17 interaction checks pass (`docs/qa/interaction_qa.py`).

**The user's own list, item by item**

| Asked for | Done |
|---|---|
| Cinematic logo intro: the ball rises inside the bar, pops out into place, the wordmark spreads from the centre while fading in, the slogan fades in place, subtle depth and lighting, minimal background | `index.html` + `css/app.css` (`#intro`): plays on every launch, about two seconds; under reduced motion the finished logo is shown still for under a second |
| Remove the over-explaining paragraphs on the signals screen | gone from Markets for every sport |
| Capitalise the first letter of every word in tab headings | every heading and tab is Title Case ("Hit Rate By Rating", "Small Sample") |
| A simpler "Today's board" strip without words | rank, crest, side code, market code and score only |
| Remove the explanation text under each tab | removed; the plain-English help lives in Settings |
| Remove the "L10 7-3 · L10 3-7 · H2H" line under each game | removed everywhere |
| Team logo next to the name and the record under it, every tab | `teamBlock` (crest + name + record) everywhere teams appear; monogram fallback when a crest is unavailable |
| The logo's glow behind the nav bar, never overlapping it | the glow is a layer under the nav items (`z-index`); the bar always sits in front |
| Consolidate Games and Stats: open the game, then the stats | Research: game list, then Overview / Markets / Stats / Lineups / History tabs |
| Games tab lists all games for the day regardless of signal strength | Research lists every event of the scan |
| Odds chart like the reference: straight segments between dots, gradient under the blue line, dotted orange second line, no Smooth/Step options, exact value and time on hover | `charts.oddsChart`: straight segments, gradient fill, dotted other side, tooltip on pointer and keyboard; Smooth/Step removed |
| No em dashes anywhere; use a colon if needed | none in the interface, narratives, verdicts, docs or code comments that reach the screen |
| Signal games at the bottom moved to the top, more space, delete unnecessary elements | the ranked strip is the first element on Markets; descriptions removed |
| Geist as the main font, bold allowed | Geist 400 to 800 bundled from `@fontsource/geist-sans` (OFL licence included) |
| Real league logos, dark until selected, then coloured | league marks from the public CDN, desaturated at rest, full colour when selected, with an icon fallback offline |

**Second round (after review)**: the intro plays on every launch and was shortened to about two seconds; the sidebar footer text was removed; team crests are drawn with no box behind them (the monogram fallback keeps its tile); NCAAF and NCAAMB use their own league marks, looked up from ESPN's scoreboard and cached for two weeks, with a fallback chain (college-football / mens-college-basketball, then the NCAA seal, then a neutral icon); the dotted underline under tile labels is gone; the Performance and Journal tiles have the 300 ms hover (label underline sweeping left to right, 1.03 scale that does not move neighbours, a glowing logo-blue #60A5FA border); the six Journal tiles sit on one line from 1024 px up (three per row on phones) and the chart, goal, calendar, accuracy and bets follow directly beneath.

**Third round (after review)**: ESPN's CDN turned out to have no league mark at all for college football, college basketball or tennis (it only publishes generic sport icons for them, which is why those pills showed a neutral icon), so the NCAA mark is now bundled with the app (`static/img/leagues/ncaa.svg`, the public-domain vector from Wikimedia Commons, see the NOTICE file) and used for NCAAF and NCAAMB; tennis keeps a neutral icon. The "messed up" crests were ESPN's standard editions of navy, brown and black crests (Penn State, Duke, Notre Dame, Cowboys, Seahawks, Yankees, Padres and others) disappearing into the dark background; every crest and league mark now loads ESPN's `500-dark` edition first (drawn for dark screens, with a keyline where the crest needs one) and falls back to the standard edition, then to the monogram. Crest images are no longer rounded or clipped at the corners. The page cannot be selected or copied with the mouse (typing fields still work); the hover explanations on words and all hover titles are gone (`docs/DICTIONARY.md` defines every term instead); the tile glow fades in and out over 900 ms while the pop stays at 300 ms.

**Limitations**: crests and league marks come from a public CDN and are trademarks of their owners; offline or for an unknown team the monogram shows. A future commercial release should settle its own licensing position (see DATA_SOURCES.md).

## Stage 5: forward validation

**Status: not claimed.** The pieces are in place (environments, immutable decisions, qualified closes, the settlement job, cohort reports with ranges), but a forward-paper record needs real scans over real time. Nothing in this release asserts that any signal or model is profitable. The hit-rate tracker and the beat-the-close rate are the instruments that will answer that, and they refuse to answer on small samples.

## Stage 6: local deployment

**What changed**

* No third-party runtime dependency: FastAPI, uvicorn, requests and python-dotenv were replaced by the standard library (`dashboard/server.py`, `data/http.py`, `config.load_dotenv`). `requirements.txt` lists only `pytest` for development.
* `Iridium.exe`: `make_app.py` copies the code-signed `pythonw.exe` and runtime DLLs from the user's Python installation, writes `Iridium._pth` and a `.pth` hook, smoke-tests the result and creates Desktop and in-folder shortcuts with the Iridium icon (COM through `ctypes`; no PowerShell). `iridium_launcher.py` starts the server on 127.0.0.1, opens the browser, reuses a running instance, picks a free port, logs to `data/launcher.log`, and stops on Quit or after ten idle minutes. `Iridium.pyw` is the no-exe fallback; `Start Iridium.py` keeps a console. `install.py` does all of it once. The mechanism was exercised end to end on Linux with a copied interpreter (start, serve, Quit, idle stop). See `packaging/README.md` for the Smart App Control reasoning and the limits (Python icon on the exe; re-run after a Python upgrade; Store Python gets a shortcut instead).
* Schema migrations (`data/store.migrate`, version 3) that only add columns and tag ambiguous rows `legacy_unverified`; `python -m iridium backup` and `migrate` commands; `doctor` prints the schema version and per-source reachability; the Data Health panel shows source failures and the quote policy.
* Secrets: the bundle ships `.env.example` only; `.env` is created locally and never packaged; nothing echoes credentials into logs.

**Limitations**: single-user, local only. A public version needs authentication, per-user isolation and server-side secret handling before any write endpoint is exposed; none of that is claimed here.
