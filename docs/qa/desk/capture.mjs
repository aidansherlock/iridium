// usage: node capture.mjs <port> <outdir>   A fresh demo scan through the API, then the two overview captures (desktop table, phone card).
import {createRequire} from "node:module";
const require = createRequire("C:/Users/aidan/AppData/Local/npm-cache/_npx/9833c18b2d85bc59/node_modules/");
const {chromium} = require("playwright-core");
const [port, out] = process.argv.slice(2);
const base = `http://127.0.0.1:${port}`;
const browser = await chromium.launch({channel: "msedge"});
const open = async (w, h) => { const ctx = await browser.newContext({viewport: {width: w, height: h}, deviceScaleFactor: 2, reducedMotion: "reduce"});
  await ctx.addInitScript(() => { try { localStorage.setItem("iridium.prefs", JSON.stringify({intro: "off"})); } catch (e) {} }); return {ctx, page: await ctx.newPage()}; };
{
  const {ctx, page} = await open(1440, 900);
  await page.goto(base + "/"); await page.waitForSelector("#page *");
  if (await page.locator("#modal-root form").count()) { await page.locator("#modal-root form").evaluate(f => f.requestSubmit()); await page.waitForSelector("#modal-root [role=dialog]", {state: "detached"}); }
  const token = await page.evaluate(() => document.querySelector("meta[name=iridium-token]").content);
  const r = await page.evaluate(async t => (await fetch("/api/scan?sports=mlb,nfl,nba,nhl&mode=demo", {method: "POST", headers: {"X-Iridium-Token": t}})).status, token);
  console.log("scan status", r);
  await page.goto(base + "/#/opportunities?filter=all"); await page.reload(); await page.waitForSelector("#page .rowbtn"); await page.waitForTimeout(1500);
  for (let i = 0; i < 3 && await page.locator("#modal-root form").count(); i++) { await page.locator("#modal-root form button[type=submit], #modal-root form .btn:not(.ghost)").last().click(); await page.waitForTimeout(1500); }
  console.log("dialog left:", await page.locator("#modal-root [role=dialog]").count());
  await page.evaluate(() => document.fonts.ready);
  const box = await page.locator("#page .card.flush.lit").first().boundingBox();
  const rows = await page.locator("#page table.desk tbody tr").evaluateAll(trs => trs.slice(0, 5).map(t => t.getBoundingClientRect().bottom));
  const h = Math.round(rows[3] - box.y);   // caption, headings and four rows
  await page.screenshot({path: `${out}/overview-sample.png`, clip: {x: box.x, y: box.y, width: box.width, height: h}});
  console.log("desktop clip", Math.round(box.width), h, "first row:", (await page.locator("#page table.desk tbody tr").first().innerText()).replace(/\s+/g, " "));
  await ctx.close();
}
{
  const {ctx, page} = await open(390, 844);
  await page.goto(base + "/#/opportunities?filter=all"); await page.waitForSelector("#page .opp-cards .game"); await page.waitForTimeout(900); await page.evaluate(() => document.fonts.ready);
  const a = await page.locator("#page .toolbar").boundingBox(); const c = await page.locator("#page .opp-cards .ocw .game").nth(0).boundingBox();
  await page.screenshot({path: `${out}/overview-sample-390.png`, clip: {x: 0, y: a.y - 8, width: 390, height: Math.round(c.y + c.height - a.y + 16)}});
  console.log("phone clip", Math.round(c.y + c.height - a.y + 16));
  await ctx.close();
}
await browser.close();
