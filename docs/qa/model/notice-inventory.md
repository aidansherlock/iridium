# Notice inventory: the classic desk

Taken 23 December 2026 from the worktree `iridium-model`. Another session was committing to this branch while the inventory was made: it began at commit `20f9741` and the line numbers were checked again at `a356c3b`, after that session shortened helper text in `pages/settings.js`, `pages/opportunities.js`, `features/licence.js`, `features/orderbook.js`, `features/props.js`, `newuser/apikey.js`, `newuser/health.js` and `newuser/limits.js`. If those files have moved again, a line number in them can be off by a line or two; search for the quoted text.

This is an inventory, not a decision. Nobody who wrote it is a lawyer. "No rule found" means: nothing in `CLAUDE.md`, `docs/DATA_LICENSES.md`, `docs/BRAND.md` or the launch checklist (`iridium-0.10.0/docs/legal/launch-review-checklist.md`) asks for the text. It does not mean the law does not ask for it.

How this was made: grep across `iridium/dashboard/static/index.html`, `iridium/dashboard/static/js/**`, `iridium/dashboard/server.py` and the Python modules whose strings the API returns, then each hit opened to confirm it is text a user sees and not a comment or a test. Repeat counts come from reading the code, not from a running desk. N means the number of rows on screen.

Short paths: `js/` is `iridium/dashboard/static/js/`. `server.py` is `iridium/dashboard/server.py`. `sources.py` is `iridium/data/sources.py`.

## What the four documents actually require

| Source | What it says | What it requires on screen |
|---|---|---|
| `docs/DATA_LICENSES.md`, registry, column "Attribution text" | Eight sources have an attribution line. The Odds API: "none required". | The eight lines, word for word |
| `docs/DATA_LICENSES.md`, registry, column "Retention rule" | nflverse: "credit and licence link kept with the data". Retrosheet: "the notice is shown wherever the data is". Chadwick and Lahman: "credit kept with the data". | The credit next to the data, not only on a Credits screen |
| `docs/DATA_LICENSES.md`, "What the interface does when a source is gated" | "It says so. ... Nothing is substituted: no demo data, no padded sample, no silent fallback." | One sentence per gated source where the data would have been |
| `docs/DATA_LICENSES.md`, notes | "Kalshi and Polymarket prices that arrive through The Odds API ... are shown in both modes, labelled indicative. An indicative price never carries a stake." | The word "indicative" on those prices |
| `CLAUDE.md`, Standards, Freshness | "every price shows its source and age. Stale prices dim and say \"stale\"." | Source, age, the word "stale" |
| `CLAUDE.md`, rule 7 | "Unknown is not zero. An unknown fee, a missing close or a stale price is shown as unknown" | The word "unknown" |
| `CLAUDE.md`, rule 5 | "No profit language. Never write \"guaranteed\", \"sharp money\", \"verified picks\" or \"winning\". Report results as CLV and calibration with sample size and dates." | A ban on words, plus sample size and dates on results. It does not ask for a disclaimer |
| `CLAUDE.md`, rule 6 | "The legacy record and any 30-day result are not proof of skill." | A constraint on claims. The record page states it once |
| `CLAUDE.md`, Standards, Model honesty | "A 0 to 100 rating is not a probability." | A constraint on how a rating is described |
| `CLAUDE.md`, Standards, Logos | "team marks are trademarks. The app shows monograms only." | No crests. It does not ask for a trademark sentence |
| `CLAUDE.md`, "What Iridium is" | "It never places an order and never promises profit." | A description of the product. It does not ask for the sentence on screen |
| Launch checklist, Product and customers | "Whether \"not placing a bet\" answers any regulatory question. The website already says it does not." | Nothing. It is an open question |
| Launch checklist, Product and customers | "The beta line \"18 or older\" is printed on the home page. Counsel has not confirmed an age, a country rule, or how it would be enforced." | Nothing decided. No age line and no helpline is required by any document here |
| Launch checklist, Brand and insurance | "Permission to use the name, the mark, and any league or team reference. The desk shows monograms, not crests." | Nothing decided |
| `docs/BRAND.md` | Colour table only: Warning `--warn` is for "stale, demo, caution". | No notice text |

The demo label has no licence or legal rule behind it. Two of the product's own published sentences promise it: the Terms page ("Demo mode is labeled demo. Its prices are sample data.", `server.py:516`) and the landing page ("The demo and this page use synthetic data, and both say so.", `landing.html:152`). It is treated below as required once, on that basis and on the Freshness rule (a price shows its source).

## Table 1: every notice, disclaimer, demo label and attribution line

### Demo labels

| # | Text | Where (file:line, screen) | On screen at once | Rule |
|---|---|---|---|---|
| D1 | `DEMO` (the mode in capitals; reads `LIVE` otherwise) | `js/app.js:123`, header pill, every page | 1 | Own promise: Terms "Demo mode is labeled demo." (`server.py:516`); `CLAUDE.md` Freshness: "every price shows its source" |
| D2 | `Research only` (takes the place of "Eligible" on demo data) | Defined `js/core.js:33`. Shown: `js/pages/opportunities.js:91` (chip on every eligible row), `js/pages/opportunities.js:138` (scope tab "Research only · N"), `js/lens.js:298` (detail panel, Status row), `js/lens.js:395` (chip), `js/pages/research.js:131` (chip per pick on a game), `js/pages/home.js:59` (tile label), `js/pages/home.js:79` (board card label) | Opportunities: N + 1, plus 1 with the detail panel open. Home: 2 | No rule found. It repeats D1 |
| D3 | `Demo data: research only, never a recommendation.` | Defined `js/core.js:32`. Shown: `js/lens.js:298` (detail panel, under Status), `js/lens.js:244` (the "why" line when it is the first reason) | 1 to 2 | No rule found |
| D4 | `demo data` (short reason) | Defined `js/core.js:19`. Shown: `js/pages/opportunities.js:80` and `:203` (row reason, reason filter), `js/pages/home.js:56` | Up to N + 1 | No rule found |
| D5 | `Demo data: for learning the desk. Nothing here is a live price.` | Defined `js/core.js:35`. Shown: `js/pages/opportunities.js:91` (tooltip on the row chip) | 1 on hover, per row | No rule found |
| D6 | `Research only: demo data.` (last sentence of the eligibility definition) | `js/core.js:83`, definition tooltip | 1 on hover | No rule found |
| D7 | `Demo data: for practice, never a bet` | `js/newuser/reasons.js:46`, the plain "why" line on a card or row with no stake (beginner mode) | Up to N | No rule found |
| D8 | `Synthetic demo data.` (end of the detail panel's footer line) | `js/lens.js:261`, detail panel | 1 | No rule found. Repeats D1 |
| D9 | `demo data` (end of the provenance line) | `js/lens.js:209`, detail panel, Prices | 1 | `CLAUDE.md` Freshness (source of the price). This one is the source label |
| D10 | `Labelled Demo` | `js/lens.js:332`, detail panel, Share snapshot heading | 1 | No rule found |
| D11 | `Sample data` (bold, end of the table caption) | `js/pages/opportunities.js:186`, Opportunities table caption | 1 | No rule found. Repeats D1 |
| D12 | Chip `DEMO` and `Synthetic prices generated for the demo. Never live.` | `js/features/props.js:125`, props board on a game page | 1 | No rule found. Repeats D1 |
| D13 | Chip `Demo` and `Synthetic data. Never live.` Tooltip: `Demo: synthetic data generated by Iridium. Never live.` | Banner `js/pages/research.js:380` (player props page). Chip also at `js/pages/research.js:93` and `:136` (Research list, game header). Tooltip text `js/pages/research.js:62` | Player page: 2 (banner chip and sentence). Research list: 1 | No rule found. Repeats D1 |
| D14 | Fixture versions: `Made-up player, books and prices for testing. Never live and never a performance claim.` / `Fixture: made-up test data from a published sample. Never live, never a performance claim.` / `FIXTURE sample {v}: made-up player, books and prices for testing. Never live, never a performance claim.` / `Fixture: made-up books, prices and forecasts for checking the chart. Never live, never a performance claim.` | `js/pages/research.js:380`, `js/pages/research.js:62`, `iridium/fixtures.py:136`, `iridium/engine/pricepath.py:168` (shown through `js/pricepath.js:253`) | 1 to 2 on a fixture page | No rule found. Fixtures are a test aid |
| D15 | `Fixture data (sample {v}): this entry is saved in the Demo cohort with the fixture label and never counts as live.` | `js/logform.js:42`, Record bet form | 1 | No rule found |
| D16 | Row label chip `Demo` / `Fixture` / `Replay` / `Live` | `js/pages/journal.js:211-212` (every journal row), `js/pricepath.js:272` | N on Bets | No rule found. The cohort picker above the table already says which environment is shown |
| D17 | `Synthetic demo data. A sample of what a graded record looks like. None of these calls was made.` | `js/pages/record.js:28`, Record page with an empty demo ledger | 1, and its second half is said again by D18 | No rule found |
| D18 | `A sample of what a graded record looks like. None of these calls was made. It is not a record of profit, and a small sample is not proof of skill.` then `The demo ledger itself has no call in it yet.` | `iridium/engine/audit_ledger.py:113` and `js/pages/record.js:46`, foot of the Record page | 1 (so "None of these calls was made" is on screen twice with D17) | Second sentence: `CLAUDE.md` rule 6. First sentence: no rule found |
| D19 | `This ledger is the demo's synthetic data.` | `js/pages/record.js:46`, foot of the Record page on demo | 1 | No rule found. Repeats D1 |
| D20 | Chip `DEMO DATA` | `js/pages/guard.js:39` (Edge Guard), `js/pages/reportcard.js:62` (Report card), `js/pages/autopsy.js:84` (Autopsy heading), `js/pages/autopsy.js:49` (prefix in the import picker) | 1 per page, 2 on Autopsy | No rule found for Guard (repeats D1). On Report card and Autopsy it marks a made-up sample loaded beside the user's own file, which D1 does not cover |
| D21 | `The sample is made up and badged DEMO DATA wherever it appears.` and button `Load demo autopsy (Sample data)` | `js/pages/autopsy.js:58`, `js/pages/autopsy.js:54`, Autopsy empty state | 2 | No rule found |
| D22 | `· sample data` | `js/features/makerdesk.js:45`, every guard row in the cancel guards panel | N guards | No rule found |
| D23 | Chip `Demo mode`; `Synthetic, demo only` / `Synthetic, seeded {time}`; `Demo, no API use`; `Not used on sample data`; `Demo data` (zone map source) | `js/pages/settings.js:65`, `js/pages/settings.js:94`, `js/pages/settings.js:173`, `js/pages/guard.js:78`, `js/pages/research.js:479` | 1 each | No rule found. These are settings states, not warnings |

### Research only, not advice, not proof

| # | Text | Where | On screen at once | Rule |
|---|---|---|---|---|
| R1 | `Research only, not a recommendation.` | `js/lens.js:261`, detail panel footer (demo only) | 1 | No rule found |
| R2 | `Iridium is for information only. Nothing here is a guarantee of profit, and Iridium never places a bet.` | `sources.py:95`, shown at `js/features/licence.js:17` (Settings, Credits and data sources, Notices) | 1 | No rule found. Note: `CLAUDE.md` rule 5 bans the word "guaranteed"; this sentence uses "guarantee" in the negative |
| R3 | `For information only, with no promise of profit. 21 and over, or the legal age in your state. Gambling problem? Call or TEXT 1-800-GAMBLER.` | `js/features/licence.js:10` | 0. The constant is defined and nothing prints it | No rule found. Dead code |
| R4 | Terms page: `Iridium compares sports prices and keeps a record. It does not place a bet or a trade, hold funds, or connect to a brokerage or sportsbook account.` / `Iridium is an informational market-analytics tool. Nothing in it is financial, investment, or legal advice, and nothing in it promises profit, a hit rate, or a result.` / `Demo mode is labeled demo. Its prices are sample data. A paper record is the operator's note, not a brokerage statement.` | `server.py:514-516`, page `/terms` (linked from Settings, `js/pages/settings.js:92`) | 1 each, on its own page | No rule found. Launch checklist: the drafts need "Counsel's review" |
| R5 | `Iridium: {title}. An informational market-analytics tool; it places no trades.` | `server.py:549`, the meta description of `/privacy`, `/terms`, `/risk`, `/security` | 0 on screen (search and link previews only) | No rule found |
| R6 | `(general info under 26 U.S.C. § 165(d), not tax or legal advice)` and `Illustrative general info under 26 U.S.C. § 165(d), not tax or legal advice.` | `js/features/makerdesk.js:147` (Settings switch label), `server.py:1703` shown at `js/features/makerdesk.js:137` (maker plan, after-tax line) | 1 each, on different screens | No rule found |
| R7 | `General contract summary only; verify the full exchange rulebook before trading.` | `iridium/markets/contracts.py:111`, shown at `js/features/makerdesk.js:135` (maker plan, Settlement rules check) | 1 | No rule found. `CLAUDE.md` open decisions: "the settlement warnings are general wording: both still need checking" |
| R8 | `This table records a terms review. It is not legal advice and not a statement that any source is licensed to Iridium.` then `Terms read {date}. The full table is in docs/DATA_LICENSES.md.` | `iridium/features/licence.py:12`, shown at `js/features/licence.js:22` (Credits and data sources) | 1 | `docs/DATA_LICENSES.md`, opening paragraph: "It is not legal advice, and it does not say that any source is licensed to Iridium" (the document says it about itself; it does not ask the app to print it) |
| R9 | `A record of price against the Pinnacle close, with its sample size and dates. It is not a record of profit, and a small sample is not proof of skill.` | `iridium/engine/audit_ledger.py:88`, shown at `js/pages/record.js:46` (foot of the Record page) | 1 | `CLAUDE.md` rule 6: "not proof of skill"; rule 5: "Report results as CLV and calibration with sample size and dates" |
| R10 | `This is a past hit rate against today's line, not a probability or a forecast.` | `js/pages/research.js:392`, player props page, inside the closed "How it is counted" fold | 1, hidden until opened | `CLAUDE.md` Model honesty: "A 0 to 100 rating is not a probability" (nearest; the rule is about ratings) |
| R11 | `Kinds of evidence share data, so agreement is not proof.` | `js/core.js:51`, Confluence definition tooltip (`js/lens.js:313`) | 1 on hover | `CLAUDE.md` Model honesty (nearest) |
| R12 | `A market reference, not an Iridium forecast.` | `iridium/engine/pricepath.py:87`, shown at `js/pricepath.js:194` (price path chart) | 1 | `CLAUDE.md` Model honesty: "the baseline is Pinnacle no-vig at call time" (nearest) |
| R13 | `experimental` / `Experimental, Never sizes A Stake` / `The model is experimental and never sizes a stake.` / `The model is labelled experimental everywhere and never sizes a stake.` | `js/core.js:19`, `js/core.js:32`, `js/compare.js:71`, `js/lens.js:129`, `js/lens.js:157`, `js/lens.js:166`, `js/lens.js:312`, `js/lens.js:374`, `js/pages/performance.js:31`, `js/pages/performance.js:68-70` | Detail panel: up to 4. Performance, Model tab: 4 | No rule found by those words. Nearest: `CLAUDE.md` Model honesty |
| R14 | `Research snapshot, not a bet. Prices are as of the scan time; nothing here was placed.` | `iridium/engine/lens.py:130`, inside the copied or downloaded snapshot (`js/lens.js:337-343`) | 0 on screen (it travels in the shared text) | No rule found |

### Never places orders

| # | Text | Where | On screen at once | Rule |
|---|---|---|---|---|
| N1 | Tooltip `Record a bet you placed yourself. Iridium never places orders.` | `index.html:79` (header Record bet button, every page), `js/app.js:133` (header selection chip), `js/lens.js:392` (detail panel button), `js/pages/markets.js:32` (Markets card button) | Hover only. Three buttons can carry it on one screen | No rule found. `CLAUDE.md` describes the product this way; the launch checklist leaves the regulatory weight open |
| N2 | `You place the order yourself. Iridium never places orders.` | `js/lens.js:261`, detail panel footer | 1 | No rule found |
| N3 | `Nothing recorded yet. Record a bet you placed yourself ... Iridium never places orders.` | `js/pages/journal.js:79`, Bets empty state | 1 | No rule found |
| N4 | `Iridium never places bets.` | `js/pages/settings.js:98`, Settings, Help fold | 1 | No rule found |
| N5 | `A bet you placed yourself. Nothing is sent to a sportsbook.` plus ` Iridium never asks for a sportsbook login.` | `js/logform.js:18` and `js/newuser/record.js:15`, Record bet form | 1 (two sentences) | No rule found |
| N6 | `Checked at each scan against the latest stored Pinnacle price. Iridium never places or cancels an order.` | `js/features/makerdesk.js:51`, cancel guards panel | 1 | No rule found |
| N7 | `You place and cancel the order yourself, at the venue.` | `js/features/makerdesk.js:89`, guard form | 1 | No rule found |
| N8 | `It notifies on your alert channels and never places a bet.` | `js/core.js:81`, Watch definition tooltip (`js/lens.js:323`) | 1 on hover | No rule found |
| N9 | `Public data, paper only` | `js/features/orderbook.js:20`, Settings, Data Health, Kalshi logger | 1 | No rule found |
| N10 | The same statement inside R2 (`sources.py:95`), R4 (`server.py:514`) and R5 (`server.py:549`) | see those rows | see those rows | No rule found |

With the detail panel open on a contract that has a maker guard, N2 and N6 are both on screen as text, and N1 sits behind three buttons.

### Risk, age and gambling harm

| # | Text | Where | On screen at once | Rule |
|---|---|---|---|---|
| H1 | `Gambling problem? Call or text 1-800-GAMBLER.` (the number is a phone link) | `js/pages/guard.js:34`, foot of the Edge Guard page | 1 | No rule found. Launch checklist: no age or helpline decision has been made |
| H2 | `Gambling problem? Call or TEXT 1-800-GAMBLER.` | `sources.py:97`, shown at `js/features/licence.js:17` (Credits and data sources, Notices) | 1 | No rule found |
| H3 | `You must be 21 or older, or the legal betting age in your state.` | `sources.py:96`, shown at `js/features/licence.js:17` | 1 | No rule found. Launch checklist: "Counsel has not confirmed an age" |
| H4 | `Betting and trading event contracts can lose money. If gambling is causing you harm, the National Problem Gambling Helpline, operated by the National Council on Problem Gambling, takes calls and texts at 1-800-MY-RESET.` | `server.py:524`, page `/risk` | 1 | No rule found. The desk's Settings links to Privacy, Terms and Security but not to Risk (`js/pages/settings.js:92`); `/risk` is reached only from the nav on the other notice pages (`server.py:546`) |
| H5 | `Iridium is intended for adults. Any decision to place a bet or a trade is yours, made on a venue of your choosing and under that venue's own terms. You are responsible for following the law where you live.` | `server.py:517`, page `/terms` | 1 | No rule found |
| H6 | `A calculation against a no-vig reference is not a promise that the price can be traded, and a past record is not a forecast.` | `server.py:523`, page `/risk` | 1 | No rule found (nearest: `CLAUDE.md` rule 6) |
| H7 | "What to expect": `A good bet still loses often. Positive expected value means the price was better than the true odds. It does not mean the pick wins. Expect losing days and losing weeks.` / `A short record proves little. Until you have a few hundred bets, a hot or cold run is mostly luck. Judge the method, not last week.` / `Beating the closing line is not profit. It is a sign you got a good price. Money only shows over many bets, and it is never certain.` / `Iridium finds prices. It cannot make a pick win.` | `js/newuser/expectations.js:11-13` and `:20`. The link "What to expect" is at `js/newuser/expectations.js:19`, on Bets (`js/pages/journal.js:76`) and Performance (`js/pages/performance.js:37`), beginner mode only | The link: 1. The text: only in its dialog | Second point: `CLAUDE.md` rule 6: "Luck dominates for thousands of bets". The rest: no rule found |
| H8 | `Requires simultaneous fills on both venues; a partial fill leaves directional exposure. Stake limits and a moved line can undo it.` | `iridium/core/arbitrage.py:120`, shown at `js/features/middles.js:18` (detail panel, Overlapping totals) | 1 | No rule found. This is execution risk, not gambling harm |
| H9 | The dead constant R3 also carries an age line and a helpline | `js/features/licence.js:10` | 0 | No rule found |

Three things here disagree with each other and need the owner: the age is "21 or older" in H3, "adults" in H5, and "18 or older" in the launch checklist's account of the home page; the helpline is 1-800-GAMBLER in H1 and H2 and 1-800-MY-RESET in H4.

### Data attribution

| # | Text | Where | On screen at once | Rule |
|---|---|---|---|---|
| A1 | The Credits list, eight lines word for word: `College football data from CollegeFootballData.com.` / `College basketball data from CollegeBasketballData.com.` / `NFL data from nflverse, licensed CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). FTN Data via nflverse (CC BY-SA 4.0).` / `The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at www.retrosheet.org.` / `Player identifiers from the Chadwick Bureau register, Open Data Commons Attribution License (ODC-BY 1.0).` / `Season statistics from the Lahman Baseball Database, Creative Commons Attribution-ShareAlike 3.0 Unported (CC BY-SA 3.0).` / `Weather forecasts from the National Weather Service (public domain). No endorsement by the National Weather Service is implied.` / `Weather Data Provided by Visual Crossing (https://www.visualcrossing.com/).` | `sources.py:46-64` (the registry), served by `iridium/features/licence.py:9`, shown at `js/features/licence.js:18` (Settings, Credits and data sources) | 1 each | `docs/DATA_LICENSES.md`, registry, "Attribution text" for each source |
| A2 | The Retrosheet notice again, on the team page | `iridium/data/retrosheet.py:77`, shown at `js/pages/research.js:280` (team page notes), `js/pages/research.js:279`, and `js/pages/research.js:170` (game coverage block, first two notes only) | 1 per MLB team page | `docs/DATA_LICENSES.md`, Retrosheet retention: "the notice is shown wherever the data is" |
| A3 | `{year} season: {W}-{L}, ... (Lahman Baseball Database, CC BY-SA 3.0).` | `iridium/data/lahman.py:53`, team page notes (`js/pages/research.js:280`) | 1 | `docs/DATA_LICENSES.md`, Lahman retention: "credit kept with the data" |
| A4 | `Forecast at the start (National Weather Service, assuming the home team's usual open-air venue): ...` | `iridium/data/nws.py:82`, game notes | 1 | `docs/DATA_LICENSES.md`, National Weather Service attribution |
| A5 | `Not available in this build: {source} ({what it takes}). {why} (terms read {date}).` | `sources.py:136`, added to notes at `iridium/data/providers.py:278`, shown at `js/pages/research.js:170` and `:280`; also `server.py:943` (zone maps) | 1 per gated source, per page | `docs/DATA_LICENSES.md`, "What the interface does when a source is gated": "It says so." |
| A6 | Credits screen, gated list: `{name}: {takes}. {why}.` then `Where one of these would have filled a screen, the screen says the data is not available. Nothing is substituted.` | `js/features/licence.js:19-21` | 1 | Same section of `docs/DATA_LICENSES.md` |
| A7 | `Odds and prices: The Odds API (Pinnacle, US books, Kalshi and Polymarket as indicative prices through The Odds API, exchanges) ... Records and player logs in a commercial build: nflverse, CollegeFootballData, CollegeBasketballData, Retrosheet and Lahman where those terms allow. ESPN, the MLB Stats API, the NHL API and Baseball Savant are not used in commercial mode.` | `js/pages/settings.js:85`, Settings, "Providers and setup" fold | 1, hidden until opened | No rule found. `docs/DATA_LICENSES.md`: The Odds API attribution is "none required". It restates A1 and A6 |
| A8 | Source words on a price: `Books' Prices (The Odds API)`, `Pinnacle price feed`, `Displayed price from {provider}`, `Pinnacle reference, margin removed by the {method} method · as of {time}` | `js/lens.js:130`, `js/lens.js:282`, `js/lens.js:209` | 1 each in the detail panel | `CLAUDE.md` Freshness: "every price shows its source and age" |

A gap to check, not a removal: nflverse's rule is "credit and licence link kept with the data", and the NFL team and player pages print no nflverse credit. The credit is only on the Credits screen (A1). The same question applies to CollegeFootballData and CollegeBasketballData ("no bulk redistribution" is their retention rule, so the Credits screen may be enough).

### Trademark

| # | Text | Where | On screen at once | Rule |
|---|---|---|---|---|
| T1 | `Names of sportsbooks, leagues and teams are used for identification only. Iridium has no affiliation with them and is not endorsed by them.` | `sources.py:99`, shown at `js/features/licence.js:17` (Credits and data sources, Notices) | 1 | No rule found. `CLAUDE.md` Logos asks for monograms, not for this sentence. Launch checklist: permission for "any league or team reference" is undecided |

No copyright line (©) and no "Powered by" line exists anywhere on the classic desk.

### Other

| # | Text | Where | On screen at once | Rule |
|---|---|---|---|---|
| O1 | `Odds and statistics are unofficial and may be delayed.` | `sources.py:98`, shown at `js/features/licence.js:17` | 1 | No rule found |
| O2 | `Free tier: signals appear {N} minutes after they are made. ...` | `js/pages/opportunities.js:209`, Opportunities, free tier only | 1 | A tier line. `CLAUDE.md` rule 3 freezes tier lines; this is a product fact, not a disclaimer |
| O3 | `Sportsbooks often limit accounts that win, sometimes within days. Limited at {book}? Mark it` | `js/newuser/limits.js:11` and `:15`, top of the detail panel on a sportsbook price (beginner mode) | 1 | No rule found |
| O4 | Privacy lines: `Saved only in the .env file on this computer. Sent only to the Odds API, to check it.` / `Your API key is saved only in the .env file on this computer and is sent only to The Odds API ...` / `Credentials redacted` / `They hold no credentials and none of your bankroll, stakes or profit. Nothing is sent automatically.` / `Copy the diagnostics into your message. They contain no credentials and none of your bankroll, stakes or profit.` / `Credentials are redacted and your bankroll, stakes and profit are omitted. ...` / `Kept on this computer ... Nothing is sent by itself.` / `Sent to api.anthropic.com` | `js/newuser/apikey.js:12` (setup dialog), `js/pages/settings.js:98` (Help fold), `js/pages/settings.js` Support rows (edited by the other session; near line 90), `js/newuser/support.js:25` (Feedback dialog), `server.py:1117`, `iridium/engine/diagnostics.py:57`, `js/features/away.js:23`, `js/pages/settings.js` Data rows | Settings with Help open: about 4. Feedback dialog: 1 | No rule found. Launch checklist: "Which privacy law applies. Not decided." |
| O5 | `Iridium is free in the beta. No subscription, no card on file.` / `Iridium never bills you. Anything past your plan is between you and The Odds API.` | `js/newuser/cost.js:10` and `:23` (setup dialog), `js/newuser/cost.js:40` (not enough credits dialog); also `server.py:518` on `/terms` | 1 | No rule found |
| O6 | `A real person reads every message. Replies are not instant.` | `iridium/newuser/support.py:15`, shown at `js/newuser/support.js:16` (foot of Home), `:17` (every error box), `:26` (Feedback dialog) | Up to 2 (Home foot and the dialog) | No rule found |
| O7 | Policies links: `Privacy`, `Terms`, `Security` | `js/pages/settings.js:92`, Settings | 1 row | No rule found. Launch checklist treats those pages as drafts awaiting counsel |
| O8 | Notice pages `/privacy` (6 paragraphs), `/security` (4 paragraphs), `Last updated 8 December 2026.` | `server.py:501-533` | Own pages | No rule found. Drafts |
| O9 | `... suggested stakes total {amount}, none of it at risk` | `js/pages/opportunities.js:186`, table caption | 1 | No rule found. Informational |

## Table 2: freshness words (product rules, not disclaimers): keep

| Word | Where | Rule |
|---|---|---|
| `stale` (`Stale price`, `price stale`, `Stale quote · Rescan`, `reference stale`, `STALE REF`, `stale quote`, `too stale to bet`, `Stale after {N} min`) | `js/core.js:16-17`, `:25`, `:33`, `:35`, `:84`; `js/pages/opportunities.js:76`, `:78`, `:99`; `js/features/makerdesk.js:24`, `:26`, `:31`; `js/features/props.js:56`; `js/lens.js:294`; `js/newuser/reasons.js:17`, `:22`; `js/pages/autopsy.js:19`; `js/pricepath.js:97`, `:278`; `js/since.js:55`, `:61` | `CLAUDE.md` Freshness: "Stale prices dim and say \"stale\"" |
| `indicative` (`indicative price`, `Indicative quote`, `indicative price, not an executable offer`, `indicative price: display only, no stake`, `size not read (indicative)`) | `js/core.js:17`, `:28`; `js/pages/opportunities.js:70`, `:76`; `js/lens.js:163`, `:282`, `:283`; `js/features/props.js:103`; `js/pricepath.js:98`, `:104`, `:275` | `docs/DATA_LICENSES.md` notes: "labelled indicative. An indicative price never carries a stake." |
| `unknown` / `Unavailable` / `Status unknown` / `Unverified` / `Fee not confirmed.` / `Source not known.` | `js/core.js:19-25`, `:33`; `js/lens.js:163`, `:166`, `:244`, `:298`, `:395`; `js/pages/opportunities.js:91`; `js/features/riskmeters.js:12`, `:20-23`; `js/features/middles.js:16`; `js/pages/autopsy.js:124` and `iridium/engine/autopsy.py:45`; `js/pages/research.js:61-62`, `:380` | `CLAUDE.md` rule 7: "Unknown is not zero" |
| `expired`, `Suspended` | `js/core.js:16-17`, `:33`, `:35`; `js/pages/opportunities.js:76` | `CLAUDE.md` Freshness, and the stale limit in Open decisions |
| `Status refresh failed ... figures are the last received; no stake is actionable until it succeeds.` and `Status refresh failed.` | `js/core.js:448` (banner on every page), `js/lens.js:261` (detail panel footer) | `CLAUDE.md` rule 7 and Freshness. The two can be on screen together: one is enough |
| Price age and source on each price (`as of {time}`, `{age} Ago`, `Price ages are measured at {time}`) | `js/lens.js:209`, `js/pages/opportunities.js:99`, `js/features/props.js:125`, `js/pages/research.js:380` | `CLAUDE.md` Freshness: "every price shows its source and age" |

## List 1. Required: keep once

| Notice | Rule | Suggested single place |
|---|---|---|
| The demo label | Own promise ("Demo mode is labeled demo", `server.py:516`; landing page) and `CLAUDE.md` Freshness (source) | D1, the `DEMO` pill in the header (`js/app.js:123`). It is on every page. D9 (the word in the provenance line) can stay as the price's source |
| A made-up sample loaded beside the user's own file | The same promise; the header pill does not cover it when the desk is live | D20 on Report card and Autopsy only: one `DEMO DATA` chip in the page heading |
| The eight attribution lines | `docs/DATA_LICENSES.md`, "Attribution text" | A1, the Credits screen. Contract terms: they stay word for word |
| The Retrosheet notice with the data | `docs/DATA_LICENSES.md`: "the notice is shown wherever the data is" | A2, the MLB team page notes. Stays in addition to A1 |
| The Lahman credit with the data | `docs/DATA_LICENSES.md`: "credit kept with the data" | A3, in the note that carries the figures |
| The National Weather Service credit | `docs/DATA_LICENSES.md` attribution | A4 in the forecast note, and the "No endorsement" sentence in A1 |
| Gated source sentences | `docs/DATA_LICENSES.md`: "It says so." | A5 where the data would have been, A6 on the Credits screen |
| Source and age on a price | `CLAUDE.md` Freshness | A8 and Table 2, as they are |
| Freshness words | `CLAUDE.md` Freshness and rule 7; `docs/DATA_LICENSES.md` (indicative) | Table 2, as they are. Of the two "Status refresh failed" lines, keep the banner (`js/core.js:448`) |
| "Not a record of profit, and a small sample is not proof of skill", with sample size and dates | `CLAUDE.md` rules 5 and 6 | R9, once at the foot of the Record page |
| Model honesty wording | `CLAUDE.md` Model honesty | R10, R11, R12: each sits once, beside the figure it describes |
| The free tier delay line | `CLAUDE.md` rule 3 (a tier line is frozen) | O2, as it is |

No document here requires a helpline, an age line, a "never places orders" line, a "not advice" line or a trademark line. Whether the law does is for counsel (launch checklist).

## List 2. No rule found, and not about risk, age or gambling harm: candidates to remove

Demo repeats (the header pill D1 already says it):

- D2 `Research only` as a row label, tab label and tile label. Caution: it is also the row's state name on demo data. Removing it means choosing what the row says instead, so this one is a wording change, not a deletion.
- D3 `Demo data: research only, never a recommendation.`
- D4 `demo data` as a row reason
- D5 tooltip `Demo data: for learning the desk. Nothing here is a live price.`
- D6 `Research only: demo data.` in the definition
- D7 `Demo data: for practice, never a bet`
- D8 `Synthetic demo data.` in the detail panel footer
- D10 `Labelled Demo`
- D11 `Sample data` in the table caption
- D12 props banner `DEMO` and `Synthetic prices generated for the demo. Never live.`
- D13 banner sentence `Synthetic data. Never live.` (the chip could stay as the source label)
- D16 the `Demo` chip on every journal row
- D17, and the first sentence of D18 (they say the same thing twice on one page): keep one
- D19 `This ledger is the demo's synthetic data.`
- D20 on Edge Guard only (`js/pages/guard.js:39`)
- D21 `The sample is made up and badged DEMO DATA wherever it appears.`
- D22 `· sample data` on each guard row
- D14, D15 fixture wording: only seen with test fixtures
- D23: leave, these are settings states

Research only and not advice:

- R1 `Research only, not a recommendation.`
- R2 `Iridium is for information only. Nothing here is a guarantee of profit, and Iridium never places a bet.` (also the only place the word "guarantee" appears)
- R3 the unused constant in `js/features/licence.js:10` (dead code; it also holds an age line and a helpline, see List 3)
- R5 the meta description
- R6 `not tax or legal advice`, twice. Caution: it sits on a tax figure. Ask before removing both; one is enough
- R7 `General contract summary only; verify the full exchange rulebook before trading.` Caution: `CLAUDE.md` says the settlement warnings still need checking
- R8 `It is not legal advice and not a statement that any source is licensed to Iridium.`
- R13 the repeats of "experimental, never sizes a stake" (up to 4 in one panel): one label is enough
- R14 `Research snapshot, not a bet.` in the shared text
- R4 the Terms page: a draft page, not a notice on the desk. Leave it for counsel

Never places orders (N1 to N9): none is required by a document here. If one is kept, the Terms page (`server.py:514`) already says it. Candidates: the three tooltips (N1), the detail panel footer (N2), the Bets empty state (N3), the Settings help line (N4), the cancel guards line (N6), the guard form line (N7), the Watch definition (N8), the logger line (N9). N5 (`Nothing is sent to a sportsbook.` / `never asks for a sportsbook login`) answers a question a new user has at that form; it is the least like a disclaimer.

Trademark and other:

- T1 the names sentence. It appears once already. Cheap to keep until counsel answers the checklist line on league and team references
- O1 `Odds and statistics are unofficial and may be delayed.`
- A7 the "Providers and setup" paragraph (it restates the Credits screen)
- O3 the sportsbook limits note
- O4 the privacy lines: several say the same thing about the key and the diagnostics. Caution: the launch checklist has privacy undecided; keep one of each fact until that is answered
- O5 the "free in the beta" lines
- O6 `A real person reads every message. Replies are not instant.` (up to three places)
- O9 `none of it at risk`

## List 3. No rule found, and about risk, age or gambling harm: show the owner before deleting

| # | Text | Places |
|---|---|---|
| H1 | `Gambling problem? Call or text 1-800-GAMBLER.` | `js/pages/guard.js:34`, foot of the Edge Guard page |
| H2 | `Gambling problem? Call or TEXT 1-800-GAMBLER.` | `sources.py:97`, shown in Settings, Credits and data sources (`js/features/licence.js:17`) |
| H3 | `You must be 21 or older, or the legal betting age in your state.` | `sources.py:96`, same screen |
| H4 | `Betting and trading event contracts can lose money. If gambling is causing you harm, the National Problem Gambling Helpline, operated by the National Council on Problem Gambling, takes calls and texts at 1-800-MY-RESET.` | `server.py:524`, page `/risk` |
| H5 | `Iridium is intended for adults. Any decision to place a bet or a trade is yours, made on a venue of your choosing and under that venue's own terms. You are responsible for following the law where you live.` | `server.py:517`, page `/terms` |
| H6 | `A calculation against a no-vig reference is not a promise that the price can be traded, and a past record is not a forecast.` | `server.py:523`, page `/risk` |
| H7 | "What to expect": `A good bet still loses often. ...` / `Beating the closing line is not profit. ...` / `Iridium finds prices. It cannot make a pick win.` (the middle point, `A short record proves little`, rests on `CLAUDE.md` rule 6) | `js/newuser/expectations.js:11-13`, `:19`, `:20`; link on Bets and Performance |
| H8 | `Requires simultaneous fills on both venues; a partial fill leaves directional exposure. Stake limits and a moved line can undo it.` | `iridium/core/arbitrage.py:120`, shown at `js/features/middles.js:18` |
| H9 | `For information only, with no promise of profit. 21 and over, or the legal age in your state. Gambling problem? Call or TEXT 1-800-GAMBLER.` | `js/features/licence.js:10`. Never shown. Removing it changes nothing on screen, but it is listed here because of what it says |

Questions these raise for the owner:

1. Which age: 21 (H3), "adults" (H5) or 18 (the launch checklist's account of the home page)?
2. Which helpline: 1-800-GAMBLER (H1, H2) or 1-800-MY-RESET (H4)?
3. If a helpline is kept once, where? Today the desk shows it on the Edge Guard page and inside the Credits screen, and the `/risk` page that carries the fullest version has no link from the desk's Settings.

## Appendix A: pages outside the scope that carry notices

| Page | Notices |
|---|---|
| `iridium/dashboard/static/landing.html` | `:84` "Synthetic demo data · ..."; `:119` "There's no checkout on this page. ... A signal is a price observation: it can lose, and it promises no result."; `:137` "So far, this has only been checked on demo data."; `:152` "The demo and this page use synthetic data, and both say so."; `:162-163` Privacy and Terms links; `:167` "Iridium is an informational market-analytics tool. It does not place trades and does not provide financial, investment, or legal advice." Also `js/landing.js:60` "Synthetic" on each receipt. No "18 or older" line is on this branch's copy |
| `iridium/dashboard/static/overview.html` | `:51` "a research desk that never places a bet"; `:56` "Sample data. A synthetic demo slate, not real prices."; `:64` "never place an order"; `:73` "No return, hit rate or closing-line figure is quoted here. ... the demo dataset is synthetic and labelled as such."; `:88` "Iridium does not place bets, does not promise returns, and does not hold a licence to offer wagering. ..." |
| `iridium/dashboard/static/sign-in.html` | `:28` "This copy is the local research desk. It has no account provider."; `:31` "The records on this computer belong to the person running it."; `:35-37` Privacy, Terms and Risk links |

## Appendix B: method notes that are not counted as notices

These explain how a figure was worked out. They were read and left out of the tables because they do not disclaim anything: `iridium/engine/autopsy.py:45`, `:47`, `:409`, `:436`, `:587`; `iridium/engine/pass_audit.py:14`; `iridium/engine/research.py:139`, `:144`, `:166`; `iridium/features/depth.py:73`; `iridium/engine/settle.py:164`; the stake and price notes in `iridium/markets/bridge.py:239-348`; the reason sentences in `js/core.js:20-32`; the Edge Guard trip sentences (`iridium/engine/guard.py`, shown at `js/pages/guard.js:40` and `:123`), which are the user's own rules firing.

Returned by the API but not printed by the classic desk (checked against `js/pages/performance.js`): `iridium/engine/paper.py:121` ("... Not your bets."), `iridium/engine/research.py:318` ("... it does not establish future profits."), `iridium/engine/research.py:348`, `server.py:1277` ("... observations are evidence of what was seen, not bets.").
