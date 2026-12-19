# DRAFT, not published. Addendum 2 to the Iridium CLV pre-registration: orders at venues that settle by a different rule

**Status:** a draft for Aidan to approve, edit or reject. It has no force until he publishes it with a timestamp.
**Timestamp (UTC):** `to be set at publication`
**Amends:** `CLV_PREREGISTRATION_2026-11-21.md`, SHA-256 `18f22e5941ebc64f4bd9506518927d9af390338394726a94ad35653ab0bca386`. That file is unchanged. Addendum 1 is unchanged.
**Changes:** one rule is added to section 4, "Rows that enter the test". Nothing else changes. That includes the hypothesis, the metric, the close and its 60-minute window, the dedupe key, the entry policy, n ≥ 300, the freeze, the bootstrap, the labels and the kill check.

## 1. What was found

An error in how the software under test compared prices, found on 19 December 2026.

- Section 2 measures each order against Pinnacle's closing price for "that market". It assumes the order and the close are the same bet.
- For NHL totals they were not always the same bet. Some European books settle the total on regulation time (60 minutes). Pinnacle's listed total counts overtime and the shootout. A game level after 60 minutes adds a goal to Pinnacle's total and none to theirs, so the regulation Over is the less likely bet and pays more.
- Iridium compared the two as one bet. On the scheduled scan of 27 November 2026 16:00 UTC it opened six paper orders on Over 6.5, five at `onexbet` and one at `unibet_nl`, at prices of 2.14 to 2.27 while Pinnacle and every US book priced the same line at 1.80 to 1.93.
- Published rules read on 19 December 2026: 1xBet (rules section 10.30) and Coolbet (sport rules 3.20) settle the plain total on regular time. Pinnacle, DraftKings, FanDuel, BetMGM, Caesars and Kalshi count overtime. For `unibet_nl`, `marathonbet` and `tipico_de` the rule could not be confirmed; their stored prices sit 5 to 6 probability points from Pinnacle in 85% to 100% of games, like a regulation line.
- Evidence and method: `docs/audit/SETTLEMENT-BASIS-2026-12.md`.

## 2. The corrected rule

A row enters the test only if, in addition to every section 4 condition:

- its venue's settlement basis for that sport and market is **known and the same as Pinnacle's**, wherever venues are known to settle on different periods of play. On the date of this addendum that is NHL totals.

The settlement basis is the registry `iridium/markets/settlement.py` as committed with this addendum: `incl_ot`, `regulation` or `unknown`, each entry from a rule that was read. A row whose venue is `regulation` or `unknown` there is **not comparable**. It leaves the test the same way a market outside `h2h`, `spreads`, `totals` does: it is not counted in n, in the mean or in close coverage, and it is reported as a separate, labelled series.

Fixed in advance:

- **The registry is frozen for this test at publication.** A rule read later is reported as a note. It does not move a row in or out.
- **Dedupe.** Section 4's dedupe runs first, unchanged. If the representative order of a key is not comparable, the key is not comparable, even when another tester's order on the same key is. (Decision for Aidan: the alternative is to let the earliest comparable order represent the key. This draft keeps the published dedupe untouched.)
- **The software changed on the same day** (policy version `decision-policy/4`): it no longer sizes or opens such an order. Rows record their policy version, and the pre-registration's rule that testers' versions are part of the product being tested stands.

## 3. Reporting

The 21 December and 20 January reports each give the full result under both rules, each labelled:

- the original rule: the pre-registration and Addendum 1 as published, with every such order graded against the Pinnacle close;
- this addendum: those orders not comparable.

The label decided under this addendum is reported beside the label under the original rule. Neither replaces the other. `python -m iridium ledger-merge --both-rules` writes both for every selection.

## 4. What had been computed before this timestamp

Stated so a reader can check it. This addendum was drafted after these numbers were seen, which is why both rules are reported.

- **Install `3f60c71a-c1c2-44f0-86de-2289c26ee63a`** (the author's; its scheduled-window orders are in the main series under Addendum 1). Exports of 27 November and 13 December 2026: 7 paper orders. The six NHL orders above were opened at 16:06 UTC on Friday 27 November, inside a scheduled window.
- Under the original rule: 4 of the 6 are close-graded, at +4.47, +5.55, +6.29 and +6.38 points, mean +5.67. Two have no qualified close.
- Under this addendum: all 6 are not comparable. No selection from this install is graded.
- No tester export had been merged or read when this draft was written.
