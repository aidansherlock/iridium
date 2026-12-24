// usage: node docs/qa/model/speed.mjs <port> <out.json>
// The three speed standards in CLAUDE.md, measured after the chart library was added, on the demo desk, in Edge, on this
// machine: main content (largest contentful paint) within 2.5 s, a click answered within 200 ms, layout shift 0.1 or less.
// A local server has no network delay, so the first number is a floor, not what a slow connection sees.
import {createRequire} from "node:module";
import fs from "node:fs";
const require = createRequire("C:/Users/aidan/AppData/Local/npm-cache/_npx/9833c18b2d85bc59/node_modules/");
const {chromium} = require("playwright-core");
const [port, outFile] = process.argv.slice(2); const base = `http://127.0.0.1:${port}`;
const browser = await chromium.launch({channel: "msedge"});
const res = {when: new Date().toISOString(), limits: {lcp_ms: 2500, click_ms: 200, cls: 0.1}, routes: {}, clicks: {}};
const observe = () => { window.__lcp = 0; window.__cls = 0;
  new PerformanceObserver(l => { for (const e of l.getEntries()) window.__lcp = e.startTime; }).observe({type: "largest-contentful-paint", buffered: true});
  new PerformanceObserver(l => { for (const e of l.getEntries()) if (!e.hadRecentInput) window.__cls += e.value; }).observe({type: "layout-shift", buffered: true}); };
/** From the click to the first frame in which `sel` is on the page. */
const click = async (page, target, sel) => page.evaluate(([t, s]) => new Promise(done => { const el = document.querySelector(t); const t0 = performance.now();
  const seen = () => { if (document.querySelector(s)) requestAnimationFrame(() => done(Math.round(performance.now() - t0))); else requestAnimationFrame(seen); }; el.click(); seen(); }), [target, sel]);
for (const [w, h, name] of [[1440, 960, "1440"], [390, 844, "390"]]) {
  for (const route of ["opportunities", "markets", "research", "record", "performance", "journal"]) {
    const ctx = await browser.newContext({viewport: {width: w, height: h}, hasTouch: w < 800, isMobile: w < 800});
    await ctx.addInitScript(() => { try { localStorage.setItem("iridium.prefs", JSON.stringify({intro: "off"})); } catch (e) {} });
    await ctx.addInitScript(observe);
    const page = await ctx.newPage();
    await page.goto(`${base}/#/${route}${route === "opportunities" ? "?filter=all" : ""}`); await page.waitForSelector("#page *"); await page.waitForTimeout(3500);
    if (await page.locator("#modal-root form").count()) { await page.locator("#modal-root form").evaluate(f => f.requestSubmit()); await page.waitForTimeout(600); }
    const m = await page.evaluate(() => ({lcp_ms: Math.round(window.__lcp), cls: +window.__cls.toFixed(4)}));
    res.routes[`${route}@${name}`] = m;
    if (route === "opportunities") {
      res.clicks[`open the contract panel@${name}`] = await click(page, w > 1023 ? "#page tr[data-key]" : "#page .opp-cards [data-key]", "#lens [data-block], #lens .skeleton");
      await page.waitForSelector("#lens .lm-row"); await page.waitForTimeout(1500);
      res.clicks[`choose another venue (row marked)@${name}`] = await page.evaluate(() => new Promise(done => { const b = document.querySelector("#lens .lm-row[aria-pressed=false]"); const v = JSON.parse(b.dataset.arg); const t0 = performance.now();
        const seen = () => { const now = document.querySelector("#lens .lm-row[aria-pressed=true]"); if (now && JSON.parse(now.dataset.arg) === v) done(Math.round(performance.now() - t0)); else requestAnimationFrame(seen); }; b.click(); seen(); }));
      await page.waitForTimeout(1200);
      res.routes[`${route}@${name} after the panel and a venue change`] = await page.evaluate(() => ({cls: +window.__cls.toFixed(4)}));
    }
    if (route === "markets" && w > 1023) { res.clicks[`open a move (chart slot)@${name}`] = await click(page, "#page tr.clickable", "#page .lc"); await page.waitForSelector("#page .lc canvas"); await page.waitForTimeout(800);
      res.routes[`${route}@${name} after the chart drew`] = await page.evaluate(() => ({cls: +window.__cls.toFixed(4)})); }
    await ctx.close();
  }
}
await browser.close();
const bad = [...Object.entries(res.routes).filter(([, m]) => (m.lcp_ms != null && m.lcp_ms > 2500) || m.cls > 0.1).map(([k]) => k), ...Object.entries(res.clicks).filter(([, ms]) => ms > 200).map(([k]) => k)];
res.over_limit = bad;
fs.writeFileSync(outFile, JSON.stringify(res, null, 1));
for (const [k, m] of Object.entries(res.routes)) console.log(k.padEnd(62), m.lcp_ms != null ? `LCP ${m.lcp_ms} ms` : "", `CLS ${m.cls}`);
for (const [k, ms] of Object.entries(res.clicks)) console.log(k.padEnd(62), `${ms} ms`);
console.log("over a limit:", bad.length ? bad : "none");
