// Worst-case data through the real pages: long team names, missing prices, sixty picks, huge figures, a count of exactly one, nothing
// at all. The data enters where real data does (the API responses are rewritten in the test browser); no page or style is touched.
//   node docs/qa/signature/stress.mjs <private demo instance> [output folder for screenshots]
// Reports, per page and width: sideways page scroll, text cut off with no ellipsis, content running past its card.
import {createRequire} from "node:module";
import fs from "node:fs";
const BASE = process.argv[2], OUT = process.argv[3] || "";
if (!BASE || /:(4173|8765)\b/.test(BASE)) { console.error("Give the address of a private demo instance (not 4173 or 8765)."); process.exit(2); }
const require = createRequire((process.env.PLAYWRIGHT || "C:/Users/aidan/AppData/Local/npm-cache/_npx/9833c18b2d85bc59/node_modules") + "/");
const {chromium} = require("playwright-core");
const sleep = ms => new Promise(r => setTimeout(r, ms));
if (OUT) fs.mkdirSync(OUT, {recursive: true});

// ---- the worst realistic values
const TEAMS = ["Borussia Mönchengladbach", "Wolverhampton Wanderers", "Los Angeles Angels of Anaheim", "Anna-Karolína Schmiedlová", "Brighton & Hove Albion", "Jo", "Saint Mary's College of California Gaels", "Đồng Tháp"];
const BOOKS = [["williamhill_us", "Caesars Sportsbook & Casino"], ["hardrockbet", "Hard Rock Bet"], ["pointsbetus", "PointsBet (US)"]];
const rename = (ev, i) => { const m = {[ev.home]: TEAMS[i % TEAMS.length], [ev.away]: TEAMS[(i + 3) % TEAMS.length]}; return {m, ev: {...ev, home: m[ev.home], away: m[ev.away]}}; };
function worstBoard(b, mode) {
  if (mode === "empty") return {...b, picks: [], eligible: []};
  let picks = b.picks || [];
  if (mode === "one") picks = picks.slice(0, 1);
  else { const base = picks.slice(); while (picks.length < 60 && base.length) picks = picks.concat(base.map((p, k) => ({...p, selection_key: p.selection_key + "#" + picks.length + "-" + k}))); picks = picks.slice(0, 60); }
  picks = picks.map((p, i) => { const {m, ev} = rename(p.event, i); const q = {...p, event: ev, side: m[p.side] || p.side};
    if (i % 5 === 1) { q.best_venue = null; q.best_anywhere = null; q.ev = null; q.edge = null; q.stake = 0; q.all_venues = []; }                    // no price anywhere
    if (i % 5 === 2 && q.best_venue) { q.best_venue = {...q.best_venue, decimal: 1251, american: 125000, venue: BOOKS[0][0], name: BOOKS[0][1]}; q.ev = 18.4321; q.stake = 104250.5; q.kelly_pct = 0.25; }   // a huge price, return and stake
    if (i % 5 === 3 && q.best_venue) { q.best_venue = {...q.best_venue, decimal: 1.001, american: -100000}; q.ev = -0.9991; q.edge = -0.4412; q.fair_prob = 0.0004; }   // a tiny one
    if (i % 5 === 4) { q.point = q.market === "h2h" ? q.point : -1234.5; q.psr = 100; q.confluence = 100; }
    return q; });
  return {...b, picks, eligible: picks.filter(p => p.eligibility === "eligible")};
}
function worstEvents(es, mode) {
  if (mode === "empty") return [];
  return (mode === "one" ? es.slice(0, 1) : es).map((e, i) => { const {m, ev} = rename(e.event, i); const out = {...e, event: ev};
    if (i % 3 === 1) out.markets = {};                                                                                                                 // a game with no prices at all
    return out; });
}
function worstJournal(j, mode) {
  const rows = j.entries || []; if (!rows.length) return j;
  let entries = mode === "empty" ? [] : (mode === "one" ? rows.slice(0, 1) : Array.from({length: 240}, (_, i) => ({...rows[i % rows.length], id: 100000 + i})));
  entries = entries.map((r, i) => ({...r, ...(i % 4 === 0 ? {event_label: "Saint Mary's College of California Gaels @ Borussia Mönchengladbach", side: "Borussia Mönchengladbach", notes: "Took it late after the line moved three times; see bartholomew.fitzgerald@northwind-industries-holdings.example.com for the thread"} : {}),
    ...(i % 4 === 1 ? {stake: 1284500.75, profit: -1284500.75, result: "LOSS", odds_american: 125000, units: 128450.1} : {}), ...(i % 4 === 2 ? {venue: "", odds_american: null, tier: "", psr: null, event_label: ""} : {}), ...(i % 4 === 3 ? {side: "X", market: "prop", prop_player: "Giannis Sina Ugo Antetokounmpo", prop_stat: "PTS+REB+AST", point: 54.5} : {})}));
  const s = {...j.summary, ...(mode === "worst" ? {profit: -12845300.55, staked: 98765432.1, exposure: 1284500.75, units: -128453.1, max_drawdown: 12845300.55, pending: 1, settled: 240, wins: 1200, losses: 1040, pushes: 133, roi: -1.8432, win_rate: 0.5357} : {}), ...(mode === "one" ? {pending: 1, settled: 1, wins: 1, losses: 0} : {}), ...(mode === "empty" ? {pending: 0, settled: 0, wins: 0, losses: 0, pushes: 0, profit: 0, staked: 0, exposure: 0, units: 0, roi: null, win_rate: null, win_interval: null} : {})};
  return {...j, entries, summary: s};
}
const worstStatus = (s, mode) => mode !== "worst" ? s : {...s, credits_remaining: "1,284,500", user: {...s.user, display_name: "Aleksandra Wiśniewska-Kowalczyk", bankroll: 12845300.55, unit_size: 128453.01}};

const browser = await chromium.launch({channel: "msedge", headless: true});
const findings = [], errors = [];
for (const mode of ["worst", "one", "empty"]) {
  for (const [w, h] of [[1440, 900], [390, 844], [320, 640]]) {
    const ctx = await browser.newContext({viewport: {width: w, height: h}, reducedMotion: "reduce", hasTouch: w < 600, isMobile: w < 600});
    await ctx.addInitScript(() => { try { localStorage.setItem("iridium.prefs", JSON.stringify({intro: "off", motion: "reduced"})); } catch (e) {} });
    const rewrite = (glob, fn) => ctx.route(glob, async r => { if (r.request().method() !== "GET") return r.continue(); const res = await r.fetch(); let j; try { j = await res.json(); } catch (e) { return r.fulfill({response: res}); } r.fulfill({response: res, json: fn(j, mode)}); });
    await rewrite("**/api/board", worstBoard); await rewrite("**/api/events", worstEvents); await rewrite("**/api/journal?*", worstJournal); await rewrite("**/api/status", worstStatus);
    const p = await ctx.newPage(); p.on("pageerror", e => errors.push(`${mode} ${w}: ${e.message}`));
    await p.goto(BASE + "/#/home"); await sleep(1500);
    for (const [hash, name] of [["#/home", "home"], ["#/opportunities?filter=all", "board"], ["#/markets", "markets"], ["#/research", "research"], ["#/journal", "journal"]]) {
      await p.evaluate(x => { location.hash = x; }, hash); await sleep(1300);
      if (name === "board" && mode !== "empty") { const row = p.locator(w < 1024 ? "#page .opp-cards [data-key]" : "#page tr[data-key]").nth(mode === "one" ? 0 : 2); if (await row.count()) { await row.click(); await sleep(700); } }
      const f = await p.evaluate(() => { const out = {scroll: document.documentElement.scrollWidth - innerWidth, cut: [], past: [], bad: []};
        const roots = [document.getElementById("page"), document.getElementById("drawer-root"), document.querySelector("header.top")].filter(Boolean);
        for (const root of roots) for (const el of root.querySelectorAll("*")) { if (!el.getClientRects().length || el.closest(".sr-only")) continue; const cs = getComputedStyle(el);
          const own = [...el.childNodes].some(n => n.nodeType === 3 && n.nodeValue.trim());
          if (own && el.scrollWidth > el.clientWidth + 1 && /hidden|clip/.test(cs.overflowX) && cs.textOverflow !== "ellipsis") out.cut.push((el.className || el.tagName) + ": " + el.textContent.trim().slice(0, 40));
          if (own && /\b(NaN|undefined|null|Infinity)\b/.test(el.textContent) && !/aria/.test(el.tagName)) out.bad.push((el.className || el.tagName) + ": " + el.textContent.trim().slice(0, 50));
          const card = el.closest(".card, .tile, .hcard, .hact, .hlist, .game, .lens, .drawer"); if (card && card !== el && own) { const a = el.getBoundingClientRect(), b = card.getBoundingClientRect(); const scroller = el.closest(".tblwrap, .htrack, .ltabs, .subtabs, .leagues, .lens-list, .cal"); if (!scroller && a.right > b.right + 2 && a.width > 0) out.past.push((el.className || el.tagName) + ": " + el.textContent.trim().slice(0, 40)); } }
        out.cut = [...new Set(out.cut)].slice(0, 6); out.past = [...new Set(out.past)].slice(0, 6); out.bad = [...new Set(out.bad)].slice(0, 6); return out; });
      if (f.scroll > 1 || f.cut.length || f.past.length || f.bad.length) findings.push({mode, w, page: name, ...f});
      if (OUT) await p.screenshot({path: `${OUT}/${mode}-${w}-${name}.png`});
      if (name === "board") { await p.keyboard.press("Escape"); await sleep(200); }
    }
    await ctx.close();
  }
}
await browser.close();
for (const f of findings) console.log(`${f.mode} ${f.w} ${f.page}:` + (f.scroll > 1 ? ` page scrolls sideways by ${f.scroll}px;` : "") + (f.cut.length ? ` cut off: ${f.cut.join(" | ")};` : "") + (f.past.length ? ` past its card: ${f.past.join(" | ")};` : "") + (f.bad.length ? ` raw value: ${f.bad.join(" | ")}` : ""));
console.log(errors.length ? "errors: " + [...new Set(errors)].join(" | ") : "no JavaScript errors");
console.log(`${findings.length} page states with findings, of 45`);
process.exit(findings.length || errors.length ? 1 : 0);
