# How Iridium works: every calculation, step by step, in plain English

This is the long version. Nothing here needs math beyond percentages. Where a number on screen comes from one of these steps, [docs/DICTIONARY.md](DICTIONARY.md) names the step.

---

## Step 0. What a scan writes down

Every scan asks the price feed for every book's moneyline, spread and total on every upcoming game and saves each price as a **quote** with three clocks:

* **source time**: the timestamp the book itself put on the price,
* **captured time**: when Iridium received it,
* **ingested time**: when it was written to the database.

They are never merged. A book that has not touched its price for four hours shows a four-hour-old source time even if Iridium fetched it a minute ago. Two things are checked for every price: when it last CHANGED (the source clock) and when its availability was last VERIFIED (the capture clock). The base limits are `QUOTE_STALE_MIN` (30 minutes) and `QUOTE_EXPIRE_MIN` (90 minutes); they are halved for prediction markets and inside the last two hours before the start, doubled a day out, and they apply to the reference estimate as well as to the offer. A **stale**, **expired**, **unverified** (a displayed venue price with no order-book read) or **suspended** price, or a price with no clock, is shown with its state and never carries a stake. A missing source timestamp stays "unknown"; Iridium never invents one, and a price re-read from a cache keeps the cache's clocks. The stored decision never changes; the board re-evaluates every snapshot's state each time it is read (ages, kickoff), so guidance expires on its own.

Each quote belongs to exactly one **selection**: `event | market | side | signed line`. Home -1.5 and Home +1.5 are different selections. The away side of a spread carries its own signed line (+1.5 when the home line is -1.5), so a signal, a card, a journal entry and a settlement all talk about the same contract. Two games between the same clubs on the same day are two events with two IDs (the provider's game number is stored), so their starters, logs, prices and results never mix.

Every quote, signal, decision and result also carries an **environment**: `live`, `demo`, `replay` or `paper`. They are kept apart everywhere. Demo data is synthetic and says so on every screen; it can never join a live record.

## Step 1. Turning a price into a probability

A sportsbook price is a probability in disguise.

* American **-150** means "risk 150 to win 100". As a decimal it is **1.667** (you get back 1.667 per 1 staked). The implied chance is **1 / 1.667 = 60.0%**.
* American **+135** is decimal **2.35**, implied **42.6%**.
* A Kalshi or Polymarket contract at **$0.58** pays $1.00, so it is simply **58%** (decimal 1 / 0.58 = 1.724).

Add the two implied chances on a game: 60.0% + 42.6% = **102.6%**. That extra 2.6% is the book's margin, the **vig**.

## Step 2. Removing the vig: the reference probability

The true chances must add to 100%, so the 2.6% is shaved off. How you shave it matters for big favourites and longshots, so Iridium implements several methods and lets you pick (`DEVIG_METHOD` in `.env`):

| Method | What it does | When it is right |
|---|---|---|
| multiplicative | divide both by 1.026 | quick and common |
| additive | subtract 1.3% from each | fine near 50/50 |
| **power** (default) | raise both to a power so they sum to 100%, which shaves more off the longshot | the usual choice for 2-way markets |
| shin | models a share of bettors as insiders; also shaves longshots | academic favourite |
| worst_case | for each side, the lowest fair probability across all methods | when you want to be conservative |
| consensus | average of the methods | balanced |

Pinnacle -150 / +135 under power devig gives Yankees **58.9%**, Red Sox **41.1%**. That 58.9% is the **reference probability** every other number in Iridium is measured against. Why Pinnacle? It takes large bets from sharp bettors and moves its line to what they bet, so its line is a strong public forecast. If Pinnacle has not priced a market, Iridium falls back to the next sharpest books, then to everyone's average, and labels which one it used (`fair_source`).

## Step 3. Win, loss and push

A bet does not just win or lose. On a whole-number line (a total of 8, a spread of -3) the game can land exactly on the number and the bet **pushes**. Iridium keeps three numbers for every selection, **p(win), p(loss), p(push)**, and they always add to one. Push mass is never counted as an Under win, and Under is never computed as "1 minus Over". Harder lines are always at least as unlikely as easier ones from the same distribution. Settlement uses the same rules, with a version stamp: in a soccer 1X2 market a home bet **loses** on a draw; a two-way market that ties pushes; an integer total that lands on the number pushes.

## Step 4. Value (EV) and the price you can actually get

If the reference chance is 58.9% and your book offers +104 (decimal 2.04):

* **Edge** = 58.9% minus the price's implied 49.0% = **+9.9 probability points**.
* **EV per $1 risked** = 58.9% × 2.04 minus 1 = **+20.2%** (a made-up number to keep the arithmetic short; real edges are small).

Only the books you said you use count for the price (or every book, if you left the list empty). Kalshi's fee is about 7% × price × (1 minus price) per contract, rounded up to the cent **once per order**, not once per contract, and it is added to the cost before EV is computed. Fees eat most small edges, which is exactly why they are modelled.

The **minimum price** on a card is the fair price turned back into odds: any price longer than it has positive EV; anything at or below it does not.

## Step 5. Sizing the bet (quarter-Kelly)

The Kelly formula gives the stake that grows a bankroll fastest: `f = (b·p minus q) / b` where p is the win chance, q = 1 minus p and b = decimal odds minus 1. Full Kelly is a rollercoaster; Iridium uses **a quarter** of it (`KELLY_FRACTION=0.25`) and caps any single bet at 3% of bankroll (`MAX_STAKE_PCT`). If Kelly comes out at zero or negative, the stake **is zero**: on the card, in the drawer, in the API, in the alert and in the journal prefill. The **Bet Ticket** then shrinks that stake by the doubt in the reference (how far two ways of removing the margin disagree, plus the age of the Pinnacle price), and that smaller figure is the one every screen and alert shows. Saved decisions and paper orders keep the policy's own stake. A max bet above 5% of bankroll takes a typed word. **Session Guard** reads your own rules against the day so far (bets, result, deposits, hours) and takes the suggested stake to zero when one closes the day; you can go past it, with a reason that is kept. There is no "flat unit" suggestion, because a bet with no edge has no right size.

## Step 6. Eligibility, in words and in codes

Every priced contract gets one state and a list of reason codes (the codes are what the screens read; the words are for you):

| State | Meaning |
|---|---|
| **eligible** | positive EV after fees at a fresh, usable price, with the inputs it needs |
| **watch_price** | the evidence is interesting but the best usable price is at or below fair (`nonpositive_net_ev`), or nobody you use prices it (`no_price_at_my_books`) |
| **watch_data** | required inputs are missing (`missing_inputs`); the model is reported for research only (`unvalidated_model`) |
| **expired** | the quote is older than the expiry limit (`quote_expired`) or the game has started (`event_started`) |
| **research_only** | the data is synthetic (`synthetic_data`, demo and replay environments) |

A rating can never override economics. A -1.9% EV contract with a 90 movement score is a watch row with a zero stake, everywhere.

## Contracts, venues and costs

A price is for an exact proposition: the game (bound by both team names AND the start time, so a doubleheader or two dates never bind to the wrong contract), the market, the side, the signed line, the period and the settlement rules. A sportsbook moneyline refunds a tie; a "YES Eagles" share on a prediction market loses on a tie; "NO Eagles" is "Eagles do not win" and is only relabelled as the opponent when the sport cannot end level. Where a declared venue rule differs from the sportsbook rule, the tie is carried as its own cash flow rather than ignored. A prediction-market price from a feed or a market list is **indicative**; the executable price is the order book's asks for the bound contract, read live with their size. Costs are solved at the intended size: Kelly proposes a stake, the stake becomes a quantity, the quantity is filled across the asks, the venue fee is charged once for that order in the venue's own rounding, and the all-in cost re-prices the EV and the stake until it settles. A fill the book cannot cover is reported as insufficient depth; an unknown fee is reported as unknown, never assumed to be zero; an all-in cost at or above the payout yields a negative return and stays negative.

## Portfolio limits

Every stake is sized against what is already at risk: pending journal bets and open paper orders, by game, by team and by venue, under the limits you set (total open risk, per game, per team, per venue). Bets on one game or one team share a cap, as if they moved together: that is a conservative assumption stated as such, not a correlation estimate. The drawer shows the unconstrained Kelly stake, the approved stake, the binding constraint and the budget left after it.

## Step 7. The movement score (Pinnacle engine)

Every scan saves every book's prices, so over the day Iridium has a history of how Pinnacle's reference probability for each side moved. The engine turns that history into a **movement score** from 0 to 100. It is **descriptive**: an 86 is a bigger, faster, cleaner move than an 84, not an 86% chance of anything. The components overlap on purpose (one move can score on several), which is why the score is not a probability:

| Component | Max | Plain English |
|---|---|---|
| magnitude | 25 | how far Pinnacle moved toward this side, in "big move" units for the sport (MLB moneyline: 2.5 probability points; NFL spread: 1 point; ...) |
| velocity | 15 | how fast: a full big move inside 90 minutes is a **fast move** |
| consistency | 10 | did every update go the same way, or wobble |
| consensus lean | 15 | Pinnacle's reference chance minus the average soft book's, right now |
| value available | 15 | a soft-book price still below Pinnacle's fair price (lag = value) |
| key number | 10 | the line crossed 3 or 7 in football, 1.5 on a run or puck line, 2.5 in soccer |
| timing | 10 | a real move inside 3 hours of the start scores 10; inside 12 hours 7; inside 24 hours 4 |
| cross market | 10 | the spread and the moneyline moved the same way |
| reference divergence | 8 | Pinnacle moved toward the side while the soft books did not reprice |

Sum, cap at 100, then multiply by the **reliability multiplier** (0.7 to 1.3) that the ledger has learned for the flags that fired, in that sport. Tiers: **EXCEPTIONAL 85+**, ELITE 80+, STRONG 65+, NOTABLE 50+, WEAK below. Every score carries its observation interval, the number of distinct updates and the widest gap between observations, so you can see how much of the chart is real data.

The flags are written in plain words. "Reference divergence" replaces the old "reverse line move / sharp money" label: Iridium sees that Pinnacle and the soft books disagree; it does not see who bet.

## Step 8. Recency decay and the freshness index

Head-to-head records built on last season's games are misleading. Iridium applies this everywhere:

`weight = 0.5 ^ (days ago / half-life)` × `0.35 if the game was last season`

With MLB's 25-day half-life, a game 25 days ago counts half, 50 days ago a quarter, and last season's game is cut to a third of that. The **freshness index** is the average weight of a sample: **FRESH ≥ 0.60**, MIXED 0.30 to 0.60, **STALE < 0.30**. A stale trend is still displayed, but it can never become a signal. The **effective sample size** ("7 games, effectively 2.1") is shown so a pile of old games is never mistaken for evidence.

## Step 9. The trend, matchup, situational and model engines

* **Trend**: for any stat with game-by-game values: season average, decay-weighted "now" value, last 3/5/10/20, slope, how unusual the last five games are in standard deviations, streak, hit rate against a line, home/away split, volatility, freshness, and a **regression flag** when a luck-driven stat (BABIP, strand rate, 3-point %, PDO, shooting %) runs extreme. L5, L10 and L20 are views of overlapping history, not three independent confirmations.
* **Matchup**: decay-weighted head-to-head (fires only when usable: effective n ≥ 3 and not STALE); the starting pitcher against this opponent; his form over the last five starts; and the team's record in his starts, not his personal win/loss.
* **Situational**: rest, back-to-backs, travel, congestion, bullpen fatigue, absences.
* **Model**: a small transparent model per sport turns the profiles into a probability, an expected total and an expected margin (MLB runs expectancy with real FIP where hits, walks, strikeouts, home runs and hit batters are known, otherwise a labelled K/BB proxy; rating gap plus a normal margin for football and basketball; Poisson goals for the NHL; Dixon-Coles for soccer). It tracks which inputs were missing. Below `MODEL_MIN_CONFIDENCE` (50% of inputs) it emits **no signal** and the card says `watch_data`. The model is **experimental**: it is shown next to the reference for research and is never used for stakes until a chronological validation says it should be.

## Step 10. Confluence

Six families vote: Pinnacle (weight 0.40), model (0.15), trend (0.15), matchup (0.12), market (0.10), situational (0.08). For a side, each family contributes its best signal's score minus half the best opposing signal's score. The weighted average is scaled by how much of the total weight actually spoke (missing evidence costs something), and independent families agreeing earn +5 each (max +15). Without a Pinnacle signal the score is capped at 60.

## Step 11. Grades and the list

Grades describe evidence; eligibility describes economics; a row needs both to be a bet.

* **A**: confluence ≥ 65 and EV ≥ +1% after fees at a usable price.
* **B**: confluence ≥ 55 or movement score ≥ 65, and EV > 0. There is no negative-EV grade.
* **C**: confluence ≥ 40 or movement score ≥ 50: watch.

One row per exact contract. Different lines of the same side stay apart. The list is never padded to a minimum length; on a quiet day it says so.

## Step 12. Decisions, the ledger and settlement

When the board is built, every priced row is frozen as a **decision snapshot**: the quote (with its clocks), the reference and model estimates, the policy version, the net EV, the eligibility and reasons, the stake. Later scans add new rows; they never rewrite old ones.

When a signal fires, the ledger writes down the side, the signed line, the reference price and the best price. The **settlement job** (Run Settlement in Performance, or `python -m iridium settle`, or automatically at the end of a scan) does the grading:

* **Closing price**: the last Pinnacle reference seen before the start, but only if it was seen inside `CLOSE_WINDOW_MIN` (180 minutes) of the start. Otherwise the close is **unqualified** with a reason and the row is left out of beat-the-close rates rather than silently counted.
* **Beat the close**: did our side close at a better reference chance than when the signal fired? For spreads and totals the line matters too.
* **Result**: WIN / LOSS / PUSH from the final score, using the versioned settlement rules of Step 3.

Per sport and per flag, the ledger computes the share that beat the close, then shrinks it toward "no opinion" with 20 pseudo-observations at 50% (so three lucky signals cannot hijack anything) and turns it into the multiplier of Step 7: `1 + 1.2 × (shrunk beat rate minus 0.5)`, clamped to 0.7 to 1.3. Rates are shown with a **95% range** (Wilson interval) and a **Small Sample** label when the range is wide. Only qualified closes in the same environment count.

Viewing a page never changes the record. Reading the journal does not settle anything; the settlement job does, and every page shows when it last ran.

### Close capture

A scan usually runs hours before the games, so on its own it never sees a close. `python -m iridium close-capture --every 15` fills the gap on game days. Each pass picks the open live decisions and paper orders whose game starts within `--window-min` (60, the pre-registered window). For those games only, it fetches Pinnacle plus each row's own venue. It makes one call per league, or uses the per-event endpoint when a league has one such game, and filters by `bookmakers`. A call costs markets × ⌈books ÷ 10⌉ credits. The prices are stored as ordinary quotes with their three clocks, unless they are identical to the stored ones, so a repeat pass adds nothing. The pass then close-grades the decisions with `CLV = q_close + line_adj − 1/d_eff` (power devig, `docs/prereg`). `close_fair`, `clv_points`, `close_status`, `close_ts`, `close_reason` and `close_commence` are written on the decision, and paper orders read them through `decision_id`. `d_eff` is the decision's stored decimal, which for Kalshi and Polymarket already includes the fee; a prediction-market decision whose fee was unknown at the open is not graded. Ledger rows are not graded here: `settle` grades them at the start with the app's own window and devig, so Signal CLV keeps one definition, and the quotes this job stores become their closes.

* The close is the **latest** pre-start snapshot with Pinnacle for that market. It is qualified only if it was fetched within 60 minutes of the start, after the scan that opened the row finished, with every Pinnacle outcome quoted and with plausible clocks (a book time after our capture time is a clock error). An older snapshot is never used instead. `--window-min` widens only which games are fetched; qualification stays at 60.
* Before the start a grade is provisional, and only a later snapshot can replace it. At or after the start every decision is graded once more against the latest pre-start snapshot and then final for that start time (`close_commence`). If the start moves, for example a postponement, it is graded again at the new start. So a provisional close never survives a later failing snapshot. `settle` does this as well, without fetching.
* `--dry-run` lists the games and the credit estimate and fetches nothing. `--max-credits N` and the credits reserve refuse any call that would go past them. The demo environment never fetches. Without an `ODDS_API_KEY` the command says so, fetches nothing, and still grades started decisions from stored quotes. With `--every`, a failing pass is reported and the loop carries on.
* Both the ledger and decisions reject a "close" taken from the scan that opened the row, looking only at scans of the row's own environment. This rule also applies to `settle`.

## Player props: propositions, freshness, the registry and grading

**One statement per price.** A sportsbook writes "Over 1.5 touchdowns", Kalshi writes "2+ touchdowns", another book writes "Anytime touchdown: Yes". Each prop price is reduced to the exact statement it is a bet on: the game, the player (by ID, never by name alone), the stat, the period, a comparator and a threshold. For a stat counted in whole numbers, Over x.5 is "at least the next whole number" (Over 1.5 = at least 2) and Under x.5 is "at most the whole number below" (Under 1.5 = at most 1); Yes on an anytime market is "at least 1". Two prices are compared only when the statements are the same. An Over at a whole-number line (Over 2) can push at the book and cannot push at a venue, so the two are shown side by side as "push state differs" and never treated as one price. A contract that pays in proportion to the result, or inside a band, is never matched to an over/under.

**Who the player is.** A name from a feed is folded (accents, punctuation, suffixes) and matched against the players of the two teams in that game only. An exact match binds; a dropped suffix binds only to a player with an ID from a league table; two candidates, or none, bind nothing and the name goes to a review queue. The same input gives the same answer on every run (`test_matching_determinism.py`, 21 hash seeds).

**Freshness.** A prop quote has the same two clocks as a game quote: the book's own update time and the time Iridium fetched it. Freshness is worked out when the screen is read, by the same function as game quotes, so a price is fresh, stale, expired or unknown at that moment. Only a fresh price can be the best price; an old one is shown with its age and is not ranked. Each sweep is stored, so the line history ("open 247.5, moved to 249.5, price changed") and the last quotes before the start (the close) come from the record, not from memory.

**Both sides, or it says so.** A fair price needs both sides of the same market at the same line from the same source. Where a book lists only Yes (first touchdown scorer, for example) the No side reads "not offered" and no fair price is made from one side. For a market with many runners the Yes prices of the whole field are normalised together instead.

**The market-type registry** (`iridium/markets/registry.py`) is one table that says, for each venue and market type: which feed keys and venue series it maps to, where the contract terms are, which statistics settle it, whether a later stat correction counts, what happens when a player does not play or leaves early, whether overtime counts, when it expires and how the fee is charged. A field nobody has read from the contract says **unknown**; it is not filled with the sportsbook's rule. Each series carries a status: confirmed, inferred (verify live), archived or not seen.

**Grading.** After a game the settlement job reads the official stat per player from a source whose terms allow it (today nflverse for the NFL; the college sources when a key is set) and stores it **with a version**: a league correction is a new version and the old one is kept. Each proposition then gets one grade per venue: win, loss, push, void, fair price (a venue rule for a player who was active and took no snap) or **pending** with the reason. A sportsbook row is graded on the latest final value and labelled "book rule unverified". A Kalshi row is graded on the stat as it stood at the venue's expiration, 10:00 AM Eastern on the day after the game, and stays pending until then; a correction after that does not change it, and the note says so. A player with no participation record is pending, never graded as zero. A league with no stat source this build may use stays pending with exactly that reason. Running settlement again changes nothing.

**Closing line value for a prop bet** in the journal uses the last two-sided quotes before the start at the bet's own line: the vig is removed with the method the rest of the app uses and compared with the price taken. No close at that line, or a one-sided close, is reported as a reason code rather than a number.

## Step 13. Backtest and replay

`python -m iridium backtest` replays every stored game that has a price history and a final score, re-runs the Pinnacle engine as it would have looked N hours before the start, then grades it. The rule is strict: only observations at or before the cutoff are used, and a game whose history starts after the cutoff is **excluded with a reason** rather than judged on later data. Replay runs are their own environment and never mix with live results.

---

## The stat tracker (Research, Stats tab)

Outlier-style, built from real game logs. The backend owns the sample: one filter pipeline chooses the games for **H2H, L5, L10, L20, L50, this season, last season, home, away**, and the same list feeds the record, the hit rate, the bars, the sample table and the CSV export, so they always agree ("Showing 25 of 25"). A missing measurement (a pitch count the feed did not report) is excluded and counted as excluded, never filled with a zero. Rates are shown as **"7 of 10"** with a range, never as a confident-looking percentage on a tiny sample. Prices are bound to the line: the market line has a price; an alternate line the books offer has its own; any other line shows **no quote at this line** rather than a made-up -115.

## The journal

You log what you actually bet (or press **+ Journal** on any row and the form fills itself), in dollars and **units**. The unit size that applied on the day you placed the bet is stored with it, so changing your unit size later never rewrites history. Every edit and settlement is recorded as a correction; nothing is overwritten. One cohort (environment, sport, dates, market) drives the summary, the curve, the calendar, the table and the export, so they always describe the same bets. Accuracy by rating is shown cumulatively and as disjoint bands: if your high-rated bets are not your best bucket, the journal will say so.

## Home: the desk at a glance

Home reads from three places and computes nothing new: your settings (name, bankroll, unit, books, monthly goal), the journal (every bet in the current environment, this month's record by placement date, the last six bets) and the last scan (the board's best playable contracts, the games starting soonest, the portfolio's risk budget, the data's age). The streak is counted across settled bets, most recent first. The goal progress is this month's settled profit divided by the goal. The month curve is cumulative profit by placement date, in the units of the day each bet was placed. Every row opens the thing it names: a board row opens that selection on Opportunities, a game opens its research, a bet opens its context. Nothing on Home is a recommendation and nothing on it changes a stake.

## Iridium Lens: the same numbers, read three ways

The Lens does not compute anything new. **What is available** is the pick's best venue quote with its two clocks (price changed, availability verified), its size and fee, and the price ruler: the quote, the no-vig price and the break-even threshold on one scale, the cost per $1 of payout. The venue ladder asks the pricing engine of Step 4 (`markets.bridge._ev_and_plan`) to re-price every quote the scan saw for the same exact contract, so the EV, edge and unconstrained quarter-Kelly it shows are exactly what the board would show if that venue were the best usable one; the board's own freshness rules and exposure limits (Steps 5 and 6) still apply on top. **Why investigate it** lays the Step 7 to 10 signals out as evidence with their source, period and sample size, grouping windows that share games. **What changes the decision** restates Step 6 in prices: the minimum price for +EV, the break-even at the venue, the freshness limits that apply right now, the kickoff, and the exposure cap that binds. The timeline under the price chart only moves through observations a scan stored; the "recorded eligibility" at any point is the latest decision saved at or before that observation, never a later one.
