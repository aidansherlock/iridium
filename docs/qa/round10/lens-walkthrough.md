# The Lens in ninety seconds (investor walkthrough script)

Run against the demo dataset: `IRIDIUM_DB=data/demo.sqlite python -m iridium scan --demo && IRIDIUM_DB=data/demo.sqlite python -m iridium presentation seed && IRIDIUM_DB=data/demo.sqlite python -m iridium serve`. Every screen says **Demo** (synthetic data); no figure here is a performance claim.

The recording `lens-walkthrough.webm` predates the restored dark surfaces (2026-10-31): its canvas and panels are lighter than the shipped build; the flow is unchanged.

| Time | Screen | Say | Point at |
|---|---|---|---|
| 0:00–0:10 | Home | "Iridium is a research desk for sports prices. It never places a bet. The first screen leads with what is usable now, the month's journal P&L, actual exposure and how fresh the data is." | the four cards; the Demo badge |
| 0:10–0:20 | Opportunities | "One exact contract per row: game, side, signed line. The status badge says whether it is eligible, priced out or stale, and why." | a Watch Price row's reason; the Actual Exposure card |
| 0:20–0:35 | Lens, Prices | "Select a row and the Lens opens beside the list. The ruler puts the quote, the no-vig price and the break-even after fees on one scale. The ladder prices every venue for the *same* contract through the same engine; a different line or tie rule is shown apart." | the price ruler; a Kalshi row's fee and size |
| 0:35–0:50 | Lens, Risk | "This is what changes the decision: the minimum price for value, the freshness limits, and exposure before and after this stake from the same allocation the board uses. Here the per-game cap binds, so the stake is reduced and re-quoted." | Actual Exposure Before / After; "limited by the event cap" |
| 0:50–1:05 | Lens, Risk (watch + snapshot) | "A watch pins a target price or an eligibility change to this exact contract. It fires once, expires at kickoff and never places an order. The snapshot freezes the decision for sharing; bankroll, name and stake stay out unless you include them." | add a watch; Copy Text |
| 1:05–1:20 | Record Bet, Journal | "You record the bet you placed yourself, at the price you took. Corrections are kept. Settlement catches up after a day offline." | Save To Journal; the Audit Trail |
| 1:20–1:30 | Performance, Bet CLV | "Every recorded bet is graded against the Pinnacle close for the same line, and the ones that cannot be qualified say why. Signal CLV is reported separately, and the model stays experimental until a frozen holdout of 200 games says otherwise." | the Not Qualified reasons; Model (Experimental) |

Close: "What you have seen is measurement. The live record starts when the first beta tester scans."
