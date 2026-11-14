// A few more demo scans a little apart, so the demo game has several captures and forecasts made by real scans.
const {open, BASE, token} = require("./lib.js");
(async () => {
  const {browser, page} = await open();
  await page.goto(BASE + "/"); await page.waitForTimeout(1500);
  const tok = await token(page);
  for (let i = 0; i < Number(process.argv[2] || 3); i++) {
    const r = await page.evaluate(async tok => { const x = await fetch("/api/scan?sports=mlb,nfl,nba,nhl&mode=demo", {method: "POST", headers: {"X-Iridium-Token": tok}}); return x.status; }, tok);
    console.log("scan", i, r); await page.waitForTimeout(Number(process.argv[3] || 20000));
  }
  await browser.close();
})();
