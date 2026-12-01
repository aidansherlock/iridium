# Ledger export: testers' paper orders, with consent, merged into one Ledger

Written 21 November 2026 for IRI-69. The field list is the one set by the pre-registration
(`docs/prereg/CLV_PREREGISTRATION_2026-11-21.md`, section 9). This spec does not change that list; if the two
ever disagree, the pre-registration wins and this file is corrected.

## What it is

One opt-in export, **off by default**, that writes every paper order in the tester's **live** record
(`environment='live'`, `run_id='live'`) to a JSON Lines file, one row per order, with the raw prices the CLV test
recomputes from. It is not the Performance summary.

- Nothing leaves the PC by itself. The export writes a file in `data/exports/`; the tester sends that file
  (attach it to the mail opened by Feedback, which goes to `CONTACT_EMAIL`, or post it in the beta Discord). A hosted
  upload endpoint would need hosting decided by aidan; it is not part of this change.
- Every row is exported each time, including open, unsettled and close-ungraded orders. Each weekly file is a full
  copy, so a lost week costs nothing; the merge keeps the latest copy of each `(install_id, order_id)`.
- Demo, sample, replay and simulation rows are never exported.

## Consent

| State | What happens |
|---|---|
| never asked (default) | nothing is exported; no `install_id` exists |
| `iridium ledger-export --consent on` | the consent text is shown, consent and its time are stored in `meta`, a random `install_id` (UUID4) is made once |
| consent on | `iridium ledger-export` writes the file now; after any live scan, a file is also written automatically when the last one is 7 or more days old |
| `iridium ledger-export --consent off` | future exports stop at once; files already sent stay in the aggregate as pseudonymous rows |

`meta` keys: `ledger_export_consent` (`on`/`off`), `ledger_export_consent_at`, `install_id`,
`ledger_export_last_at`, `ledger_export_last_file`.

What a row never contains: name, email, API keys, bankroll, profit, journal entries, settings, IP address.
`stake` is included because the pre-registration's contract count is computed from it.

## The row (schema `prereg-1`)

Fields, in this order: `schema_version`, `install_id`, `app_version`, `build`, `policy_version`, `entry_policy`,
`order_id`, `decision_id`, `sport`, `league`, `event_id`, `home`, `away`, `commence_at_open`, `commence_latest`,
`market`, `side`, `point`, `selection_key`, `open_ts`, `quote_source_ts`, `quote_captured_ts`, `venue`, `venue_kind`,
`open_price_raw`, `contracts`, `fee_rate`, `fee_multiplier`, `venue_fee`, `open_decimal_effective`, `stake`,
`fair_prob_at_open`, `fair_source`, `model_prob`, `ev`, `pin_open_prices`, `pin_close_prices`, `pin_close_fetch_ts`,
`pin_close_source_ts`, `result`, `result_version`, `settled_at`, `home_score`, `away_score`, `exported_at`.

Where each comes from:

- `build`: `src-` plus the first 12 hex digits of a SHA-256 over the installed `iridium/**/*.py` (tests excluded),
  so two installs of the same zip report the same build and a changed model shows up as a changed build.
- `open_ts` = `paper_orders.created`.
- `commence_at_open`: the game's start time as Iridium knew it when the order opened. It is stored on the order (new
  column) because `events.commence` is overwritten when a game moves. `commence_latest` = `events.commence` now.
  Orders opened before this release have `commence_at_open = null`.
- `venue_kind`: `prediction` for Kalshi and Polymarket, else `sportsbook`.
- `open_price_raw`, `contracts`, `fee_rate`, `fee_multiplier`, `venue_fee`: new columns on `paper_orders`, written
  when the order opens from the venue price the order used.
  - Sportsbook: `open_price_raw` = the quoted decimal, `contracts` = null, `fee_rate` = 0, `fee_multiplier` = null,
    `venue_fee` = 0.
  - Prediction venue: `open_price_raw` = the average fill price (0 to 1), `contracts` = the quantity filled,
    `fee_rate` = the rate actually passed to the fee function (Kalshi's series multiplier is already inside it, as
    Kalshi publishes it), `fee_multiplier` = 1.0, `venue_fee` = the dollar fee for the whole order. So
    `venue_fee == kalshi_fee(open_price_raw, contracts, fee_rate, fee_multiplier)` for Kalshi.
  - Orders opened before this release have these as null; the analysis can only use `open_decimal_effective` for them.
- `open_decimal_effective` = `paper_orders.decimal` (fee-inclusive, as the app computed it).
- `fair_prob_at_open`, `fair_source`, `model_prob`, `ev`: from `decisions` via `decision_id`.
- `pin_open_prices`: every Pinnacle outcome of the order's market from the latest Pinnacle fetch at or before
  `open_ts`, as `[{outcome, decimal, point, captured_ts, source_ts}]`. Empty list if none.
- `pin_close_prices`: the same, from the latest Pinnacle fetch at or before `commence_latest`: raw decimals for every
  outcome (2, or 3 for soccer moneylines). Never the devigged fair. Empty list if none.
- `pin_close_fetch_ts` / `pin_close_source_ts`: that fetch's `captured_ts`, and the latest bookmaker update time
  among its outcomes; null if no close.
- `result`, `result_version`, `settled_at`: from `paper_orders`; `home_score`, `away_score`: from `results`.
- All timestamps are UTC ISO-8601.

The exporter does not qualify or filter closes. That happens only in the merge and analysis.

## Merge: `iridium ledger-merge`

`iridium ledger-merge <files or folders> --out <dir> [--since <ISO>] [--exclude-installs id1,id2]`

1. Read every row. Keep the latest `exported_at` copy of each `(install_id, order_id)`. Every row, kept or not, must
   carry a readable `open_ts` and `exported_at`. One that does not stops the merge with a message naming its install
   and order, and nothing is written: a damaged export is found and corrected, never dropped or guessed at.
   A line that is not one JSON object, or a file that is not text, stops the merge the same way, named by file and line.
2. Group rows by the dedupe key `event_id|market|side` (line left out, pre-registration section 4). The
   representative order is the earliest `open_ts` (ignoring excluded installs whenever another install holds the key);
   ties go to the smallest `install_id`, then the smallest `order_id`.
3. The close is pooled: of all `pin_close_prices` snapshots exported for that `event_id` and `market` by any install,
   take the one with the latest fetch time at or before the game's start (`commence_latest`).
4. Qualify it (pre-registration section 3): fetch time ≥ start − 60 min, fetch time ≥ the representative `open_ts`,
   and every outcome present. A 180-minute window is computed as a sensitivity column.
5. `d_eff`: sportsbook = `open_price_raw`; prediction = `C / (C·p + fee)` with `C = max(1, floor(stake / p))` and the
   fee recomputed from the venue schedule (Kalshi `kalshi_fee`, Polymarket `polymarket_fee`). Rows without raw price
   fall back to `open_decimal_effective` and say so in `d_eff_source`.
6. `q_close` = power devig of the raw close; `line_adj` = `point_value(...)` for spreads and totals;
   `clv_points = q_close + line_adj − 1/d_eff`.
7. Write `ledger_selections.csv` and `ledger_selections.json` (the table the Ledger page reads, one row per distinct
   selection) and `ledger_merge_summary.json` (counts by status and reason, installs, last export per install).

`status` is one of `graded`, `ungraded`, `void`, `excluded`. `reason` is one of: `no qualified close`,
`close fetched before the open`, `market missing at the close`, `postponed`, `market not in test`,
`opened before the pre-registration`, `opened after the start`, `excluded install`, `not live`.

The merge computes per-selection numbers only. The mean, the game-cluster bootstrap and the pass label belong to
the analysis script (IRI-74) and the red-team recompute (IRI-72).
