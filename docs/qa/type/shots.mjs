// Before and after pictures and measurements for the typography round: Opportunities with the panel open, Markets and
// Performance at 1440 and 390, on the demo scan and the presentation dataset.
//   node docs/qa/type/shots.mjs <a private demo instance, never the owner's data> <before|after> [seed]
// "seed" runs a demo scan, saves the first-run settings and seeds the presentation dataset, so it writes records.
// It prints what it measured and saves it as <tag>-metrics.json: distinct font sizes and weights per page, horizontal
// overflow, clipped text, the font requests and their bytes, how many lines the two long tile labels take, and whether
// signed figures line up in number columns.
import {createRequire} from "node:module";
import {fileURLToPath} from "node:url";
import {writeFileSync} from "node:fs";
const [BASE, tag, seed] = process.argv.slice(2);
if (!BASE || !tag || /:(4173|8765)\b/.test(BASE)) { console.error("usage: shots.mjs <private demo instance, not 4173 or 8765> <before|after> [seed]"); process.exit(2); }
const require = createRequire((process.env.PLAYWRIGHT || "C:/Users/aidan/AppData/Local/npm-cache/_npx/9833c18b2d85bc59/node_modules") + "/");
const {chromium} = require("playwright-core");
const out = n => fileURLToPath(new URL(`./${tag}-${n}`, import.meta.url));
const sleep = ms => new Promise(r => setTimeout(r, ms));
const browser = await chromium.launch({channel: "msedge", headless: true});
const open = async (w, h) => {
  const ctx = await browser.newContext({viewport: {width: w, height: h}, deviceScaleFactor: 1, ...(w < 600 ? {hasTouch: true, isMobile: true} : {})});
  await ctx.addInitScript(() => { try { localStorage.setItem("iridium.prefs", JSON.stringify({intro: "off", motion: "reduced"})); } catch (e) {} });
  const p = await ctx.newPage(); p.fonts = [];
  p.on("response", async r => { if (r.request().resourceType() === "font") { let n = 0; try { n = (await r.body()).length; } catch (e) {} p.fonts.push({url: new URL(r.url()).pathname, bytes: n}); } });
  return {ctx, p};
};
const call = (p, method, path, body) => p.evaluate(async ([m, u, b]) => { const t = document.querySelector('meta[name="iridium-token"]').content; const r = await fetch(u, {method: m, headers: {"X-Iridium-Token": t, "Content-Type": "application/json"}, body: b ? JSON.stringify(b) : undefined}); return r.status; }, [method, path, body]);

if (seed) {
  const {ctx, p} = await open(1440, 900);
  await p.goto(BASE + "/#/home"); await p.waitForSelector("#page > *", {timeout: 60000}); await sleep(1500);
  console.log("scan", await call(p, "POST", "/api/scan?sports=nfl,nba,nhl,mlb&mode=demo"));
  console.log("settings", await call(p, "POST", "/api/settings", {setup_done: true, bankroll: 1000, unit_size: 10, monthly_goal: 300, display_name: ""}));
  console.log("seed", await call(p, "POST", "/api/presentation?action=seed"));
  await ctx.close();
}

/** What the page's type looks like to a ruler: run in the page. */
const measure = () => {
  const vis = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== "hidden" && s.display !== "none" && +s.opacity > 0.01; };
  const own = e => [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
  const els = [...document.querySelectorAll("body *")].filter(e => !e.closest("#intro") && own(e) && vis(e));
  const sizes = {}, weights = {}, lh = {}, tracking = {}, upper = [];
  for (const e of els) {
    const s = getComputedStyle(e); const fs = parseFloat(s.fontSize);
    sizes[+fs.toFixed(2)] = (sizes[+fs.toFixed(2)] || 0) + 1; weights[s.fontWeight] = (weights[s.fontWeight] || 0) + 1;
    const l = s.lineHeight === "normal" ? "normal" : +(parseFloat(s.lineHeight) / fs).toFixed(2); lh[l] = (lh[l] || 0) + 1;
    const t = s.letterSpacing === "normal" ? 0 : +(parseFloat(s.letterSpacing) / fs).toFixed(3); tracking[t] = (tracking[t] || 0) + 1;
    if (s.textTransform === "uppercase") upper.push(e.tagName.toLowerCase() + (e.className && typeof e.className === "string" ? "." + e.className.trim().split(/\s+/).join(".") : ""));
  }
  // text that is cut off: wider than its box, hidden, and not an intended ellipsis
  const clipped = els.filter(e => { const s = getComputedStyle(e); return e.scrollWidth > e.clientWidth + 1 && /hidden|clip/.test(s.overflowX) && s.textOverflow !== "ellipsis"; })
    .map(e => (e.className || e.tagName) + ": " + e.textContent.trim().slice(0, 40));
  const ellipsed = els.filter(e => { const s = getComputedStyle(e); return e.scrollWidth > e.clientWidth + 1 && s.textOverflow === "ellipsis"; }).map(e => e.textContent.trim().slice(0, 40));
  const lines = e => { const r = document.createRange(); r.selectNodeContents(e); const tops = [...r.getClientRects()].filter(x => x.width > 0).map(x => x.top).sort((a, b) => a - b); return tops.filter((t, i) => !i || t - tops[i - 1] > 6).length; };   // rows of text, not boxes: an icon a pixel higher is the same row
  const labels = {}; for (const e of els) { const t = e.textContent.trim(); if (/^(beat the close|avg\. signal clv \(pp\))$/i.test(t)) labels[t + " <" + e.tagName.toLowerCase() + (e.className ? "." + e.className : "") + ">"] = lines(e); }
  const headWrap = [...document.querySelectorAll("th")].filter(vis).filter(e => lines(e) > 1).map(e => e.textContent.trim());
  // number columns: every signed figure in a column ends at the same x, and equal-length figures are equally wide
  const cols = {}; let ti = 0;
  for (const t of document.querySelectorAll("table")) { ti++; if (!vis(t)) continue;
    for (const td of t.querySelectorAll("tbody td")) { const tx = td.textContent.trim(); if (!/^[+\-−]?\$?\d[\d,.]*\s?(%|pp)?$/.test(tx) || !vis(td)) continue;
      const node = [...td.querySelectorAll("*"), td].find(e => own(e)); const r = document.createRange(); r.selectNodeContents(td); const b = r.getBoundingClientRect(); const s = getComputedStyle(node);
      (cols[ti + ":" + td.cellIndex] ||= []).push({tx, right: b.right, w: b.width, fam: s.fontFamily.split(",")[0].replace(/"/g, ""), wt: s.fontWeight, align: getComputedStyle(td).textAlign, dec: (tx.match(/\.(\d+)/) || [, ""])[1].length}); } }
  const columns = Object.entries(cols).filter(([, v]) => v.length > 1).map(([k, v]) => {
    const byLen = {}; v.forEach(x => (byLen[x.tx.length] ||= []).push(x.w));
    return {col: k, n: v.length, sample: [...new Set(v.map(x => x.tx))].slice(0, 4).join("  "), rightSpread: +(Math.max(...v.map(x => x.right)) - Math.min(...v.map(x => x.right))).toFixed(2),
      widthSpread: +Math.max(...Object.values(byLen).map(a => Math.max(...a) - Math.min(...a))).toFixed(2), family: [...new Set(v.map(x => x.fam))].join("|"), weights: [...new Set(v.map(x => x.wt))].join("|"),
      align: [...new Set(v.map(x => x.align))].join("|"), decimals: [...new Set(v.map(x => x.dec))].sort().join("|")}; });
  // the same check on the venue ladder and price chips, which are not tables: +150 and -110 take the same width
  const oddsEls = [...document.querySelectorAll(".price,.odds,.cell,.ladder .n")].filter(vis).map(e => [...e.childNodes].find(n => n.nodeType === 3 && /^[+\-−]\d{3}$/.test(n.textContent.trim()))).filter(Boolean);
  const odds = oddsEls.map(n => { const r = document.createRange(); r.selectNodeContents(n); return +(r.getBoundingClientRect().width / parseFloat(getComputedStyle(n.parentElement).fontSize)).toFixed(3); });
  return {sizes, weights, lineHeights: lh, tracking, uppercase: [...new Set(upper)], overflowX: document.documentElement.scrollWidth - innerWidth, clipped, ellipsed: ellipsed.length, labels, headWrap, columns,
    oddsWidthSpreadEm: odds.length ? +(Math.max(...odds) - Math.min(...odds)).toFixed(3) : null, oddsCount: odds.length, oddsSample: [...new Set(oddsEls.map(n => n.textContent.trim()))].slice(0, 6).join(" "),
    faces: [...document.fonts].filter(f => f.status === "loaded").map(f => f.family.replace(/"/g, "") + " " + f.weight)};
};

const M = {};
for (const [w, h] of [[1440, 900], [390, 844]]) {
  const {ctx, p} = await open(w, h);
  for (const pg of ["opportunities", "markets", "performance"]) {
    await p.goto(BASE + "/#/" + pg + (pg === "opportunities" ? "?filter=all" : "")); await p.waitForSelector("#page > *", {timeout: 60000}); await sleep(2200);
    if (pg === "opportunities") { const rows = p.locator("[data-act='opp.open']:visible"); if (await rows.count()) { await rows.first().click(); await sleep(2500); } }
    await p.evaluate(() => document.fonts.ready);
    await p.screenshot({path: out(`${pg}-${w}.png`), fullPage: pg !== "opportunities"});
    const m = await p.evaluate(measure); M[`${pg}-${w}`] = m;
    console.log(`\n== ${pg} @ ${w}`);
    console.log("  sizes  ", Object.keys(m.sizes).length, JSON.stringify(m.sizes));
    console.log("  weights", Object.keys(m.weights).length, JSON.stringify(m.weights));
    console.log("  line-heights", Object.keys(m.lineHeights).length, JSON.stringify(m.lineHeights));
    console.log("  tracking", JSON.stringify(m.tracking));
    console.log("  uppercase", m.uppercase.join(", "));
    console.log("  overflowX", m.overflowX, "| clipped", JSON.stringify(m.clipped), "| ellipsis", m.ellipsed, "| th on 2+ lines", JSON.stringify(m.headWrap));
    console.log("  labels (lines)", JSON.stringify(m.labels));
    console.log("  odds figures", m.oddsCount, `(${m.oddsSample})`, "width spread", m.oddsWidthSpreadEm, "em");
    for (const c of m.columns) console.log("  col", JSON.stringify(c));
  }
  M[`fonts-${w}`] = p.fonts; console.log(`\n== fonts @ ${w}:`, p.fonts.length, "requests,", p.fonts.reduce((a, f) => a + f.bytes, 0), "bytes", JSON.stringify(p.fonts));
  await ctx.close();
}
// the investor overview: one page, served apart from the workspace
for (const w of [1440, 390]) { const {ctx, p} = await open(w, 900); await p.goto(BASE + "/overview"); await sleep(1200); await p.evaluate(() => document.fonts.ready); await p.screenshot({path: out(`overview-${w}.png`), fullPage: true});
  const m = await p.evaluate(measure); M[`overview-${w}`] = m; console.log(`\n== overview @ ${w} sizes`, JSON.stringify(m.sizes), "weights", JSON.stringify(m.weights), "overflowX", m.overflowX, "fonts", JSON.stringify(p.fonts)); await ctx.close(); }
writeFileSync(out("metrics.json"), JSON.stringify(M, null, 1));
await browser.close(); console.log("\ndone", tag);
