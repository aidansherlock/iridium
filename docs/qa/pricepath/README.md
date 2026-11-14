# Research price-and-value chart (Apache ECharts 6.1.0)

Research > game > Markets > Price History, and Enhance Chart (from Research and from Markets), now draw one chart:
the selected book's break-even (cyan steps), Iridium's model win probability (violet steps), Pinnacle no-vig (dashed),
and below it the estimated EV per $100 staked, on one time cursor.

Code: `iridium/engine/pricepath.py` (records), `GET /api/pricepath/{event_id}?market=&side=`,
`iridium/dashboard/static/js/pricepath.js` + `css/pricepath.css`, ECharts in `static/vendor/echarts/` (licence files beside it).
Every figure in the tooltip, the plotted points and the View Observations table comes from one function, `valueAt(model, time)`.

## What real Iridium records support today

| Series | Recorded history? | Where it comes from | Limits |
|---|---|---|---|
| Selected book, break-even (cyan) | Yes, for every book, back to the first scan of the game | `quotes` table: one row per book, side and line per capture, with the book's own clock (`source_ts`), Iridium's capture time and the open / suspended status | Resolution is the scan interval: a price that moved and moved back between two scans was never seen. The feed is decimal odds, so the American figure is derived from it, not the book's original text. A book that drops out of the feed shows as a "Not Quoted" gap; "Suspended" appears only when the feed says so. |
| Pinnacle no-vig (dashed) | Yes, wherever Pinnacle quoted every side at that line | Recomputed on read from the stored Pinnacle quotes with the configured de-vig method (the same market view the board uses) | Not stored as its own record. When Pinnacle is missing the chart shows no benchmark; the semi-sharp and consensus fallbacks are never drawn under the Pinnacle name. |
| Iridium model, win probability (violet) | Only from now on | New `model_forecasts` table: every scan stores each side's forecast with the time it became available, the exact line, the basis (P(win \| decided)), status and input completeness | Before this change a forecast was kept only when the selection made the board (`decisions.model_prob`); those rows are still read. Everything earlier is blank and labelled as such. There is no model version number in the code: the app version and the status ("experimental") are shown instead. |
| Estimated EV per $100 (lower plot) | Wherever a quote and a forecast for the same exact line both existed | Derived, never stored: the board's pricing engine (`bridge._ev_and_plan`: venue fees, tie rules, push refund) re-prices each stored quote | Same coverage as the forecast. Indicative venue prices and unknown fees show EV as unavailable. |

Not covered: player props (only the current props quotes are cached, there is no per-capture history), periods other than
the full game, and any forecast issue time separate from the time Iridium stored it (for the built-in model they are the same moment).

Demo data: a demo game's first scan writes about seven synthetic captures into the past, but forecasts exist only from real scans,
so the violet line and EV start at the first scan. Demo forecasts can jump between scans because the demo provider rebuilds its
team profiles; that is the synthetic data, not the chart.

## Worked example

The "Worked Example" link under the chart loads labelled fixture cases (made-up books and prices, tagged Fixture) through the same
endpoint and code: fixed 51% forecast with -110 / +100 / +105, forecast-only update, late-arriving quote, suspended market,
exact-line change (Over 8.5 to Over 9), no-vig benchmark without a forecast, single snapshot with an undated forecast.

## Checks

- `python -m pytest iridium/tests/test_price_path.py` : the records and the published table (6 tests).
- `node docs/qa/pricepath/qa.js 1360 900` (also `390 844`, `820 1100`) : 72 browser checks against a private demo instance on
  port 8797 (`IRIDIUM_DATA_DIR=<scratch> IRIDIUM_DEMO=1 ODDS_API_KEY= python -m iridium serve --port 8797`, then one demo scan);
  outside requests are blocked for the whole run. `lib.js` holds the path to `playwright-core` and launches the installed Edge.
- `packaged.js` : the same chart from an unzipped `make_release.py` build on port 8796, offline.
- `pricepath-walkthrough.webm` : book switch, historical inspection, zoom, then the worked example and its table (made by `record.js`).
