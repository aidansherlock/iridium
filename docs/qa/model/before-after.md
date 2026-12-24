# Judge: before and after, every route

Before is untouched `master` (`baseline/baseline.json`); after is this branch (`after/after.json`), same demo data, same script (`measure.mjs`), 24 December 2026. Zero page errors in both runs.

Target for words: at least half gone. The panel has its own targets: 120 words, 5 blocks, no scrolling at 1440x960.

| State | Words before | Words after | Cut | Half target | Result | Cells over 2 lines, before to after | Helpers over 5 words, before to after | Spinners shown | Bordered cells, before to after |
|---|---|---|---|---|---|---|---|---|---|
| home@1440 | 355 | 156 | 56% | 177.5 | met | 0 to 0 | 9 to 1 |  |  to  |
| opportunities@1440 | 471 | 226 | 52% | 235.5 | met | 14 to 0 | 11 to 0 |  |  to  |
| markets@1440 | 506 | 238 | 53% | 253 | met | 9 to 0 | 6 to 0 |  |  to  |
| research@1440 | 255 | 253 | 1% | 127.5 | **missed by 126** | 0 to 0 | 0 to 0 |  |  to  |
| performance@1440 | 149 | 149 | 0% | 74.5 | **missed by 74** | 0 to 0 | 1 to 1 |  |  to  |
| record@1440 | 273 | 256 | 6% | 136.5 | **missed by 120** | 0 to 0 | 2 to 4 |  |  to  |
| autopsy@1440 | 74 | 34 | 54% | 37 | met | 0 to 0 | 3 to 1 |  |  to  |
| journal@1440 | 713 | 415 | 42% | 356.5 | **missed by 58** | 16 to 0 | 8 to 1 |  |  to  |
| guard@1440 | 280 | 222 | 21% | 140 | **missed by 82** | 0 to 0 | 9 to 9 |  |  to  |
| settings@1440 | 551 | 275 | 50% | 275.5 | met | 0 to 0 | 13 to 0 |  |  to  |
| markets-open@1440 | 635 | 302 | 52% | 317.5 | met | 10 to 0 | 7 to 1 |  |  to  |
| panel@1440 | 143 | 116 | 19% | 71.5 | met (120) | 0 to 0 | 4 to 1 |  |  to  |
| panel-details-open@1440 | 1621 | 1459 | 10% | 810.5 | not a target (Details opened by hand) | 6 to 10 | 33 to 25 |  |  to  |
| home@390 | 351 | 154 | 56% | 175.5 | met | 0 to 0 | 9 to 1 |  |  to  |
| opportunities@390 | 404 | 181 | 55% | 202 | met | 0 to 0 | 0 to 0 |  |  to  |
| markets@390 | 451 | 276 | 39% | 225.5 | **missed by 50** | 3 to 0 | 0 to 0 |  |  to  |
| research@390 | 207 | 205 | 1% | 103.5 | **missed by 102** | 0 to 0 | 0 to 0 |  |  to  |
| performance@390 | 149 | 149 | 0% | 74.5 | **missed by 74** | 2 to 2 | 1 to 1 |  |  to  |
| record@390 | 273 | 256 | 6% | 136.5 | **missed by 120** | 15 to 12 | 2 to 4 |  |  to  |
| autopsy@390 | 74 | 34 | 54% | 37 | met | 0 to 0 | 3 to 1 |  |  to  |
| journal@390 | 699 | 415 | 41% | 349.5 | **missed by 66** | 48 to 0 | 8 to 1 |  |  to  |
| guard@390 | 280 | 222 | 21% | 140 | **missed by 82** | 0 to 0 | 9 to 9 |  |  to  |
| settings@390 | 551 | 275 | 50% | 275.5 | met | 0 to 0 | 13 to 0 |  |  to  |
| markets-open@390 | 580 | 340 | 41% | 290 | **missed by 50** | 3 to 0 | 1 to 1 |  |  to  |
| panel@390 | 137 | 117 | 15% | 68.5 | met (120) | 0 to 0 | 4 to 1 |  |  to  |
| panel-details-open@390 | 1600 | 1438 | 10% | 800 | not a target (Details opened by hand) | 11 to 11 | 33 to 25 |  |  to  |

## Targets missed, by how much

- research@1440: 255 to 253 words, 126 over half.
- performance@1440: 149 to 149 words, 74 over half.
- record@1440: 273 to 256 words, 120 over half.
- journal@1440: 713 to 415 words, 58 over half.
- guard@1440: 280 to 222 words, 82 over half.
- markets@390: 451 to 276 words, 50 over half.
- research@390: 207 to 205 words, 102 over half.
- performance@390: 149 to 149 words, 74 over half.
- record@390: 273 to 256 words, 120 over half.
- journal@390: 699 to 415 words, 66 over half.
- guard@390: 280 to 222 words, 82 over half.
- markets-open@390: 580 to 340 words, 50 over half.
