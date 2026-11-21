# The signal catalog

Every signal Iridium can fire, what triggers it, what it means, and how it is scored. All signals name a **side** of a **market** (moneyline / spread / total) at a **signed line**, carry a 0 to 100 score and a tier (EXCEPTIONAL ≥ 85, ELITE ≥ 80, STRONG ≥ 65, NOTABLE ≥ 50, WEAK), and are logged to the signal ledger for grading in their own environment.

Two rules apply to all of them:

1. A signal is **evidence**, never a bet. Eligibility (positive net EV at a fresh, usable price) is decided separately by the board; see HOW_IT_WORKS.md, step 6.
2. Scores are **descriptive**. A movement score of 86 is a larger, faster, cleaner move than 84. It is not an 86% chance of winning, and the hit-rate tracker is there precisely so that claim is measured rather than assumed.

## Family: Pinnacle (weight 0.40 in confluence)

One composite signal per side per market, the **movement score**, with the flags below recorded inside it. The ledger tracks reliability **per flag**, per sport, from qualified closes only.

| Flag | Fires when | What it means (and what it does not) |
|---|---|---|
| `line_move` | Pinnacle's reference probability / line moved at least one "big move" unit toward the side since first seen | the reference book repriced this side |
| `steam` (shown as **Fast Move**) | a full big-move unit inside any 90-minute window | a burst of repricing; often, not always, informed money |
| `reference_divergence` | Pinnacle moved toward the side while the soft-book consensus did not follow | the sharp and soft books disagree. Iridium sees prices, not bettors; whether this was "sharp money" or "the public" is not observable, so it is not claimed |
| `consensus_divergence` (shown as **Consensus Lean**) | Pinnacle's reference chance sits ≥ 2 points above the soft-book average, right now | Pinnacle leans this side more than the market, even without a move |
| `soft_book_lag` | the best soft-book price implies ≥ 2 points less than Pinnacle's fair | a price you can still get below the reference; where value, if any, lives |
| `key_number_cross` | the spread or total crossed a key number toward the side (NFL 3/7/10, NCAAF 3/7/10/14/17/21, MLB 1.5 run line and 7 to 9 totals, NHL 1.5 and 5.5 to 6.5, soccer 0.5/1.5/2.5) | a half-point through a key number is worth several ordinary half-points |
| `late_move` | a real move (≥ 0.5 units) with ≤ 12 hours to the start | late repricing; also check the news |
| `cross_market_confirm` | the other market (spread and moneyline) moved ≥ 0.4 units the same way | two markets agreeing is harder to produce by noise |

Big-move units per sport: MLB 2.5 points (moneyline) / 0.5 (run line, totals); NFL 3 points / 1.0 / 1.0; NCAAF 3 / 1.5 / 1.5; NBA 3 / 1.5 / 2.0; WNBA 3 / 1.5 / 2.0; NCAAMB 3 / 1.5 / 2.0; NHL 3 / 0.5 / 0.5; soccer 3 / 0.25 / 0.25.

Components and maxima: magnitude 25, velocity 15, consistency 10, consensus lean 15, value available 15, key number 10, timing 10, cross market 10, reference divergence 8. They overlap (one move can score on magnitude, velocity, value available and reference divergence at once), so the raw sum, capped at 100, is an index, not a probability. The reliability multiplier (0.7 to 1.3) is applied last.

Every Pinnacle signal carries its **story**: the price path in American odds (`-128 → -163 → -178 → -186`), the number of reversals, whether the big move **held** or gave some back (judged only once there is an observation after it), the late move, the quote's age on Pinnacle's own clock and its status (fresh / stale / expired), the observation interval, the number of distinct updates and the widest gap between them, a chart-quality grade (Excellent / Very good / Good / Mixed / Modest / Flat), and a verdict in plain words. The narrative never says why the market moved, because prices do not say.

## Family: Market (0.10)

| Signal | Fires when | Score |
|---|---|---|
| `value_gap` | the best usable price implies ≥ 1.5 points less than the reference | 40 + 60 × edge / 5 points |
| `better_number` | a book offers a more favourable line at a similar price (+3.5 vs +3) | 45 (55 if through a key number) |
| `arbitrage` | best prices across venues return ≥ 0.3% whichever side wins; side "*" (an opportunity, not evidence for a side) | 60+ |
| `wide_market` | books disagree by ≥ 6 points on a side; informational, side "*" | 20 |

## Family: Model (0.15), experimental

| Signal | Fires when |
|---|---|
| `model_edge` | the sport's baseline model differs from the reference by ≥ 3 points on a side (moneyline, spread cover, or over/under), using that side's own leg of the win/loss/push triple; the score is scaled by input completeness; below 50% completeness no signal is emitted and the row is `watch_data` |

Models: MLB runs expectancy (offence, opposing starter FIP or a labelled K/BB proxy, bullpen, park) to Pythagenpat; NFL/NCAAF regressed point differential to a normal margin (SD 13.5 / 16.5); NBA/WNBA/NCAAMB net rating × pace plus home court and rest to a normal margin (SD 12 / 10.5 / 11); NHL expected goals with goalie save % to a Poisson grid; soccer attack/defence strengths to Dixon-Coles Poisson to 1X2 and totals; tennis serve strength = hold rate + break rate. The model is shown next to the reference for research. It is not used for stakes, and every card that shows it says so, until a chronological validation report supports it (that report needs real observations; it cannot be produced from demo data).

## Family: Trend (0.15), fresh data only (freshness ≥ 0.30)

| Signal | Fires when |
|---|---|
| `stat_edge` | the weighted aggregate of the sport's driver stats (home vs away, decay-weighted means, effect size in SD) leans ≥ 0.35 SD to a side |
| `totals_lean` | both teams' recent scoring / conceding sit ≥ 0.6 SD above or below their season norms |
| `regression_fade` | a luck-driven stat (BABIP, strand rate, 3P%, PDO, shooting %, one-run record) is ≥ 1.5 SD extreme over the last five: fade the lucky team |

Driver stats by sport: MLB runs per game, runs allowed, OPS, bullpen ERA, run differential · NFL/NCAAF point differential, yards per play, yards per play allowed, turnover margin · NBA/WNBA/NCAAMB net rating, ORtg, DRtg, eFG%, pace · NHL goal differential, GF/GA per game, save %, shots · soccer goals for/against, form (points per game last 5), shots on target.

## Family: Matchup (0.12)

| Signal | Fires when |
|---|---|
| `h2h_edge` | decay-weighted head-to-head win rate ≥ 62% (or ≤ 38%), effective sample ≥ 3, not STALE |
| `pitcher_form` / `pitcher_cold` | the starter's ERA over his last five starts is ≥ 0.75 better (or ≥ 1.0 worse) than his season ERA; the team wins ≥ 55% of his starts for HOT; also leans the total |
| `pitcher_vs_opp` | the starter's decay-weighted ERA against this opponent ≤ 3.00 with the team winning ≥ 60% of those starts (or ≥ 5.50: fade), usable sample only |

## Family: Situational (0.08)

`rest_edge` (≥ 2 days more rest, basketball / hockey) · `back_to_back` · `schedule_fatigue` (3 in 4 nights) · `travel` (≥ 2 time zones) · `short_week` / `off_bye` (football) · `backup_qb` · `bullpen_fatigue` (≥ 12 bullpen innings in 3 days, MLB; also an over lean) · `congestion` (soccer, ≥ 4 matches in 14 days) · `key_absence`.

## Confluence

For a side: the weighted average of each family's best score (minus half the best opposing score in that family) over the families that spoke, × coverage^0.35, + 5 per extra agreeing family (max 15), capped at 60 without a Pinnacle signal ≥ 35. See HOW_IT_WORKS.md, step 10.

## The hit-rate tracker

The Markets screen answers "how often does an 86+ hit?" from the ledger: every rated selection is graded by the final score when it arrives (WIN = that side won / covered / went over; pushes are pushes), cumulatively by rating (86+, 85+, 84+, 80+, 75+, 70+) and as **disjoint bands** (86+, 84 to 85, 80 to 83, 70 to 79, under 70). Cumulative rows overlap on purpose and say so; the disjoint view counts each selection once. Pending games are listed but not counted, every rate carries a 95% range, small samples are labelled, and the beat-the-close rate only counts qualified closes. Each selection is graded **as it first fired, at its own line**: a -1.5 that won and a -2.5 that lost are two records, never one "best score" row. The journal answers the same question for the bets you actually placed.

## The odds-movement chart

Drawn the way an odds chart is read: Pinnacle's price for the side over time, with straight segments between the observations (an observation is a point; nothing is smoothed), a gradient under the line, the other side as a dotted line, and the exact value and time at the pointer or the keyboard cursor. Three views: **Offered Odds** (American, up = shorter), **Reference %** (devigged probability, dotted = soft-book consensus) and **Line** (the handicap or total, which steps only when it changes). The observation count and interval are printed under the chart so a two-point chart is never mistaken for a trend.
