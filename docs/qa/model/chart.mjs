// usage: node docs/qa/model/chart.mjs <port> <outdir>
// The line movement chart on Markets: a screenshot with the crosshair on it, what the crosshair reads, and checks that a
// silent stretch is a gap, a changed quote is a step, and the table carries the same observations.
import {createRequire} from "node:module";
import fs from "node:fs";
const require = createRequire("C:/Users/aidan/AppData/Local/npm-cache/_npx/9833c18b2d85bc59/node_modules/");
const {chromium} = require("playwright-core");
const [port, out] = process.argv.slice(2);
fs.mkdirSync(out, {recursive: true});
const browser = await chromium.launch({channel: "msedge"});
const ctx = await browser.newContext({viewport: {width: 1440, height: 960}, reducedMotion: "reduce"});
await ctx.addInitScript(() => { try { localStorage.setItem("iridium.prefs", JSON.stringify({intro: "off"})); } catch (e) {} });
const page = await ctx.newPage(); const errs = []; page.on("pageerror", e => errs.push(String(e))); page.on("console", m => { if (m.type() === "error") errs.push(m.text()); });
const ext = []; page.on("request", r => { if (!r.url().startsWith(`http://127.0.0.1:${port}`) && !r.url().startsWith("data:")) ext.push(r.url()); });
await page.goto(`http://127.0.0.1:${port}/`); await page.waitForSelector("#page *"); await page.waitForTimeout(800);
if (await page.locator("#modal-root form").count()) { await page.locator("#modal-root form").evaluate(f => f.requestSubmit()); await page.waitForTimeout(800); }
await page.goto(`http://127.0.0.1:${port}/#/markets`); await page.waitForSelector("#page tr.clickable");
const rows = page.locator("#page tr.clickable"); const n = await rows.count(); let best = null;
for (let i = 0; i < n; i++) {                                  // the move with the longest silent stretch shows the gap best
  await page.locator("#page tr.clickable").nth(i).click(); await page.waitForTimeout(400);
  if (!(await page.locator("#page .lc:visible").count())) { await page.locator("#page tr.clickable").nth(i).click(); }
  await page.waitForSelector("#page .lc:visible canvas", {timeout: 15000}).catch(() => {});
  await page.waitForFunction(() => [...document.querySelectorAll("#page .lc")].some(e => e.lcTest), null, {timeout: 15000}).catch(() => {});
  const info = await page.evaluate(() => { const el = [...document.querySelectorAll("#page .lc")].find(e => e.lcTest); const t = el && el.lcTest; if (!t) return null; const m = t.model; const ref = m.series.find(s => s.key === "ref");
    return {runs: Object.fromEntries(m.series.map(s => [s.key, s.runs.map(r => r.length)])), captures: m.caps.length, silentMin: Math.round(m.silentMs / 60000), refSteps: ref ? ref.runs.flat().filter((o, i, a) => i && o.v !== a[i - 1].v).length : 0}; });
  if (info && (!best || info.runs.ref.length > best.info.runs.ref.length)) best = {i, info};
  if (best && best.i === i && info.runs.ref.length > 1) break;       // a silent stretch found: keep this one open
  await page.locator("#page tr.clickable").nth(i).click(); await page.waitForTimeout(150);
}
console.log("chosen row", best.i, JSON.stringify(best.info));
if (!(await page.locator("#page .lc:visible").count())) await page.locator("#page tr.clickable").nth(best.i).click();
await page.waitForSelector("#page .lc:visible canvas"); await page.waitForTimeout(700);
const plot = page.locator("#page .lc:visible .lc-plot"); await plot.scrollIntoViewIfNeeded(); const box = await plot.boundingBox();
await page.mouse.move(box.x + box.width * 0.35, box.y + box.height * 0.5); await page.waitForTimeout(300);
const reading = await page.locator("#page .lc:visible .lc-read").innerText();
console.log("crosshair reads:", reading.replace(/\s+/g, " "));
await page.locator("#page .lc:visible").screenshot({path: `${out}/chart-crosshair-1440.png`});
await page.screenshot({path: `${out}/chart-markets-1440.png`});
const tbl = await page.evaluate(() => { const t = [...document.querySelectorAll("#page .lc-table")].pop(); return {rows: t.querySelectorAll("tbody tr").length, gapRows: [...t.querySelectorAll(".lc-gaprow")].map(r => r.textContent.trim()), head: [...t.querySelectorAll("thead th")].map(h => h.textContent)}; });
console.log("table:", JSON.stringify(tbl));
console.log("sentence:", await page.locator("#page .lc:visible .lc-say").innerText().catch(() => "(none)"));
console.log("attribution logo link:", await page.evaluate(() => { const a = document.querySelector("#page .lc a[href*='tradingview']"); return a ? a.href : null; }));
console.log("requests to other hosts:", ext.length, ext.slice(0, 3), " page errors:", errs.length, errs.slice(0, 3));
fs.writeFileSync(`${out}/chart-check.json`, JSON.stringify({chosen: best, reading, table: tbl, externalRequests: ext, errors: errs}, null, 1));
await browser.close();
