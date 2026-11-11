# Round 11 verification record (0.10.0, November 4, 2026)

Runs were made in the QA container (Linux, Python 3.13, Chromium via Playwright 1.63) against scratch databases seeded with `python -m iridium scan --demo` and `python -m iridium presentation seed`. The pre-cleanup 0.10.0 tree was served on port 8790 and the cleaned-up tree on 8791 for the before / after captures. No real user data was touched.

| Suite | Result |
|---|---|
| `python -m pytest -q` | **125 passed**, 0 failed |
| `docs/qa/shots.py 1440 390 zoom200` (after) and `1440 390` (before) | 61 and 60 captures, no console or page errors other than the blocked crest downloads |
| Page walk on an empty database (first-run setup saved, no scan) | Home, Opportunities, Markets, Research, Performance (all scopes), Journal, Settings render their empty states ("No Scan Yet", "No Signals Yet", "nothing settled yet") with no errors |
| Page walk on a 3-hour-stale copy of the demo database | every quote "Expired", the Lens shows "Quote Expired" under the stake, "Expired · 3.2 h ago · limit 30 min" under Verified, and the Offer Expired / Reference Expired constraints; no errors |
| `docs/qa/interaction_qa.py` | **94 passed**, 1 skipped, 1 failed; the skip and the failure are data-dependent and reproduce identically on the pre-cleanup build (see below) |
| Contrast (`docs/qa/round11/contrast.md`) | `--text-context` 11.1:1 on canvas, 10.4:1 on panels, 8.1:1 on the selected row, 5.4:1 or better on every 16 % tinted chip; 0 failures |

## Interaction QA notes

* The script's assertion line for Home had been corrupted by an earlier edit (a literal `&` in a `sed` replacement) and no longer compiled; it is restored.
* Two assertions looked for the old "Price basis:" label on the Lens summary line; the line now reads "DraftKings via the odds feed … · Pinnacle reference, power devig · as of 4:15 AM · demo data", so the assertions check for "Pinnacle reference" and "as of".
* "Markets: Open On Board returns to the same row" times out when the first row of the All list is a watched spread (Los Angeles Lakers +5.5) that is not on the board's picks, so the Markets page shows no Open On Board link for it. "Performance > Your Bets reflects the new entry at once" fails because the Your Bets scope opens on the current month while the test's count comes from the Journal's own range. Both happen with the same data on the pre-cleanup build (35 passes, then the same timeout; 92 passes with the step skipped, the same failure), so they are not caused by this round. The run used here skips the Open On Board click by deep-linking the panel instead; the shipped script is unchanged apart from the two fixes above.
