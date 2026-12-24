# Iridium research environment

A separate folder with its own virtual environment and its own tests. The app never imports it (a test checks this).
Its only product is versioned JSON result files that the app can later read as plain data. The app stays standard
library only; the packages below live in `research/.venv` and nowhere else.

Nothing here places an order, sizes a stake or changes a rule. Nothing here is a claim of skill.

## Set up

Windows, Python 3.12, from the `research` folder:

```
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

`requirements.txt` pins the six packages asked for and everything they pulled in, at the versions pip resolved on
23 December 2026. `.venv/` and `out/` are in `.gitignore`: a result made from a real ledger is never committed by accident.

## Data: a scratch database, never the owner's

Every script takes the database path as its first argument. None has a default path. A checkout's own
`data/iridium.sqlite` is refused, and the file is opened read-only. Make a scratch demo database like this (Git Bash,
from the repository root):

```
D=$(mktemp -d); export IRIDIUM_DATA_DIR="$(cygpath -w $D)" IRIDIUM_DEMO=1 ODDS_API_KEY=""
python -m iridium presentation seed
python -m iridium scan --demo
# the database is $D/iridium.sqlite
```

## Run

From the `research` folder, with the venv's Python:

```
.venv\Scripts\python run_all.py <db> --copy-to ..\docs\qa\model\research     # all four, plus devig-agreement.md
.venv\Scripts\python quotes_asof.py <db>          # 1. as-of joins
.venv\Scripts\python devig_agreement.py           # 2. devig judge (needs no database)
.venv\Scripts\python clv_bootstrap.py <db>        # 3. CLV interval over time
.venv\Scripts\python calibration.py <db>          # 4. reliability table and scores
.venv\Scripts\python compare_app.py <db>          # research numbers against the app's own functions
.venv\Scripts\python -m pytest tests -q           # the tests
```

Each script accepts `--environment` (default `demo`), `--out` (default `research/out`) and `--copy-to`.
Result files are named `<schema>.v<version>.json`.

## The result files

Every file has the same top-level keys:

| Key | Meaning |
|---|---|
| `schema` | the file's name, for example `calibration` |
| `version` | an integer; it goes up when the shape changes |
| `generated_at` | UTC, ISO 8601 |
| `inputs` | `from`, `to` (the date range of the rows used), `n`, `environment`, `source` (`synthetic demo data` when the environment is demo) |
| `method` | the tool and its version, the settings, the rule text |
| `data` | the result |

A JSON Schema for each is in `schemas/`. A value that is not known is `null`, never 0. The demo-data versions are
copied to `docs/qa/model/research/`.

## What each tool did

### 1. DuckDB: `quotes_asof.py` -> `quotes_asof.v1.json`

DuckDB 2.0.1 runs one `ASOF LEFT JOIN` over the stored quotes: each venue quote is paired with the latest Pinnacle
quote of the same selection (event, market, outcome) at or before it. A later quote is never used. Two reference rows
at the same instant resolve to the higher row id. A venue quote with no earlier reference keeps null reference fields.
The line is carried on both sides and counted as same or different; it is not part of the match.

The clock is the `ts` column by default (the snapshot time, which is what the app's own price path replays on).
`--clock captured_ts` or `--clock source_ts` uses another stored clock. In the demo data the past games carry a
`captured_ts` later than their start, so `captured_ts` is not a usable clock there.

The Pinnacle no-vig price at the paired moment (`ref_fair`) is the app's own power devig, imported read-only, of every
outcome Pinnacle showed for that market at that instant. It is null when fewer than two outcomes were shown.

The check: a plain Python loop does the same pairing and the two are compared field by field with no tolerance. On
the demo database the sample was all 7,632 venue quotes and the two agreed exactly (0 differences). Above 20,000
venue quotes the check uses a seeded random sample of 20,000 (`--sample`).

To keep the file small it holds a summary of every selection and the full series of the first three (`--max-series`).

### 2. penaltyblog: `devig_agreement.py` -> `devig_agreement.v1.json`, `devig-agreement.md`

penaltyblog 1.14.0 is the independent judge. Its `penaltyblog.implied.calculate_implied(odds, method="power")` and
`method="shin"` (read from the installed source, not from memory) are run beside `power` and `shin` in
`iridium/core/devig.py` on 708 markets: 115 two-way and 593 three-way decimal prices to three places, overround 0.5%
to 12%, favourites up to 97%.

Tolerance: 1e-8 in any fair probability. Iridium stops its bisection when the probabilities sum to 1 within 1e-10
and then renormalises; penaltyblog uses a scipy root finder and does not renormalise.

| Method | Shape | Markets | Max absolute difference | Tolerance |
|---|---|---|---|---|
| power | two-way | 115 | 7.950e-11 | 1e-8 |
| power | three-way | 593 | 5.926e-11 | 1e-8 |
| shin | two-way | 115 | 8.389e-11 | 1e-8 |
| shin | three-way | 593 | 7.321e-11 | 1e-8 |

All four rows are inside the tolerance. Not compared: prices with no vig (Iridium's Shin returns the multiplicative
answer there by design; penaltyblog's solver has no root to find), and the additive and multiplicative methods.
If a later run disagrees, the script exits 1 and the worst case is in the file. `iridium/core/devig.py` is not
changed by anything here.

### 3. SciPy: `clv_bootstrap.py` -> `clv_bootstrap.v1.json`

`scipy.stats.bootstrap` (SciPy 1.18.1) gives the interval the pre-registration fixes in section 5: resample whole
games with replacement, take the mean CLV over the selections drawn, 10,000 resamples, seed 20261121, percentile
95%. The series is cumulative through the end of each UTC day that has a graded row; each point is bootstrapped
afresh from the same seed. A point with fewer than 30 graded rows is flagged `too_few` and still shown. Fewer than
two games gives a mean and no interval.

Two series, never blended:

- `orders`: the pre-registered unit. One paper order per distinct selection (`event_id|market|side`, earliest open),
  in h2h, spreads or totals, opened before the start. Its CLV is the sealed `clv_points` of its linked decision.
  It is graded only when the close is qualified, was fetched at or after the open, and falls in the 60 minutes
  before the start. Every order is accounted for: those left out by the entry rule and those with no usable close
  are counted by reason, and none is scored as 0. The same result is also given with orders at venues that settle
  by another rule left out (addendum 2, a draft with no force).
- `signals`: every `signal_ledger` row with a qualified close. This is a different quantity: Pinnacle no-vig at the
  close minus Pinnacle no-vig when the signal fired. It has no venue price and no fee. It is not the pre-registered CLV.

The rule text: `CLV_PREREGISTRATION_2026-11-21.md`, SHA-256 `18f22e59...ca386`, sections 3 to 6. On this branch
`docs/prereg/` holds only the addendum 2 draft; the published text was read from git commit `46cbfb5`
(`prereg/CLV_PREREGISTRATION_2026-11-21.md`).

What one local database cannot apply, and so is not applied: live environment only, the publication timestamp, the
install exclusion list, and the recompute of the fee and the close from raw pooled Pinnacle snapshots (that is
`iridium/engine/ledger_merge.py` on testers' exports). This file describes one ledger. It is not the test.

### 4. scikit-learn and scoringrules: `calibration.py` -> `calibration.v1.json`

scikit-learn 1.10.0 makes the reliability table (`sklearn.calibration.calibration_curve`, ten equal bins) and the
scores (`brier_score_loss`, `log_loss`). scoringrules 0.12.0 scores the same calls a second time (`brier_score`,
`log_score`); the file records both and whether they agree within 1e-12.

Three forecasts, each against the graded WIN or LOSS (a push is counted and not scored):

- `decisions.market_reference`: Pinnacle no-vig at call time (`decisions.fair_prob`). This is the baseline.
- `decisions.model`: the experimental model (`decisions.model_prob`).
- `signals.pinnacle_at_fire`: Pinnacle no-vig when the signal fired (`signal_ledger.pin_fair_at_fire`).

All ten bins are always listed with `lo`, `hi`, `n`, `forecast_mean`, `observed_freq`. A bin with fewer than 20
calls has `too_few: true`. An empty bin has `n: 0` and null means. Bin i covers (i/10, (i+1)/10]; that is
scikit-learn's edge rule. The app's own table uses [lo, hi), so a forecast exactly on an edge sits one bin higher
in the app.

## What the app already computes, and whether the numbers agree

`compare_app.py` runs the app's own functions on the same database through a read-only stand-in for the store.
Output on the demo database: `docs/qa/model/research/app-agreement.txt`.

| The app has | Function | Agreement on the demo data |
|---|---|---|
| Calibration: Brier, log loss, ten bins with a Wilson range, train and holdout split (`/api/calibration`) | `iridium.engine.research.calibration`, `_score`, `_wilson` | 0 decided decisions in the demo data on both sides. `_score` run on the 28 graded signals gives the same n, Brier (0.2680), log loss (0.7303) and the same four bins to the app's four places. |
| Signal CLV mean and count (`/api/performance`, `/api/ledger`) | `iridium.signals.ledger.Ledger.overall` | 28 graded, mean +0.000210: equal to the last digit. |
| Paper order CLV with a 95% bootstrap range (`/api/performance`) | `iridium.engine.paper.close_report` | 0 qualified closes on both sides. The interval is a different one by design: the app resamples single orders 2,000 times with seed 20261125 and shows none under 30 closes. It is not a game-cluster bootstrap. |
| Track record: mean CLV, t-statistic, Wilson range on the beat rate, Brier at entry and at close (`/api/public-record`) | `iridium.engine.audit_ledger.calls`, `summarize`; `iridium.core.stats.sample_t_stat` | 0 calls in the demo data. Its unit (first eligible decision) is not the paper order, so it is shown beside, not compared. |

So the app has calibration bins in the standard library, and a CLV interval for paper orders only. It has no
game-cluster interval, no CLV interval over time, and no calibration of the signal ledger.

## Tests

`tests/` has 26 tests. They build their own tiny databases and never open a real one.

- Bootstrap: an all-equal sample whose interval is exactly the value; two games (0 and 1) whose interval is [0, 1]
  by listing all four resamples; a four-game sample checked against a plain Python bootstrap with the same seed;
  the entry rule on ten hand-made orders with every one accounted for.
- Calibration: an eight-call ledger where every bin's n, forecast mean and observed frequency, the Brier score and
  the log score are worked out by hand in the comments; the `too_few` flag; agreement with the app's own scorer.
- As-of: hand-worked pairs (before any reference, exactly at one, between two, a tie, a later reference that must
  not be used), DuckDB against the loop on 2,000 random quotes, and a check that a wrong pairing is caught.
- Devig: the agreement table within tolerance, and a market with a known answer.
- Walls: read-only open, refusal of an app checkout's data file, no NaN in a file, the app does not import `research`.

## Not installed, and why

PyMC, ArviZ, statsmodels and XGBoost are not installed. No result here needs them: the interval is a bootstrap
(SciPy), the table and the scores are counting and averaging (scikit-learn, scoringrules), and no model is fitted.
No JSON Schema validator is installed either; a small test checks that each result carries every key its schema
marks as required.

Two things penaltyblog pulled in are worth knowing about. `socks 0` is an empty placeholder package on PyPI with no
code. `wrapper-tls-requests` is an HTTP library that penaltyblog's scrapers use; nothing here imports the scrapers
and no request is made. Both are pinned in `requirements.txt`.

## Limits

- The demo data is synthetic. A number made from it says nothing about any real price.
- Sample sizes on the demo database: 28 graded signals over 15 games, 14 to 22 December 2026; 0 graded paper orders
  (2 open); 0 decided decisions. Every CLV point and every calibration bin there is flagged `too_few`.
- In the demo data every venue quote shares its snapshot time with a Pinnacle quote, so the reference age is always
  0 there. The as-of cases that matter (an older reference, none, a tie) are exercised by the tests, not by the demo.
- No result is described as skill. An interval that excludes zero on a small sample is not evidence of an edge, and
  only the pre-registered analysis of 20 January 2027 is a test.
- `clv_points` is read as sealed. This folder does not recompute a fee or a close.
- The bootstrap treats games as independent. It does not model dependence between games on one slate.
