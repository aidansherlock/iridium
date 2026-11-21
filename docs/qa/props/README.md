# Props board: browser check (Round 17, Phase 7)

`check.mjs` loads one demo NFL game and one demo NHL game on a fresh private demo instance, at 1440 x 900 and at 390 x 844, and judges the props board on the Lineups tab:

* every rendered prop price carries `data-as-of` (the book's clock), its fetch time, both clocks in words and a freshness chip;
* every Yes/No row has two cells, each a price or the words "not offered" (a missing No side names the venue and the time);
* every venue row has a fee (or "fee unknown") and a settlement chip, and the chip opens the rule in plain language;
* no hit rate appears without its count, on the board, on the player page or in its supporting-stats table ("33% (4/12)");
* the model row shows the venue price as American odds, the fair probability with its source, the edge in points and when the price was updated;
* a one-sided market says it has no fair price; line history shows the open, each change and the latest per book;
* the board keeps its data and its open sections when the page re-draws itself; nothing overflows sideways; no script error.

```
set IRIDIUM_DATA_DIR=<an empty folder>  &  set IRIDIUM_DEMO=1  &  set IRIDIUM_PORT=8799  &  set LICENSE_MODE=personal
python -m iridium serve
node docs/qa/props/check.mjs http://127.0.0.1:8799
```

Result on 2026-11-21 (commit 1bd6567 plus this file): **61 of 61 checks passed**, desktop and phone, zero script errors. Screenshots: `board-desktop.png`, `board-phone.png`.

Not covered by this check: a live (non-demo) board, graded results on a finished game (graded rows are checked in `iridium/tests/test_prop_grading.py`; the board shows them from the same data), and the older browser suites in `docs/qa/*`, which were not re-run after the hit-rate text changed from "62%" + "5/8" to "62% (5/8)".
