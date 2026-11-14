// The packaged copy, offline: scan demo data, open Research and the worked example with every outside request blocked.
const {chromium} = require("C:/Users/aidan/AppData/Local/npm-cache/_npx/9833c18b2d85bc59/node_modules/playwright-core");
const BASE = "http://127.0.0.1:8796";
(async () => {
  const browser = await chromium.launch({channel: "msedge", headless: true});
  const ctx = await browser.newContext({viewport: {width: 1360, height: 900}, reducedMotion: "reduce", offline: false});
  const outside = []; await ctx.route(u => !u.href.startsWith(BASE), r => { outside.push(r.request().url()); r.abort(); });
  const page = await ctx.newPage(); const errors = []; page.on("pageerror", e => errors.push(e.message));
  await page.goto(BASE + "/"); await page.waitForTimeout(2500);
  const save = await page.$("#modal-root button[type=submit], #modal-root .btn:not(.ghost)"); if (save) { await save.click(); await page.waitForTimeout(600); }
  const tok = await page.evaluate(() => document.querySelector('meta[name="iridium-token"]').content);
  const scan = await page.evaluate(async tok => (await fetch("/api/scan?sports=mlb,nfl,nba,nhl&mode=demo", {method: "POST", headers: {"X-Iridium-Token": tok}})).status, tok);
  const id = await page.evaluate(async () => (await (await fetch("/api/events")).json())[0].event.id);
  const lic = await page.evaluate(async () => Promise.all(["echarts.min.js", "LICENSE.txt", "NOTICE.txt", "LICENSE-d3.txt", "LICENSE-zrender.txt", "README.txt"].map(async f => [f, (await fetch("/static/vendor/echarts/" + f)).status])));
  await page.goto(`${BASE}/#/research/game/${id}?tab=markets`); await page.reload();
  await page.waitForFunction(() => !document.getElementById("intro") || document.querySelector("#intro button"), null, {timeout: 8000}).catch(() => {});
  const skip = page.getByRole("button", {name: "Skip"}); if (await skip.count()) await skip.first().click().catch(() => {});
  await page.waitForTimeout(2500); await page.waitForFunction(() => window.echarts && document.querySelector(".pp-canvas canvas") && echarts.getInstanceByDom(document.querySelector(".pp-canvas")), null, {timeout: 15000});
  const real = await page.evaluate(() => { const o = echarts.getInstanceByDom(document.querySelector(".pp-canvas")).getOption(); return [echarts.version, o.series[0].data.length, o.series[1].data.length, o.series[3].data.length]; });
  await page.click('[data-act="pp.example"]'); await page.waitForSelector(".pp-ex"); await page.waitForTimeout(300);
  const ex = await page.evaluate(() => { const d = document.querySelector(".pp-obs"); d.open = true; return [...d.querySelectorAll("tbody tr")].map(tr => [...tr.cells].slice(3, 8).map(c => c.innerText.trim()).join(" ")); });
  console.log(JSON.stringify({scan, vendor: lic, echarts: real[0], demoGame: {bookPoints: real[1], forecastPoints: real[2], evPoints: real[3]}, example: ex, errors, outsideHosts: [...new Set(outside.map(u => new URL(u).host))]}, null, 1));
  await browser.close();
})().catch(e => { console.error("CRASH", e); process.exit(2); });
