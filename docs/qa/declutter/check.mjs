// usage: node check.mjs <port> <outdir> [shots-only]
// Rendered checks for the declutter pass, against a private demo copy (scratch data folder, IRIDIUM_DEMO=1, no key).
// It reads pages and takes pictures. It records no bet and changes no setting on the server.
import {createRequire} from "node:module";
import {mkdirSync} from "node:fs";
const require = createRequire("C:/Users/aidan/AppData/Local/npm-cache/_npx/9833c18b2d85bc59/node_modules/");
const {chromium} = require("playwright-core");
const [port, out, mode] = process.argv.slice(2);
const base = `http://127.0.0.1:${port}`;
mkdirSync(out, {recursive: true});
const browser = await chromium.launch({channel: "msedge"});
let pass = 0, fail = 0;
const check = (name, ok, detail = "") => { ok ? pass++ : fail++; console.log(`${ok ? "PASS" : "FAIL"}  ${name}${detail ? "  [" + String(detail).slice(0, 300) + "]" : ""}`); };
const open = async (w, h, dsf = 1, motion = "reduce") => { const ctx = await browser.newContext({viewport: {width: w, height: h}, deviceScaleFactor: dsf, reducedMotion: motion});
  await ctx.addInitScript(() => { try { if (!localStorage.getItem("iridium.prefs")) localStorage.setItem("iridium.prefs", JSON.stringify({intro: "off", lensCalc: false})); } catch (e) {} });
  const page = await ctx.newPage(); const errs = []; page.on("pageerror", e => errs.push(String(e))); return {ctx, page, errs}; };
const settle = page => page.waitForTimeout(700);
const over = page => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
const row = w => w > 1023 ? "#page .rowbtn" : "#page .opp-cards .game";
const board = async (page, w) => { await page.goto(base + "/#/opportunities?filter=all"); await page.waitForSelector(row(w), {timeout: 20000}); await page.waitForTimeout(1500);
  if (await page.locator("#modal-root :text('Welcome to Iridium')").count()) { await page.keyboard.press("Escape"); await settle(page); } };   // the first-run dialog covers the page on a fresh browser
const openPick = async (page, w) => { await page.locator(row(w)).first().click(); await page.waitForSelector(".lbrief, .lsum", {timeout: 10000}); await settle(page); };
/** Text boxes inside the price ruler that sit on top of each other, and ruler labels that leave the ruler. */
const rulerClash = page => page.evaluate(() => { const svg = document.querySelector(".ruler svg"); if (!svg) return "no ruler";
  const host = svg.getBoundingClientRect(); const bs = [...svg.querySelectorAll("text")].filter(t => t.getClientRects().length).map(t => t.getBoundingClientRect()); let hit = 0, outside = 0;
  bs.forEach((a, i) => { if (a.left < host.left - 1 || a.right > host.right + 1) outside++; bs.slice(i + 1).forEach(b => { if (a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom) hit++; }); });
  return `${hit} overlapping, ${outside} outside`; });

const SIZES = [[320, 568], [360, 800], [375, 812], [390, 844], [430, 932], [568, 320], [844, 390], [768, 1024], [1024, 768], [1024, 1366], [1280, 720], [1366, 768], [1440, 900], [1536, 864], [1920, 1080], [2560, 1440], [3440, 1440], [3840, 2160]];
const ROUTES = ["opportunities", "markets", "research", "journal", "guard", "performance", "record", "autopsy", "settings", "home"];
const SHOTS = new Set(["390x844", "1440x900", "1920x1080", "3440x1440"]);

// ---------- 1. every size: no page wider than its window on any route, no script error, the panel opens and fits
for (const [w, h] of SIZES) {
  const {ctx, page, errs} = await open(w, h); const wide = [];
  await board(page, w);
  if (SHOTS.has(`${w}x${h}`)) await page.screenshot({path: `${out}/board-${w}x${h}.png`});
  for (const r of ROUTES) { await page.goto(`${base}/#/${r}`); await settle(page); const o = await over(page); if (o > 1) wide.push(`${r} +${o}px`); }
  await board(page, w); let panel = "opened";
  try { await openPick(page, w); const o = await over(page); if (o > 1) wide.push(`panel +${o}px`);
    if (SHOTS.has(`${w}x${h}`)) await page.screenshot({path: `${out}/panel-${w}x${h}.png`});
  } catch (e) { panel = "did not open: " + String(e).slice(0, 80); }
  if (mode !== "shots-only") { check(`${w}x${h}: no route is wider than the window`, wide.length === 0, wide.join(", ")); check(`${w}x${h}: the pick panel opens`, panel === "opened", panel); check(`${w}x${h}: no script error`, errs.length === 0, errs.join(" | ")); }
  await ctx.close();
}
if (mode === "shots-only") { await browser.close(); process.exit(0); }

// ---------- 2. zoom: 80% to 200% of a 1440 window, and 400% reflow (320 CSS px wide)
for (const [label, w, h, dsf] of [["80%", 1800, 1125, 0.8], ["125%", 1152, 720, 1.25], ["150%", 960, 600, 1.5], ["200%", 720, 450, 2], ["400% reflow", 320, 256, 4]]) {
  const {ctx, page, errs} = await open(w, h, dsf); const wide = [];
  for (const r of ROUTES) { await page.goto(`${base}/#/${r}`); await settle(page); const o = await over(page); if (o > 1) wide.push(`${r} +${o}px`); }
  check(`zoom ${label}: no route is wider than the window`, wide.length === 0 && errs.length === 0, wide.concat(errs).join(", ")); await ctx.close();
}

// ---------- 3. the pick panel: brief first, calculation one action away, ruler labels apart at every panel width
for (const [w, h] of [[1024, 768], [1280, 720], [1440, 900], [1920, 1080], [3440, 1440]]) {
  const {ctx, page} = await open(w, h); await board(page, w); await openPick(page, w);
  const brief = await page.locator(".lbrief").innerText();
  if (w === 1440) { check("brief: names the price, the benchmark, the cost and the difference", ["Estimated fair probability", "Cost after fees", "Difference", "Suggested stake", "Supports", "Against"].every(x => brief.includes(x)), brief.replace(/\s+/g, " ").slice(0, 200));
    check("brief: says Iridium never places orders", brief.includes("Iridium never places orders."));
    check("brief: a stake that is not there is not a number", /Suggested stake\s+(Unavailable|\$)/.test(brief), brief.match(/Suggested stake\s+\S+/)?.[0]);
    check("calculation is closed until asked for", !(await page.locator(".lcalc").evaluate(d => d.open))); }
  await page.locator(".lcalc > summary").click(); await settle(page);
  check(`${w}: ruler labels do not overlap or leave the ruler`, (await rulerClash(page)) === "0 overlapping, 0 outside", await rulerClash(page));
  check(`${w}: page is not wider than the window with the calculation open`, (await over(page)) <= 1, await over(page));
  if (w === 1440) { for (const t of ["Evidence", "Risk", "History", "Prices"]) { await page.locator(`#lens .ltabs [role=tab]:has-text("${t}")`).first().click(); await settle(page); }
    check("tabs: each one opens and the body keeps its animation hook", await page.locator("#lens .lbody.in").count() === 1); await page.screenshot({path: `${out}/calculation-1440x900.png`}); }
  await ctx.close();
}

// ---------- 3b. the brief's wording when the pick is priced, when the fee is unknown, and when there is no price
// The board the page receives is rewritten in the browser; the database is not touched.
const withPick = async (name, change, test) => { const {ctx, page, errs} = await open(1440, 900);
  await page.route("**/api/board*", async route => { const r = await route.fetch(); const d = await r.json(); const p = (d.picks || [])[0]; if (p) change(p); await route.fulfill({response: r, json: d}); });
  await board(page, 1440); await openPick(page, 1440); const brief = (await page.locator(".lbrief").innerText()).replace(/\s+/g, " ");
  check(name, test(brief) && errs.length === 0, brief.slice(0, 300)); await page.screenshot({path: `${out}/brief-${name.split(":")[0].replace(/\W+/g, "-")}.png`}); await ctx.close(); };
const fresh = p => { Object.assign(p, {ev: 0.0553, edge: 0.0205, stake: 3.82, kelly_pct: 0.00382, eligibility: "research_only", reason_codes: ["synthetic_data"], conflicts: []});
  p.best_venue.quote_status = "fresh"; p.best_venue.verified_age_min = 2; p.best_venue.decimal = 1 / (p.fair_prob - 0.0205);
  p.current = {...(p.current || {}), eligibility: "research_only", reasons: [], changed: false, offer: {...((p.current || {}).offer || {}), status: "fresh", verified_age_min: 2}}; };
await withPick("priced pick: difference in points, EV in percent, stake in dollars, each with its own unit", fresh,
  b => /Difference \+2\.05 pp net EV \+5\.53% of the stake/.test(b) && /Suggested stake \$3\.82/.test(b) && /Price is 2\.05 points below the benchmark after fees\./.test(b) && !/Stake unavailable/.test(b));
await withPick("unknown fee: the fee and the stake are not numbers", p => { fresh(p); p.best_venue.fee_known = false; p.best_venue.raw_price = 0.37; p.stake = 0; p.eligibility = "unverified"; p.current.eligibility = "unverified"; p.current.reasons = ["fee_unknown"]; p.reason_codes = ["fee_unknown"]; },
  b => /Cost after fees Unavailable fee not confirmed Difference Unavailable/.test(b) && /Suggested stake Unavailable/.test(b) && /Stake unavailable\. Fee not confirmed\./.test(b));
await withPick("no price: says so and sizes nothing", p => { p.best_venue = null; p.stake = 0; },
  b => /Price Unavailable/.test(b) && /Price unavailable\./.test(b) && /Suggested stake Unavailable/.test(b) && !/\+0\.00/.test(b));

// ---------- 4. navigation: one name per page, old addresses, back, the header button
{ const {ctx, page, errs} = await open(1440, 900); await board(page, 1440);
  const nav = (await page.locator("nav.side .items").innerText()).replace(/\s+/g, " ");
  check("nav: four groups in order", /Market desk Opportunities All markets Research My bets Bets Session Guard Performance Overview Closing line value Execution review Settings/.test(nav), nav);
  for (const [old, title] of [["tracker", "Bets"], ["reports", "Performance"], ["clv", "Closing line value"]]) { await page.goto(`${base}/#/${old}`); await settle(page); check(`nav: the old address #/${old} opens ${title}`, (await page.locator("#page-title").innerText()) === title, await page.locator("#page-title").innerText()); }
  await page.goto(`${base}/#/markets`); await settle(page); await page.goto(`${base}/#/journal`); await settle(page); await page.goBack(); await settle(page);
  check("nav: back returns to the page before", (await page.locator("#page-title").innerText()) === "All markets");
  await page.locator("#top-record").click(); await settle(page);
  check("record bet: the header button opens the form", await page.locator("#modal-root").innerText().then(t => /Record bet/i.test(t)));
  await page.keyboard.press("Escape"); await settle(page);
  check("record bet: Escape closes it and nothing was saved", !(await page.locator("#modal-root").innerText().then(t => /A bet you placed yourself/.test(t))));
  check("nav: no script error", errs.length === 0, errs.join(" | ")); await ctx.close(); }

// ---------- 5. the board remembers its filter and sort across a reload and a trip to Research
{ const {ctx, page} = await open(1440, 900); await board(page, 1440);
  await page.locator('#page [data-act="opp.filter"]:has-text("Watch")').first().click(); await settle(page);
  await page.goto(`${base}/#/research`); await settle(page); await page.goto(`${base}/#/opportunities`); await settle(page);
  const pressed = () => page.locator('#page [data-act="opp.filter"][aria-pressed="true"]').first().innerText();
  check("filter: kept after a trip to Research", /Watch/.test(await pressed()), await pressed());
  await page.reload(); await page.waitForSelector('#page [data-act="opp.filter"]', {timeout: 20000}); await settle(page);
  check("filter: kept after a reload", /Watch/.test(await pressed()), await pressed()); await ctx.close(); }

// ---------- 6. keyboard, long names, motion
{ const {ctx, page} = await open(1440, 900); await board(page, 1440);
  await page.keyboard.press("Tab"); await page.keyboard.press("Tab"); await page.keyboard.press("Tab");
  const ring = await page.evaluate(() => { const a = document.activeElement, s = getComputedStyle(a); return {tag: a.tagName, ring: s.outlineStyle !== "none" || s.boxShadow !== "none"}; });
  check("keyboard: the focused control shows a ring", ring.ring, JSON.stringify(ring));
  await page.locator("#page tr[data-key]").first().focus(); await page.keyboard.press("Enter"); await page.waitForSelector("#lens .lbrief"); check("keyboard: Enter on a row opens the panel", true);
  await ctx.close(); }
{ const {ctx, page} = await open(390, 844); const long = "Borussia Mönchengladbach Supporters Athletic Association of Greater Westphalia";
  await page.route("**/api/board*", async route => { const r = await route.fetch(); const d = await r.json(); (d.picks || []).forEach(p => { p.side = long; if (p.event) p.event.home = long; }); await route.fulfill({response: r, json: d}); });
  await board(page, 390); check("long names at 390: the page does not grow sideways", (await over(page)) <= 1, await over(page)); await page.screenshot({path: `${out}/long-names-390.png`}); await ctx.close(); }
{ const {ctx, page, errs} = await open(1440, 900, 1, "no-preference"); await board(page, 1440);
  const frames = await page.evaluate(() => { const names = new Set(); for (const sh of document.styleSheets) { let rules = []; try { rules = sh.cssRules; } catch (e) {} for (const r of rules) if (r.type === 7) names.add(r.name); } return [...names]; });
  const want = ["shimmer", "fadein", "changed", "lensin", "pulse", "skpulse", "voltpulse", "busy", "scanring"];
  check("motion: every keyframe set is still in the stylesheet", want.every(k => frames.includes(k)), want.filter(k => !frames.includes(k)).join(", ") || frames.length + " sets");
  check("motion: the WebGL backdrop is still on the page", await page.locator("#flow").count() === 1);
  await openPick(page, 1440); check("motion on: the panel opens without a script error", errs.length === 0, errs.join(" | ")); await ctx.close(); }

await browser.close();
console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
