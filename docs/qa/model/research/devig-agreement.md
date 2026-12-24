# Devig agreement: Iridium against penaltyblog

Generated 2026-12-24T03:41:40+00:00 by `research/devig_agreement.py`. iridium/core/devig.py power and shin (bisection, stops at a sum within 1e-10 of 1, then renormalises) against penaltyblog 1.14.0 penaltyblog.implied.calculate_implied(odds, method='power'|'shin') (scipy ridder root, no renormalising).

Grid: 708 markets (a price grid generated in the script (no ledger data): two-way and three-way decimal prices to three places, overround 0.5% to 12%). Tolerance: 1e-08 in any fair probability.

| Method | Market shape | Markets | Max absolute difference | Tolerance | Within tolerance |
|---|---|---|---|---|---|
| power | two-way | 115 | 7.950e-11 | 1e-08 | yes |
| power | three-way | 593 | 5.926e-11 | 1e-08 | yes |
| shin | two-way | 115 | 8.389e-11 | 1e-08 | yes |
| shin | three-way | 593 | 7.321e-11 | 1e-08 | yes |

Result: every method agrees within the tolerance on every market of the grid.

Worst case per row (decimal prices):

- power, two-way: prices [32.362, 1.001], difference 7.950e-11
- power, three-way: prices [19.608, 9.804, 1.153], difference 5.926e-11
- shin, two-way: prices [19.9, 1.047], difference 8.389e-11
- shin, three-way: prices [19.802, 19.802, 1.1], difference 7.321e-11

Limits: the grid holds prices with a positive overround only. With no vig Iridium's Shin returns the multiplicative answer by design and penaltyblog's solver has no root to find, so that case is not compared. The additive and multiplicative methods are not part of this check.
