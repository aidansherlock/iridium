<p align="center"><img src="iridium/dashboard/static/logo.svg" alt="Iridium" width="330"></p>

# Iridium

**Multi-sport betting research.** Iridium watches the reference sportsbook (Pinnacle), every book you can see a price at (sportsbooks, exchanges, Kalshi and Polymarket), and the game logs behind nine sports. It turns that into a short list of priced opportunities, an honest record of how its own signals have done, Outlier-style research pages (games, stat windows, players, pitchers, props), and a journal that grades what you actually bet.

It never places a bet. It only tells you what it sees, and it tells you when it does not know.

Sports: **MLB · NFL · College Football · Soccer (EPL, MLS, La Liga, Bundesliga, Serie A, Champions League) · WNBA · NBA · NHL · College Basketball · Tennis (ATP / WTA)**

---

## Quick start (Windows)

**Most common failure:** Python is missing, or it is installed but not on PATH, so double-clicking `install.py` opens a text editor or does nothing. Fix that in step 2 before anything else.

1. If the zip came from a browser download, right-click the downloaded **`iridium-<version>.zip`** (for example `iridium-0.11.0.zip`) **> Properties**, tick **Unblock**, Apply, then extract. Skipping Unblock is the second most common failure on Windows 11.
2. Install Python 3.10 or newer from [python.org](https://www.python.org/downloads/) if you do not have it. In the installer tick **"Add python.exe to PATH"**. That is the only thing Iridium needs: no packages are downloaded. Confirm in Terminal with `py -3 --version` or `python --version`. On current Windows, `py` is the Python Install Manager: if no Python is present, `py -3` (including the `py -3 install.py` fallback in step 4) may download one before it runs.
3. Unzip the folder anywhere you own (for example `C:\Iridium` or Documents). Avoid Program Files.
4. Double-click **`install.py`** once. It creates your settings file (`.env`), checks the installation, and builds **`Iridium.exe`** plus an **Iridium shortcut on your Desktop**. If double-click does nothing, Shift+right-click the folder > **Open in Terminal**, then run: `py -3 install.py` (or `python install.py`).
5. Double-click the **Iridium** shortcut on your Desktop (the Iridium logo). In the folder, the file to open is **Iridium (shortcut)**. Several other files are also called Iridium, so ignore them. No black window: the dashboard opens in your browser. The first time it tells you three things to expect (a good bet still loses often; a short record proves little; beating the closing line is not profit), then asks for your **bankroll** and **unit size** (one normal bet) and which **sportsbooks** you use. Leave the other fields at their defaults if you are unsure. A new desk starts at **half size** (one-eighth Kelly, no bet above 1.5% of bankroll); you can raise it there or later in Settings. Then press **Scan** (demo works with no API key).
6. To stop, press **Quit** in Settings, or just close the tab: Iridium ends itself ten minutes later.

If start fails, open **`START_FAILED.txt`** or **`data/launcher.log`** in the Iridium folder; both name the problem in plain words. A later successful start removes `START_FAILED.txt` so a stale note cannot mislead you. Settings > Diagnostics also reports the install funnel stamps (when setup ran, when the app first launched, when the first scan finished).

Iridium is **free in the beta**: no subscription and no card on file. With no API key it runs in **demo mode** on synthetic data, labelled as such on every screen, so you can see everything working. Your journal, its history and CSV export work with no key, in demo or live. To go live:

7. Get a free key at [the-odds-api.com](https://the-odds-api.com) (500 credits a month free; the $30 plan, 20,000 credits, covers about 20 scans a day of the default three leagues; see docs/DATA_SOURCES.md).
8. In the dashboard open **Settings > Data Connections** (or use the first-run dialog) and paste it into **Paste your Odds API key**, then **Check And Save**. Iridium checks the key with The Odds API (a request that costs no credits), saves it to `.env` on your computer and switches to it with no restart; the key is sent nowhere else. The next scan is live, and the DEMO chip turns LIVE once live data has replaced the demo data on screen. Settings shows what a scan of your leagues costs and how many the free 500 credits cover, and a scan that would run past what is left stops and says so first. Live is never switched on silently: if the key is missing, live scans refuse to run rather than falling back to demo data. (Editing `.env` by hand still works.)

Other ways to start: **`Iridium.pyw`** (no window, no exe needed) and **`Start Iridium.py`** (with a console window, useful for seeing what it is doing).

**Windows Smart App Control:** Iridium contains no `.bat`, `.cmd` or PowerShell files and no unsigned program. `Iridium.exe` is a renamed copy of the code-signed `pythonw.exe` from your own Python installation, made by `make_app.py`; see [packaging/README.md](packaging/README.md) for exactly how and why.

Mac / Linux: `cp .env.example .env && python3 -m iridium serve --open`

---

## The screens

The desktop sidebar is a narrow icon rail with the seven pages centred in it. A league bar sits on every screen (**All · MLB · NFL · NCAAF · Soccer · WNBA · NBA · NHL · NCAAMB · Tennis**; league logos light up when selected). Every team shows its crest and record. Deep links work everywhere (`#/research?league=mlb`, `#/research/game/<id>?tab=stats&player=...`).

| Screen | What it shows |
|---|---|
| **Home** | The first screen: your name and desk (environment, last scan, games in view, bankroll, unit, books), then a strip of cards (streak and Record Bet, monthly profit goal with progress, risk budget left, data status with Scan Now), **This Month** (P&L, ROI, win rate, open exposure, units, best and worst day, drawdown, the cumulative profit curve), **Today's Board** (the best playable contracts, each opening on Opportunities), **Up Next** (the games starting soonest) and **Recent Bets** (each opening its context). On the phone the bottom bar is Home, Board, a central Record button, Journal and More. |
| **Opportunities** | The decision workspace. A portfolio strip (bankroll, open exposure, risk budget left, what is actionable now, data status), then one exact contract per row: the venue and its available price, the **reference chance** (Pinnacle with the vig removed), the **net EV** at that price after fees with the edge in points, the available size, the **suggested stake** (the configured Kelly fraction, capped, fitted under your exposure limits), when the price was last verified, and the **status**. Only positive-EV rows at a fresh, verified price are *eligible*; stale, expired, unverified or suspended prices, a stale reference, too little depth, an unknown fee or a game that has started never carry a stake, and the status is re-evaluated every time the board is read. Demo rows are always *research only*. The drawer opens with a six-point decision summary (proposition and settlement rules, available price and size, reference and model estimates, net return and worst case at size, approved stake and binding cap, thesis and counterargument) with the evidence, book comparison, price history and the full calculation chain in expandable details, an Explain button, and an action bar that tells recording a bet already placed apart from reviewing a prospective one. |
| **Markets** | Every Pinnacle move, scored 0 to 100 as a **movement score** (descriptive, not a probability), with the price path, divergence from the soft books, value left, chart quality and quote age. Expand a row for the evidence; **Enhance Chart** opens the odds-movement chart (straight segments between observations, gradient fill, dotted other side, exact value and time on hover). Underneath, **Hit Rate By Rating** shows the graded record, cumulative and as disjoint bands, with a range next to every sample. |
| **Research** | All of today's games regardless of signal strength, with the best price on every side. Open a game for **Overview** (reference vs model, key differences, top signals), **Markets** (every book on every side), **Stats** (records for H2H / L5 / L10 / L20 / L50 / season / last season / home / away with a game-by-game chart against any line; the starting pitcher card; players with stat chips, window chips, hit rates, average, median, streak, home/away split and a bar chart; props with the price at each line; the strike-zone matchup for MLB), **Lineups** and **History**. |
| **Performance** | Six scopes, never blended: signal grading (beat-the-close rate on qualified closes only), paper orders (one simulated position per selection, opened the first time it is eligible; repeated scans add observations, never fills), your bets, model calibration (Brier, log loss, reliability bins on a chronological holdout), execution (price drift, fill ratio, wager CLV at the exact contract) and portfolio (exposure by game, team and venue, stress scenarios). Run the settlement job from here. |
| **Journal** | What you actually bet, in the units of the day you placed it: P&L, ROI, win rate with a range, max drawdown, open exposure, streak; the P&L chart and calendar; accuracy by rating (cumulative and by band), tier, sport, market and book; every edit and settlement is audited. Export to CSV. |
| **Settings** | Profile (name, bankroll, 1u, goal, books, and the books that have **limited** you: their prices come off the board), sizing and limits (Kelly fraction and max bet, both editable here, and the exposure limits), data connections (odds feed, mode, credits, what a scan costs against the free plan, the **API key field**, alerts, leagues, providers and setup), display (definitions, glow, motion, density, intro), backup, diagnostics, **Health Check**, feedback and the beta Discord, data health, help, Quit. |

**Learn** (Settings > Help, and offered once after first-run setup): four two-minute lessons with a graded quiz on the four ideas behind every number: the no-vig price, EV after fees, closing-line value and Kelly sizing. Press **?** anywhere for the keyboard shortcuts.

**The detail panel** (Opportunities > a row): the list stays on the left and the selected contract fills the right (a full-screen sheet on phones). It opens on the decision (available price and venue, no-vig probability, net EV after fees, suggested stake, exposure, verification age) with one price-basis line (venue, provider, displayed or executable, reference and devig, as-of time, environment), then four sections: **Prices** (contract, size, fee, minimum price for +EV, the price ruler, the venue ladder priced through the engine), **Evidence** (no-vig vs model, confluence, movement score, what supports and challenges the thesis), **Risk** (constraints, sizing inputs, how it was built) and **History** (the Pinnacle price path with the timeline, your decisions and bets on this selection). Selecting another row updates it in place; Escape or Close returns to the list with the row still marked. The selection in focus follows you: a chip in the top bar routes to the Board, Markets, Research and Record Bet; Research shows the game's selections On The Board; Markets offers Open On Board. **Pressure-Test** argues the decision three ways from its own inputs: the thesis, the strongest counterargument, and what would change the call. For a Kalshi or Polymarket contract whose order book was read, **Depth At The Ask** shows the size at each price and marks where net EV after fees turns negative.

Command line (same features, for scripts and Task Scheduler):

```
python -m iridium scan            run a scan (add --alert to push new picks to your phone; --live refuses to run without a key)
python -m iridium serve --open    run the dashboard with a console window
python -m iridium settle          grade signals, decisions and journal entries from final scores
python -m iridium import-trades FILE  read your own Kalshi or Polymarket US export into the Report Card
python -m iridium backup FILE     copy the database safely
python -m iridium migrate         upgrade an older database (legacy rows are tagged, never rewritten)
python -m iridium doctor          check keys, connectivity and the schema version
python -m iridium backtest        replay stored history with the strict as-of rule
```

**Phone alerts:** install the free [ntfy](https://ntfy.sh) app, subscribe to a made-up secret topic (for example `iridium-x7q2-blue`), put it in `.env` as `NTFY_TOPIC`, then schedule **`Scan and Alert.py`** in Windows Task Scheduler every 30 minutes (Program: `python`, Arguments: the full path to the file). Pushover and Telegram work too.

---

## How it works in one paragraph

Every scan stores every book's price with three clocks (the book's own timestamp, when Iridium captured it, when it was written). Pinnacle's prices become a **reference probability** by removing the vig. Over time Iridium owns a private history of how each line moved, and the Pinnacle engine scores each move as a movement score, with the flags written in plain words (fast move, reference divergence, soft book lag, key number, late move). Team profiles (stats, game logs, starters, rest) feed the trend, matchup, situational and experimental model engines, all of which refuse to fire on stale or missing data. The **confluence** engine combines the families with Pinnacle weighted most. Each candidate is then priced at your books after fees, given a win / loss / push probability (pushes on whole-number lines are real), sized with quarter-Kelly (zero when the price is at or below fair), and given an eligibility state with reason codes. Every decision is frozen as a snapshot and graded later by the settlement job: a close only counts when it was seen inside the close window, results only count in their own environment, and nothing is ever filled in to make a list look longer.

More: **[docs/HOW_IT_WORKS.md](docs/HOW_IT_WORKS.md)** (the pipeline in plain English) · **[docs/SIGNALS.md](docs/SIGNALS.md)** (every signal and flag) · **[docs/DICTIONARY.md](docs/DICTIONARY.md)** (every metric on screen, defined) · **[docs/DATA_SOURCES.md](docs/DATA_SOURCES.md)** (feeds, coverage, costs) · **[docs/CHANGES.md](docs/CHANGES.md)** (what changed in this release, stage by stage, with evidence) · **[docs/MIGRATION.md](docs/MIGRATION.md)** (older databases) · **[docs/VALIDATION.md](docs/VALIDATION.md)** (how to check it yourself)

---

## Project layout

```
Iridium.exe / Iridium.pyw / Start Iridium.py   launchers (make_app.py builds the exe; install.py does everything once)
iridium_launcher.py   starts the server, opens the browser, stops when idle
iridium/
  core/       odds, devig, Kelly, EV, arbitrage, line shopping, CLV, decay, win/loss/push probabilities (prob.py)
  sports/     one spec per sport: markets, key numbers, decay, stat catalog, baseline model with missing-input tracking
  stats/      trend engine, matchup engine, team profiles, the stat tracker (windows.py), player props
  journal.py  the bet journal: entries, settlement, corrections, cohorts, P&L, calendar, accuracy
  signals/    Pinnacle engine and movement score, market and stat signals, confluence, the signal ledger
  markets/    market view (canonical lines, quote status) and the venue bridge (fees, best price, reasons)
  data/       The Odds API, ESPN, MLB Stats API, NHL API, Kalshi, Polymarket, SQLite store (schema v3), logos, demo world
  engine/     scan orchestration, board with eligibility, explain, backtest, settlement job
  alerts/     ntfy / Pushover / Telegram
  dashboard/  standard-library HTTP server + the web app (ES modules, design tokens, Source Sans 3)
  tests/      the automated tests (source repository only; the release zip leaves them out)
  newuser/    the new-user round, one module per fix (limits, cost, API key, doctor, sizing, support)
  features/   the improvement round, one module per item (why a desk stopped scanning, the depth view)
packaging/    the optional PyInstaller recipe and the honest note about code signing
```

## Responsible use

Iridium is an information tool. It does not place bets, it does not guarantee results, and a good beat-the-close record does not promise profit. Bet only what you can afford to lose. If gambling stops being fun, help is available at 1-800-GAMBLER.

## Notices

* Iridium is for information only. Nothing here is a guarantee of profit, and Iridium never places a bet.
* You must be 21 or older, or the legal betting age in your state.
* Gambling problem? Call or TEXT 1-800-GAMBLER.
* Odds and statistics are unofficial and may be delayed.
* Names of sportsbooks, leagues and teams are used for identification only. Iridium has no affiliation with them and is not endorsed by them.

## Data sources and licences

A release runs in `LICENSE_MODE=commercial`: it uses only data sources whose terms were read and allow a paid product (The Odds API, nflverse, CollegeFootballData, CollegeBasketballData, Retrosheet, Lahman, the National Weather Service). ESPN, the MLB Stats API, Baseball Savant, the NHL API and the venues' own APIs make no request in that mode, and the screens they used to fill say what is missing and why. `LICENSE_MODE=personal` (your own machine) uses all of them. The full table, with attribution text and the date each set of terms was read, is in `docs/DATA_LICENSES.md`; the credits are in the app under Settings > Credits And Data Sources. Team crests, league marks and sportsbook logos are not shown.
