<p align="center"><img src="../iridium/dashboard/static/logo.svg" alt="Iridium" width="330"></p>

# Iridium: product overview

*A research desk for sports prices. It compares every price it can see for one exact contract against a no-vig reference, prices fees and depth at the size you could actually buy, and keeps an auditable record of what it recommended and what happened next. It never places a bet.*

Version 0.11.0, updated November 25, 2026, for an invite-only beta. The sections below are kept apart on purpose: what is **implemented** in the shipped code, what has been **measured** and how, what we **hypothesise**, and what is **roadmap**. Nothing in this document is a return, a hit rate or a user count.

## The problem we are working on

Recreational bettors are shown prices that quietly give the edge back: a displayed line with no size behind it, a prediction-market contract whose fee and tie rule change the payoff, a "closing line value" number that compares different lines or different settlement rules. Most tools show stats or show an EV figure. Few show the fee-adjusted cost at the size the user could actually buy, and fewer grade their own recommendations against the close and the result in a way the user can audit.

## Implemented (in the 0.11.0 source)

* **One exact contract per row.** A selection is `event | market | side | signed line`; every venue quote is matched to that contract, and quotes on another line or another tie rule are shown apart and never compared.
* **The Lens**: discover (board) → inspect (one panel beside the list) → compare (venue ladder priced through the same engine, price ruler) → review risk (exposure before and after this stake, binding cap, freshness limits) → record (the bet you placed yourself) → evaluate (qualified Bet CLV against the Pinnacle close). Filters, list position and the inspected row survive every refresh.
* **Pricing that refuses to guess.** Decided-win probability basis for ties and pushes; venue tie and push rules mapped to cash flows; an unknown settlement rule blocks the stake; Kalshi decimal-string and legacy order books parsed with mirrored NO bids; one reconciled quote at the final size (quantity, average fill, fee at that quantity, total debit, net EV) after exposure limits; the venue is re-chosen at that size.
* **Exposure in three scopes** (actual, paper, planned) that are never added together; scanning opens paper orders and consumes no real risk capacity.
* **Calibration with a declared unit**: one paired observation per decided game, a frozen and versioned holdout, promotion only at 200 or more distinct holdout games with better log loss than the no-vig reference. Repeated scans cannot inflate the sample.
* **Chronological paper replay**: results arrive only after a game ends, overlapping games share capital, a later result cannot change an earlier allocation.
* **Exact-contract watches** (target price, eligibility change) that fire once, expire at kickoff, respect the notification setting, and never place an order.
* **Journal** with corrections history, settlement catch-up after offline days, explicit unresolved states, and a shareable decision snapshot that omits bankroll, name and stake by default.
* **Operations for a small beta**: credit estimate before every live scan and a reserve that blocks a scan that would exhaust the plan; last valid observations retained during upstream failures (shown stale, no stake); redacted diagnostics; local deterministic explanations by default with disclosure when an external model is configured; backup before every schema migration.
* Python 3.10+ standard library only, SQLite, a vanilla ES-module front end, loopback-only local server.

## Measured (and how)

* **Automated tests**: 256 pass on the 0.11.0 source (`python -m pytest -q` in the source repository; the tests are not shipped in the release zip); 23 of them are the round-10 regression tests for the pricing, exposure, calibration, replay, provider-failure, watch, snapshot, backup and presentation paths. Browser checks: 100 interaction checks and 49 feature checks pass against the demo dataset (details in `docs/VALIDATION.md`).
* **Performance on the demo dataset** (Chromium in the QA container): first usable Home render 0.14 s with the intro disabled; Lens panel render 0.12 s; list filtering well inside 200 ms. These are container figures, not a fleet measurement.
* **Calibration and Bet CLV** are reported inside the app per environment with the observation unit, horizon, cohort and sample sizes stated. The demo environment is synthetic and labelled Demo; its figures demonstrate the method, not performance. **No live calibration, CLV or return figure has been measured yet**: the live record starts when beta testers scan.
* **Contrast**: 58 foreground and background pairs computed against WCAG 2.2 AA (`docs/qa/round10/contrast.md`); text pairs pass, decorative borders are documented as exempt.

## Hypotheses (not yet tested)

* Serious recreational bettors will pay for honest, fee-aware comparison across regulated sportsbooks and prediction markets more readily than for picks.
* Recording decisions and grading them against the close builds trust faster than marketing a win rate.
* Prediction-market liquidity in sports keeps growing, so depth-aware pricing matters more each season.
* A small invite-only beta will surface the data-quality and settlement problems that matter before any hosted version is built.

## Roadmap

| Stage | What | Gate to the next stage |
|---|---|---|
| 1 (now) | Invite-only local beta: narrow default league coverage (NFL, NBA, NHL), manual scans, feedback by email or the beta Discord (discord.gg/vU9kkAEnsh), the Lens walkthrough | testers complete the record-and-evaluate loop; the open items in `docs/BETA_RELEASE.md` are closed |
| 2 | Hosted option with authentication and per-user isolation, central scanning under one data licence | a documented regulatory and data-licensing position for a hosted service |
| 3 | Models promoted from the frozen holdout; broader league coverage; premium data | 200 or more distinct holdout games with better log loss than the no-vig reference |

## What it is not

Iridium does not place bets, does not promise returns, and does not hold a licence to offer wagering. Not placing bets is a product decision; it is not a regulatory assurance, and the regulatory position for any hosted version is an open item. Market data is licensed from its providers under their terms, displayed and derived from, never resold.

## Competition

A dated comparison against OddsJam and Outlier, from their official pages, is in `docs/COMPETITORS.md`.

## Honesty clause

Iridium does not promise profits. It promises measurement: every decision is stored, every recommendation is graded, every number has its basis next to it, and the numbers that do not work get quieter on their own.
