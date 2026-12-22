# Settlement basis: what the stored prices show

19 December 2026. Source: the read-only copy `agent-readonly/iridium-copy-20261219.sqlite` (install `3f60c71a`, schema 5) and its
two export files. No tester export was supplied, so every number below is this one install's. Regenerate with
`python docs/audit/settlement_basis_measure.py <database> [exports...]`; the database is opened read-only.

## Summary

- **NHL totals: five books price a different bet.** `onexbet`, `unibet_nl`, `marathonbet`, `coolbet` and `tipico_de` sit 5.0 to 6.0
  probability points below Pinnacle on the Over, in 85% to 100% of 15 to 21 games each. Every other book, in every group, is
  within 0.4 points. `sport888` and `williamhill` (UK) are international books and are NOT apart.
- **No other stored sport or market shows it.** NBA and NFL moneylines, spreads and totals, and NHL moneylines and puck lines,
  have no book more than 1.4 points from Pinnacle with a steady sign (NFL is 2 games: too few to say anything).
  The NHL puck line is the same bet under both rules at 1.5: a game level after 60 minutes ends by one goal.
  NHL three-way moneylines (a Draw price) are already kept out of the two-way market by `markets/view.py` on `master`.
- **Sealed rows affected on this install: 6 of 7 paper orders, 6 of 7 eligible live decisions**, all NHL Over 6.5 from the
  scan of 27 November 2026 16:00 UTC: 5 at `onexbet`, 1 at `unibet_nl`. Four have a qualified close in the app, graded
  +4.47, +5.55, +6.29 and +6.38 points (mean +5.67). Two have no qualified close. The same six are in both exports.
  They opened on a Friday at 16:06 UTC, which is inside the scheduled window of Addendum 1, so they enter the main series.
- **Published rules (read 19 December 2026).** Regulation time for the plain total: 1xBet (rules PDF section 10.30) and
  Coolbet (sport rules 3.20). Overtime and shootout included: Pinnacle, DraftKings, FanDuel, BetMGM (retail rules),
  Caesars, Kalshi (NHLTOTAL terms). Unibet's 2022 .com rulebook says an unlabelled hockey market INCLUDES overtime, yet
  `unibet_nl` prices like a regulation line: which Kambi market the feed carries is not known, so it is recorded as unknown.
  Marathonbet (page blocked) and Tipico DE (not found) are unknown. No other book's rules were read.
- **A data fault to look at separately.** Three NBA moneyline games show every group, US books included, more than 100%
  above Pinnacle's no-vig price. That is not a settlement rule (it is in all groups at once); it looks like a reference
  captured at a different moment from the books. The tripwire withholds those too.

## Tripwire gap (item D)

Rule measured: three or more books of one venue group each price the same side of the same line more than G above
Pinnacle's no-vig price. At G = 3% it fires on 14 of 44 NHL totals game-sides in the international group and on no other
normal market; at 2% it also fires three times on US exchanges that were priced normally. Aidan chose 3% on 19 December 2026.
Cost to know about: a genuine move that Pinnacle leads and three books of one group lag by more than 3% is also withheld.
It did not happen in these 91 live games.

## Sealed rows by venue group

| table | sport | market | venue group | venue | rows | with stake |
|---|---|---|---|---|---|---|
| paper_orders | nfl | h2h | us_markets | betopenly | 1 | 1 |
| paper_orders | nhl | totals | international | onexbet | 5 | 5 |
| paper_orders | nhl | totals | international | unibet_nl | 1 | 1 |
| decisions | nfl | h2h | us_markets | betopenly | 1 | 1 |
| decisions | nhl | totals | international | onexbet | 5 | 5 |
| decisions | nhl | totals | international | unibet_nl | 1 | 1 |

Export `iridium-ledger-3f60c71a-20261127T160708Z.jsonl`: nfl h2h at betopenly (us_markets): 1; nhl totals at onexbet (international): 5; nhl totals at unibet_nl (international): 1

Export `iridium-ledger-3f60c71a-20261213T010548Z.jsonl`: nfl h2h at betopenly (us_markets): 1; nhl totals at onexbet (international): 5; nhl totals at unibet_nl (international): 1

## Gap to Pinnacle by book (no-vig probability of Over / home, book minus Pinnacle, probability points)

| sport | market | book | group | games | mean gap | median | same sign | flag |
|---|---|---|---|---|---|---|---|---|
| nba | h2h | novig | us_markets | 26 | -0.09 | -0.11 | 54% |  |
| nba | h2h | polymarket_us | us_markets | 26 | -0.09 | -0.02 | 54% |  |
| nba | h2h | kalshi | us_markets | 26 | -0.06 | +0.08 | 46% |  |
| nba | h2h | betfair_ex_eu | international | 26 | -0.03 | -0.03 | 54% |  |
| nba | h2h | prophetx | us_markets | 26 | +0.03 | +0.08 | 54% |  |
| nba | h2h | polymarket | us_markets | 25 | +0.09 | +0.08 | 56% |  |
| nba | h2h | williamhill_us | us_books | 26 | +0.13 | +0.39 | 62% |  |
| nba | h2h | limitless | international | 21 | +0.13 | +0.27 | 62% |  |
| nba | h2h | fanduel | us_books | 26 | +0.17 | +0.53 | 62% |  |
| nba | h2h | unibet_nl | international | 26 | +0.18 | +0.13 | 58% |  |
| nba | h2h | unibet_se | international | 26 | +0.18 | +0.13 | 58% |  |
| nba | h2h | bovada | offshore | 26 | +0.18 | +0.16 | 54% |  |
| nba | h2h | betonlineag | offshore | 23 | +0.21 | +0.14 | 61% |  |
| nba | h2h | lowvig | offshore | 23 | +0.22 | +0.19 | 61% |  |
| nba | h2h | betus | offshore | 14 | +0.22 | +0.32 | 64% |  |
| nba | h2h | betmgm | us_books | 26 | +0.23 | +0.43 | 62% |  |
| nba | h2h | marathonbet | international | 26 | +0.26 | +0.45 | 62% |  |
| nba | h2h | onexbet | international | 23 | +0.26 | +0.22 | 61% |  |
| nba | h2h | tipico_de | international | 26 | +0.27 | +0.38 | 54% |  |
| nba | h2h | betrivers | us_books | 26 | +0.27 | +0.16 | 58% |  |
| nba | h2h | fanatics | us_books | 25 | +0.28 | +0.13 | 56% |  |
| nba | h2h | nordicbet | international | 26 | +0.28 | +0.18 | 58% |  |
| nba | h2h | betsson | international | 26 | +0.28 | +0.18 | 58% |  |
| nba | h2h | draftkings | us_books | 26 | +0.29 | +0.47 | 73% |  |
| nba | h2h | winamax_de | international | 26 | +0.34 | +0.44 | 69% |  |
| nba | h2h | everygame | offshore | 23 | +0.34 | +0.45 | 70% |  |
| nba | h2h | leovegas_se | international | 26 | +0.34 | +0.14 | 62% |  |
| nba | h2h | betopenly | us_markets | 14 | +0.38 | +0.52 | 64% |  |
| nba | h2h | codere_it | international | 23 | +0.39 | +0.28 | 65% |  |
| nba | h2h | williamhill | international | 26 | +0.52 | +0.44 | 62% |  |
| nba | h2h | betanysports | offshore | 21 | +0.53 | +0.56 | 71% |  |
| nba | h2h | sport888 | international | 26 | +0.53 | +0.40 | 62% |  |
| nba | h2h | winamax_fr | international | 26 | +0.59 | +0.40 | 73% |  |
| nba | h2h | mybookieag | offshore | 26 | +0.63 | +0.52 | 65% |  |
| nba | h2h | pmu_fr | international | 26 | +0.70 | +0.47 | 58% |  |
| nba | h2h | betclic_fr | international | 26 | +0.71 | +0.97 | 58% |  |
| nba | h2h | unibet_fr | international | 26 | +0.72 | +0.45 | 62% |  |
| nba | h2h | circasports | international | 12 | +0.72 | +0.76 | 67% |  |
| nba | h2h | gtbets | offshore | 25 | +1.31 | +0.34 | 68% |  |
| nba | spreads | williamhill_us | us_books | 12 | -0.26 | -0.09 | 75% |  |
| nba | spreads | circasports | international | 9 | -0.09 | +0.00 | 67% |  |
| nba | spreads | bovada | offshore | 17 | -0.05 | +0.00 | 71% |  |
| nba | spreads | prophetx | us_markets | 12 | +0.01 | -0.06 | 42% |  |
| nba | spreads | betmgm | us_books | 13 | +0.01 | +0.00 | 38% |  |
| nba | spreads | fanduel | us_books | 12 | +0.02 | +0.17 | 58% |  |
| nba | spreads | fanatics | us_books | 22 | +0.07 | +0.00 | 41% |  |
| nba | spreads | draftkings | us_books | 13 | +0.07 | +0.00 | 46% |  |
| nba | spreads | onexbet | international | 14 | +0.07 | +0.13 | 50% |  |
| nba | spreads | unibet_nl | international | 11 | +0.11 | +0.35 | 55% |  |
| nba | spreads | betrivers | us_books | 11 | +0.11 | +0.35 | 55% |  |
| nba | spreads | unibet_se | international | 11 | +0.11 | +0.35 | 55% |  |
| nba | spreads | everygame | offshore | 16 | +0.11 | +0.27 | 56% |  |
| nba | spreads | leovegas_se | international | 11 | +0.16 | +0.22 | 64% |  |
| nba | spreads | kalshi | us_markets | 13 | +0.17 | +0.00 | 46% |  |
| nba | spreads | novig | us_markets | 12 | +0.18 | +0.13 | 67% |  |
| nba | spreads | gtbets | offshore | 18 | +0.18 | +0.13 | 50% |  |
| nba | spreads | mybookieag | offshore | 16 | +0.22 | +0.13 | 50% |  |
| nba | spreads | betonlineag | offshore | 12 | +0.23 | +0.63 | 58% |  |
| nba | spreads | marathonbet | international | 14 | +0.24 | +0.13 | 50% |  |
| nba | spreads | lowvig | offshore | 12 | +0.26 | +0.59 | 58% |  |
| nba | spreads | betanysports | offshore | 15 | +0.26 | +0.00 | 47% |  |
| nba | spreads | betus | offshore | 12 | +0.32 | +0.63 | 58% |  |
| nba | spreads | sport888 | international | 13 | +0.36 | +0.27 | 54% |  |
| nba | spreads | williamhill | international | 13 | +0.36 | +0.27 | 54% |  |
| nba | spreads | betopenly | us_markets | 10 | +0.37 | +0.49 | 60% |  |
| nba | spreads | polymarket | us_markets | 12 | +0.41 | +0.47 | 83% |  |
| nba | spreads | betsson | international | 6 | +0.46 | +0.13 | 50% |  |
| nba | spreads | nordicbet | international | 6 | +0.46 | +0.13 | 50% |  |
| nba | spreads | tipico_de | international | 12 | +0.53 | +0.75 | 50% |  |
| nba | totals | tipico_de | international | 7 | -0.91 | -0.61 | 100% |  |
| nba | totals | prophetx | us_markets | 11 | -0.61 | -0.26 | 64% |  |
| nba | totals | fanduel | us_books | 11 | -0.46 | +0.00 | 73% |  |
| nba | totals | novig | us_markets | 9 | -0.33 | -0.25 | 89% |  |
| nba | totals | polymarket | us_markets | 9 | -0.30 | +0.00 | 56% |  |
| nba | totals | kalshi | us_markets | 9 | -0.16 | +0.20 | 33% |  |
| nba | totals | lowvig | offshore | 11 | -0.13 | -0.14 | 73% |  |
| nba | totals | fanatics | us_books | 16 | -0.12 | +0.00 | 94% |  |
| nba | totals | betmgm | us_books | 14 | -0.12 | +0.00 | 71% |  |
| nba | totals | gtbets | offshore | 12 | -0.10 | +0.00 | 83% |  |
| nba | totals | bovada | offshore | 17 | -0.08 | +0.00 | 94% |  |
| nba | totals | betonlineag | offshore | 11 | -0.07 | -0.14 | 73% |  |
| nba | totals | betus | offshore | 10 | -0.04 | -0.07 | 60% |  |
| nba | totals | draftkings | us_books | 13 | +0.00 | +0.00 | 46% |  |
| nba | totals | betanysports | offshore | 14 | +0.06 | +0.00 | 29% |  |
| nba | totals | williamhill_us | us_books | 15 | +0.06 | +0.00 | 20% |  |
| nba | totals | onexbet | international | 11 | +0.07 | +0.41 | 55% |  |
| nba | totals | marathonbet | international | 7 | +0.10 | +0.28 | 71% |  |
| nba | totals | circasports | international | 6 | +0.11 | +0.00 | 33% |  |
| nba | totals | mybookieag | offshore | 13 | +0.17 | +0.00 | 31% |  |
| nba | totals | betopenly | us_markets | 8 | +0.23 | +0.00 | 38% |  |
| nba | totals | everygame | offshore | 13 | +0.23 | +0.00 | 38% |  |
| nba | totals | nordicbet | international | 11 | +0.24 | +0.00 | 45% |  |
| nba | totals | betsson | international | 11 | +0.24 | +0.00 | 45% |  |
| nba | totals | sport888 | international | 9 | +0.25 | +0.00 | 44% |  |
| nba | totals | codere_it | international | 10 | +0.28 | +0.42 | 60% |  |
| nba | totals | pmu_fr | international | 7 | +0.33 | +0.37 | 71% |  |
| nba | totals | unibet_nl | international | 7 | +0.36 | +0.57 | 71% |  |
| nba | totals | betrivers | us_books | 7 | +0.36 | +0.57 | 71% |  |
| nba | totals | williamhill | international | 10 | +0.57 | +0.13 | 50% |  |
| nfl | h2h | leovegas_se | international | 2 | -1.33 | -1.33 | 100% |  |
| nfl | h2h | betrivers | us_books | 2 | -1.32 | -1.32 | 100% |  |
| nfl | h2h | unibet_nl | international | 2 | -1.25 | -1.25 | 100% |  |
| nfl | h2h | unibet_se | international | 2 | -1.25 | -1.25 | 100% |  |
| nfl | h2h | pmu_fr | international | 2 | -1.19 | -1.19 | 50% |  |
| nfl | h2h | betopenly | us_markets | 2 | -0.66 | -0.66 | 50% |  |
| nfl | h2h | fanduel | us_books | 2 | -0.37 | -0.37 | 50% |  |
| nfl | h2h | mybookieag | offshore | 2 | -0.35 | -0.35 | 50% |  |
| nfl | h2h | nordicbet | international | 2 | -0.34 | -0.34 | 50% |  |
| nfl | h2h | betsson | international | 2 | -0.34 | -0.34 | 50% |  |
| nfl | h2h | codere_it | international | 2 | -0.32 | -0.32 | 100% |  |
| nfl | h2h | williamhill_us | us_books | 2 | -0.27 | -0.27 | 50% |  |
| nfl | h2h | betclic_fr | international | 2 | -0.25 | -0.25 | 100% |  |
| nfl | h2h | matchbook | international | 2 | -0.22 | -0.22 | 100% |  |
| nfl | h2h | betfair_ex_eu | international | 2 | -0.21 | -0.21 | 50% |  |
| nfl | h2h | coolbet | international | 2 | -0.18 | -0.18 | 50% |  |
| nfl | h2h | novig | us_markets | 2 | -0.10 | -0.10 | 50% |  |
| nfl | h2h | draftkings | us_books | 2 | -0.09 | -0.09 | 50% |  |
| nfl | h2h | polymarket | us_markets | 2 | -0.06 | -0.06 | 50% |  |
| nfl | h2h | polymarket_us | us_markets | 2 | -0.04 | -0.04 | 50% |  |
| nfl | h2h | kalshi | us_markets | 2 | -0.02 | -0.02 | 50% |  |
| nfl | h2h | prophetx | us_markets | 2 | +0.06 | +0.06 | 50% |  |
| nfl | h2h | everygame | offshore | 2 | +0.07 | +0.07 | 50% |  |
| nfl | h2h | limitless | international | 2 | +0.07 | +0.07 | 50% |  |
| nfl | h2h | betmgm | us_books | 2 | +0.08 | +0.08 | 50% |  |
| nfl | h2h | betus | offshore | 2 | +0.08 | +0.08 | 50% |  |
| nfl | h2h | lowvig | offshore | 2 | +0.08 | +0.08 | 50% |  |
| nfl | h2h | betonlineag | offshore | 2 | +0.08 | +0.08 | 50% |  |
| nfl | h2h | gtbets | offshore | 2 | +0.08 | +0.08 | 50% |  |
| nfl | h2h | betanysports | offshore | 2 | +0.08 | +0.08 | 50% |  |
| nfl | h2h | marathonbet | international | 2 | +0.12 | +0.12 | 50% |  |
| nfl | h2h | williamhill | international | 2 | +0.21 | +0.21 | 50% |  |
| nfl | h2h | sport888 | international | 2 | +0.21 | +0.21 | 50% |  |
| nfl | h2h | fanatics | us_books | 2 | +0.36 | +0.36 | 100% |  |
| nfl | h2h | circasports | international | 2 | +0.61 | +0.61 | 100% |  |
| nfl | h2h | tipico_de | international | 2 | +0.69 | +0.69 | 100% |  |
| nfl | spreads | betopenly | us_markets | 1 | -0.35 | -0.35 | 100% |  |
| nfl | spreads | marathonbet | international | 1 | -0.14 | -0.14 | 100% |  |
| nfl | spreads | polymarket | us_markets | 1 | -0.11 | -0.11 | 100% |  |
| nfl | spreads | everygame | offshore | 2 | -0.03 | -0.03 | 50% |  |
| nfl | spreads | betonlineag | offshore | 1 | +0.11 | +0.11 | 100% |  |
| nfl | spreads | betmgm | us_books | 1 | +0.13 | +0.13 | 100% |  |
| nfl | spreads | draftkings | us_books | 1 | +0.26 | +0.26 | 100% |  |
| nfl | spreads | williamhill_us | us_books | 1 | +0.26 | +0.26 | 100% |  |
| nfl | spreads | nordicbet | international | 1 | +0.40 | +0.40 | 100% |  |
| nfl | spreads | gtbets | offshore | 1 | +0.40 | +0.40 | 100% |  |
| nfl | spreads | betsson | international | 1 | +0.40 | +0.40 | 100% |  |
| nfl | spreads | sport888 | international | 1 | +0.40 | +0.40 | 100% |  |
| nfl | spreads | fanatics | us_books | 1 | +0.40 | +0.40 | 100% |  |
| nfl | spreads | coolbet | international | 1 | +0.40 | +0.40 | 100% |  |
| nfl | spreads | circasports | international | 2 | +0.54 | +0.54 | 100% |  |
| nfl | spreads | betanysports | offshore | 2 | +0.54 | +0.54 | 100% |  |
| nfl | spreads | lowvig | offshore | 2 | +0.54 | +0.54 | 100% |  |
| nfl | spreads | pmu_fr | international | 1 | +0.60 | +0.60 | 100% |  |
| nfl | spreads | novig | us_markets | 1 | +0.65 | +0.65 | 100% |  |
| nfl | spreads | prophetx | us_markets | 1 | +0.65 | +0.65 | 100% |  |
| nfl | spreads | mybookieag | offshore | 1 | +0.67 | +0.67 | 100% |  |
| nfl | spreads | betus | offshore | 1 | +0.67 | +0.67 | 100% |  |
| nfl | spreads | onexbet | international | 1 | +0.68 | +0.68 | 100% |  |
| nfl | spreads | matchbook | international | 1 | +0.78 | +0.78 | 100% |  |
| nfl | spreads | unibet_nl | international | 1 | +0.83 | +0.83 | 100% |  |
| nfl | spreads | unibet_se | international | 1 | +0.83 | +0.83 | 100% |  |
| nfl | spreads | betrivers | us_books | 1 | +0.83 | +0.83 | 100% |  |
| nfl | spreads | leovegas_se | international | 1 | +0.83 | +0.83 | 100% |  |
| nfl | spreads | kalshi | us_markets | 1 | +0.91 | +0.91 | 100% |  |
| nfl | spreads | fanduel | us_books | 1 | +0.96 | +0.96 | 100% |  |
| nfl | spreads | tipico_de | international | 1 | +2.88 | +2.88 | 100% |  |
| nfl | totals | draftkings | us_books | 1 | -0.85 | -0.85 | 100% |  |
| nfl | totals | onexbet | international | 1 | -0.72 | -0.72 | 100% |  |
| nfl | totals | gtbets | offshore | 1 | -0.70 | -0.70 | 100% |  |
| nfl | totals | williamhill_us | us_books | 1 | -0.30 | -0.30 | 100% |  |
| nfl | totals | fanduel | us_books | 2 | -0.19 | -0.19 | 50% |  |
| nfl | totals | kalshi | us_markets | 1 | -0.11 | -0.11 | 100% |  |
| nfl | totals | prophetx | us_markets | 2 | +0.01 | +0.01 | 50% |  |
| nfl | totals | marathonbet | international | 1 | +0.12 | +0.12 | 100% |  |
| nfl | totals | novig | us_markets | 1 | +0.15 | +0.15 | 100% |  |
| nfl | totals | matchbook | international | 1 | +0.15 | +0.15 | 100% |  |
| nfl | totals | unibet_nl | international | 1 | +0.41 | +0.41 | 100% |  |
| nfl | totals | pmu_fr | international | 1 | +0.41 | +0.41 | 100% |  |
| nfl | totals | betrivers | us_books | 1 | +0.41 | +0.41 | 100% |  |
| nfl | totals | betus | offshore | 1 | +0.41 | +0.41 | 100% |  |
| nfl | totals | betonlineag | offshore | 1 | +0.41 | +0.41 | 100% |  |
| nfl | totals | lowvig | offshore | 1 | +0.41 | +0.41 | 100% |  |
| nfl | totals | fanatics | us_books | 1 | +0.41 | +0.41 | 100% |  |
| nfl | totals | betanysports | offshore | 1 | +0.41 | +0.41 | 100% |  |
| nfl | totals | everygame | offshore | 1 | +0.41 | +0.41 | 100% |  |
| nfl | totals | coolbet | international | 2 | +1.07 | +1.07 | 100% |  |
| nfl | totals | tipico_de | international | 2 | +1.12 | +1.12 | 50% |  |
| nfl | totals | polymarket | us_markets | 1 | +1.17 | +1.17 | 100% |  |
| nfl | totals | nordicbet | international | 2 | +1.27 | +1.27 | 100% |  |
| nfl | totals | betsson | international | 2 | +1.27 | +1.27 | 100% |  |
| nhl | h2h | polymarket | us_markets | 38 | -0.22 | -0.20 | 58% |  |
| nhl | h2h | novig | us_markets | 38 | -0.16 | -0.18 | 63% |  |
| nhl | h2h | prophetx | us_markets | 38 | -0.14 | -0.12 | 68% |  |
| nhl | h2h | kalshi | us_markets | 38 | -0.06 | -0.11 | 55% |  |
| nhl | h2h | matchbook | international | 35 | -0.06 | -0.00 | 51% |  |
| nhl | h2h | betus | offshore | 38 | -0.04 | +0.07 | 47% |  |
| nhl | h2h | circasports | international | 35 | -0.04 | +0.05 | 49% |  |
| nhl | h2h | mybookieag | offshore | 35 | -0.03 | -0.12 | 51% |  |
| nhl | h2h | polymarket_us | us_markets | 38 | -0.02 | -0.05 | 50% |  |
| nhl | h2h | betsson | international | 38 | +0.01 | -0.07 | 47% |  |
| nhl | h2h | nordicbet | international | 38 | +0.01 | -0.07 | 47% |  |
| nhl | h2h | fanatics | us_books | 38 | +0.01 | +0.08 | 53% |  |
| nhl | h2h | williamhill | international | 38 | +0.03 | -0.28 | 45% |  |
| nhl | h2h | bovada | offshore | 38 | +0.05 | +0.09 | 61% |  |
| nhl | h2h | betanysports | offshore | 24 | +0.05 | +0.05 | 54% |  |
| nhl | h2h | sport888 | international | 38 | +0.08 | -0.17 | 45% |  |
| nhl | h2h | betmgm | us_books | 38 | +0.12 | +0.10 | 58% |  |
| nhl | h2h | lowvig | offshore | 38 | +0.14 | +0.21 | 63% |  |
| nhl | h2h | betonlineag | offshore | 38 | +0.14 | +0.21 | 63% |  |
| nhl | h2h | gtbets | offshore | 38 | +0.14 | +0.10 | 58% |  |
| nhl | h2h | fanduel | us_books | 38 | +0.15 | -0.09 | 47% |  |
| nhl | h2h | betopenly | us_markets | 15 | +0.17 | -0.01 | 47% |  |
| nhl | h2h | everygame | offshore | 24 | +0.24 | +0.24 | 62% |  |
| nhl | h2h | draftkings | us_books | 38 | +0.25 | +0.18 | 66% |  |
| nhl | h2h | williamhill_us | us_books | 38 | +0.35 | +0.28 | 61% |  |
| nhl | h2h | betrivers | us_books | 38 | +0.55 | +0.55 | 66% |  |
| nhl | spreads | polymarket | us_markets | 27 | -0.12 | -0.14 | 63% |  |
| nhl | spreads | matchbook | international | 42 | -0.09 | -0.15 | 62% |  |
| nhl | spreads | novig | us_markets | 29 | -0.07 | +0.09 | 41% |  |
| nhl | spreads | betus | offshore | 45 | +0.00 | +0.14 | 53% |  |
| nhl | spreads | marathonbet | international | 2 | +0.00 | +0.00 | 50% |  |
| nhl | spreads | coolbet | international | 45 | +0.03 | +0.13 | 62% |  |
| nhl | spreads | prophetx | us_markets | 45 | +0.04 | +0.06 | 51% |  |
| nhl | spreads | bovada | offshore | 45 | +0.04 | +0.06 | 56% |  |
| nhl | spreads | betrivers | us_books | 45 | +0.06 | +0.20 | 56% |  |
| nhl | spreads | unibet_se | international | 45 | +0.06 | +0.20 | 56% |  |
| nhl | spreads | unibet_nl | international | 45 | +0.06 | +0.20 | 56% |  |
| nhl | spreads | kalshi | us_markets | 45 | +0.08 | +0.13 | 58% |  |
| nhl | spreads | betopenly | us_markets | 17 | +0.09 | -0.01 | 47% |  |
| nhl | spreads | everygame | offshore | 31 | +0.10 | +0.10 | 61% |  |
| nhl | spreads | fanduel | us_books | 45 | +0.11 | +0.02 | 51% |  |
| nhl | spreads | lowvig | offshore | 45 | +0.11 | +0.18 | 62% |  |
| nhl | spreads | betonlineag | offshore | 45 | +0.11 | +0.18 | 62% |  |
| nhl | spreads | circasports | international | 42 | +0.12 | +0.23 | 55% |  |
| nhl | spreads | betanysports | offshore | 31 | +0.14 | +0.19 | 65% |  |
| nhl | spreads | gtbets | offshore | 45 | +0.15 | +0.00 | 49% |  |
| nhl | spreads | leovegas_se | international | 45 | +0.20 | +0.32 | 56% |  |
| nhl | spreads | draftkings | us_books | 45 | +0.20 | +0.19 | 58% |  |
| nhl | spreads | fanatics | us_books | 45 | +0.20 | +0.18 | 73% |  |
| nhl | spreads | sport888 | international | 45 | +0.20 | +0.37 | 60% |  |
| nhl | spreads | williamhill | international | 45 | +0.20 | +0.37 | 62% |  |
| nhl | spreads | onexbet | international | 11 | +0.36 | +0.50 | 64% |  |
| nhl | spreads | williamhill_us | us_books | 45 | +0.36 | +0.30 | 64% |  |
| nhl | spreads | mybookieag | offshore | 42 | +0.43 | +0.67 | 69% |  |
| nhl | spreads | nordicbet | international | 44 | +0.64 | +0.75 | 61% |  |
| nhl | spreads | betsson | international | 45 | +0.70 | +0.93 | 62% |  |
| nhl | spreads | betmgm | us_books | 45 | +0.75 | +1.17 | 71% |  |
| nhl | totals | onexbet | international | 21 | -5.95 | -6.83 | 95% | APART |
| nhl | totals | unibet_nl | international | 19 | -5.46 | -6.48 | 89% | APART |
| nhl | totals | marathonbet | international | 20 | -5.35 | -6.17 | 100% | APART |
| nhl | totals | coolbet | international | 15 | -5.17 | -6.52 | 87% | APART |
| nhl | totals | tipico_de | international | 20 | -4.99 | -5.63 | 85% | APART |
| nhl | totals | fanduel | us_books | 22 | -0.38 | -0.61 | 77% |  |
| nhl | totals | sport888 | international | 22 | -0.23 | -0.09 | 64% |  |
| nhl | totals | williamhill | international | 22 | -0.23 | -0.09 | 64% |  |
| nhl | totals | fanatics | us_books | 22 | -0.23 | -0.08 | 64% |  |
| nhl | totals | circasports | international | 28 | -0.18 | -0.21 | 64% |  |
| nhl | totals | lowvig | offshore | 29 | -0.15 | -0.02 | 59% |  |
| nhl | totals | betonlineag | offshore | 29 | -0.15 | -0.02 | 59% |  |
| nhl | totals | bovada | offshore | 35 | -0.14 | -0.10 | 69% |  |
| nhl | totals | betus | offshore | 29 | -0.09 | +0.00 | 55% |  |
| nhl | totals | mybookieag | offshore | 31 | -0.07 | -0.13 | 61% |  |
| nhl | totals | kalshi | us_markets | 22 | -0.06 | +0.04 | 50% |  |
| nhl | totals | novig | us_markets | 20 | -0.05 | +0.00 | 55% |  |
| nhl | totals | polymarket | us_markets | 21 | -0.04 | +0.03 | 48% |  |
| nhl | totals | draftkings | us_books | 22 | +0.00 | +0.00 | 45% |  |
| nhl | totals | gtbets | offshore | 28 | +0.01 | +0.00 | 46% |  |
| nhl | totals | williamhill_us | us_books | 34 | +0.04 | +0.16 | 53% |  |
| nhl | totals | betanysports | offshore | 22 | +0.05 | -0.02 | 50% |  |
| nhl | totals | betmgm | us_books | 32 | +0.05 | +0.08 | 53% |  |
| nhl | totals | betopenly | us_markets | 14 | +0.06 | -0.08 | 36% |  |
| nhl | totals | everygame | offshore | 19 | +0.08 | +0.00 | 47% |  |
| nhl | totals | betrivers | us_books | 22 | +0.15 | -0.00 | 50% |  |
| nhl | totals | prophetx | us_markets | 32 | +0.16 | +0.14 | 66% |  |
| nhl | totals | matchbook | international | 19 | +0.19 | +0.21 | 68% |  |

## Best-side edge against Pinnacle's no-vig price, per book per game, by venue group

| sport | market | group | prices | median | 90th pct | 99th pct | max | share above 3% | share above 5% |
|---|---|---|---|---|---|---|---|---|---|
| nba | h2h | international | 469 | -3.2% | +0.5% | +119.5% | +156.6% | 7.5% | 6.8% |
| nba | h2h | offshore | 181 | -2.3% | -0.5% | +85.7% | +119.5% | 3.3% | 2.8% |
| nba | h2h | us_books | 155 | -2.5% | +2.1% | +119.5% | +122.9% | 9.7% | 8.4% |
| nba | h2h | us_markets | 143 | +0.1% | +4.2% | +160.0% | +170.1% | 12.6% | 9.8% |
| nba | spreads | international | 120 | -4.0% | -1.7% | -0.1% | +0.4% | 0.0% | 0.0% |
| nba | spreads | offshore | 118 | -3.2% | -1.2% | +0.4% | +0.4% | 0.0% | 0.0% |
| nba | spreads | us_books | 83 | -3.3% | -2.2% | -1.2% | -1.2% | 0.0% | 0.0% |
| nba | spreads | us_markets | 59 | +0.0% | +2.4% | +4.5% | +4.5% | 5.1% | 0.0% |
| nba | totals | international | 96 | -4.8% | -1.4% | -0.1% | -0.1% | 0.0% | 0.0% |
| nba | totals | offshore | 101 | -3.7% | -1.2% | -0.9% | +0.3% | 0.0% | 0.0% |
| nba | totals | us_books | 76 | -4.0% | -2.5% | +1.7% | +1.7% | 0.0% | 0.0% |
| nba | totals | us_markets | 46 | +0.0% | +2.2% | +4.0% | +4.0% | 8.7% | 0.0% |
| nfl | h2h | international | 34 | -3.5% | +0.3% | +1.3% | +1.3% | 0.0% | 0.0% |
| nfl | h2h | offshore | 14 | -3.3% | -3.0% | -2.6% | -2.6% | 0.0% | 0.0% |
| nfl | h2h | us_books | 12 | -3.1% | -0.6% | -0.6% | -0.6% | 0.0% | 0.0% |
| nfl | h2h | us_markets | 12 | -0.3% | +0.3% | +4.1% | +4.1% | 8.3% | 0.0% |
| nfl | spreads | international | 14 | -3.2% | -0.7% | +0.8% | +0.8% | 0.0% | 0.0% |
| nfl | spreads | offshore | 10 | -3.2% | -0.7% | -0.7% | -0.7% | 0.0% | 0.0% |
| nfl | spreads | us_books | 6 | -3.7% | -2.7% | -2.7% | -2.7% | 0.0% | 0.0% |
| nfl | spreads | us_markets | 5 | +0.8% | +0.8% | +0.8% | +0.8% | 0.0% | 0.0% |
| nfl | totals | international | 13 | -3.7% | -0.2% | +0.1% | +0.1% | 0.0% | 0.0% |
| nfl | totals | offshore | 6 | -3.7% | -2.7% | -2.7% | -2.7% | 0.0% | 0.0% |
| nfl | totals | us_books | 6 | -3.6% | -2.8% | -2.8% | -2.8% | 0.0% | 0.0% |
| nfl | totals | us_markets | 5 | -0.8% | +1.2% | +1.2% | +1.2% | 0.0% | 0.0% |
| nhl | h2h | international | 222 | -3.0% | -0.3% | +1.6% | +2.3% | 0.0% | 0.0% |
| nhl | h2h | offshore | 273 | -2.7% | -1.1% | +0.7% | +1.0% | 0.0% | 0.0% |
| nhl | h2h | us_books | 228 | -2.8% | -1.3% | +0.6% | +1.6% | 0.0% | 0.0% |
| nhl | h2h | us_markets | 205 | -0.2% | +1.3% | +2.5% | +3.0% | 0.5% | 0.0% |
| nhl | spreads | international | 456 | -2.5% | -0.5% | +1.1% | +2.2% | 0.0% | 0.0% |
| nhl | spreads | offshore | 329 | -2.1% | -0.7% | +0.2% | +0.4% | 0.0% | 0.0% |
| nhl | spreads | us_books | 270 | -2.4% | -0.5% | +1.6% | +2.2% | 0.0% | 0.0% |
| nhl | spreads | us_markets | 163 | +0.0% | +1.4% | +3.3% | +4.1% | 1.8% | 0.0% |
| nhl | totals | international | 186 | -1.4% | +11.0% | +13.8% | +14.3% | 36.6% | 34.4% |
| nhl | totals | offshore | 222 | -3.5% | -1.7% | +0.6% | +1.2% | 0.0% | 0.0% |
| nhl | totals | us_books | 154 | -3.8% | -2.5% | -0.4% | -0.3% | 0.0% | 0.0% |
| nhl | totals | us_markets | 109 | -0.6% | +1.6% | +2.7% | +3.3% | 0.9% | 0.0% |

## Tripwire: game-sides where three or more books of one group all sit above the gap

| sport | market | group | game-sides with 3+ books | fires at 2% | at 3% | at 4% | at 5% | at 6% |
|---|---|---|---|---|---|---|---|---|
| nba | h2h | international | 52 | 4 | 3 | 3 | 2 | 2 |
| nba | h2h | offshore | 50 | 1 | 1 | 1 | 1 | 1 |
| nba | h2h | us_books | 52 | 3 | 3 | 2 | 2 | 2 |
| nba | h2h | us_markets | 52 | 3 | 3 | 3 | 3 | 3 |
| nba | spreads | international | 28 | 0 | 0 | 0 | 0 | 0 |
| nba | spreads | offshore | 36 | 0 | 0 | 0 | 0 | 0 |
| nba | spreads | us_books | 26 | 0 | 0 | 0 | 0 | 0 |
| nba | spreads | us_markets | 26 | 1 | 0 | 0 | 0 | 0 |
| nba | totals | international | 30 | 0 | 0 | 0 | 0 | 0 |
| nba | totals | offshore | 30 | 0 | 0 | 0 | 0 | 0 |
| nba | totals | us_books | 26 | 0 | 0 | 0 | 0 | 0 |
| nba | totals | us_markets | 18 | 0 | 0 | 0 | 0 | 0 |
| nfl | h2h | international | 4 | 0 | 0 | 0 | 0 | 0 |
| nfl | h2h | offshore | 4 | 0 | 0 | 0 | 0 | 0 |
| nfl | h2h | us_books | 4 | 0 | 0 | 0 | 0 | 0 |
| nfl | h2h | us_markets | 4 | 0 | 0 | 0 | 0 | 0 |
| nfl | spreads | international | 2 | 0 | 0 | 0 | 0 | 0 |
| nfl | spreads | offshore | 4 | 0 | 0 | 0 | 0 | 0 |
| nfl | spreads | us_books | 2 | 0 | 0 | 0 | 0 | 0 |
| nfl | spreads | us_markets | 2 | 0 | 0 | 0 | 0 | 0 |
| nfl | totals | international | 4 | 0 | 0 | 0 | 0 | 0 |
| nfl | totals | offshore | 2 | 0 | 0 | 0 | 0 | 0 |
| nfl | totals | us_books | 2 | 0 | 0 | 0 | 0 | 0 |
| nfl | totals | us_markets | 2 | 0 | 0 | 0 | 0 | 0 |
| nhl | h2h | international | 76 | 0 | 0 | 0 | 0 | 0 |
| nhl | h2h | offshore | 76 | 0 | 0 | 0 | 0 | 0 |
| nhl | h2h | us_books | 76 | 0 | 0 | 0 | 0 | 0 |
| nhl | h2h | us_markets | 76 | 1 | 0 | 0 | 0 | 0 |
| nhl | spreads | international | 90 | 0 | 0 | 0 | 0 | 0 |
| nhl | spreads | offshore | 90 | 0 | 0 | 0 | 0 | 0 |
| nhl | spreads | us_books | 90 | 0 | 0 | 0 | 0 | 0 |
| nhl | spreads | us_markets | 76 | 1 | 0 | 0 | 0 | 0 |
| nhl | totals | international | 44 | 15 | 14 | 14 | 14 | 14 |
| nhl | totals | offshore | 62 | 0 | 0 | 0 | 0 | 0 |
| nhl | totals | us_books | 44 | 0 | 0 | 0 | 0 | 0 |
| nhl | totals | us_markets | 44 | 1 | 0 | 0 | 0 | 0 |
