# The desk edit (Round 17): checks

Run against a private demo copy, never the owner's app (ports 4173 and 8765 are off limits):

```
IRIDIUM_DATA_DIR=<scratch> IRIDIUM_DEMO=1 ODDS_API_KEY= python -m iridium demo-seed
IRIDIUM_DATA_DIR=<scratch> IRIDIUM_DEMO=1 ODDS_API_KEY= python -m iridium scan --demo --sports mlb,nfl,nba,nhl
IRIDIUM_DATA_DIR=<scratch> IRIDIUM_DEMO=1 ODDS_API_KEY= python -m iridium serve --port 8854
node docs/qa/desk/verify.mjs 8854 <outdir>     # 37 acceptance checks
node docs/qa/desk/shots.mjs 8854 <outdir> after  # the comparison screenshots at 1440x900 and 390x844
node docs/qa/desk/capture.mjs 8854 <outdir>    # retakes the two overview captures (it runs a demo scan first)
```

The scripts drive the installed Edge through `playwright-core` from the npx cache; the path is at the top of each file.
`verify.mjs` rewrites the board the page receives to show a long name, a missing price and a stale quote. It never writes to the database.
After `capture.mjs`, copy the two images into `iridium/dashboard/static/` and bring the figures in the caption of `overview.html` into line with the new first row.
