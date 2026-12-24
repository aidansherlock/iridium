# Five-person test: does the panel answer in five seconds?

For Aidan to run with five people who bet. Nobody's answers are written here in advance, and none were simulated.
The test checks one sentence from the brief: a bettor opens any contract and within five seconds, without reading a
paragraph, knows whether the price is good, what the line did to get here, and how easily the edge disappears.

## Who

Five people who place sports bets at least monthly. At least two who use a sportsbook only, and at least one who has
used Kalshi or Polymarket. None of them should have seen this desk before. Do not coach them on the terms.

## Setup (about 5 minutes, once)

1. Start the demo on a private port, never on your live data:
   `IRIDIUM_DATA_DIR=<an empty scratch folder> IRIDIUM_DEMO=1 ODDS_API_KEY="" python -m iridium presentation seed`,
   then `python -m iridium scan --demo`, then `python -m iridium serve --port 18940`.
2. Open `http://127.0.0.1:18940/#/opportunities` in a 1440 wide window. For one of the five, use a phone-sized window (390 wide).
3. Have a stopwatch and the answer sheet below. Record the screen if the person agrees.
4. Tell each person: "This is made-up demo data. I am testing the screen, not you. Say what you see out loud."

## Tasks

Each task starts when you say "go" and they click the row. Stop the clock when they give an answer, right or wrong.
Do not help. Write down their words.

| # | You say | What they must find | Pass if |
|---|---|---|---|
| 1 | "Open the first row. Is this price good or bad, after fees?" | The verdict line: the signed percent after fees | Correct sign within 5 seconds |
| 2 | "Where is this price compared with Pinnacle's?" | The spectrum: the offered dot against the Pinnacle no-vig mark | Says cheaper or dearer than Pinnacle correctly within 5 seconds |
| 3 | "What did the line do to get here?" | The chart and its one sentence | Describes direction and roughly how much within 5 seconds, without naming a cause the screen does not give |
| 4 | "If the price gets one step worse, is it still worth it?" | The price strip and the break-even | Correct yes or no within 5 seconds |
| 5 | "Which other place has the next best price?" | The venue rows | Names the second row within 5 seconds |
| 6 | "Click that place. What changed?" | Verdict, chart and strip update in place | Notices the verdict changed, and the list did not jump |
| 7 | "How old is this price, and who is it from?" | Source and age on the verdict line and each row | Names both within 5 seconds |
| 8 | (exchange user only) Switch the scope to "US markets", open a moneyline row. "How much can you buy before it stops being worth it?" | The Execution block | Finds the level where net value turns negative |
| 9 | "What does the grey band mean?" | The band label: the range across devig methods | Does NOT call it Iridium's estimate or a confidence interval. Record their words exactly |
| 10 | "Where would you look for the fee, the stake and the rules?" | The Details disclosure | Opens Details within 10 seconds |

Then two open questions, no clock:

- "Was there anything on this panel you had to read twice?"
- "Was there anything you expected to see and did not?"

## Answer sheet (one per person)

| Task | Seconds | Their words | Pass / fail | What they looked at first |
|---|---|---|---|---|
| 1 | | | | |
| 2 | | | | |
| 3 | | | | |
| 4 | | | | |
| 5 | | | | |
| 6 | | | | |
| 7 | | | | |
| 8 | | | | |
| 9 | | | | |
| 10 | | | | |

## Reading the result

- The brief's bar is tasks 1, 3 and 4 inside five seconds. If three of five people miss the same one, that block needs rework before anything else.
- Task 9 is a safety check, not a speed check. If anyone reads the band as a prediction, the label is wrong and should change.
- Task 3: if anyone says why the line moved ("sharp money", "injury news"), write it down. The screen gives no cause, and a block that invites one needs a plainer sentence.
- Five people find most large problems and few small ones. Treat this as a check for big misses, not as proof the panel works.
