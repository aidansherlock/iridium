// usage: node docs/qa/model/measure.mjs <port> <outdir> <tag>
// The judge for "model, not explain". Opens every route of the desk and the open contract panel on demo data at
// 1440x960 and 390x844 and records what a reader has to get through: visible words, sections, labelled rows, lines per
// table cell, helper texts and their length, number inputs that still show a spinner, table cell borders, and a
// screenshot. Writes <outdir>/<tag>.json and <outdir>/<tag>-<state>-<size>.png. Run it against a private demo copy only:
//   IRIDIUM_DATA_DIR=<scratch> IRIDIUM_DEMO=1 ODDS_API_KEY= python -m iridium serve --port <port>
// It drives the installed Edge through playwright-core from the npx cache, as docs/qa/desk does.
import {createRequire} from "node:module";
import fs from "node:fs";
const require = createRequire("C:/Users/aidan/AppData/Local/npm-cache/_npx/9833c18b2d85bc59/node_modules/");
const {chromium} = require("playwright-core");
const [port, out, tag] = process.argv.slice(2);
if (!port || !out || !tag) { console.error("usage: node measure.mjs <port> <outdir> <tag>"); process.exit(2); }
const base = `http://127.0.0.1:${port}`;
fs.mkdirSync(out, {recursive: true});
const ROUTES = ["home", "opportunities", "markets", "research", "performance", "record", "autopsy", "journal", "guard", "settings"];
const SIZES = [[1440, 960, "1440"], [390, 844, "390"]];

/** Everything is read from what is rendered and visible; a closed <details> or a hidden tab counts for nothing. */
const measure = sel => {
  const root = document.querySelector(sel);
  if (!root) return {missing: sel};
  const vis = e => { const r = e.getBoundingClientRect(); const cs = getComputedStyle(e); return r.width > 0 && r.height > 0 && cs.visibility !== "hidden" && cs.display !== "none" && !e.closest(".sr-only") && (!e.checkVisibility || e.checkVisibility({visibilityProperty: true})); };
  const words = t => (t || "").replace(/\s+/g, " ").trim().split(" ").filter(Boolean).length;
  const all = q => [...root.querySelectorAll(q)].filter(vis);
  const lines = e => { const r = document.createRange(); r.selectNodeContents(e); const tops = new Set(); for (const b of r.getClientRects()) if (b.width > 1 && b.height > 1) tops.add(Math.round(b.top / 4)); return tops.size; };
  const cells = all("td, th, .lrow > span, .ladder .lhead > span").filter(c => words(c.innerText) > 0);
  const cellLines = cells.map(lines);
  const helperSel = ".hint, .help, .f small, .f .muted, label small, p.muted, .muted.small, .muted.xs, .sub, .note, .lnote, small.muted, [role=note]";
  const helpers = all(helperSel).filter(e => !e.querySelector(helperSel) || true).map(e => ({words: words(e.innerText), text: e.innerText.replace(/\s+/g, " ").trim().slice(0, 140)})).filter(h => h.words > 0);
  const nums = all("input[type=number]");
  const spinner = e => { const p = getComputedStyle(e, "::-webkit-inner-spin-button"); const a = getComputedStyle(e).appearance; return !(a === "textfield" || p.appearance === "none" || p.display === "none"); };
  const borders = {};
  let bordered = 0;
  const tcells = all("td, th, tr");
  tcells.forEach(c => { const cs = getComputedStyle(c); const w = ["Top", "Right", "Bottom", "Left"].map(s => cs["border" + s + "Style"] === "none" ? 0 : parseFloat(cs["border" + s + "Width"]) || 0); if (w.some(x => x > 0)) bordered++; const k = w.join("/"); borders[k] = (borders[k] || 0) + 1; });
  const scroller = (() => { let e = root; while (e && e !== document.body) { const cs = getComputedStyle(e); if (/(auto|scroll)/.test(cs.overflowY) && e.scrollHeight > e.clientHeight + 1) return e; e = e.parentElement; } return null; })();
  const inner = [...root.querySelectorAll("*")].filter(e => /(auto|scroll)/.test(getComputedStyle(e).overflowY) && e.scrollHeight > e.clientHeight + 1 && vis(e));
  const rr = root.getBoundingClientRect();
  return {
    words: words(root.innerText),
    sections: all("h2, h3, h4, summary, .gh, .sgroup, .eyebrow").length,
    tabs: all("[role=tab]").length,
    labelledRows: all("dt, label, .lrow, .mkfacts > div, .mkparts > span, .facts > div > span:first-child").length,
    cells: cells.length, cellLinesMax: cellLines.length ? Math.max(...cellLines) : 0, cellsOver1Line: cellLines.filter(n => n > 1).length, cellsOver2Lines: cellLines.filter(n => n > 2).length,
    helpers: helpers.length, helperWordsAvg: helpers.length ? +(helpers.reduce((a, h) => a + h.words, 0) / helpers.length).toFixed(1) : 0, helpersOver5Words: helpers.filter(h => h.words > 5).length, helperList: helpers,
    numberInputs: nums.length, visibleSpinners: nums.filter(spinner).length,
    selects: all("select").length,
    tableCells: tcells.length, cellsWithBorder: bordered, borderWidths: borders,
    scoreParts: /score parts/i.test(root.innerText),
    overflowPx: Math.max(0, Math.round(rr.bottom - innerHeight), scroller ? scroller.scrollHeight - scroller.clientHeight : 0, ...inner.map(e => e.scrollHeight - e.clientHeight)),
  };
};

const browser = await chromium.launch({channel: "msedge"});
const result = {tag, base, when: new Date().toISOString(), states: {}};
for (const [w, h, name] of SIZES) {
  const ctx = await browser.newContext({viewport: {width: w, height: h}, reducedMotion: "reduce", hasTouch: w < 800, isMobile: w < 800});
  await ctx.addInitScript(() => { try { localStorage.setItem("iridium.prefs", JSON.stringify({intro: "off"})); } catch (e) {} });
  const page = await ctx.newPage();
  const errs = []; page.on("pageerror", e => errs.push(String(e)));
  const settle = async (ms = 900) => { await page.waitForTimeout(ms); await page.evaluate(() => document.fonts.ready); };
  const rec = async (state, sel) => { await settle(); const m = await page.evaluate(measure, sel); result.states[`${state}@${name}`] = m; await page.screenshot({path: `${out}/${tag}-${state}-${name}.png`}); console.log(`${state}@${name}`.padEnd(28), m.missing ? "MISSING " + m.missing : `words ${m.words}  sections ${m.sections}  rows ${m.labelledRows}  maxLines ${m.cellLinesMax}  helpers ${m.helpers} (avg ${m.helperWordsAvg})  spinners ${m.visibleSpinners}/${m.numberInputs}  bordered ${m.cellsWithBorder}/${m.tableCells}  overflow ${m.overflowPx}px${m.scoreParts ? "  SCORE PARTS" : ""}`); };
  await page.goto(base + "/"); await page.waitForSelector("#page *"); await settle();
  if (await page.locator("#modal-root form").count()) { await page.locator("#modal-root form").evaluate(f => f.requestSubmit()); await settle(); }
  for (const r of ROUTES) { await page.goto(base + "/#/" + r + (r === "opportunities" ? "?filter=all" : "")); await settle(1200); await rec(r, "#page"); }
  // Markets with one move open: where Score Parts lived
  await page.goto(base + "/#/markets"); await settle(1200);
  const mrow = page.locator(w > 1023 ? "#page tr.clickable" : "#page .ocard .clickable").first();
  if (await mrow.count()) { await mrow.click(); await rec("markets-open", "#page"); }
  // Settings on its own: helper texts
  // The contract panel: as it opens, then with every disclosure in it open
  await page.goto(base + "/#/opportunities?filter=all"); await settle(1200);
  const row = page.locator(w > 1023 ? "#page tr[data-key]" : "#page .opp-cards [data-key]").first();
  if (await row.count()) {
    await row.click(); await page.waitForSelector("#lens *"); await settle(2200);
    await rec("panel", "#lens");
    await page.evaluate(() => document.querySelectorAll("#lens details").forEach(d => { d.open = true; }));
    await rec("panel-details-open", "#lens");
    // a second contract at another venue type, where one exists: exchange-only sections must not show on a sportsbook row
    const kinds = await page.evaluate(() => [...document.querySelectorAll("#page tr[data-key], #page .opp-cards [data-key]")].map(r => r.getAttribute("data-key")));
    result.keys = result.keys || kinds.slice(0, 40);
  }
  result.errors = (result.errors || []).concat(errs.map(e => `${name}: ${e}`));
  await ctx.close();
}
await browser.close();
fs.writeFileSync(`${out}/${tag}.json`, JSON.stringify(result, null, 1));
console.log("saved", `${out}/${tag}.json`, "page errors:", (result.errors || []).length);
