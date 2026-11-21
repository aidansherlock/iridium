# Iridium beta testers

> This file holds the data-export consent section (IRI-69). If you keep a longer BETA_TESTERS.md for the tester
> hand-out, paste this section into it, word for word, before the first tester runs an export.

## Sharing your paper orders (optional, off unless you turn it on)

**By turning on the Ledger export, you agree that Iridium may write a file of your live paper orders once a week, and that rows you send may be published in a public Ledger as pseudonymous rows that stay in the aggregate even after you turn the export off.**

- **What it is for.** The beta is a pre-registered test of one claim: that Iridium's paper orders beat Pinnacle's closing line after venue fees. Your orders are evidence for or against that claim, whichever way they go.
- **It is off by default.** Nothing is exported until you run `iridium ledger-export --consent on`. That command shows you this text again.
- **Nothing is uploaded by itself.** The export writes a file in `data/exports/`. You decide whether to send it (attach it to the Feedback email or post it in the beta Discord).
- **What a row contains.** The game, market and side, the time the paper order opened, the price and venue fee at the open, the stake, Pinnacle's prices at the open and at the close, the result, the app version, and a random install id made on this PC.
- **What it never contains.** Your name, email, API keys, bankroll, profit, journal (your real bets) or settings.
- **Demo, sample and replay data are never exported.** Only the live paper record is.
- **Every order is included,** whether it won, lost or is still open, so the record cannot be cherry-picked, by you or by us.
- **Turning it off.** `iridium ledger-export --consent off` stops all future exports at once. Rows you already sent stay in the published aggregate, with your install id replaced by a random label. The test's result would be biased if quitters' orders disappeared, so they do not.
- **See what you are sharing.** Open any file in `data/exports/` in a text editor; each line is one order. `iridium ledger-export --status` shows whether the export is on and when it last ran.
