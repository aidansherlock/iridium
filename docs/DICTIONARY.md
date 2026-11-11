# Metric and signal dictionary

Every number or label on screen, what it means, its units, and where it comes from. "Step" refers to [HOW_IT_WORKS.md](HOW_IT_WORKS.md). Probabilities are stored in [0, 1] and displayed as percentages; differences between probabilities are shown in **points** (percentage points); prices are shown in American odds unless a venue quotes in dollars per contract.

## Prices and probabilities

| Term | Where | Definition |
|---|---|---|
| Price | everywhere | The odds a venue offers for one exact selection. American (`-150`, `+135`) for sportsbooks; dollars per $1 contract (`$0.58`) for Kalshi and Polymarket. |
| Implied chance | detail panel | `1 / decimal odds`, before the vig is removed. Step 1. |
| No-Vig Probability (shown as "No-Vig" in tight columns; the "reference" in the code) | Opportunities, detail panel, Research, Markets | Pinnacle's two (or three) prices with the bookmaker margin (the vig) removed by the chosen devig method. The chance of winning the market implies, and the number every other number is measured against. Step 2. |
| Fair source | detail panel, Overview | Which book(s) the reference came from: `pinnacle`, a sharp-book fallback, or the consensus. |
| Model estimate | detail panel, Overview | The sport's experimental baseline model's probability for this side. Shown for research; not used for stakes. Step 9. |
| Gap (pp) | Overview | Model minus no-vig probability, in probability points (`+2.10 pp`). |
| Win / loss / push | detail panel, settlement | The three outcome probabilities of a selection; they sum to one. Pushes only exist on whole-number lines. Step 3. |
| Edge (pp) | Opportunities, detail panel | No-vig probability minus the implied chance of the quoted price, in probability points. A difference between two chances, never a percentage return. |
| Net EV (+EV) | Opportunities, detail panel | Expected profit per $1 risked at the quoted price, after fees, shown as a percentage of the money risked. "+EV" means it is positive; at or below 0 there is no stake. Step 4. |
| Minimum price | detail panel | The no-vig probability as odds. Any price longer than it is +EV. |
| Break-even | Lens (price ruler, ladder) | The all-in cost per $1 of payout at which net EV is zero. At a sportsbook it equals the no-vig price; at a venue with fees it is lower by the fee, and the ladder also shows the break-even ask before the fee. |
| Cost per $1 of payout | Lens (price ruler) | The implied chance of a price (1 / decimal odds, fees included): the one scale the quote, the no-vig price and the break-even share. Lower is a better price. |
| Venue ladder | Lens | Every quote for the same exact contract, re-priced through the board's pricing engine; quotes for a different line or settlement rule are listed apart. |
| Value left | Markets | The best soft-book edge still available on the side, in probability points (pp), with the book and price; "none" when the move has already been priced in. |
| Divergence | Markets | Pinnacle's no-vig probability minus the soft-book average, in probability points (positive = Pinnacle likes the side more than the market). |

## Stakes and eligibility

| Term | Where | Definition |
|---|---|---|
| Stake | Opportunities, detail panel | Quarter-Kelly of your bankroll, capped at `MAX_STAKE_PCT`; zero whenever net EV is not positive. Step 5. |
| Units | Opportunities, detail panel, Journal | Stake divided by your unit size **at the time** (`1.5 Units`); journal rows keep the unit size they were placed with. The Journal's Streak tile shows the bankroll and unit size in force. |
| Kelly | detail panel | The uncapped fraction of bankroll the Kelly formula gives, before the quarter factor and the cap. |
| Eligibility | Opportunities, detail panel | `eligible`, `watch_price`, `watch_data`, `expired`, `research_only`. Step 6. |
| Reason codes | detail panel, API | Machine-readable reasons behind an eligibility state (`nonpositive_net_ev`, `no_price_at_my_books`, `quote_stale`, `quote_expired`, `quote_clock_unknown`, `quote_unverified`, `reference_stale`, `reference_expired`, `reference_clock_unknown`, `insufficient_depth`, `fee_unknown`, `contract_mismatch`, `below_minimum`, `event_started`, `missing_inputs`, `unvalidated_model`, `synthetic_data`, `exposure_limit`, `line_changed`, `market_suspended`), each with one sentence for people. |
| Verification | price cells, detail panel | How a price was obtained: `feed` (the bookmaker's price with its own clock), `book_read` (a venue order book read live: an executable ask with a size), `indicative` (a displayed venue price, never staked), `cached` (re-read from a cache, keeps the cache's clocks). |
| Available / size | Opportunities | For an order-book venue, the shares on offer and how many of the intended order they cover; a sportsbook publishes no limit ("limit not published"). |
| Approved stake | Opportunities, detail panel | The stake after the portfolio step: the unconstrained quarter-Kelly amount fitted under your total, per-game, per-team and per-venue limits. The binding cap is named. |
| Contract | detail panel | The exact proposition: game, market, side, signed line, period, tie rule, overtime treatment; for a venue share, its contract id and declared tie rule. |
| Paper order | Performance | One simulated position per selection, opened the first time it is eligible at the quoted price and approved stake (entry policy `first_eligible/1`). Repeated scans add observations, never orders. |
| Observation | Performance | One decision snapshot per priced selection per scan: evidence of what was seen, not a bet. |
| Run id | Performance, API | The namespace of a replay or simulation. Live scans use `live`, demo scans `demo`; every replay gets its own id and can never change or be counted with the live record. |
| Date basis | Journal | Whether a cohort is cut by placement date or settlement date. Every panel on the page uses the same basis. |
| Wager CLV | Performance, Execution | The closing reference for the exact contract minus the implied probability of the price you took. Kept apart from the signal ledger's movement grading. |
| Grade (A / B / C) | Opportunities | How strong the evidence is. A: confluence ≥ 65 and EV ≥ +1%. B: confluence ≥ 55 or movement score ≥ 65, and EV > 0. C: watch. A grade never makes a row eligible on its own. Step 11. |
| Decision policy | Opportunities footer | The version of the rules that built the list (`decision-policy/2`). Every frozen decision records it. |
| Prices as of | Opportunities | The capture time of the scan the list was built from. |

## Iridium Lens and the record

| Term | Where | Definition |
|---|---|---|
| Supports / Challenges / Still unknown | Lens | Evidence for the selection's side, evidence on the other side (and a price at or below the no-vig price), and what the inputs do not contain. Overlapping windows (L5 / L10 / L20; price movement and book prices) are grouped and count once. |
| Period, Sample | Lens (evidence rows) | The time span a piece of evidence covers and the sample size it reports (effective n, observations); "not reported" when the signal carries none. |
| Recorded eligibility | timeline readout | The eligibility of the latest decision saved at or before the selected observation. A later decision is never shown at an earlier time. |
| Historical | timeline | The chart readout is at a past observation; Return to Latest clears it. Only stored values are shown. |
| Record Bet | detail panel, Markets, Research, Journal | Writes down a bet you placed or are about to place, at the stake and price you actually got. Iridium never places bets. |
| Since your last scan | Opportunities | Differences between the previous and the new board: prices changed, eligibility changed, quotes gone stale, research newly available, new and departed selections. |
| Closing-line comparison | Journal context | The closing no-vig probability for the exact contract minus the chance implied by the price you took (wager CLV, in pp), or the reason it is unavailable (no qualified close, line changed, prop). |

## Quotes and time

| Term | Where | Definition |
|---|---|---|
| Book updated | detail panel | The venue's own timestamp on the price (source time). |
| Captured | detail panel | When Iridium fetched it. |
| Quote status | everywhere a price appears | `fresh` (inside the limit for this feed and time to start; base 30 min, halved for prediction markets and in the last two hours, doubled a day out), `stale` (past it; no stake), `expired` (past the hard limit, base 90 min; no stake), `unverified` (indicative or cached; no stake), `suspended`, `unknown` (no clock; no stake). |
| Observations | Markets, Research header | How many distinct price captures exist for the game; a chart with two observations is two points, not a trend. |
| Observation interval | Markets evidence | Minutes between the first and last observation, the number of distinct updates and the widest gap between them. |

## Movement and signals

| Term | Where | Definition |
|---|---|---|
| Movement score | Markets, detail panel | 0 to 100 descriptive index of a Pinnacle move (magnitude, velocity, consistency, consensus lean, value available, key number, timing, cross market, reference divergence), times the reliability multiplier. Not a probability. Step 7. |
| Tier (Exceptional / Elite / Strong / Notable / Weak) | Markets | Movement score bands: 85+, 80+, 65+, 50+, below. |
| Flags | Markets | Line Move, Fast Move, Reference Divergence, Consensus Lean, Soft Book Lag, Key Number, Late Move, Cross Market. See SIGNALS.md. |
| Path | Markets evidence | Pinnacle's price for the side at each observation, in American odds, oldest first. |
| Held | Markets evidence | Whether the big move was still in place at the latest observation ("gave back" if it retraced; "too soon" if nothing has been observed since). |
| Reversals | Markets evidence | How many times the direction of movement flipped. |
| Chart quality | Markets | Excellent / Very good / Good / Mixed / Modest / Flat: how clean and one-directional the move was. |
| Reliability | Markets evidence | The multiplier (0.7 to 1.3) learned from this sport's qualified closes for the flags that fired. Step 12. |
| Confluence | detail panel | The weighted combination of the six signal families for a side, 0 to 100. Step 10. |
| Evidence for / against | detail panel | Every signal on this side, and every signal ≥ 45 on the other side of the same market. |
| Freshness | detail panel, Research | The average recency weight of a sample (FRESH ≥ 0.60, MIXED, STALE < 0.30). Step 8. |
| Effective sample | Research | The sum of recency weights ("18 games, effective 6.5"). |

## Performance and the ledger

| Term | Where | Definition |
|---|---|---|
| Environment | Performance, Journal, Markets | `live`, `demo`, `replay`, `paper`. Records are only ever compared within one environment. |
| Signals scope | Performance | Every rated signal's own record (beat the close, results), graded by the settlement job. |
| Recommendations scope | Performance | The paper record of frozen decisions from the board, by eligibility and grade. |
| Journal scope | Performance, Journal | Your actual bets. |
| Beat The Close Rate | Markets, Performance | The share of signals whose side closed at a better no-vig probability than when the signal fired, counting **qualified closes only**. |
| Qualified close | Performance | A Pinnacle reference seen within `CLOSE_WINDOW_MIN` (180 min) before the start. Otherwise `unqualified` with a reason, or `unavailable`. |
| Avg. Signal CLV (pp) | Performance, Signals | Mean movement of the no-vig reference toward the signal's side between firing and the close, in probability points (`+0.29 pp`), over qualified closes. It measures the reference's movement, not a price anyone took. |
| Avg. Wager CLV (pp) | Performance, Execution | For your own bets: the closing no-vig probability of the exact contract minus the probability implied by the price you took, in probability points. Positive = you beat the close. |
| Hit rate | Markets, Journal | Wins divided by decided (wins + losses); pushes are not decided. Always shown with a 95% Wilson range. |
| Small Sample | everywhere a rate appears | The range is too wide to read the rate as a fact. |
| Cumulative rows / disjoint bands | Markets, Journal | `85+` contains every `86+` selection; bands (`84 to 85`) count each selection once. |
| Pending | Markets | Rated selections whose game has not settled; listed, not counted. |
| Last settlement | Journal, Performance | When the settlement job last ran and what it graded. Viewing a page never settles anything. |

## Research (stat tracker)

| Term | Where | Definition |
|---|---|---|
| Record windows | Stats | H2H, L5, L10, L20, L50, this season, last season, home, away: straight up, against the spread (ATS) and over/under (O/U). One filter pipeline chooses the games; the record, hit rate, bars, sample table and CSV all use that list. |
| Showing N of M | Stats | N bars drawn of the M games in the selected window (pagination), with the number excluded for a missing measurement. |
| Line | Stats, players | The number the bars are tested against; the market line when a quote exists, otherwise the median put on a half. |
| Over rate | players | Games over the line divided by decided games in the window, as "k of n" with a range. |
| Average / median / streak | players | Of the selected window; the streak counts consecutive overs (positive) or unders (negative). |
| Home / away over | players | Over rate split by venue within the window. |
| Price at line | players | `quoted` (the market line), `quoted_alt` (an alternate line the books offer), `no_quote_at_line` (no book quotes this line; no price is shown), `no_market`. |
| Rest pattern | pitcher card | Typical days between starts and the next expected start. |
| ERA / FIP | pitcher card | Earned runs per nine innings; FIP = `(13 HR + 3 (BB + HBP) minus 2 K) / IP + 3.15` when hits by pitch and home runs are known, otherwise a labelled K/BB proxy. |
| Coverage | Overview | Which inputs were present for this game: profile sources, player logs per team, props, missing model inputs. |
| Zone maps | Key Matchup | Batter average by strike-zone cell and the opposing starter's pitch share by cell, by handedness. Descriptive only. |

## Journal

| Term | Where | Definition |
|---|---|---|
| Total P&L | Journal | Sum of profit over settled bets in the cohort, in dollars. |
| ROI | Journal | Profit divided by the amount staked over settled bets. |
| Win rate | Journal | Wins over decided bets, with a range. |
| Max drawdown | Journal | Largest peak-to-trough fall of cumulative profit, by settlement date. |
| Open exposure | Journal | Stake of pending bets. |
| Streak | Journal | Consecutive wins or losses, most recent first. |
| Cohort | Journal, Performance | The environment, sport, date range and market that select the bets; summary, chart, calendar, table and export share it. |
| Corrections | Journal | Every edit, settlement and deletion, with who, when and the previous value. Nothing is overwritten. |

## Terms changed in 0.8

| Term | Where | Definition |
|---|---|---|
| Suggested Stake | Opportunities, Lens, Journal | The stake Iridium proposes: the configured Kelly fraction of the full Kelly stake, capped at the max bet, then fitted under the exposure limits. Replaces "Approved Stake". |
| 1u | Settings, Home, Journal | One unit: your standard bet size in dollars. Results are kept in the units that applied when each bet was placed. |
| Stake Ratio | Performance > Execution | Recorded stake divided by suggested stake. Replaces "Fill Ratio"; it says nothing about execution or partial fills. |
| Bet CLV (pp) | Performance > Execution, Journal | Closing no-vig probability for the exact contract minus the probability implied by the price you took. Distinct from Signal CLV, which measures the reference's movement. |

## Home

| Term | Where | Definition |
|---|---|---|
| Streak | Home, Journal | Consecutive wins (W3) or losses (L2) across settled bets in the current environment, most recent first. Shown as a note, never a headline. |
| Monthly goal | Home, Journal | The profit target you set in Settings for a calendar month; progress is this month's settled profit by placement date divided by the goal. It never changes a stake. |
| Risk budget left | Home, Opportunities | The total exposure cap minus what is open and what is planned on the board; the same number as the Opportunities portfolio strip. |
| Since last scan | Home, Opportunities | The actual age of the last scan; amber past two hours; Refresh Failed when the server cannot be reached; No Scan Yet before the first scan. |
| This Month | Home | The Journal's month summary (P&L, ROI, win rate, open exposure, units, best and worst day, max drawdown) by placement date, with the cumulative profit curve. |
| Today's Board | Home | The best playable contracts (eligible or research only) from the last scan by EV; the top of the watch list when nothing is eligible, with the most common blocking reason named. |
| Up Next | Home | The scanned games starting soonest, with their signal count and best movement score. |
