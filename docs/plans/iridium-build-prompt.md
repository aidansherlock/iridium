- **What this is:** one build prompt for Claude Code. Part A makes the paid build use only data whose terms allow it. Part B adds full player-prop coverage and every Kalshi/Polymarket sports market type, fixing the stale-line, wrong-player and settlement failures competitors are criticised for.
- **Where to run it:** on your Windows PC, in Claude Code opened at the root of the live Iridium repo (0.11.0). Paste everything inside the fenced block below as one message.
- **It replaces** the two earlier prompts (`research/data-sources/legal/ai-build-prompt.md` and `research/reports/claude-code-props-kalshi-build-prompt.md`). Don't run those as well.
- **It stops twice for you:** after Phase 0 (audit and plan) and before spending about 30 Odds API credits. No later phase spends credits without a budget you set.

````text
You are working in the Iridium repository on the owner's Windows PC (PowerShell). Iridium is a local, single-user sports-betting research app. It uses Python 3.10+ with the standard library only at runtime, its own HTTP server (iridium/dashboard/server.py), one SQLite store with versioned migrations (iridium/data/store.py), a vanilla ES-module dashboard (iridium/dashboard/static/js/) and pytest tests (iridium/tests/, testpaths in pyproject.toml). It never places bets. The live copy is 0.11.0. Everything below was read from a 0.10.0 copy, so treat each file:line as a lead: re-open the file and confirm it before you edit anything.

This one prompt covers two jobs, in this order. Part A (Phase L, section 4A) makes the paid build run only on data whose terms allow it. Part B (Phases 1 to 8) adds full player-prop and Kalshi/Polymarket coverage on top of it. Phase 0 verifies the code for both.

# 1. Role and goal

Act as the data engineer who owns Iridium's market data. The goal is not "add more prop keys". The goal is that a user can trust every player-prop price and every Kalshi or Polymarket price Iridium shows:
- it is fresh, and both of its clocks are shown;
- it is mapped to the right player, game and market, by a rule that gives the same answer every run;
- both sides are shown, or the screen says plainly that a side is not offered;
- fees are included where the venue charges them;
- the settlement rule and settlement source are visible next to the price;
- it is graded after the game against an official stat, with "pending" shown until the grade is final.

Work the way a top market-data engineer would. Start from raw payloads recorded as fixtures, not from guesses about their shape. Make matching deterministic and auditable. Measure staleness instead of asserting it. Every phase below has an outside judge, and you do not grade your own work: a test that fails before the change and passes after it, a replay of recorded fixtures, a PYTHONHASHSEED sweep, a credit-budget assertion, or the end-to-end acceptance check in section 13. If a target looks too hard, treat it as reachable and keep going. A missed target reported with real numbers is a good result. A faked pass is not.

# 2. Hard rules

1. Standard library only at runtime. Add no new runtime dependency. pytest stays a dev dependency.
2. Licence gates. These hold in every phase:
   - Direct Kalshi (api.elections.kalshi.com) and Polymarket (gamma-api / clob.polymarket.com) stay OFF by default in the paid build. In the paid build, venue prices come only through The Odds API region `us_ex` (bookmaker keys: kalshi, polymarket, polymarket_us, novig, prophetx, betopenly, limitless), labelled indicative.
   - Phase L builds `LICENSE_MODE` and the source registry. Every new network call in later phases goes through them. Any direct-venue code checks one function, `direct_venue_allowed(settings)`, which Phase L defines as `getattr(settings, "license_mode", "commercial") == "personal"`.
   - Add no new use of ESPN, MLB Stats API, Baseball Savant, NHL API or stats.nba.com: no new calls, no new features built on their data, and no grading from them. Existing uses stay as they are, because Phase L gates them.
   - Add no new data host. Allowed inputs are The Odds API, plus nflverse, CollegeFootballData, CollegeBasketballData, Retrosheet, Chadwick and Lahman through the adapters Phase L adds. Where those adapters do not exist, say so and leave the feature "unavailable, no licensed source".
   - Do not bundle the DynastyProcess `ff_playerids` file. It is GPL-3.0 and not yet cleared. You may support loading it from a user-supplied path in personal mode only.
3. New prop pricing is an explicit, flagged extension. Do not change the existing signal, devig, EV, Kelly, staking, board or ledger maths. Reuse those functions (for example core/devig.devig, markets/view.freshness, markets/bridge.contract_fee) without editing them. Prop fair prices and edges live in new code behind a setting `PROP_PRICING` with the values `off` and `display`. Default to `display` when `license_mode` is personal or absent, and `off` in commercial mode until the owner turns it on. Props never get a stake, a Kelly size, a decision row or a paper order in this build.
4. Do not break demo mode. With IRIDIUM_DEMO=1 the app makes zero network calls, and every new market type and screen has a demo version generated from the existing demo world (iridium/data/sample.py, stats/props.py demo_props). Missing data stays labelled as missing. Never pad with demo data in live mode.
5. Migrations: the store already copies the file to data/backups/pre-migrate-v{n}-{ts}.sqlite before any schema write, and runs the steps in one transaction (store.py, Store.__init__ / migrate). Keep that behaviour. Bump SCHEMA_VERSION by exactly one from whatever the live copy has. Only add tables and columns, never rewrite old rows. Before the first launch on the owner's real database, run `python -m iridium backup` once more. Tests use tmp_path databases, never data/iridium.sqlite.
6. No secrets in code, fixtures, logs or commits. Strip apiKey from every recorded URL and payload. Read keys from the environment or .env only.
7. Git: create the branch `props-kalshi-coverage` from the current branch. Make small commits, at least one per phase, each message naming the phase and its judge result. Do not push and do not merge.
8. After each phase, run the tests the phase touched, then the full suite (`python -m pytest -q`). Paste the pass/fail counts.
9. If a phase's judge fails and you cannot fix the cause, stop. Report what failed, what you tried and what you need. Do not start the next phase on a red judge, and never weaken or delete a test to get a green one.
10. Copy rules from the existing codebase: never write "guaranteed", "lock", "risk-free", "no-risk", "fixed" or "inside information". Do not write "real-time" without a number. Show every hit rate as a percentage with its count, for example "33% (4/12)".
11. Ask before you remove any file or any user-facing feature.

# 3. Facts you need (from research read on 2026-11-21; "verify live" = not confirmed by a direct read)

## 3a. What 0.10.0 does today (re-verify each line in 0.11.0)

- Scans request `h2h,spreads,totals` (config.py:92). `parse_odds` drops every other market key (data/odds_api.py:142-143), so `alternate_*`, period markets and team totals cost credits and are then thrown away.
- Props are fetched on demand, one game per click: `POST /api/props/{event_id}` (dashboard/server.py:616-646), `OddsAPI.event_props` (odds_api.py:84-89), region `us` only (`PROP_REGIONS`, stats/props.py:27). The whole payload is cached for 12 h as one JSON blob, `stats_cache` key `props:{event_id}`. It has one `fetched` time (props.py:145-146). Per-book `last_update` is ignored, props never pass through `freshness()`, and the UI shows only "Updated <clock>" (pages/research.js:139-142). This contradicts docs/DATA_SOURCES.md, which says "pre-game quotes are not cached at all".
- The parser keeps only `over`/`under` outcomes that have a point (props.py:44-55). So Yes/No and one-sided props are dropped: anytime/first/last TD, goal scorer, HR yes/no, first basket, double-double.
- `PROP_MARKETS` and `DEFAULT_PROP_MARKETS` (stats/windows.py:58-85) map 16 MLB keys, 11 NBA keys (WNBA and NCAAMB alias NBA), 10 NFL keys (NCAAF aliases NFL), 7 NHL keys, 3 soccer keys and none for tennis. There are no `_alternate` keys and no TD scorer keys.
- `bind_prop_price` binds a price only at the exact line (windows.py:298-312). This is correct; keep it.
- Props never reach the `quotes` table, devig, signals, ledger or CLV. Schema v5 has no player column (store.py:40-53).
- Name matching (data/names.py):
  - `contains_team` ends with `longest = max(toks, key=len)` over a set (names.py:72). When tokens tie in length, the result depends on PYTHONHASHSEED. This was run: `contains_team("Los Angeles D", "Los Angeles Dodgers")` is False with seed 1 and True with seeds 2 to 6.
  - `best_match` has the same pattern (names.py:36).
  - Shared-city false positives were run and confirmed: "Los Angeles Rams" matched a Chargers title, Chicago Cubs matched a White Sox title, and Manchester City matched a "Manchester United vs Arsenal" title.
  - The player matcher `_same` (windows.py:122-131) accepts token subsets, so `_same("Will Smith", "Will Smith Jr.")` and `_same("Smith", "Will Smith")` are both True. `normalize` turns non-ASCII letters into spaces (names.py:12), so "Acuña" becomes "acu a".
  - There is no stored player or team ID crosswalk. Player logs are keyed by display name (stats/profile.py).
- Kalshi direct (data/kalshi.py):
  - `SERIES_HINTS` holds only `*GAME` series (kalshi.py:31), and every quote is hard-coded as market "h2h" (kalshi.py:157,162).
  - `candidates()` needs both team names in title + yes_sub_title + subtitle + event_ticker. `bind()` (markets/contracts.py:127-139) needs exactly one candidate inside `BIND_WINDOW = 6h`. Suspected failure: a Kalshi game event lists one market per team (test ticker `KXMLBGAME-26SEP16NYYBOS-NYY`). Both siblings share the title and close time, so `bind()` sees two near candidates and returns "ambiguous", and no direct Kalshi quote appears.
  - Polymarket has the same failure when one game has moneyline, spread and total markets, because candidates are not filtered by `sportsMarketType` first (polymarket.py:95-145). Soccer home/tie/away markets fail the same way.
  - The only test (tests/test_adapters.py:89-95) uses one market with no start time, so it never runs this path.
  - Side assignment checks home first, so a city-only `yes_sub_title` labels YES as the home team (kalshi.py:138-139).
- Freshness for game quotes is good, so reuse it: three clocks per quote (source_ts = the book's last_update, captured_ts, ingested_ts), `QUOTE_STALE_MIN=30` and `QUOTE_EXPIRE_MIN=90`, scaled by markets/view.py `freshness_limits()` / `freshness()` (view.py:284-309), with reason codes `quote_stale` / `reference_stale` and no stake (engine/board.py).
- Existing pieces to reuse:
  - `markets.contracts.Contract`, `equivalent()` and the TIE_* rules; an unknown settlement rule already blocks a stake with `settlement_unknown`.
  - `markets/bridge.contract_fee()`: Kalshi fee = 7% × P × (1−P) per contract, rounded up to the cent once per order, times the series `fee_multiplier` when published. Polymarket fee = the venue's published rate, else `POLYMARKET_FEE_RATE`, else UNKNOWN, and UNKNOWN is never zero.
  - The journal already stores `prop_player` and `prop_stat`, with prop selection keys of the form `{event}|prop|{player}|{stat}|{side}|{point}` (journal.py:49,187).
  - `results_history`-style versioning, `/api/health`, and the Data Health panel (engine/diagnostics.py, pages/settings.js).
- tests/ is excluded from the release zip (make_release.py `DENY_PARTS` contains "tests"), so fixtures under iridium/tests/fixtures/ never ship.

## 3b. The Odds API prop market keys (docs page "Betting markets", read 2026-11-21)

- NFL / NCAAF / CFL: player_assists, player_defensive_interceptions, player_field_goals, player_kicking_points, player_pass_attempts, player_pass_completions, player_pass_interceptions, player_pass_longest_completion, player_pass_rush_yds, player_pass_rush_reception_tds, player_pass_rush_reception_yds, player_pass_tds, player_pass_yds, player_pass_yds_q1, player_pats, player_receptions, player_reception_longest, player_reception_tds, player_reception_yds, player_rush_attempts, player_rush_longest, player_rush_reception_tds, player_rush_reception_yds, player_rush_tds, player_rush_yds, player_sacks, player_solo_tackles, player_tackles_assists, player_tds_over, player_1st_td, player_anytime_td, player_last_td.
  - 26 of these have `_alternate` versions, including player_pass_yds_alternate, player_rush_yds_alternate, player_reception_yds_alternate, player_receptions_alternate, player_pass_tds_alternate and player_rush_reception_tds_alternate.
  - There is NO `_alternate` for player_1st_td, player_anytime_td or player_last_td.
- NBA / NCAAB / WNBA: player_points, player_points_q1, player_rebounds, player_rebounds_q1, player_assists, player_assists_q1, player_threes, player_blocks, player_steals, player_blocks_steals, player_turnovers, player_points_rebounds_assists, player_points_rebounds, player_points_assists, player_rebounds_assists, player_field_goals, player_frees_made, player_frees_attempts, player_first_basket, player_first_team_basket, player_double_double, player_triple_double, player_method_of_first_basket, player_fantasy_points.
  - 12 `_alternate` keys: points, rebounds, assists, blocks, steals, turnovers, threes, PA, PR, RA, PRA and fantasy. The exact names follow the pattern `<key>_alternate` (verify live).
- MLB: batter_home_runs, batter_first_home_run, batter_hits, batter_total_bases, batter_rbis, batter_runs_scored, batter_hits_runs_rbis, batter_singles, batter_doubles, batter_triples, batter_walks, batter_strikeouts, batter_stolen_bases, batter_fantasy_score, pitcher_strikeouts, pitcher_record_a_win, pitcher_hits_allowed, pitcher_walks, pitcher_earned_runs, pitcher_outs. There are 17 `_alternate` keys, not listed by name (verify live).
- NHL: player_points, player_power_play_points, player_assists, player_blocked_shots, player_shots_on_goal, player_goals, player_total_saves, player_faceoffs_won, player_time_on_ice, player_goal_scorer_first, player_goal_scorer_last, player_goal_scorer_anytime. There are 9 `_alternate` keys, not listed by name (verify live).
- Soccer (EPL, Ligue 1, Bundesliga, Serie A, La Liga and MLS only; "coverage is currently limited to US bookmakers"): player_assists, player_assists_alternate, player_first_goal_scorer, player_goal_scorer_anytime, player_last_goal_scorer, player_shots, player_shots_alternate, player_shots_on_target, player_shots_on_target_alternate, player_to_receive_card, player_to_receive_red_card.
- Tennis has no player props. It has set markets only: h2h_s1, spreads_s1, totals_s1, alternate_set_spreads, alternate_set_totals.
- Game and period keys that match Kalshi period contracts: h2h_q1–q4, h2h_h1/h2, h2h_p1–p3, h2h_1st_5_innings, spreads_q1, totals_h1, alternate_totals_p2, btts, btts_h1/h2, btts_q1–q4, btts_p1–p3, team_totals_h1, alternate_team_totals_q1.
- "DFS only" keys: player_fantasy_points, player_faceoffs_won, player_time_on_ice, batter_fantasy_score. Exclude them from default sweeps. PrizePicks demons and goblins appear under `_alternate` keys; DFS odds are "indicative only".
- Regions:
  - `us`: betonlineag, betmgm, betrivers, betus, bovada, williamhill_us, draftkings, fanatics, fanduel, lowvig, mybookieag.
  - `us2`: ballybet, betanysports, betparx, betwhale, courtside, espnbet, fliff, hardrockbet, rebet.
  - `us_dfs`: dabble_us_dfs, parlayplay, pick6, prizepicks, underdog.
  - `us_ex`: betopenly, kalshi, limitless, novig, polymarket, polymarket_us, prophetx.
  - `eu`: pinnacle ("from public website which may incur a delay"), betfair_ex_eu, matchbook.
  - The docs do not say which `us_ex` venue posts which prop key, or whether Pinnacle posts props via `eu`. Verify both live.
- Outcomes carry the player name only, in `description`. There is no player ID.
- Update cadence: props, alternates and period markets update every 60 s pre-match and in-play, exchanges every 20 s pre-match. Polling only, no push. Suspended markets drop out of responses after about 15 minutes. Each market carries `last_update`.
- Cost: live event odds cost 1 credit per market per region. Historical event odds (`/v4/historical/sports/{sport}/events/{eventId}/odds?date=`, 5-minute snapshots, props from 2023-05-03, paid plans only) cost 10 × markets × regions.
- Plans: free 500 credits; $30 (20K), $59 (100K), $119 (5M), $249 (15M).
- Headers: x-requests-remaining and x-requests-used are already tracked. Also read x-requests-last if present (verify live).
- An event-markets endpoint, `/v4/sports/{sport}/events/{eventId}/markets`, may list which keys each book offers before you pay for them. It is not in the research notes, so verify live and skip it if absent.
- Example arithmetic: 13 NFL games × 10 markets × 2 regions = 260 credits per sweep, so a $30 plan buys about 76 such sweeps a month.

## 3c. Kalshi sports series (public API listing, read 2026-11-21; contract PDFs at https://assets.kalshi.com/regulatory/product-certifications/<FILE>.pdf)

The listing summary was partial, so a series missing from this list may still exist.

- NFL:
  - KXNFLTD: Touchdowns, anytime/2+ ladder. It includes D/ST entities, which must be filtered out. One source says "1+ only", so verify the strikes live. Contract FOOTBALLENTITYSTAT.
  - KXNFLTDPROT: Touchdowns Protected. Contract NFLENTITYSTATCOVERED; settlement sources ESPN and NFL; fee quadratic, multiplier 1.
  - KXNFLANYTD: legacy anytime TD, archived (FOOTBALLARCHIVED).
  - KXNFLFIRSTTD: first TD scorer (inferred, verify live).
  - KXNFLFIRSTTDTEAM: first team to score a TD (FOOTBALLWHOSTAT).
  - KXNFLTOTALTD: game total TDs.
  - Yardage and counts:
    - KXNFLPASSYDS and KXNFLPASSTDS (seen in a third-party PR)
    - KXNFLPASSINT (verify live)
    - KXNFLPASSATT (API)
    - KXNFLPASSCOMP
    - KXNFLRSHYDS (API, FOOTBALLENTITYSTAT)
    - KXNFLRSHATT
    - KXNFLRECYDS (verify live)
    - KXNFLRECYDSPRECISE (exact/band strikes)
    - KXNFLREC
  - KXNFLESCALATORRSHYDS: rushing-yards escalator, contract FOOTBALLENTITYSCALARSTAT. The payout is scalar and its terms were not read.
  - KXNFLRSHYDSH2H: head-to-head rushing yards (FOOTBALLH2HSTAT).
  - Defensive and game props: KXNFLSACK, KXNFLTKL, KXNFLINT, KXNFLGAMESACK.
  - Period lines: KXNFL1Q, KXNFL1H.
  - Other: KXNFLOT; game winner KXNFLGAME (inferred).
  - No last-TD series was seen.
- NBA / WNBA / NCAAB:
  - KXNBAPTS (verify live)
  - KXNBAESCALATORPTS (NBAENTITYSCALARSTAT, scalar)
  - KXNBAREB, KXNBAAST, KXNBA3PT, KXNBASTL, KXNBABLK (verify live)
  - KXNBAPRA (BASKETBALLENTITYSTAT, seen)
  - KXNBAFTM, KXNBABENCHPTS
  - KXNBAFIRSTBASKET (NBAFIRSTBASKET)
  - KXNBA3DPROT: triple-double Protected, NBAENTITYSTATCOVERED
  - KXNBAPR, KXNBAPA and KXNBARA do NOT exist (Oct 2026). No double-double series was seen.
  - Game lines: KXNBAGAME, KXNBASPREAD, KXNBATOTAL (inferred); KXWNBAGAME is confirmed.
  - WNBA points: KXWNBAPTS.
- NHL (no protected markets):
  - KXNHLGAME, KXNHLSPREAD, KXNHLTOTAL, KXNHLTEAMTOTAL
  - Period lines: KXNHL1P, KXNHL2P, KXNHL3P, KXNHL1PTOTAL
  - KXNHLFIRSTGOAL (NHLFIRSTGOAL)
  - KXNHLGOAL (goalscorer), KXNHLAST, KXNHLPTS, KXNHLSAVE (HOCKEYENTITYSTAT)
  - KXNHLSOG, KXNHLSHOTS and KXNHLBLK do NOT exist (Oct 2026).
- MLB (no protected markets):
  - KXMLBHIT, KXMLBTB (BASEBALLENTITYSTAT)
  - KXMLBHR (ticker not confirmed)
  - KXMLBKS (inferred)
  - KXMLBSPREAD, KXMLBF7
  - Game lines: KXMLBGAME, KXMLBTOTAL (inferred)
- Soccer:
  - Games: KX<LEAGUE>GAME (3-way, SOCCERGAMEWIN), for example KXUCLGAME
  - Lines: spreads, totals, team totals, BTTS, correct score
  - Kalshi player props exist for EPL and UCL, but their tickers were not seen.

## 3d. Kalshi settlement rules (FOOTBALLENTITYSTAT contract terms, NFLENTITYSTATCOVERED CFTC filing, Kalshi help centre)

- Standard player stat contract: "Will <entity> record <above/below/between/exactly/at least> <count> <stat> in <time period> of <game>?"
  - The underlying is the "official attribution" of the stat. Source Agencies, in order: governing league, ESPN, Fox Sports, NFL.com, NCAA.com, then the official broadcaster.
  - Overtime counts unless the period says otherwise.
  - The player "must participate in at least one play" for the contract to settle on stats. After one play it settles on actual stats despite any injury, ejection or removal. A player who is active but never plays a snap settles at Kalshi's last pre-game "fair price". Markets are never voided.
  - "Official stat corrections made by the league after the game will not affect the value." Revisions after expiration are ignored.
  - Expiration and last trading time are 10:00 AM ET. The latest expiration is the 15th day after the game. Settlement is no later than the day after expiration, unless under review.
  - A game delayed 48 h or less keeps its markets open. Longer delays and some cancellations resolve to the last fair price.
  - Defensive and return TDs count as TD stat types.
- "Protected" (contract name "Covered"; launched for NFL 2026-10-11, also on select NBA player markets; not offered for MLB, NHL or soccer):
  - It applies only to Yes positions with "at least" / "above" strikes.
  - If the player plays in the first half but not after it (OT included) and has not yet reached the target, Yes settles at the last fair price before kickoff or tip, as set by the exchange "in its sole discretion". A player who never plays also settles at the fair price. Targets already reached pay normally. No-holders get $1 minus the fair price.
  - Protected and standard markets are separate order books.
  - Pricing identity (inferred, display it as a formula, do not model it): Yes_protected = P(hit) + [P(first-half-only exit and not hit) + P(DNP)] × fair_price. So a protected Yes should trade at or above the standard Yes on the same player and strike.
- API `settlement_sources`, by sport:
  - NFL: ESPN, Fox, the governing league
  - NBA: NBA, ESPN
  - NHL: NHL, ESPN
  - MLB: mlb.com
  - College: ESPN, plus "Kalshi using information originating from the NCAA"
- Contract terms for BASKETBALLENTITYSTAT, BASEBALLENTITYSTAT, HOCKEYENTITYSTAT and the GAMEWIN files were NOT read. Their DNP, tie and postponement rules are unknown, and unknown means unknown: never default them to the NFL rule.
- Polymarket global settles through the UMA Optimistic Oracle: a $750 bond and a 2-hour challenge window. That is about 2 h undisputed and 4 to 6 days disputed. "Unknown/50-50" pays $0.50. Each market names its own resolution source, and its inactive-player rule varies by market (resolves No, void, or 50-50). The Polymarket US rulebook was not read.
- Polymarket `sportsMarketType` values for props:
  - NFL/NCAAF: anytime_touchdowns, first_touchdowns, two_plus_touchdowns, passing_yards, passing_attempts, passing_completions, passing_touchdowns, rushing_yards, receiving_yards, receptions, longest_reception, longest_rush
  - Basketball: points, rebounds, assists, threes, steals, blocks, assists_points_rebounds, double_doubles
  - NHL: hockey_player_anytime_goalscorer, first_goalscorer, goals, assists, points, shots_on_goal, saves
  - MLB: baseball_player_hits, home_runs, total_bases, rbis, hits_runs_rbis, stolen_bases, strikeouts, outs, earned_runs_allowed, hits_allowed, walks_allowed
  - Game lines: moneyline, spreads, totals, team_totals and the period variants

## 3e. What users complain about (the failures this build must not have)

- Stale or delayed lines are the one complaint that is large in every source (about 28 to 30%). For example: "hours of expired lines", props "not updated real time", and a first-TD ladder that stayed live after the TD was scored.
- Wrong settlement shows up as 23% of forum data complaints. Example: an NBA "8+ rebounds" market settled NO on 7, and the NBA later corrected the stat to 8. Users asked to be shown the rule and the source, and to see "pending" while grading is not final. Cross-venue "arbitrage" fails because the venues' rules differ.
- Missing markets: Kalshi NO sides that are absent ("a missing NO side can just mean nobody is quoting it yet").
- Mapping errors: "Kalshi 'PSG' on Stade Brest", "Kalshi 'Stars' on St Louis Blues", "Polymarket 'Lightning' on Montreal Canadiens" (35 of 454 name links were wrong). "Ohio St." did not match "Ohio State Buckeyes". A first-TD market had two legs both named "No Touchdown".
- The top wish list: prop results and grading with transparent settlement; both sides on prediction-market props; wider prop coverage with alerts when a market opens; closing prop odds; size- and fee-aware prices.
- UI patterns worth copying: a hit rate with its count ("33% (4/12)") and a game-by-game chart against the line; one row with the Kalshi price as odds, model probability, edge and a data-updated stamp (RotoGrinders, which is the only competitor that prints a timestamp, at page level). Iridium goes further and stamps each price with its source and as-of time.

# 4. Phase 0: first, verify (no product code changes; report, then wait for the owner's go-ahead)

1. Read: README.md, docs/DATA_SOURCES.md, docs/HOW_IT_WORKS.md, docs/MIGRATION.md, the latest round in docs/CHANGES.md, then:
   - iridium/data/: odds_api, kalshi, polymarket, names, providers, store, http, sample
   - iridium/markets/: contracts, view, bridge
   - iridium/stats/: props, windows, profile
   - iridium/engine/: scan, settle, board, diagnostics
   - iridium/signals/ledger.py, iridium/journal.py, iridium/config.py
   - dashboard/server.py (the props routes and /api/health), static/js/pages/research.js, settings.js, lens.js
   - iridium/tests/
   Check whether any part of Phase L already exists (LICENSE_MODE, a source registry, docs/DATA_LICENSES.md, nflverse / CFBD / CBBD / Chadwick adapters). Phase L builds only what is missing.
2. Build a table with one row per claim in section 3a. Columns: claim, 0.11.0 file:line, status (confirmed / changed / already fixed).
3. Run the full test suite and record the baseline count and any failures.
4. Record fixtures in iridium/tests/fixtures/ (create the folder):
   - If ODDS_API_KEY is set, first print an estimate and wait for the owner's yes. The estimate covers:
     - one upcoming NFL event, markets player_anytime_td, player_1st_td, player_last_td, player_tds_over, player_pass_yds, player_pass_yds_alternate, player_receptions, regions us,us_ex: 7 × 2 = 14 credits;
     - one NBA event, markets player_points, player_points_alternate, player_points_rebounds_assists, player_double_double, player_first_basket, regions us,us_ex: 10 credits;
     - one NHL event, markets player_goal_scorer_anytime, player_points, player_shots_on_goal, region us,us_ex: 6 credits;
     - the event-markets endpoint for the NFL event, if it exists.
     That totals about 30 credits.
   - Save each raw JSON response unmodified, except for the apiKey, plus a sidecar .meta.json holding the request (without the key), the x-requests-* headers and captured_ts. Use a short dev-only script under iridium/tests/fixtures/ that is never shipped.
   - If there is no key, or the owner says no, write synthetic fixtures in the documented shape and name them `synthetic_*.json`:
     - Over/Under rows with point;
     - Yes/No rows with description=player, with and without a No side;
     - a "No Touchdown" outcome;
     - an `_alternate` ladder of 5 points for one player;
     - per-market last_update values 1 min, 45 min and 3 h old.
   - Direct Kalshi: do not call it in this phase. Write `synthetic_kalshi_game_event.json`, one event with two sibling markets (`KXMLBGAME-26SEP16NYYBOS-NYY` and `-BOS`, same title "Yankees vs Red Sox", same close_time, yes_sub_title naming each team). Write `synthetic_kalshi_kxnfltd.json`, one player with "1+" and "2+" strikes, one D/ST entity and one "Protected" twin from KXNFLTDPROT. Record a real Kalshi payload only if the owner explicitly says so in personal mode, and it never ships.
5. Confirm or refute the Kalshi two-candidate bind failure. Add `test_kalshi_sibling_markets_bind_to_one_event` (it loads the synthetic event and calls `Kalshi(http=object()).find_game(..., commence=<event start>)`), and similar tests for a Polymarket game with moneyline+spread+total and a soccer 3-way. Run them against the unchanged code and paste the result. If they fail as predicted, mark them xfail with reason="phase 5" and commit. If they pass, say the suspicion is refuted and why.
6. Baseline matching numbers (the judge for Phase 1):
   - From the props fixture(s), list every player name.
   - Match them against the player-log keys already cached in stats_cache. Read the cache only; make no new ESPN, MLB or NHL calls. If there is no cache, use the demo world.
   - Report the counts: exact, normalised, fuzzy, unmatched and ambiguous.
   - Run the shared-city cases below under PYTHONHASHSEED 0 to 20 and report how many seeds disagree.
7. Host audit (Phase L's first step): find every outbound host and every remote image URL in the code. Draft the table for docs/DATA_LICENSES.md with columns: source, host, what Iridium takes, status under the section 4A policy, attribution text, retention rule, terms URL, date terms were read.
8. Report to the owner: the host audit table, the section-3a table, the baseline tests, the fixtures recorded and the credits spent, the bind verdict, the matching baseline, and any change to the phase plan below. Then wait for the owner's go-ahead.

# 4A. Phase L: the paid build uses only data whose terms allow it (Part A)

Why: Iridium is about to be sold as a $25 and $50 monthly subscription. A terms review on 19 November 2026 found that several feeds it reads today forbid commercial use, gambling-related use or automated access. Your job is to make the paid build run only on sources whose terms allow it, and to make that provable in the code. This is engineering to match a terms review, not legal clearance. A lawyer has not signed off yet, so never write "legally cleared" or "licensed" in code, docs or the interface. Write "terms read on <date>" instead.

## Source policy

Treat this as the single source of truth. If a host is not listed, mark it unverified and gate it. Do not guess a licence.

Allowed in the paid build:
- The Odds API, all plans. Display, indefinite storage, derived values and model training are permitted. Never expose its data as a raw feed, export or API. No attribution required.
- CollegeFootballData and CollegeBasketballData. Commercial use permitted. No bulk redistribution.
- nflverse data, CC BY 4.0. Credit nflverse and link the licence.
- FTN charting through nflverse, CC BY-SA 4.0. Show "FTN Data via nflverse".
- Retrosheet. Show this sentence prominently: "The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at www.retrosheet.org."
- Chadwick register and the Lahman database. Credit both with the licence name.
- National Weather Service. Public domain. Do not imply endorsement.
- Visual Crossing free tier. Show "Weather Data Provided by Visual Crossing" with a link. Refresh forecasts within 6 hours.

Not allowed in the paid build:
- ESPN endpoints and ESPN crest image URLs.
- MLB Stats API and Baseball Savant.
- NHL API.
- stats.nba.com.
- Any direct scraping of a sportsbook site.

Needs written permission first, so off by default:
- Kalshi's API as a feed shown to users. Its agreement limits the API to a member's own trading and bars storing or sharing data.
- Polymarket's Gamma and CLOB APIs as a feed shown to users.
Kalshi and Polymarket prices that arrive through The Odds API may be shown, labelled indicative.

## What to build (the host audit was done in Phase 0)

1. Add one registry module under `iridium/data/` that holds the same facts in code. Every network call must go through a source named in it.
2. Add a setting `LICENSE_MODE` with the values `commercial` and `personal`. Release builds default to `commercial`. In that mode, any source that is not allowed makes no request at all.
3. When a source is gated, the interface says the data is not available and why, using the existing coverage block. Never fall back silently, never substitute demo data, never pad a sample.
4. Remove all team crests, league marks and sportsbook logos from the interface. Use the existing neutral monogram and plain text names.
5. Replace league event names such as March Madness, Final Four, Sweet 16 and Super Bowl in interface copy with plain descriptions.
6. Add adapters for the allowed sources that restore the most coverage: nflverse for NFL, Retrosheet and Lahman for MLB history, CollegeFootballData and CollegeBasketballData for college, National Weather Service for outdoor venues. One file each, using the existing adapter interface.
7. Add a Credits screen with every attribution line above, word for word.
8. Add these notices to the app and the README: for information only with no guarantee of profit, 21 and over or the legal age in your state, "Gambling problem? Call or TEXT 1-800-GAMBLER", odds and stats are unofficial and may be delayed, and names of sportsbooks, leagues and teams are used for identification only with no affiliation or endorsement.
9. Add tests: every outbound host maps to a registry entry, commercial mode sends nothing to a gated host, each attribution string is present, and none of these words appear in interface copy or docs: "inside information", "fixed", "guaranteed", "lock", "risk-free", "no-risk".
10. Update `docs/DATA_SOURCES.md` and add a round to `docs/CHANGES.md` in the existing style.
11. Define `direct_venue_allowed(settings)` in the registry module, as in hard rule 2, and route the existing direct Kalshi and Polymarket adapters through it.

## Extra rules for this phase

- Keep every existing honesty rule: environments never mix, missing data stays labelled as missing, no stake on a stale or unverified price.
- Do not delete the gated adapters. Gate them, so they can return if a licence or written permission arrives.
- Do not build adapters for paid vendors that have not been bought. List STAT-API, SportsDataIO, TheRundown Pro and football-data.org in the docs as the candidate replacements and stop there.
- Send a descriptive User-Agent, respect rate limits, and never bypass a login, token or CAPTCHA.

## Judge for Phase L

The tests in item 9 pass, and a test with an Http stub that records every host shows commercial mode sends nothing to any gated host during a full scan. Commit as "Phase L: licence gate" with the judge result. Then report the final licence table and the coverage lost in commercial mode, league by league and screen by screen, and continue to Phase 1.

# 5. Phase 1: deterministic name matching and a player crosswalk (wrong mapping corrupts everything downstream, so it goes first)

Build:
- data/names.py:
  - Make every tie-break total and seed-independent: pick by (length, then the word itself) over the ordered word list, never over a set.
  - Fold accents with unicodedata NFKD instead of blanking them ("Acuña" becomes "acuna").
  - Keep suffixes (Jr, Sr, II, III, IV) as a separate field rather than dropping them.
  - Add a per-league collision rule: a token that more than one team in the league uses (los angeles, new york, chicago, manchester, st louis...) can never decide a match on its own. It needs the nickname or a known alias.
  - Add a small alias table in code for known venue spellings: "Ohio St." ↔ "Ohio State", "PSG" ↔ "Paris Saint-Germain", "Man City", "Man Utd", and so on.
- Schema +1, new tables:
  - `players`: id TEXT PRIMARY KEY (internal, e.g. "nfl:<gsis_id>" when a licensed ID exists, else "nfl:h:<hash of league+normalised name+birth year or first team>"), league, display_name, name_norm, suffix, team, position, ids TEXT (JSON: gsis_id, mlbam, retro, chadwick_uuid, ...), first_seen, last_seen.
  - `player_aliases`: alias_norm, league, source (odds_api | kalshi | polymarket | nflverse | chadwick | manual), player_id, team_at_time, confidence (exact | normalised | context | manual), first_seen, UNIQUE(alias_norm, league, source, team_at_time).
  - Seed from licensed sources only: nflverse player IDs for NFL and Chadwick for MLB, if Phase L's adapters exist. Otherwise grow the table from observed names plus team context.
- Replace `_same`'s subset rule. A player name binds only when:
  - (a) an alias row exists; or
  - (b) the normalised full name and suffix are equal and the player is on one of the event's two teams; or
  - (c) there is a unique subset match within the event's two rosters, the suffixes do not conflict, and the match is recorded with confidence "context".
  Anything else stays unbound, goes to an `unmatched` queue (`GET /api/players/unmatched`) and is never bound silently. Add a manual-link endpoint that writes a `manual` alias.
- Kalshi side labelling: when yes_sub_title matches both teams (city only), do not label it. Return "ambiguous side".

Judge:
- New tests/test_matching_determinism.py. It runs a subprocess per seed (`subprocess.run([sys.executable, "-c", ...], env={**os.environ, "PYTHONHASHSEED": str(s)})`) for seeds 0 to 20 over this adversarial set. Every seed must give the same output, and the output must equal the expected value:
  - Lakers/Clippers, Dodgers/Angels ("Los Angeles D"), Jets/Giants, Cubs/White Sox, Rams/Chargers, Man City/Man United, Mets/Yankees;
  - "Ohio St." vs "Ohio State Buckeyes"; "PSG" vs Stade Brest (must NOT match); "Stars" vs St Louis Blues (must NOT match); "Lightning" vs Montreal Canadiens (must NOT match);
  - Will Smith vs Will Smith Jr.; "Smith" vs "Will Smith"; Ronald Acuña Jr. vs "Ronald Acuna Jr.".
- Write the test first and show it failing on the old code.
- Re-run the Phase 0 matching baseline. Target: zero wrong binds on the adversarial set, zero seed disagreements, and on the real fixture at least 98% of player names bound with every remaining name in the unmatched queue. Report the before and after counts.

# 6. Phase 2: a credit planner for prop calls (so no later phase can burn credits)

Build:
- One planner function used by every prop fetch, manual or automated:
  - estimate = events × markets × regions;
  - it refuses when the estimate would cross `CREDITS_RESERVE` or a new `PROP_DAILY_CREDITS` budget. The default is 0, which means automated prop sweeps are off and manual clicks behave as today, showing the estimate first;
  - it prioritises the nearest start time first, then markets that have a venue counterpart (section 3c), then the rest;
  - it excludes DFS-only keys unless they are asked for.
- Settings:
  - `PROP_REGIONS`, default `us,us_ex`. Add `eu` only if Phase 0 showed that Pinnacle posts props.
  - `PROP_SWEEP_MARKETS_<SPORT>`, defaults in stats/windows.py.
  - `PROP_SWEEP_MIN`, the sweep cadence.
- Log the estimated against the actual credits per call. Actual = the change in x-requests-used, or x-requests-last if present. Store it in `meta` and show it in Settings next to the existing Next Scan estimate.
- If the event-markets endpoint exists, use it to skip keys that no book offers for that event.

Judge:
- tests/test_prop_credits.py with a fake Http that charges credits the way the API does and returns the fixture headers:
  - (a) a 16-game NFL slate with a 300-credit budget never spends more than 300, and picks the nearest games first;
  - (b) the estimate equals the actual on the fixture replay;
  - (c) the reserve blocks automation and is never overridden automatically;
  - (d) demo mode makes zero Http calls. Assert it with an Http that raises on use.
- Put the real per-sweep costs for NFL, NBA and NHL defaults into docs/DATA_SOURCES.md.

# 7. Phase 3: props in the quote pipeline (two clocks, a stale gate, line history, the close and CLV)

Build:
- A new table `prop_quotes`, kept separate from `quotes` so the game-market views, devig and signals are untouched. Columns:
  - id, event_id, player_id (nullable until bound), participant (the raw name), market_key (the Odds API key), stat, period, outcome (over | under | yes | no), point;
  - book, decimal, source_ts (the market's last_update, falling back to the bookmaker's, then None; never "now"), captured_ts, ingested_ts;
  - status, verification (feed | indicative for us_ex venues and DFS), fee_rate, contract_id, sweep_id.
  - Add an index on (event_id, player_id, market_key, ts).
- The parser: extend stats/props.parse_event_props, or add a sibling function, so that it returns typed rows carrying both clocks. Keep the existing return shape for the Research screen, with the new fields added. Never drop a row silently: count rows dropped per reason and return the counts.
- Freshness: build a `models.Quote` from each prop row and pass it through the existing `markets/view.freshness()` and `freshness_limits()`, unchanged, with the event's minutes to start. A stale, expired, unverified or suspended prop price is shown greyed with its status, and is excluded from "best price" and from any fair-price or edge display.
- Remove the 12-hour blob cache as the source of truth. The Research screen reads the latest sweep from prop_quotes. Keep `props:{event_id}` only as a summary, or delete it if nothing else reads it, and ask first if it is user-visible. Fix the DATA_SOURCES.md sentence about pre-game quotes so it matches the code.
- Line history: each sweep appends rows. Add `GET /api/props/{event_id}/history?player_id=&market_key=`, which returns open → each change → latest, per book.
- Closing line: the last quote per book, side and point before commence, inside `CLOSE_WINDOW_MIN` (reuse the setting). Prop Bet CLV for journal entries with prop_player and prop_stat: bind the journal row to player_id through the crosswalk, then compare the bet's decimal with the devigged close at the SAME line. Devig two-sided book pairs with the existing core/devig.devig. If no same-line close exists, give the reason "no_close_at_line", using the same reason-code style as research.qualified_close. Leave Signal CLV untouched.
- Measured staleness: for every sweep, record (captured_ts − source_ts) per book per market family. Expose p50 and p90 in /api/health and in Data Health.
- `PROP_PRICING=display` (the flagged extension): a no-vig fair probability from the sharpest two-sided source at the same line, in this order: Pinnacle when present, then exchanges (novig, prophetx), then the consensus of soft books with at least 3 books. The label names its source. No stake and no decision row.

Judge:
- tests/test_props_pipeline.py replays three recorded or synthetic sweeps of one game (T−24 h, T−2 h, T−5 min) plus a journal prop bet. It asserts:
  - every stored row has a source_ts or an explicit None, plus a captured_ts;
  - the 3-hour-old fixture row comes out "expired" and is excluded from best price;
  - history returns the line moves in order;
  - the close is taken from the T−5 min sweep;
  - the bet's CLV equals a hand-computed value to 1e-9;
  - an off-line close returns "no_close_at_line".
- Write it first and show it failing.
- The full suite stays green, and test_pricing_integrity.py must not change.

# 8. Phase 4: Yes/No props, TD scorer markets and ladders, mapped to Kalshi rungs

Build:
- The parser accepts:
  - Yes/No outcomes (outcome name "Yes"/"No" with the player in description; verify the exact names against the Phase 0 fixture);
  - one-sided Yes-only rows, kept with "No side not offered";
  - player_tds_over Over/Under with point;
  - `_alternate` ladders, with every point kept, not only the modal one.
  Drop "No Touchdown" / "No Goalscorer" outcomes as player rows. Keep them as the field's complement for first-TD and first-goal devig. Two legs with the same name in one market are a data error: flag it, do not merge them.
- Add to PROP_MARKETS / DEFAULT_PROP_MARKETS (keep the defaults short; the sweep lists in Phase 2 decide the cost):
  - NFL / NCAAF: player_anytime_td, player_1st_td, player_last_td, player_tds_over, player_rush_tds, player_reception_tds, player_pass_longest_completion, player_reception_longest, player_rush_longest, player_field_goals, player_kicking_points, player_sacks, player_solo_tackles, player_tackles_assists, player_defensive_interceptions, plus the `_alternate` keys of the yardage, receptions and TD keys;
  - NBA family: player_double_double, player_triple_double, player_first_basket, player_first_team_basket, player_blocks_steals, player_frees_made, player_field_goals, the q1 keys and the `_alternate` keys;
  - NHL: player_goal_scorer_anytime, player_goal_scorer_first, player_goal_scorer_last and the `_alternate` keys;
  - MLB: batter_first_home_run, batter_triples, pitcher_record_a_win and the `_alternate` keys;
  - Soccer: player_goal_scorer_anytime, player_first_goal_scorer, player_last_goal_scorer, player_to_receive_card, player_to_receive_red_card and the `_alternate` keys.
  Add the stat codes they need (TD, FIRST_TD, LAST_TD, DD, TD3, FIRST_BASKET, FIRST_GOAL, LAST_GOAL, CARD, ...) to the existing chip and label tables.
- A canonical proposition for every prop row and every venue contract: (event_id, player_id, stat, period, comparator, threshold). Integer-valued stats normalise like this:
  - Over x.5 ⇔ "≥ ceil(x)"
  - Under x.5 ⇔ "≤ floor(x)", which is NOT "≥ ceil(x)"
  - Anytime TD Yes ⇔ "TD ≥ 1"
  - player_tds_over Over 1.5 ⇔ "TD ≥ 2"
  - Kalshi "at least N" ⇔ "≥ N"
  - Kalshi "above X" ⇔ "> X"
  - an integer sportsbook line (Over 2) has a push state, so it is NOT equivalent to any Kalshi rung: extend the `equivalent()` diffs with "push state differs".
  Build the key as `prop|{event_id}|{player_id}|{stat}|{period}|{op}|{k}`. Scalar (escalator) and exact/band ("precise") contracts get the comparator "scalar" or "band", are never matched to an O/U, and say why.
- Fair price for Yes/No (PROP_PRICING=display only):
  - Two-sided Yes/No pairs are devigged as a pair.
  - First and last scorer markets are mutually exclusive across the field, so devig across all players plus the "No TD" outcome per book, and say so in the label.
  - Anytime markets are NOT mutually exclusive. A Yes-only anytime price gets no fair price unless a two-sided same-proposition source exists (an exchange, or Kalshi Yes and No via us_ex). Show "One-sided market: no fair price" and never invent one.
- Venue rows from us_ex (kalshi, polymarket, polymarket_us) map onto the same canonical propositions. Show their Yes and No prices separately, with the fee-adjusted price from markets/bridge.contract_fee. A missing No side reads "No side not offered at <venue> (as of <time>)".

Judge:
- tests/test_props_yes_no.py runs on the fixtures and asserts:
  - every Yes/No row parses;
  - Yes-only rows survive with the "not offered" flag;
  - "No Touchdown" is not a player;
  - a duplicate-name leg is flagged;
  - all 5 ladder points are kept;
  - Over 1.5 TDs and Kalshi "2+" give the same canonical key;
  - Over 2 (integer) and "2+" are NOT equivalent, with the diff text;
  - first-TD devig over the field sums to 1 within 1e-9;
  - the D/ST entity in the synthetic KXNFLTD fixture is excluded.
- Re-run the Phase 1 matching judge on the larger set of names.

# 9. Phase 5: a market-type registry with settlement rules, and the direct bind fix (personal mode only)

Build:
- iridium/markets/registry.py: plain data in code, one entry per market family per venue. Fields:
  - venue; odds_api_keys; kalshi_series (with status confirmed | inferred-verify-live | not-seen); polymarket_type; stat; comparator family;
  - contract_file and terms URL;
  - settlement_sources (in order); stat_version_rule (for example "official stat as of expiration 10:00 AM ET next day; later corrections ignored", or "unknown");
  - dnp_rule (for example "≥1 play: settle on stats; active but 0 plays: last pre-game fair price; never void", or "unknown"); early_exit_rule ("Covered: first-half-only exit and not yet hit → fair price" or "none"); ot_counts;
  - expiration_rule; protected (bool); fee_model (kalshi_quadratic multiplier, or polymarket_published | unknown);
  - source_note (where the fact came from and the date it was read).
  Fill it from sections 3c and 3d word for word. Sportsbook entries get the rule "book rules vary; not verified", with dnp_rule "unknown". Every field is either filled or the literal "unknown".
- An unknown settlement rule already blocks a stake (`settlement_unknown`). For props there are no stakes, so the rule instead shows an "Unknown rule" chip and excludes the row from cross-venue comparisons that depend on the rule.
- Cross-venue comparison: two rows are comparable only when the canonical propositions are equal AND the rules agree on DNP, OT and stat version. Otherwise list the differences, for example "Kalshi: 0 snaps → fair price; book: void (unverified)". That rule difference is exactly what broke users' "arbitrage".
- Protected: a protected Kalshi row is its own contract, never merged with the standard one. When both prices exist for the same player and strike, check that Yes_protected ≥ Yes_standard − 1 tick, and flag it as a data-quality warning if not. Show the Covered rule in plain language and the inferred formula from 3d. Do not model P(early exit), and list it as open.
- Direct Kalshi/Polymarket bind fix, only behind direct_venue_allowed(settings):
  - Group Kalshi candidates by `event_ticker`, bind the EVENT (exactly one event inside BIND_WINDOW), then take every market of that event as its own contract, with the side taken from yes_sub_title and the per-team ticker suffix.
  - For Polymarket, filter by sportsMarketType before bind().
  - For soccer 3-way, bind the event and map home, tie and away.
  - Replace the hard-coded "h2h" with the registry's market family.
  - Add prop series from 3c to the series list only in personal mode. Fetch them only when the owner enables direct venues.
  - For the user's own record in personal mode only: read a settled Kalshi market's `result` for use as an outside check in Phase 6.

Judge:
- Phase 0's xfail bind tests now pass, with xfail removed.
- tests/test_registry.py asserts:
  - every entry has every field set (filled or "unknown");
  - every confirmed Kalshi series in 3c is present;
  - KXNBAPR, KXNBAPA, KXNBARA, KXNHLSOG, KXNHLSHOTS and KXNHLBLK are absent or marked "does not exist";
  - comparing a Kalshi KXNFLTD row with a sportsbook anytime TD row lists the DNP difference;
  - the protected ≥ standard check fires on a crafted violation.
- Commercial mode test: with license_mode commercial (or absent), a full scan plus a props sweep opens zero connections to kalshi.com or polymarket.com. Assert it with an Http that records every host.

# 10. Phase 6: grading and settlement after games

Build:
- A table `prop_results`: event_id, player_id, stat, period, value, participated (yes | no | unknown), source, source_version, observed_at, is_final, version. Store every change as a new version, the way results_history does.
- A table `prop_grades`: canonical key, venue, rule_id (from the registry), grade (win | loss | push | void | fair_price | pending), graded_value, value_version, graded_at, note.
- Licensed stat sources only:
  - NFL and NCAAF: the nflverse player stats and play-by-play from Phase L's adapter. Play-by-play gives the first and last TD scorer; player stats give the counts.
  - College: CFBD / CBBD if their adapters exist.
  - MLB: Retrosheet is history, not same-day, so current-season MLB stays "pending: no licensed same-day source".
  - NBA, WNBA and NHL: no licensed source yet, so "pending: no licensed stat source". List the paid candidates (STAT-API, SportsDataIO, TheRundown) in the report and build nothing for them.
  - Personal mode only: Kalshi's own settled `result` as a second opinion, never as the stat.
- Grading rules come from the registry:
  - Kalshi grades on the value as of its expiration (10:00 AM ET the day after the game) and ignores later corrections.
  - When a later version differs, keep the grade and show "Stat corrected to Y after settlement; Kalshi's rule ignores corrections".
  - No participation row means pending (needs review), never a 0. For Kalshi standard NFL contracts, active with 0 plays means `fair_price`.
  - Sportsbook rows grade on the final official value and are labelled "book rule unverified".
  - Everything stays `pending` until the source marks the stats final AND the venue's expiration has passed.
- Wire grading into engine/settle.settle_all as a new idempotent step, with counts added to the `settlements` row. Re-running it changes nothing.
- Grade the user's journal prop bets through the same path, and keep the existing journal settlement rules for game markets unchanged.

Judge:
- tests/test_prop_grading.py, built from a synthetic NFL game:
  - box scores at version 1 and version 2 (a corrected reception count) and play-by-play with the first and last TD;
  - it asserts the anytime, first, last and 2+ TD grades, an O/U yardage grade, a push on an integer line, a 0-snap active player becoming fair_price on Kalshi and void (unverified) on a book, a missing player becoming pending, and the version-2 correction not changing the Kalshi grade while showing the note;
  - re-running settle_all is a no-op.
- In personal mode with a recorded Kalshi `result`, the stat-derived grade must equal Kalshi's result. Any mismatch is listed, not hidden.

# 11. Phase 7: the UI (research.js, lens.js, the Markets and Performance pages; vanilla ES modules and the existing tokens)

Build:
- For every prop line, per book:
  - both sides (Over/Under or Yes/No), or "No side not offered";
  - "as of hh:mm:ss (book clock) · fetched hh:mm:ss" plus a freshness chip (fresh, stale, expired or unverified, using the existing colours);
  - the fee-adjusted price for Kalshi and Polymarket, with "fee unknown" when it is unknown;
  - a settlement chip that opens the registry rule in plain language: source, stat version rule, DNP rule, OT, and Protected (a shield label plus the one-line difference from the standard market).
- Hit rates as "33% (4/12)" for L5, L10, L20 and season against the bound line (the l10_hits / l10_n fields already exist), with a game-by-game strip against the line. In commercial mode, where logs are gated, the existing coverage block says why the hit rates are blank.
- A model-against-venue row, only with PROP_PRICING=display: venue Yes price as American odds, fair probability with its source, edge in points, and a data-updated stamp.
- Line history sparkline (from the Phase 3 endpoint), the close, and CLV on journal prop bets.
- Graded props: the result, the value with its source and version, the rule applied, and "pending" with its reason.
- Demo mode shows every element with demo data and the demo label.

Judge:
- Extend docs/qa/interaction_qa.py, or the browser checks it already has, to load one demo game. It asserts that every rendered prop price element carries a data-as-of attribute and a freshness chip, that every Yes/No row has two cells or the "not offered" text, that every venue row has a fee and a settlement chip, and that no hit rate appears without "(k/n)".
- Run the desktop and phone sweeps the repo already uses, and expect zero console errors.

# 12. Phase 8: Data Health that logs disappearing books and markets

Build:
- A table `feed_presence`, one row per sweep: league, event_id, book, market_key, n_outcomes, first_seen, last_seen.
- When a book or market that was present in the last sweep is absent now, log a `disappeared` event with times. Mark it `suspended?` while the gap is under 15 minutes, because the Odds API drops suspended markets after about 15 minutes, and `removed` after that. Flag a book that vanishes from every event in a league ("bet365 removed"), and a market that appears for the first time ("market opened").
- /api/health and the Data Health panel show: books and markets present per league, recent disappearances, the staleness p50/p90 from Phase 3, rows dropped by the parser per reason, the unmatched-player count from Phase 1, and estimated against actual credits from Phase 2.

Judge:
- tests/test_feed_presence.py replays the three Phase 3 sweeps with one book removed in sweep 3 and one market added. It asserts exactly one `disappeared` row and one `market opened` row, with the right times, and the right suspended/removed status at 10 and 20 minutes.

# 13. Final acceptance check (the outside judge for the whole build)

Add tests/test_props_end_to_end.py. It replays the recorded fixtures (or the synthetic set) for one NFL game through the real code paths:
sweep × 3 → bind → store → freshness → history → close → journal CLV → settle with stat versions → grade → health.

It must assert all of these, and print them as a scorecard:
- (1) 100% of player rows in the synthetic set, and at least 98% in the recorded set, are bound to a player_id, with zero wrong binds on the adversarial names;
- (2) every displayed price has two clocks and a freshness status, and no stale or expired price is used as best price;
- (3) every Yes/No proposition shows both sides or "not offered";
- (4) every venue row has a fee (or "unknown") and a registry rule;
- (5) the close and CLV exist for the journal prop bet, or carry a reason code;
- (6) every finished proposition has a grade with its source, version and rule, or "pending" with a reason;
- (7) credits spent ≤ budget, and the estimate equals the actual on the replay;
- (8) the PYTHONHASHSEED sweep is identical over seeds 0 to 20;
- (9) commercial mode opened zero connections to Kalshi or Polymarket hosts, and demo mode opened zero connections at all.

If ODDS_API_KEY is set and the owner approves the estimate, run one real sweep for one league and report the same scorecard on live data: binds %, the unmatched names, credits estimated against actual, staleness p50/p90, and the books and markets seen. Then run the full suite.

# 14. Docs

- Update docs/DATA_SOURCES.md: the props row, the regions, the real per-sweep credit costs, caching (fix the "pre-game quotes" sentence), and the coverage matrix by league for props, venue rows and grading in each mode.
- Update docs/HOW_IT_WORKS.md: a short section on canonical propositions, freshness for props, the registry and grading.
- Update docs/MIGRATION.md: the new schema version and tables.
- Add a round to docs/CHANGES.md in the existing style: what changed, why, which test verifies it, and what is still limited. Do not bump the app version unless the owner asks.

# 15. Final report format (post this when done, or when a judge stops you)

1. Summary: what a user can now trust that they could not before, in 5 lines or fewer.
2. Phase table: phase, status (done / partial / stopped), commits (hash + message), judge, and the judge result with numbers.
3. Phase 0 findings: the section-3a verification table, the bind verdict (confirmed or refuted, with test output), fixtures recorded, and credits spent.
4. The end-to-end scorecard (section 13), synthetic and live.
5. Test output: the full `python -m pytest -q` summary line before and after, and every failure in full.
6. Schema: the old version → the new one, the tables added, and the backup file path created on the owner's database.
7. Licence check: the final licence table from docs/DATA_LICENSES.md; coverage lost in commercial mode by league and screen; each feature that now depends on a paid vendor or a permission email; anything in the source policy you could not apply, and why; new hosts added by Part B (expected: none); proof that commercial mode makes no direct Kalshi/Polymarket calls; and features that stay unavailable for want of a licensed source, by league (expected: NBA, WNBA and NHL grading; same-day MLB grading).
8. "Verify live" items still open: every inferred ticker or key, whether us_ex venues post props, whether Pinnacle posts props, the exact Yes/No outcome names, the event-markets endpoint, and x-requests-last.
9. Still open, and what each needs: P(early exit) for Protected pricing, the unread contract terms (BASKETBALL/BASEBALL/HOCKEY ENTITYSTAT, GAMEWIN, the Polymarket US rulebook), the escalator payout terms, soccer and NBA/NHL player-ID crosswalks, and the injury/lineup feed for DNP risk.
10. Decisions for the owner: the PROP_PRICING default in commercial mode, the PROP_DAILY_CREDITS value, and whether to record real Kalshi fixtures in personal mode.
````
