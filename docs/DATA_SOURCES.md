# Data sources, coverage, costs and limits

Iridium's runtime needs nothing but the Python standard library. Every feed below is read with a small built-in HTTP client (timeouts, bounded retries, back-off on 429, per-source failure counts that the Data Health panel shows).

**Licence modes.** A release runs in `LICENSE_MODE=commercial` and uses only the sources whose terms allow a paid product; `LICENSE_MODE=personal` (the owner's machine) uses every source below. The "Mode" column says which. A gated source makes no request, and the screen it would have filled says what is missing and why. The registry, the attribution text and the date each set of terms was read are in `docs/DATA_LICENSES.md` and `iridium/data/sources.py`.

| Source | What Iridium takes from it | Key? | Cost | Mode |
|---|---|---|---|---|
| **The Odds API** (`api.the-odds-api.com`) | every book's moneyline / spread / total for every upcoming game; Pinnacle via region `eu`; DraftKings, FanDuel, BetMGM, Caesars, BetRivers, Bovada, BetOnline, LowVig via `us`; Kalshi, Polymarket, Novig, ProphetX via `us_ex`; final scores. The bookmaker's own `last_update` becomes the quote's **source time**; the fetch time is its **captured time**. | yes (free tier) | 1 credit per region per market per league per call, plus **2 credits per league for scores** (`daysFrom` up to 3). Default 3 regions × 3 markets = **9 + 2 = 11 credits per league per scan**. Free plan 500 a month; the paid plans are listed on the provider's pricing page and change, so the app estimates the next scan and shows the remaining quota instead of assuming a plan size. | both |
| **The Odds API, player props** (`/events/{id}/odds`) | per game, from a click in Research or a budgeted sweep: every book's **Over/Under** line and price with the alternate ladders (passing, rushing and receiving yards, receptions, points / rebounds / assists / threes, shots, saves, hits, total bases, strikeouts ...) and the **Yes/No** markets (anytime, first and last touchdown; first basket, double-double; anytime, first and last goal scorer). With region `us_ex` the same call returns the Kalshi, Polymarket, Novig and ProphetX rows for those markets. Each row is stored in `prop_quotes` with the book's `last_update` as its source time and the fetch time as its captured time, bound to a player ID, and reduced to a canonical proposition. A Yes/No market where a book quotes only Yes says "No side not offered"; nothing is inferred for the missing side. | yes | **1 credit per market per region per game** (the provider bills the markets it returns); regions are `PROP_REGIONS` (default `us,us_ex`, so 2 credits per market). A click is 4 to 5 markets = 8 to 10 credits and the button prints the figure; a sweep of one NFL game is 20. Every prop call is planned first; see "Player-prop credits" below. | both |
| **ESPN** public endpoints | team lists, season schedules with scores (records, per-game series, head-to-head, rest days), team statistics, crest URLs; player game logs for basketball (top 8 by minutes) and football (QB1, RB1 to 2, WR1 to 3, TE1) | no | free, unofficial; shapes change occasionally and everything is parsed defensively. A failed player-log call leaves the team data intact and the panel says what is missing. | personal only |
| **MLB Stats API** (`statsapi.mlb.com`) | probable starters, pitcher game logs (this season and last, with day/night, pitch counts, hits, walks, strikeouts, home runs and hit batters, so FIP is the real formula), batter game logs for the regulars, team hitting and pitching lines, game-by-game runs, the provider game ID for doubleheaders | no | free, official | personal only |
| **Baseball Savant / Statcast** | pitch-level rows for one player per season, aggregated into the strike-zone maps | no | free, unofficial, rate-limited: fetched only when you open a player's Key Matchup, the aggregated map cached 24 h, the CSV never stored | personal only |
| **NHL API** (`api-web.nhle.com`) | standings, club schedules with scores, club stats, player game logs (top 6 skaters by points and the busiest goalie) | no | free, official | personal only |
| **Kalshi** (markets + order book) | the game's contract (bound by team names AND start time), and its order book: executable YES/NO asks with size (asks are the mirror of the other side's bids). The market-list price is indicative only. Fee: 7% x price x (1 - price) per order, rounded up to the cent once per order; a series multiplier is read when published. | no | free | personal only |
| **Kalshi public market data, order-book logger** (`python -m iridium orderbook-logger`, or with `serve`) | for game-winner markets of the configured leagues (`KALSHI_LOGGER_SERIES`; NBA, NHL, NFL, NCAAF, NCAAMB by default): each series' fee type and multiplier; each game's published start time; the order book, 10 best bids per side as received plus total resting size (asks are derived on read: a YES ask at X is a NO bid at 1 - X); every public trade (id, time, price, size, taker side). Written to its own file, `data/orderbook.db`, never to the main database, which it only reads. Every missed window is a row in a `gaps` table. It places nothing. | no (no account, no key, no authenticated call) | free; one batch request per 100 markets every 900 s, every 120 s inside 3 h of the start, stopping at the start, plus one trade request per market at the same pace; it backs off on a 429 | personal only |
| **Polymarket** (Gamma + CLOB) | the game's market (bound the same way), its outcome tokens, and the CLOB book per token: asks with size, the book's own timestamp, tick size and minimum order. `outcomePrices` from Gamma are indicative only. Fee: the venue's published rate for the market when present, else `POLYMARKET_FEE_RATE`, else UNKNOWN (never zero). | no | free | personal only |
| **Your own trade export** (Kalshi Recent Activity CSV, positions CSV or fills JSON; Polymarket US trade history CSV) | the Report Card on the Autopsy page, or `python -m iridium import-trades FILE`. Kalshi's price column is always the Yes price, its Order rows repeat Trade rows, and a sale is written as a purchase of the other side. A Polymarket US buy includes its fee and a sale is net of it. Importing a file again adds nothing. | no | free | both |
| **Kalshi and Polymarket US public market data, for imported trades** (Get Results, or `import-trades FILE --fetch`) | how each imported market settled, when the game began, and the venue's last bid and ask at least one minute before it. Kalshi's `occurrence_datetime` is the expected end of a game, so the start comes from its milestones or the ticker. Polymarket US's public "long" side is the opposite of the export's "yes" on `asc-...-pos-` spreads: so in all 32 checked on 15 December 2026, and in none of 141 other markets. Only market names are sent. Polymarket US's taker fee is `POLYMARKET_US_FEE_RATE` x price x (1 - price), read from its fee page on 15 December 2026. | no | free | personal only |
| **nflverse** (GitHub release files, CC BY 4.0) | NFL schedules with final scores, closing spread and total and rest days; one row per player per game (passing, rushing, receiving); the player table with the league's own IDs; play by play | no | free; files cached on disk (6 h for games and weekly stats, 7 days for players) | both |
| **CollegeFootballData** / **CollegeBasketballData** | college games with scores, player game statistics | yes (free key each: `CFBD_API_KEY`, `CBBD_API_KEY`) | free tier; field names follow the documentation and were not checked against a live response | both |
| **Retrosheet** game logs | MLB results from past seasons with the starters (records and head-to-head history; never this season) | no | free; its notice is shown with the data | both |
| **Lahman Baseball Database** | last season's team record and runs per game, from a folder you downloaded (`LAHMAN_DIR`) | no | free; not downloaded by Iridium | both |
| **National Weather Service** (`api.weather.gov`) | the hourly forecast at an open-air home venue for the start time (NFL and MLB) | no | free; cached 3 h | both |

## Coverage matrix: what each screen can show, per league (personal mode)

In commercial mode the ESPN, MLB Stats API, Statcast and NHL API cells below are **not available**; the commercial-mode matrix is in `docs/DATA_LICENSES.md`. The Crests column is historical: no crest or league mark is shown in either mode.

| League | Team records and windows | Player game logs | Pitcher patterns | Props | Crests |
|---|---|---|---|---|---|
| MLB | ESPN + MLB Stats API | MLB Stats API (batters and starter); zone maps from Statcast | MLB Stats API | The Odds API | ESPN CDN |
| NBA / WNBA / NCAAMB | ESPN | ESPN athlete game logs (best effort) | not applicable | The Odds API | ESPN CDN |
| NFL / NCAAF | ESPN | ESPN athlete game logs via the depth chart (best effort) | not applicable | The Odds API | ESPN CDN |
| NHL | ESPN + NHL API | NHL API | not applicable | The Odds API | ESPN CDN |
| Soccer | ESPN | **not available** from free sources; the panel says so | not applicable | The Odds API (shots) | ESPN CDN |
| Tennis | The Odds API results | **not available** | not applicable | none | league mark only |

Every game report carries a `coverage` block (profile source per team, player logs per team, props loaded, model inputs missing) and a `freshness` block (age and status of the Pinnacle quote). The Overview tab prints them, so "the numbers are there" and "the inputs are current" are never confused. When a provider is down, the last valid observation is kept and shown with a stale marker; an empty response, a valid no-markets response, a suspended market and a failed request are four different states.

The Odds API's `us_ex` region also lists Kalshi and Polymarket prices; those are displayed prices without size, so they are marked indicative and, in personal mode only, replaced by the venue's own book when the contract binds. A declared venue tie rule (a YES share loses on an NFL tie; Polymarket's 50-50 resolution) is carried on the contract with `rules_verified=False` until the rule text has been checked for that exact contract.

Not possible for free with confidence: pitch-by-pitch detail beyond the zone maps, soccer and tennis player logs, injury and lineup feeds. Those need a licensed feed (SportsDataIO, Sportradar, Stats Perform / Opta for soccer, Sportlogiq or Natural Stat Trick for hockey, OddsJam or TheRundown for props at scale). The adapter interface (`TeamProfile.add_player_game`) is ready; each new source is one file.

## Player props: what each league gets, in each mode

Prices come from one place in both modes: The Odds API. What differs by league is whether the player has an ID from a source whose terms allow it, and whether a finished prop can be graded.

| League | Over/Under props and ladders | Yes/No props | Venue rows (commercial) | Venue rows (personal) | Player IDs | Grading (both modes) |
|---|---|---|---|---|---|---|
| NFL | The Odds API | anytime, first and last touchdown | Kalshi, Polymarket, Novig, ProphetX through `us_ex`: **indicative**, no size | the same, plus Kalshi's own prop contracts read on a click (each its own contract, with its rule and fee) | nflverse (the league's own IDs) | nflverse weekly stats, play by play (first and last touchdown) and snap counts (participation) |
| NCAAF | The Odds API | anytime, first and last touchdown | through `us_ex`, indicative | the same; Kalshi college series are in the registry as "inferred, verify live" | hashed from name and team | CollegeFootballData when `CFBD_API_KEY` is set (not checked against a live response); otherwise **pending**, with the reason |
| NCAAMB | The Odds API | first basket, double-double, triple-double | through `us_ex`, indicative | the same | hashed from name and team | CollegeBasketballData when `CBBD_API_KEY` is set (not checked live); otherwise **pending** |
| NBA / WNBA | The Odds API | first basket, double-double, triple-double | through `us_ex`, indicative | the same, plus Kalshi's own contracts on a click | hashed from name and team | **pending: no licensed stat source**. No stat host whose terms allow it exists for these leagues yet |
| NHL | The Odds API | anytime, first and last goal scorer | through `us_ex`, indicative | the same, plus Kalshi's own contracts on a click | hashed from name and team | **pending: no licensed stat source** |
| MLB | The Odds API | first home run, pitcher to record a win | through `us_ex`, indicative | the same, plus Kalshi's own contracts on a click | hashed from name and team | **pending: no licensed same-day source** (Retrosheet publishes after the season) |
| Soccer | The Odds API (shots, shots on target, assists) | anytime, first and last goal scorer, cards | through `us_ex`, indicative | the same | hashed from name and team | **pending: no licensed stat source** |
| Tennis | none | none | none | none | none | none |

* **Venue rows in commercial mode** are prices a feed reports for a venue. They carry no size, so they are labelled indicative, they never feed a fair price, and they never carry a stake. Each still shows a fee (or "unknown") and its registry rule. Kalshi's and Polymarket's own APIs are not called; `iridium/tests/test_props_end_to_end.py` and `test_licence.py` record every request to prove it.
* **Fair prices for props** are shown only when `PROP_PRICING=display` (the default in personal mode; `off` is the default in commercial mode). The reference is Pinnacle's two-sided price when present, then an exchange's, then the average of at least 3 sportsbooks with the vig removed, always from both sides of the same market at the same line. Props never get a stake, a Kelly size, a decision row or a paper order.
* **A hashed player ID** is stable (league, folded name and team), so history and CLV work, but two feeds that spell a name differently beyond the alias rules land in the unmatched queue (Settings > Data Health) instead of being joined by a guess.
* **Grading never uses** ESPN, the MLB Stats API, Baseball Savant, the NHL API or stats.nba.com, in either mode.

## Data the comparison dock cannot show yet

The pitcher comparison lists **pitch mix** and **velocity** as not available. Both need Statcast pitch-level data per pitcher (pitch type, release speed, per game), which the current sources do not supply: the MLB Stats API game logs carry innings, earned runs, strikeouts, walks, hits and pitch counts, and the Statcast export Iridium reads is limited to the batter zone maps. Adding them means a per-pitcher Statcast search (pybaseball-style `statcast_pitcher`, or a licensed feed) cached per start, with its own freshness label. Until then the rows say so instead of showing a proxy.

## Crests and league marks

Iridium shows none. Team crests, league marks and sportsbook logos are trademarks of their owners, and the image host they were loaded from does not allow that use, so the interface shows a neutral monogram and the plain-text name (`iridium/data/logos.py`). No league artwork is bundled.

## Credit budgeting

The default scope is **NBA, NFL**: 2 leagues × (9 odds + 2 scores) = **22 credits per scan**, so the free plan covers about twenty-two scans a month. A full 9-sport scan with 6 soccer leagues is 14 leagues × 11 = **154 credits**: three full scans a month on the free plan. Do the arithmetic before promising a cadence: a 126-credit scan every 30 minutes, 48 times a day for 30 days, is 126 × 48 × 30 = **181,440 credits a month**, which no 20,000-credit plan covers. Options:

* Scan only what is in season and what you bet (`SPORTS=nfl,nba` gives 22 credits per scan).
* Drop a region you do not use (`ODDS_REGIONS=eu,us_ex` gives 6 + 2 credits per league).
* Before every live scan the app estimates the cost (Settings → Next Scan, or `GET /api/scan/estimate`) and refuses a scan that would leave fewer than `CREDITS_RESERVE` credits (409 with the estimate; `force=1` overrides knowingly). Automatic refreshes never override the reserve.

### Player-prop credits

Props are billed per game, not per league: **markets × regions for each game** (the provider bills the markets it returns, so this is the ceiling). One planner (`iridium/engine/propcredits.py`) decides every prop call before any request is made:

* **A click on one game** (Research > Load Player Props) fetches the short default list: NFL 5 markets × 2 regions = **10 credits**, NBA 10, NHL 8. It is refused, with the estimate, when it would leave fewer than `CREDITS_RESERVE` credits; only a person can override that (`force=1`).
* **An automated sweep** runs only when `PROP_DAILY_CREDITS` is set (default **0 = off**), every `PROP_SWEEP_MIN` minutes, and never passes that daily budget or the reserve. It takes the nearest start first and, inside a game, the markets that also trade at a prediction-market venue first.
* **Per game, with the default sweep lists:** NFL 10 markets × 2 regions = **20 credits**; NBA 8 × 2 = **16**; NHL 6 × 2 = **12**; MLB 6 × 2 = 12. So one sweep of a 13-game NFL Sunday is **260 credits** (16 games: 320), a 10-game NBA night is **160**, and a 10-game NHL night is **120**. A 20,000-credit plan buys about 76 NFL-Sunday sweeps a month and nothing else.
* Change the lists with `PROP_SWEEP_MARKETS_NFL` (and `_NBA`, `_NHL`, ...), the regions with `PROP_REGIONS`. "DFS only" keys (fantasy points, face-offs won, time on ice) are left out unless you name them.
* Measured on 2026-11-21 when the test fixtures were recorded: NFL 7 markets × 2 regions estimated 14, billed 14; NBA estimated 10, billed 10; NHL estimated 6, billed 6; the event-markets listing 1. The acceptance replay (three sweeps of one NFL game, 7 markets × 2 regions) estimates 42 and is billed 42. Settings > Data Connections > Player Props shows estimated against actual for the last call and today's spend (`GET /api/prop-credits`).

Credits remaining are shown after every scan (from the provider's `x-requests-remaining` header). Sports and event lists are free calls.

## Caching

Cached rows record what was observed, when it was observed, when it was fetched, how long it is valid and the source version. Reopening a cached profile does not reset its freshness. Finalised game logs are kept for a long time; lineups are not cached at all. Quotes are never served from a cache: game-market quotes are stored once per scan in `quotes` and player-prop quotes once per fetch in `prop_quotes`, each with the book's own clock and the capture time, and a screen reads the latest sweep and works out freshness at the moment it is read. (Before this round a prop fetch was kept as one blob for 12 hours with a single fetch time; that blob is no longer written or read. A labelled fixture sample still loads from its own cache entry.)

## Storage

Everything lives in one SQLite file (`data/iridium.sqlite`, schema version 9): the bet tickets each scan saved, what you did about them and why (`guard_log`), events (with environment, provider IDs and game number), every quote with its three clocks, results, the signal ledger, frozen decisions, scans, settlements, journal entries with their corrections, a stats cache, and for props: the player crosswalk (`players`, `player_aliases`, `player_unmatched`), every prop quote (`prop_quotes`), versioned official stats and grades (`prop_results`, `prop_grades`) and what each sweep carried (`feed_presence`, `feed_events`). Imported trades are in `trade_fills`, `trade_cash` and `trade_markets`; Delete History on the Autopsy page removes them. `python -m iridium backup FILE` copies it safely; see MIGRATION.md for older files.

## Privacy

Iridium runs entirely on your machine and listens on 127.0.0.1 only. The only outbound traffic goes to the data sources above (those your licence mode allows) and, if configured, your push-alert service and your own AI-explanation key. No telemetry. Your `.env` (with your API key) is never bundled; the zip ships `.env.example` only.
