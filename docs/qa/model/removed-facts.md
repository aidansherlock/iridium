# Every fact removed from view, and where it lives now

Screen cuts of 23 December 2026 (commits `b8726be`, `3b67cdc`, `815a6cb`, `de256ad`). The panel, the chart, the first
Settings pass, Score Parts, Record, Performance and the intro are in `removed-facts-panel-and-early-cuts.md`.

"Tooltip" means a `title` attribute. A phone cannot open a tooltip, so a fact whose only home is a tooltip is marked
**(touch: none)** and is, on a phone, removed. Those are listed again at the end for Aidan to rule on.

## Desk (`pages/opportunities.js`)

| Before | Now |
|---|---|
| Hidden screen-reader text "Price details: X, market, A at B" in each row | The row button's `aria-label` |
| Market word (Moneyline, Spread, Total) in Simple rows | Tooltip on the contract cell, the row's `aria-label`, and the panel header. Pro mode keeps it in the sub-line |
| Kickoff time, league, full team names, scope | Tooltip on the contract cell, and the panel header |
| Heading notes "Sorts by kickoff", "Venue", "No-vig probability", "After fees" | Tooltips on the headings **(touch: none)** |
| Heading "Fair value" with "Pinnacle" in every row | Heading reads "Pinnacle no-vig" when every row's source is Pinnacle. If any row has another source the heading reads "No-vig" and every row names its source |
| Heading "Edge & stake" | "Net EV" |
| "Stale quote · Rescan" | "Stale quote". The price line still reads "DK · 59m · stale" |
| Caption "one matched contract per row" | Tooltip on the caption **(touch: none)** |
| "was <old status>" under the status chip | The chip's tooltip, and the panel |
| Pro status cell "needs -102 or better" | The cell's tooltip, and the panel's price strip (break-even) |
| Strip captions "Risk headroom left", "Of the $150 Cap", "Actual logged risk", "2 pending bets" | "Risk headroom", "of $150", "Logged risk" (tooltip keeps the explanation), "2 pending" |
| Phone card: league and kickoff, market, No-Vig figure | The panel |
| Phone card: "Stake 0" when there is no stake | Removed: it showed 0 for an unknown stake. A real stake still shows |
| Phone card: age "42 min" | "42m" |
| Phone card: the beginner sentence ("Price is 42 min old, too stale to bet") | The status chip and the panel. The slot call was removed from the card |

## Home (`pages/home.js`)

| Before | Now |
|---|---|
| Profile line: books list, "N games in view", "1u $10" | Tooltip on the line **(touch: none)**; books and unit are in Settings |
| "On the watch list · mostly price stale" | "10 watching", full text in tooltip |
| Buttons "View watch list", "Review last scan", "View board" | "Watch list", "Last scan", "Board" |
| P&L card: "· Journal", ROI, pending count | Tooltip. The record "8-6" stays. ROI is in the month card |
| Exposure card "Actual exposure", pending count, "Paper $12 kept apart" | "At risk"; the rest in a tooltip **(touch: none for the paper figure)**. "$60 of $150 left" stays. Unknown exposure still says unknown |
| Scan card timestamp | Tooltip; also in the top bar |
| "Since last scan" | "Since scan" |
| "Scan to load today's games." | Removed: the Scan button is beside it |
| Month card "December 2026 · By placement date", units, "$380 staked" | Tooltips; the Bets page shows all three |
| Month card stat "At risk (Journal) $90, 2 pending" | Removed: it repeats the exposure card |
| Chart caption "Cumulative P&L", best and worst day, drawdown, streak | Tooltip on the chart **(touch: none)**; the Bets page shows the chart with its figures |
| "Open journal", "Open opportunities", "Record bet", "All bets" | "Open", "Open", "Record", "All", each with the long name as `aria-label` |
| Today's board: "· Nothing eligible", "All expired" | Removed: each row's status chip says it |
| Today's board: market, kickoff, full book name | Row tooltip; book shown as its short code ("DK +143"). The Desk shows all three |
| Up next: two monograms per row, full names, league, "move 35" | Name is "PHI @ DAL"; the rest in the row tooltip. Markets shows all of it |
| Recent bets: event label, date, venue, odds | Row tooltip; the Bets page shows all four |
| The word "profit" on settled bets | Removed: the Win or Loss chip and the sign say it. "at risk" stays on open bets |

## Settings, second pass (`pages/settings.js` and its slots)

| Before | Now |
|---|---|
| Headings (long forms) | "Venues", "Bankroll", "Display", "Data feed", "Workspace" |
| Group labels "Venue preset" and the second "Bankroll" | Removed from view; the radio group keeps its `aria-label` |
| "Stake size", "Exposure caps (% Of bankroll)" | "Stake", "Caps (%)" with tooltip |
| Preset names (long) | "US markets", "US books + markets", "Custom"; long name in tooltip. The Individual venues list shows what each covers |
| "27 Selected", "Default board scope" | "27", "Default scope" |
| "Saving costs no credits" | Tooltip on that label; the save toast also says it |
| Field labels (long forms) | "Unit ($)", "Goal ($)", "Total", "Name", "Kelly", "Max bet (%)", "Tax rate (%)", "Min edge (%)", "API key", each with its long form as tooltip |
| "Discord webhook", "ntfy topic", "Order size (Contracts)", "Edge buffer (% EV)" | Shortened, no tooltip. The units "(Contracts)" and "(% EV)" have **no home** on the Settings page |
| Kelly options "One-eighth Kelly" and so on | "One-eighth", "Quarter", "Half" beside the label "Kelly" |
| Summaries "How A Stake is sized", "Secondary leagues (Advanced)", "Providers and setup" | "Stake sizing", "More leagues", "Providers". Contents unchanged |
| Display: '"?" Next to metric names', "Off holds it still", "Auto (System)" | '"?" by metrics', tooltip, "Auto" |
| Alerts: "After each scan", "When A Watch triggers", "Send test notification" | "Each scan", "On trigger", "Send test" with tooltip |
| Workspace helpers: "Saved to data/backups", "Opens your mail app", "Never your records", "Costs no credits", "Limited books leave the board", "Free at the-odds-api.com", "Schema v9" | Tooltips on their buttons **(touch: none)**. "Never your records" and "Limited books leave the board" are the two that tell the user what a button will do to their data |
| Next scan (live mode): the credits sum | Tooltip. "blocked by the reserve" stays in words. Not seen on demo data |
| Player props: "Automatic sweeps off · Set PROP_DAILY_CREDITS" | "Sweeps off"; the setting name in the tooltip **(touch: none)** |
| Data health: Pinnacle average and oldest age; database row counts | Tooltips. "8 games · 0% stale" and "schema v9" stay |
| Data health "API Credits" row | Removed: repeats "Credits left" in Data feed |
| Kalshi logger and Props feed long labels, "logger has not run yet" | Short labels; long forms and the sentence in tooltips |

## Markets (`pages/markets.js`)

| Before | Now |
|---|---|
| Ranked strip: rank number and market name on each button | Button tooltip; the order still shows the rank |
| Team crests in the Game cell | Removed: they repeated the team codes |
| League name under the game | Tooltip on the Game cell, and the league tabs above |
| Full selection name | Team code plus line ("OKC -3"); full name in the cell tooltip and on the open row's chart |
| Pinnacle open and now prices ("-116 → -132") | The Move column shows the no-vig change in points. Prices are in the cell tooltip and on the chart when the row is open |
| "no-vig" and "pp" in each row | Column heads "Move (pp)", "Divergence (pp)", "Value left (pp)" |
| Line change ("Line 4 to 3") | Cell tooltip, and "Line" in the open row's closed "Path" disclosure |
| Quality column (Good, Mixed, Excellent) | Tooltip on the score chip, and "Chart quality" in the "Path" disclosure |
| Open row: score "/ 100" and bar, Path, Held, Reversals, Chart quality, Pinnacle quote | A closed disclosure named "Path" under the chart. Held and the path are also on the chart and in its sentence |
| Empty state second sentence ("Moves appear once two or more scans have captured a price.") | Tooltip on the empty message **(touch: none)** |
| "Hit rate by rating" card | A closed disclosure with the same heading and "· demo" visible. Contents unchanged |
| Phone card: league, open and now prices | League tabs; the chart when the card is opened |

Added: a Pinnacle quote that is not fresh now says its status word after the age ("45 min · stale"). Before, a dot colour said it.

## Research and the game page (`pages/research.js`)

| Before | Now |
|---|---|
| "8 games" count | Tooltip on the search box **(touch: none)** |
| Team records ("3-6") on the list | Tooltip on the team name; shown on the game page header |
| Game header "Pinnacle quote 52 min old (fresh) · 9 observations" | "Pinnacle 52 min · fresh"; the observation count in its tooltip **(touch: none)** |
| Table heads "No-vig probability", "Model − No-Vig (pp)" | "No-vig", "Gap (pp)"; long forms in head tooltips |
| Model footnote "P(win \| decided), pushes left out like the no-vig price · issued ... · scan ... · version" | The footnote's tooltip **(touch: none)**. "Model: experimental, inputs N% complete" and both warnings stay on screen |
| Markets tab sub-line "Moneyline · Full game" | "Full game"; the market is the heading above the table |
| Best price age "fresh · 52 min old" | "fresh · 52 min" |
| Player price comparison: "same player, market, side and line at every book", "decimal 1.9091", "from the price, with vig" | Tooltips **(touch: none)** |

## Bets (`pages/journal.js`)

| Before | Now |
|---|---|
| Visible labels "Environment", "Sport" | `aria-label` on each select; the sport option "All" reads "All sports" |
| Status line "By placement date · Demo · All sports · 14 settled · 2 pending" | Tooltip on that line. The range and any chosen day stay visible; the selects show Demo and All sports |
| "Last settlement Wed 10:20 PM" | "Settled Wed 10:20 PM" |
| "Starting bankroll", "Current balance" | "Bankroll", "Balance"; long forms in tooltips |
| "Your CLV ... across 14 qualified closes" | "CLV +1.14 pp n 14"; "Across 14 qualified closes" in the tooltip |
| Tiles: "· 14 settled", "95% range", "2 Pending bets", "Streak" | Tooltip, tooltip (the interval "33% to 79%" stays), "2 pending", tooltip on "W1" |
| P&L chart: big total and "Cumulative · 14 settled" | Chart tooltip: both repeat the first tile |
| Calendar "4 bets" under each day | The day's tooltip and `aria-label` |
| Calendar month total and record (Month range only) | Removed in that range: equal to the tiles. Still shown for Week, Year, All time |
| Legend "won (settled)", "lost (settled)" | "won", "lost" |
| Accuracy card | A closed disclosure. Rows read "n 14, 33% to 79%"; "95% range" in the tooltip **(touch: none)** |
| Game cell: full "Away at Home" label, sport, environment | Two team codes ("LAL @ MIN"); the rest in the cell tooltip |
| Bet cell: market word | Tooltip on the selection |
| Odds cell: "price typed by you" | "typed"; the book name moved under the price |
| Stake cell: "4.5 Units at $10", "suggested $x" | "4.5u"; the rest in the cell tooltip |
| Empty note middle sentence | Removed. "Nothing recorded yet. Iridium never places orders." stays |

## Guard and Autopsy (`pages/guard.js`, `pages/autopsy.js`, `features/makerdesk.js`)

| Before | Now |
|---|---|
| Deposit field label "Amount", button "Add deposit" | `aria-label` and placeholder; button shows "Add" |
| "None this week" (three rows), "0 Bets this week" | "None", "0 Bets"; the card heading says "This week" |
| Hour options "6 AM" | "6am" |
| "No guard is armed. Open a contract on the board and use Arm cancel guard in its price details." | "No guard is armed."; the how-to in the tooltip **(touch: none)** |
| "A Kalshi or Polymarket US export. Read on this computer and never uploaded." | "A Kalshi or Polymarket US export. Never uploaded." |
| "The sample is made up and badged DEMO DATA wherever it appears." | Tooltip on the "Load demo autopsy (Sample data)" button; the DEMO DATA badges are unchanged |
| "Choose a file above, or load the sample." | Removed: the two buttons sit above |

No rule explanation, warning, helpline or demo label on Guard was reworded or moved.

## For Aidan to rule on

1. **Tooltip-only facts on a phone.** Every row marked (touch: none). The ones that carry meaning rather than a repeat:
   "Never your records" and "Limited books leave the board" (Settings), the model footnote (game page), the observation
   count beside the Pinnacle age (game page), "95% range" on Accuracy (Bets), "Paper $12 kept apart" (Home).
2. **No home:** the units "(Contracts)" and "(% EV)" on two Settings fields.
3. **"Stale quote · Rescan"** lost its action word. The stale word stays.
4. **The phone card's beginner sentence** ("too stale to bet") now lives only in the status chip and the panel.
