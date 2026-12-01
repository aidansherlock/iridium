# Iridium: rules for every agent

Read this before touching anything. It records what the Phase 0 audit of 30 November 2026 found
(full report: `docs/audit/PHASE0-2026-11-30.md`) and the standards Aidan set. Where a number is
marked "target", the app does not meet it yet.

## What Iridium is

A research desk for sports prices. It checks a price on a sportsbook, Kalshi or Polymarket against
Pinnacle's no-vig price, after fees, and records every call. It never places an order and never
promises profit. Version 0.11.0. Python standard library only: no runtime dependencies, no build step.

## Hard rules

1. **Ground truth.** A task is done only with command output or test results. Never say a feature works because the code exists.
2. **Never the real data or the real key.** Run with `IRIDIUM_DATA_DIR` set to a scratch folder, `IRIDIUM_DEMO=1` and `ODDS_API_KEY=""`, on your own port. Never run a scan, a test suite or any write against the owner's running app or `data/iridium.sqlite`.
3. **Ask Aidan first** before anything that spends money, sends a message, publishes, pushes, deletes data, merges to `master`, or changes a frozen rule (a threshold, a version, a stale limit, a tier line).
4. **Words, not numbers, from language models.** A model may write summaries and explanations. It never produces a probability, a price or a stake. The math pipeline does.
5. **No profit language.** Never write "guaranteed", "sharp money", "verified picks" or "winning". Report results as CLV and calibration with sample size and dates.
6. **The legacy record and any 30-day result are not proof of skill.** Luck dominates for thousands of bets.
7. **Unknown is not zero.** An unknown fee, a missing close or a stale price is shown as unknown and never sized or graded as if it were known.
8. **Small diffs.** One commit per item, each able to revert alone. No new dependency for what a few lines can do. Standard library first.
9. **One line of work.** Check `git branch -a` and `git worktree list` before starting. Do not start a branch that redoes or fights another one. Never `git add -A` in the main checkout: it holds other sessions' uncommitted work.
10. **Plain language to Aidan.** Recommendation first, then the reason. No em dashes.

## Open decisions (do not act on these without Aidan)

- **The rest of the props line.** The licence gate reached `master` on 30 November 2026 (three commits brought over from the props line, at Aidan's word). The props work itself (`ui-props-trust`) was replayed onto `master` one phase at a time on the branch `props-on-master` (folder `iridium-props-replay`), never merged in one piece: the two lines clash in 20 files. The whole line (Phases 0 to 8, the acceptance scorecard, the props documents and the later corrections) reached `master` and the main folder on 1 December 2026, at Aidan's word. The database is schema 6. Never merge `ui-props-trust` itself. Not yet run against a live feed: the browser check covers demo data only. Aidan's decision of 1 December 2026: the app fetches nflverse files only when he asks, never when it starts; the props commit that moved that fetch to the start (`6d8119c`) was replayed without its start-up thread, and `python -m iridium props-seed` is how he asks. Aidan's decision of 1 December 2026: `prop_quotes` is sealed like `quotes`; a sweep sent again under the same id is left as first recorded.
- **The maker desk and the execution autopsy.** Built on the branch `maker-desk` (folder `iridium-maker-desk`), six commits and one for the documents, replayed on `master` after the props line. NOT merged: that needs Aidan. A second branch, `execution-autopsy` (folder `iridium-execution-autopsy`), does the same job from a later version of the brief and also sits on `master`. Only one of the two can merge. On 1 December 2026 Aidan told each of the two sessions that its own branch stays, so the choice is open: merge neither and delete neither until he names one in his own words. This branch's new tables (`import_batches`, `imported_fills`, `maker_guards`) are the user's own records and are not sealed.
- **Crash reporting.** Sentry and PostHog are not installed. They would add a dependency and send testers' data off their machines.
- **Stale limit.** Today: stale at 30 minutes, expired at 90 (`config.py`). The plan's target is a refusal past 10 minutes before a game.
- **Unused reference math.** `contract_ev`, `breakeven_prob`, `kelly_fraction_contract` in `iridium/core` are called by nothing; live contract pricing is in `iridium/markets/bridge.py`.

## Known gaps from the audit (fix with a failing test first)

- (Closed 30 November 2026.) The ledger is sealed: database triggers refuse any change to an opening field and any delete on `decisions`, `signal_ledger`, `paper_orders` and `quotes` (`GRADED` and `Store._seal` in `iridium/data/store.py`). Only the grade is written afterwards. A new column is sealed unless it is added to `GRADED`. The journal is the user's own notebook and stays editable, with its corrections log.
- (Half closed 30 November 2026.) The daily ledger hash exists: `python -m iridium ledger-hash` fingerprints every record opened up to the end of the last finished UTC day, re-checks every earlier line and keeps them in `ledger-hashes.csv` in the data folder (`iridium/engine/ledger_hash.py`). It is not published anywhere and nothing runs it daily yet: both need Aidan.
- (Closed 30 November 2026.) The money math is pinned to hand-computed answers: `iridium/tests/test_money_math.py` covers the odds conversions, the four devig methods, the Kalshi and Polymarket fees, EV, Kelly with its cap, and CLV. The live contract pricing in `iridium/markets/bridge.py` (order book walk, fee per order, all-in cost, stake, ties and pushes, the order a budget buys) is pinned in `iridium/tests/test_contract_pricing.py`.
- (Closed 30 November 2026.) An out-of-credits reply (HTTP 401 `OUT_OF_USAGE_CREDITS`) now reads as a sentence and the credits count reads 0 (`OddsAPI._get` in `iridium/data/odds_api.py`).
- (Half closed 30 November 2026.) Team lookups use `match` in `iridium/data/names.py`: the exact name or an alias a person accepted, never a similar name. Near misses wait on a review list (`python -m iridium names`). Player names on the player page and on a prop price use `match_player` in `iridium/data/players.py`: the same name and suffix, or the one player on the list the words can mean, never a similar spelling (the rule of the props line, brought over alone). The head-to-head split on the player and team pages counts a game only when the opponent's name is the same (`_same` in `iridium/stats/windows.py`), as the signals already did. On `props-on-master`, `iridium/data/names.py` holds two families and they must not be mixed: `match` / `pending` / `review` / `partial` for the stats sources (Aidan's decision of 1 December 2026), and `canon` / `contains_team` / `same_team` / `best_match` for reading venue titles; `guess` only supplies the suggestion on the review list. Still open: the team review list has no screen; a short form of a first name ("Nic" for "Nicolas") now matches nobody and has no review list; the unmatched-player queue has no screen either.
- (Closed 30 November 2026.) `pyproject.toml` package-data now lists `js/features` and `js/newuser`, and `iridium/tests/test_packaging.py` fails if a dashboard file is left out. `img/leagues` no longer exists (the licence gate removed it).
- (Closed 30 November 2026.) The suite could write into the data folder and inherit a key from `.env` when run in the owner's folder. The autouse fixture `private_desk` in `iridium/tests/conftest.py` now gives every test an empty data folder and no credentials; `iridium/tests/test_tests_stay_private.py` is the judge. Rule 2 still stands for anything run by hand.
- (Half closed 30 November 2026.) Pyright: 0 errors in the whole app outside the tests, 92 in the tests; from 471 in all. JSON-shaped dicts are annotated `Dict[str, Any]`, never `Dict[str, object]`.
- (Closed 30 November 2026, Aidan's decision.) The ledger merge stops with a message naming the install and the order when an exported row has no readable open time or export time (`_when` in `iridium/engine/ledger_merge.py`), and writes nothing. It never drops or guesses at such a row.

## Standards (targets unless marked met)

- **Tests:** `python -m pytest -q` green before every commit (met: 604 passing on `master`, 605 on `desk-spacing`, 1 December 2026). Every money function has at least one hand-computed test (met for `iridium/core` and `iridium/markets/bridge.py`).
- **Types:** zero Pyright errors in the app outside `iridium/tests` (met). The tests are a target.
- **Speed:** main content in 2.5 s, click response in 200 ms, layout shift 0.1 or less.
- **Reading:** text contrast 4.5:1, icons and chart lines 3:1, taps 24 px (44 pt on phones), inputs 16 px on phones, visible focus rings.
- **Colour:** never colour alone for status. Always a plus or minus sign or a word. The gradient is for brand moments and the one main button, never data.
- **Freshness:** every price shows its source and age. Stale prices dim and say "stale".
- **Motion:** under 300 ms, transform and opacity only, none on keyboard or high-frequency actions, off under reduced motion.
- **Type:** see `docs/BRAND.md`.
- **Model honesty:** the baseline is Pinnacle no-vig at call time, not 50/50. A 0 to 100 rating is not a probability. Report CLV by score decile against the Pinnacle close only. Every rule version is counted as a trial.
- **Licence mode:** a release runs `LICENSE_MODE=commercial` (the default): no request goes to ESPN, the league stats APIs or Kalshi's and Polymarket's own APIs, and `iridium/data/sources.py` is the registry every request is checked against. `personal` is the owner's machine only. Tests always run as commercial.
- **Logos:** team marks are trademarks. The app shows monograms only. Public, paid and marketing surfaces use generated chips, never crests, unless Aidan has a licence. Never script downloads from ESPN.

## How to run things

```
python -m pytest -q                      # the suite
python -m iridium doctor                 # setup check
python -m iridium demo-seed              # demo history into IRIDIUM_DATA_DIR
python -m iridium scan                   # demo scan when no key is set
python -m iridium serve --port 8831      # dashboard on a private port
uvx --from pyright pyright --pythonversion 3.10 iridium/core
```
