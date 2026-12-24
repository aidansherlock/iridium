# Judge: before and after, every route

Before is untouched `master` (`baseline/baseline.json`); after is this branch after the review fixes (`after/after.json`), same script (`measure.mjs`), 24 December 2026. Zero page errors in both runs. The Desk is measured with every contract shown (`?filter=all`).

Targets: at least half of each route's words gone; the panel at most 120 words, 5 blocks, no scrolling at 1440x960; no table cell over two lines; no visible spinner; no bordered cell in the Bets table; Score Parts nowhere.

| State | Words before | Words after | Cut | Half | Result | Cells over 2 lines | Helpers over 5 words | Visible spinners | Score Parts |
|---|---|---|---|---|---|---|---|---|---|
| home@1440 | 355 | 169 | 52% | 177.5 | met | 0 to 0 | 9 to 1 | 0 to 0 | False to False |
| opportunities@1440 | 471 | 237 | 50% | 235.5 | **missed by 1.5** | 14 to 0 | 11 to 11 | 0 to 0 | False to False |
| markets@1440 | 506 | 239 | 53% | 253 | met | 9 to 0 | 6 to 0 | 0 to 0 | False to False |
| research@1440 | 255 | 255 | 0% | 127.5 | **missed by 127.5** | 0 to 0 | 0 to 0 | 0 to 0 | False to False |
| performance@1440 | 149 | 86 | 42% | 74.5 | **missed by 11.5** | 0 to 0 | 1 to 1 | 0 to 0 | False to False |
| record@1440 | 273 | 258 | 5% | 136.5 | **missed by 121.5** | 0 to 0 | 2 to 4 | 0 to 0 | False to False |
| autopsy@1440 | 74 | 54 | 27% | 37 | **missed by 17** | 0 to 0 | 3 to 3 | 0 to 0 | False to False |
| journal@1440 | 713 | 427 | 40% | 356.5 | **missed by 70.5** | 16 to 0 | 8 to 1 | 0 to 0 | False to False |
| guard@1440 | 280 | 225 | 20% | 140 | **missed by 85** | 0 to 0 | 9 to 9 | 6 to 0 | False to False |
| settings@1440 | 551 | 311 | 44% | 275.5 | **missed by 35.5** | 0 to 0 | 13 to 3 | 13 to 0 | False to False |
| markets-open@1440 | 635 | 291 | 54% | 317.5 | met | 10 to 0 | 7 to 1 | 0 to 0 | True to False |
| panel@1440 | 143 | 109 | 24% | 71.5 | met: 109 of 120 words, 5 blocks, 0 px past the fold | 0 to 0 | 4 to 1 | 0 to 0 | False to False |
| panel-details-open@1440 | 1621 | 1452 | 10% | 810.5 | not a target (every disclosure opened by hand) | 6 to 7 | 33 to 25 | 5 to 0 | False to False |
| home@390 | 351 | 167 | 52% | 175.5 | met | 0 to 0 | 9 to 1 | 0 to 0 | False to False |
| opportunities@390 | 404 | 255 | 37% | 202 | **missed by 53** | 0 to 0 | 0 to 0 | 0 to 0 | False to False |
| markets@390 | 451 | 297 | 34% | 225.5 | **missed by 71.5** | 3 to 0 | 0 to 0 | 0 to 0 | False to False |
| research@390 | 207 | 207 | 0% | 103.5 | **missed by 103.5** | 0 to 0 | 0 to 0 | 0 to 0 | False to False |
| performance@390 | 149 | 86 | 42% | 74.5 | **missed by 11.5** | 2 to 0 | 1 to 1 | 0 to 0 | False to False |
| record@390 | 273 | 258 | 5% | 136.5 | **missed by 121.5** | 15 to 0 | 2 to 4 | 0 to 0 | False to False |
| autopsy@390 | 74 | 54 | 27% | 37 | **missed by 17** | 0 to 0 | 3 to 3 | 0 to 0 | False to False |
| journal@390 | 699 | 427 | 39% | 349.5 | **missed by 77.5** | 48 to 0 | 8 to 1 | 0 to 0 | False to False |
| guard@390 | 280 | 225 | 20% | 140 | **missed by 85** | 0 to 0 | 9 to 9 | 6 to 0 | False to False |
| settings@390 | 551 | 311 | 44% | 275.5 | **missed by 35.5** | 0 to 0 | 13 to 3 | 13 to 0 | False to False |
| markets-open@390 | 580 | 349 | 40% | 290 | **missed by 59** | 3 to 0 | 1 to 1 | 0 to 0 | True to False |
| panel@390 | 137 | 110 | 20% | 68.5 | met: 110 of 120 words, 5 blocks, 283 px past the fold | 0 to 0 | 4 to 1 | 0 to 0 | False to False |
| panel-details-open@390 | 1600 | 1431 | 11% | 800 | not a target (every disclosure opened by hand) | 11 to 11 | 33 to 25 | 5 to 0 | False to False |

Bets table cells with a border: 144 before, 0 after (1440).

## Word target missed, by how much

- opportunities@1440: 471 to 237 words, 1.5 over half.
- research@1440: 255 to 255 words, 127.5 over half.
- performance@1440: 149 to 86 words, 11.5 over half.
- record@1440: 273 to 258 words, 121.5 over half.
- autopsy@1440: 74 to 54 words, 17 over half.
- journal@1440: 713 to 427 words, 70.5 over half.
- guard@1440: 280 to 225 words, 85 over half.
- settings@1440: 551 to 311 words, 35.5 over half.
- opportunities@390: 404 to 255 words, 53 over half.
- markets@390: 451 to 297 words, 71.5 over half.
- research@390: 207 to 207 words, 103.5 over half.
- performance@390: 149 to 86 words, 11.5 over half.
- record@390: 273 to 258 words, 121.5 over half.
- autopsy@390: 74 to 54 words, 17 over half.
- journal@390: 699 to 427 words, 77.5 over half.
- guard@390: 280 to 225 words, 85 over half.
- settings@390: 551 to 311 words, 35.5 over half.
- markets-open@390: 580 to 349 words, 59 over half.

## Why the misses stand

- The review found the first cut had hidden privacy and harm notices, interval labels and row state in tooltips. Those words are back (commit `01d21b7`), which moved Desk, Settings, Autopsy, Bets and the phone Markets over the line.
- Record keeps its ledger open, because the ledger is what that screen is for. Closed, it measures 128 against a target of 136.
- Research cannot reach half while every price keeps its source and age.
- Guard's rule explanations and helpline were left word for word.
- Performance is 12 over: the rest is controls, tiles and the sample-size notice.
