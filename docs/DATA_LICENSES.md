# Data licences: which sources the paid build uses

This table records a **terms review** carried out on 2026-11-19. It is engineering that follows that review. It is not legal advice, and it does not say that any source is licensed to Iridium: every row says "terms read on" a date, and a lawyer has not signed off.

The same facts live in code in `iridium/data/sources.py`, and the code is what is enforced: every network request goes through `sources.check()` before it is sent (`iridium/data/http.py`). A host that is not in the registry is never called. Tests: `iridium/tests/test_licence.py`.

## The two modes

| `LICENSE_MODE` | Who runs it | What makes a request |
|---|---|---|
| `commercial` (the default, and what a release build runs) | subscribers | only rows marked **allowed**, plus your own outbound services |
| `personal` | the owner, on their own machine | every row in the table |

Set it in `.env`. With no setting the mode is `commercial`.

## The registry

| Source | Host | What Iridium takes | Status in the paid build | Attribution text | Retention rule | Terms | Terms read |
|---|---|---|---|---|---|---|---|
| **The Odds API** | `api.the-odds-api.com` | odds, scores and player props from every listed book and venue | allowed | none required | display, storage, derived values and model training; never exposed as a raw feed, export or API | https://the-odds-api.com/terms-and-conditions.html | 2026-11-19 |
| **CollegeFootballData** | `api.collegefootballdata.com`, `apinext.collegefootballdata.com` | college football games and player game statistics | allowed | College football data from CollegeFootballData.com. | no bulk redistribution | https://collegefootballdata.com/ | 2026-11-19 |
| **CollegeBasketballData** | `api.collegebasketballdata.com` | college basketball games and player game statistics | allowed | College basketball data from CollegeBasketballData.com. | no bulk redistribution | https://collegebasketballdata.com/ | 2026-11-19 |
| **nflverse** | `github.com`, `objects.githubusercontent.com`, `release-assets.githubusercontent.com`, `raw.githubusercontent.com` | NFL schedules, player IDs, weekly player statistics and play-by-play | allowed | NFL data from nflverse, licensed CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). FTN Data via nflverse (CC BY-SA 4.0). | credit and licence link kept with the data | https://github.com/nflverse/nflverse-data | 2026-11-19 |
| **Retrosheet** | `www.retrosheet.org`, `retrosheet.org` | MLB game logs from past seasons | allowed | The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at www.retrosheet.org. | the notice is shown wherever the data is | https://www.retrosheet.org/notice.txt | 2026-11-19 |
| **Chadwick Bureau register** | none (see notes) | baseball player ID crosswalk | allowed | Player identifiers from the Chadwick Bureau register, Open Data Commons Attribution License (ODC-BY 1.0). | credit kept with the data | https://github.com/chadwickbureau/register | 2026-11-19 |
| **Lahman Baseball Database** | none (see notes) | MLB season totals by team from past seasons | allowed | Season statistics from the Lahman Baseball Database, Creative Commons Attribution-ShareAlike 3.0 Unported (CC BY-SA 3.0). | credit kept with the data | https://sabr.org/lahman-database/ | 2026-11-19 |
| **National Weather Service** | `api.weather.gov` | hourly forecast at outdoor venues | allowed | Weather forecasts from the National Weather Service (public domain). No endorsement by the National Weather Service is implied. | n/a | https://www.weather.gov/disclaimer | 2026-11-19 |
| **Visual Crossing** | `weather.visualcrossing.com` | weather forecast (free tier); no adapter in this build | allowed | Weather Data Provided by Visual Crossing (https://www.visualcrossing.com/). | forecasts refreshed within 6 hours | https://www.visualcrossing.com/weather-services-terms/ | 2026-11-19 |
| **ESPN** | `site.api.espn.com`, `site.web.api.espn.com`, `a.espncdn.com` | team schedules, statistics, rosters, player game logs, crest images | not allowed: no request in commercial mode | none required | n/a | see the terms review notes | 2026-11-19 |
| **MLB Stats API** | `statsapi.mlb.com` | probable starters, game logs, team lines | not allowed: no request in commercial mode | none required | n/a | see the terms review notes | 2026-11-19 |
| **Baseball Savant** | `baseballsavant.mlb.com` | pitch-level rows for the zone maps | not allowed: no request in commercial mode | none required | n/a | see the terms review notes | 2026-11-19 |
| **NHL API** | `api-web.nhle.com` | standings, schedules, club statistics, player game logs | not allowed: no request in commercial mode | none required | n/a | see the terms review notes | 2026-11-19 |
| **stats.nba.com** | `stats.nba.com` | nothing (never used) | not allowed: no request in commercial mode | none required | n/a | see the terms review notes | 2026-11-19 |
| **Kalshi (direct API)** | `api.elections.kalshi.com`, `assets.kalshi.com` | market list and order book for a bound contract; settlement-rule PDFs are cited at assets.kalshi.com and are not fetched in commercial mode | needs written permission: off in commercial mode | none required | n/a | see the terms review notes | 2026-11-19 |
| **Polymarket (Gamma and CLOB APIs)** | `gamma-api.polymarket.com`, `clob.polymarket.com` | market list and order book for a bound market | needs written permission: off in commercial mode | none required | n/a | see the terms review notes | 2026-11-19 |
| **Polymarket US (public market API)** | `gateway.polymarket.us` | results, start times and pre-start prices of markets in your own imported history | needs written permission: off in commercial mode | none required | n/a | terms not read yet, see the question below | 2026-12-15 |
| **Your alert service (Discord, ntfy, Pushover, Telegram)** | `discord.com`, `discordapp.com`, `ntfy.sh`, `api.pushover.net`, `api.telegram.org` | nothing: Iridium sends your own alert text to the service you configured | your own outbound service (not a data source) | none required | n/a | see the terms review notes | 2026-11-19 |
| **Anthropic API (optional AI explanations, your own key)** | `api.anthropic.com` | nothing: when you add your own key, a packet of derived numbers (never your stake or bankroll) is sent and a written explanation comes back | your own outbound service (not a data source) | none required | n/a | see the terms review notes | 2026-11-19 |

Notes:

* GitHub hosts (`github.com` and its file hosts) serve nflverse's release files. The Chadwick register is also published on GitHub; Iridium does not download it in this build.
* The Lahman database is published behind a share page, so Iridium does not download it. It reads `Teams.csv` from a folder you downloaded (`LAHMAN_DIR`). Its licence name (CC BY-SA 3.0) is the one in the database's own readme; it was not re-read during this build.
* CollegeFootballData and CollegeBasketballData need a free API key each (`CFBD_API_KEY`, `CBBD_API_KEY`). Their adapters follow the documented field names and were not checked against a live response.
* Kalshi and Polymarket prices that arrive **through The Odds API** (region `us_ex`) are shown in both modes, labelled indicative. An indicative price never carries a stake.
* Alerts (Discord, ntfy, Pushover, Telegram) and the optional AI explanation (Anthropic, your own key) send your own text out; they bring no data in. They are listed so that every host in the code has a row. Whether the AI explanation should stay on in the paid build is an open decision for the owner.
* Never used: stats.nba.com, and any direct scraping of a sportsbook site.

## Open question for Aidan: results and closing prices for the Report Card (15 December 2026)

The Report Card reads a file the user exported. That needs no permission from a venue and works in both modes. What is missing from the file (how older markets settled, when a game began, the last price before it) comes from Kalshi's and Polymarket US's public market APIs, and only in personal mode. Before that goes into the paid product, someone has to read both venues' terms by hand and answer:

1. May a paid, locally run product call these public market endpoints on behalf of a user, for markets in that user's own history?
2. May it store the results and prices on the user's computer, and show figures worked out from them?
3. Is written permission needed, or a commercial data agreement, and what does it cost?
4. Does either venue treat grading a user's trades as a competing or restricted use?

Nothing here decides the answer. Until it is answered, the paid build leaves those figures unknown.

## What the interface does when a source is gated

It says so. The game's coverage block and the team page print one sentence per gated source, for example: "Not available in this build: ESPN (team schedules, statistics, rosters, player game logs, crest images). ESPN's terms do not allow this use in a paid product (terms read 2026-11-19)." Nothing is substituted: no demo data, no padded sample, no silent fallback.

Team crests, league marks and sportsbook logos are not shown in either mode. The interface uses a neutral monogram and the plain-text name.

## Coverage in commercial mode, by league and screen

| League | Team records and windows | Player game logs and hit rates | Starters, pitcher patterns, zone maps | Model inputs | Venue order books |
|---|---|---|---|---|---|
| NFL | nflverse: scores, closing spread and total, rest days | nflverse: every QB, RB, WR and TE, this season and last | not applicable | nflverse; weather from the National Weather Service at open-air venues | off (indicative prices only) |
| NCAAF | CollegeFootballData, with a key | CollegeFootballData, with a key | not applicable | with a key | off |
| NCAAMB | CollegeBasketballData, with a key | CollegeBasketballData, with a key | not applicable | with a key | off |
| MLB | Retrosheet: past seasons only; Lahman: last season's totals if you supply the files | **not available** | **not available** | **not available** for this season | off |
| NBA / WNBA | **not available** | **not available** | not applicable | **not available** | off |
| NHL | **not available** | **not available** | not applicable | **not available** | off |
| Soccer | **not available** | not available (it never was) | not applicable | **not available** | off |
| Tennis | The Odds API results, as before | not available (it never was) | not applicable | as before | off |

Prices, the no-vig probability, signals from the market, the journal and settlement from final scores are unaffected in every league: they come from The Odds API.

## Candidate replacements for the gated feeds

No adapter is built for a vendor that has not been bought. The candidates, for the owner to price: STAT-API, SportsDataIO, TheRundown Pro, football-data.org. Written permission from Kalshi and from Polymarket would turn their own APIs back on (one line each in `iridium/data/sources.py`).
