# Round 10 verification record (0.10.0, October 31, 2026)

All runs were made in the QA container (Linux, Python 3.13, Chromium via Playwright 1.63) against a scratch database seeded with `python -m iridium scan --demo` and `python -m iridium presentation seed`. No real user database was touched.

## Exact test outcomes

| Suite | Result |
|---|---|
| `python -m pytest -q` | **125 passed**, 0 failed, 0 skipped (0.9.0: 102) |
| `iridium/tests/test_round10.py` | 23 passed: exposure scopes, calibration unit and frozen holdout, decided-basis probability and push payoff, settlement gate, chronological replay, quote at size, allocation re-quote, Kalshi fixed-point and legacy books, Bet CLV qualification, backup before migration, interrupted migration, CLI backup, credit estimate and reserve (409), retained observations, unresolved states, diagnostics redaction, external packet, watches (dedupe, replace, trigger once, expiry, cancel), watch notification setting, snapshot omissions, freeze and backup routes, presentation seed and reset, overview page |
| `docs/qa/interaction_qa.py` | **95 passed**, 0 failed (reveal timing, system reduced motion respected by default, Motion: Full override, keyboard on the board and the panel, dialogs, text handling, request race, deep links, the connected workspace, 360 px flow, 200 % zoom, token-less mutation refused) |
| Round-10 feature smoke (43 checks, 1440 and 390) | **43 passed** (listed in `docs/CHANGES.md` → Round 10 → Verification) |
| Accessible-name sweep (7 pages × 2 widths) | 0 unnamed controls, 0 images without alt, 0 unlabelled SVGs |
| `docs/qa/shots.py` at 1920, 1440, 1024, 768, 390, 360 and 200 % zoom | 209 captures, no console or page errors other than the blocked crest downloads (the container cannot reach ESPN's CDN; the UI shows monograms) |

## Measured performance (demo dataset, Chromium)

| Measure | Result | Target |
|---|---|---|
| First usable Home render, intro off, cached workspace | 0.14 s | < 2 s |
| Lens panel render after selecting a row | 49 ms | < 200 ms |
| Status filter (Research Only → Watch → All) | 16–18 ms | < 200 ms |
| Back navigation after Performance → Journal | lands on Opportunities with the list intact | workflow round trip |
| Background polling | unchanged one-minute status refresh; automation off by default | no aggressive polling |

Figures are from one machine; they bound the interface cost, not network latency to providers.

## Accessibility

* Contrast: 58 pairs computed in `contrast.md`; text pairs meet WCAG 2.2 AA; decorative borders documented as exempt from 1.4.11.
* Keyboard: roving tabindex on the Lens and Performance tablists; focus returns to the row on Escape; the Lens tab regains focus after a re-render (`roveTabs`).
* Motion: the system preference is respected by default; Settings → Motion offers System / Full / Reduced; the reduced alternative is the still composition (`intro-reduced-motion.webm`).
* Touch: 44 px minimum on coarse pointers for tabs, ladder rows, watch and snapshot controls, chips and switches.

## Recordings and captures

* `intro.webm` (full reveal, fresh launch), `intro-reduced-motion.webm`, `lens-walkthrough.webm` (discover → inspect → compare → risk → watch → snapshot → record → journal → Bet CLV → back).
* Before (0.9.0) / after (0.10.0) composites: `docs/qa/before-after/round10/` (desktop home, opportunities, panel, risk, history, performance, journal, settings, markets; phone home, opportunities, panel, settings).
* The 90-second script: `lens-walkthrough.md`.

## Not verified here

* Live provider behaviour with a real Odds API key (no key in the container); provider timeouts, invalid schemas, exhausted quotas and empty responses are covered by the unit tests with fake providers.
* Install on Windows and macOS (documented, not executed here).
