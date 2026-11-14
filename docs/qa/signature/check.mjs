// Browser checks for the evidence, slate and intro changes. Two private demo instances, never the real data folder:
//   node docs/qa/signature/check.mjs <fresh slate> <all-expired slate> [node_modules with playwright-core]
//   fresh slate:        a demo instance with a scan just run (playable and watching picks)
//   all-expired slate:  a demo instance serving a copy of a scan whose games have all started
// Slate states that neither instance is in (watch-only, never scanned, failed refresh, a later model run, a missing price time)
// are made by rewriting the API responses in the browser; the servers are only read.
import {createRequire} from "node:module";
const [FRESH, EXPIRED] = process.argv.slice(2);
const require = createRequire((process.argv[4] || process.env.PLAYWRIGHT || "C:/Users/aidan/AppData/Local/npm-cache/_npx/9833c18b2d85bc59/node_modules") + "/");
const {chromium} = require("playwright-core");
const sleep = ms => new Promise(r => setTimeout(r, ms));
const R = []; const check = (name, ok, info = "") => { R.push(!!ok); console.log((ok ? "PASS " : "FAIL ") + name + (!ok && info ? "  :: " + info : "")); };
const browser = await chromium.launch({channel: "msedge", headless: true});
const errors = [];
const SIZES = [[1440, 900, "desktop"], [390, 844, "phone"]];
async function open(w, h, prefs = {intro: "off"}) {
  const ctx = await browser.newContext({viewport: {width: w, height: h}, deviceScaleFactor: 1, reducedMotion: "reduce", hasTouch: w < 600});
  await ctx.addInitScript(p => { try { localStorage.setItem("iridium.prefs", JSON.stringify(p)); } catch (e) {} }, prefs);
  const p = await ctx.newPage(); p.on("pageerror", e => errors.push(e.message));
  return {ctx, p};
}
const text = async (p, sel) => ((await p.locator(sel).first().innerText().catch(() => "")) || "").replace(/\s+/g, " ").trim();
const rewrite = (p, path, fn) => p.route(u => new URL(u).pathname === path, async route => { const r = await route.fetch(); const d = await r.json(); await route.fulfill({response: r, json: fn(d) ?? d}); });
const rowSel = w => w < 1024 ? ".opp-cards [data-key]" : "tr[data-key]";

for (const [w, h, size] of SIZES) {
  // ------------------------------------------------------------------ the all-expired slate: Home says so and opens exactly that list
  {
    const {ctx, p} = await open(w, h);
    await p.goto(EXPIRED + "/#/home"); await p.waitForSelector(".hcard"); await sleep(500);
    const card = await text(p, ".hcard");
    const n = Number((/(\d+) from the last scan/.exec(card) || [])[1]);
    check(`${size} all-expired: Home's first card reads "No actionable prices", counts the last scan and offers Review Last Scan`, /No actionable prices/.test(card) && n > 0 && /all expired/.test(card) && /Review Last Scan/.test(card) && !/watching price|View Watch List/.test(card), card);
    const board = await text(p, ".hboard");
    check(`${size} all-expired: Today's Board is labelled Last Scan · All Expired and its rows say Expired with a last observed price`, /Last Scan · All Expired/i.test(board) && /last observed/.test(board) && /Expired/.test(board) && !/Watch List/i.test(board), board.slice(0, 200));
    if (w < 600) { const a = await p.locator(".hcard a.btn").first().boundingBox(), m = await p.locator(".hmonth").boundingBox(); check("phone all-expired: the way into the evidence sits above This Month", a && m && a.y + a.height < m.y, JSON.stringify([a && a.y, m && m.y])); }
    // the journey by keyboard on the desktop, by touch on the phone
    const btn = p.locator(".hcard a.btn").first();
    if (w < 600) await btn.tap(); else { await btn.focus(); await p.keyboard.press("Enter"); }
    await p.waitForSelector(".toolbar"); await sleep(500);
    const segs = await text(p, ".toolbar .seg");
    const rows = await p.locator(rowSel(w)).count();
    check(`${size} all-expired: Review Last Scan opens the Expired list, the same ${n} it counted; Watch is empty`, new RegExp(`Expired · ${n}\\b`).test(segs) && /Watch · 0\b/.test(segs) && rows === n && (await p.locator('.toolbar .seg [aria-pressed="true"]').innerText()).startsWith("Expired"), segs + " rows " + rows);
    const first = p.locator(rowSel(w)).first(); const rowText = (await first.innerText()).replace(/\s+/g, " ");
    check(`${size} all-expired: each row keeps its Expired status and its age`, /Expired/.test(rowText) && /\d+ (d|h|min)/.test(rowText), rowText);
    if (w < 600) await first.tap(); else { await first.focus(); await p.keyboard.press("Enter"); }
    await p.waitForSelector("#lens .lsum"); await sleep(900);
    const sum = await text(p, "#lens .lsum"), facts = await text(p, "#lens .lq .facts"), ladder = await text(p, "#lens .ladder");
    check(`${size} expired detail: the price is "Last Observed Price", no stake, the reason stays`, /Last Observed Price/i.test(sum) && !/Available Price/i.test(sum) && /Suggested Stake \?? ?\$0/i.test(sum) && /Event Started/i.test(sum), sum.slice(0, 260));
    check(`${size} expired detail: the price time carries its date and its real age, the event is Started, nothing reads just now or fresh`, /Price Changed [A-Z][a-z]{2} \d+, \d+:\d\d [AP]M \(\d+ (d|h) ago\)/i.test(facts) && /Event Status Started/i.test(facts) && !/just now/i.test(sum + facts + ladder) && !/\bfresh\b/i.test(sum + facts + ladder), facts);
    const tip = await p.locator("#lens .lq .facts span[title]").first().getAttribute("title");
    check(`${size} expired detail: inspection shows the full timestamp with its time zone`, /\d{4}/.test(tip || "") && /:\d\d:\d\d/.test(tip || "") && /(GMT|UTC|[A-Z]{2,5})\s*([+-]\d+)?$/.test((tip || "").trim()), tip);
    // back: the panel closes and the place in the list is kept
    if (w < 600) { await p.locator('#drawer-root [data-act="drawer.close"]').first().tap(); await sleep(400); check("phone: closing the sheet returns to the Expired list", (await p.locator("#drawer-root [role=dialog]").count()) === 0 && (await p.locator(rowSel(w)).count()) === n); }
    else { await p.keyboard.press("Escape"); await sleep(400); check("desktop: Escape closes the panel and focus returns to the row it came from", (await p.locator("#lens").count()) === 0 && await p.evaluate(() => !!document.activeElement && document.activeElement.matches("tr[data-key]"))); }
    await p.goBack(); await sleep(700);
    check(`${size}: Back returns to Home`, (await p.locator(".hcard").count()) > 0);
    // Research on a started game
    const id = await p.evaluate(async () => (await (await fetch("/api/events")).json()).find(e => e.current && e.current.started && e.data_label !== "fixture").event.id);
    await p.goto(EXPIRED + "/#/research/game/" + encodeURIComponent(id)); await p.waitForSelector("#game-body table"); await sleep(500);
    const head = await text(p, "#page .flex.between .muted.small"), thead = await text(p, "#game-body table thead");
    check(`${size} started game: the header says Started and the Pinnacle quote is aged now, the price column is Last Observed Price`, /Started \d/.test(head) && !/\(fresh\)/.test(head) && /Last Observed Price/i.test(thead) && /Model − No-Vig/i.test(thead), head + " | " + thead);
    await p.goto(EXPIRED + "/#/research/game/" + encodeURIComponent(id) + "?tab=markets"); await p.waitForSelector("#game-body table.stack-m"); await sleep(600);
    const mrow = await text(p, "#game-body table.stack-m tbody tr");
    check(`${size} started game, Markets: the best price is expired with its age, never fresh`, /expired · \d+ (d|h|min) old/.test(mrow) && !/fresh/.test(mrow), mrow);
    await ctx.close();
  }
  // ------------------------------------------------------------------ the fresh slate: one model number, and the unchanged playable state
  {
    const {ctx, p} = await open(w, h);
    await p.goto(FRESH + "/#/home"); await p.waitForSelector(".hcard"); await sleep(500);
    const card = await text(p, ".hcard");
    const counts = await p.evaluate(async () => { const b = await (await fetch("/api/board")).json(); const s = x => (x.current && x.current.eligibility) || x.eligibility; const n = {playable: 0, watching: 0, expired: 0}; b.picks.forEach(x => n[["eligible", "research_only"].includes(s(x)) ? "playable" : (s(x) === "expired" ? "expired" : "watching")]++); return n; });
    check(`${size} fresh: Home leads with the playable count and the button for that state (View Board when something is playable, else the watch list)`, card.startsWith(String(counts.playable)) && (counts.playable ? /View Board/ : /View Watch List/).test(card) && new RegExp(`\\b${counts.watching} (watching price|on the watch list)`).test(card), card + " " + JSON.stringify(counts));
    await p.goto(FRESH + "/#/opportunities"); await p.waitForSelector(".toolbar"); await sleep(400);
    const segs = await text(p, ".toolbar .seg");
    check(`${size} fresh: Opportunities shows the same counts, and no Expired list when nothing has expired`, new RegExp(`· ${counts.playable} Watch · ${counts.watching}\\b`).test(segs) && (counts.expired ? /Expired · /.test(segs) : !/Expired/.test(segs)), segs);
    if (counts.playable) {
      await p.locator(rowSel(w)).first().click(); await p.waitForSelector("#lens .lsum"); await sleep(700);
      const sum = await text(p, "#lens .lsum"), facts = await text(p, "#lens .lq .facts");
      check(`${size} eligible detail: the price is the Available Price and the event is Scheduled`, /Available Price/i.test(sum) && !/Last Observed/i.test(sum) && /Event Status Scheduled/i.test(facts), sum.slice(0, 120) + " | " + facts);
      await p.keyboard.press("Escape");
    }
    // the same snapshot in both places: every model signal's number is the table's number for that side
    const game = await p.evaluate(async () => { for (const e of await (await fetch("/api/events")).json()) { const d = await (await fetch("/api/event/" + encodeURIComponent(e.event.id))).json(); const s = (d.signals || []).filter(x => x.family === "model" && x.side !== "*" && d.model_sides?.[x.market]?.[x.side]).sort((a, b) => b.score - a.score)[0]; if (s && (d.signals || []).filter(x => x.side !== "*").sort((a, b) => b.score - a.score).slice(0, 6).includes(s)) return {id: e.event.id, side: s.side, market: s.market, prob: d.model_sides[s.market][s.side].prob, push: d.model_sides[s.market][s.side].p_push, fair: d.markets[s.market].sides[s.side].fair, text: s.explanation[0]}; } return null; });
    if (game) {
      await p.goto(FRESH + "/#/research/game/" + encodeURIComponent(game.id)); await p.waitForSelector("#game-body table"); await sleep(500);
      const want = (100 * game.prob).toFixed(1) + "%", gap = (game.prob - game.fair >= 0 ? "+" : "") + (100 * (game.prob - game.fair)).toFixed(2) + " pp";
      const rows = (await p.locator("#game-body table tbody tr").allInnerTexts()).map(t => t.replace(/\s+/g, " "));
      const row = rows.find(t => t.includes(want) && t.includes(gap)) || "";
      check(`${size} same snapshot: the table's model number for ${game.side} is the signal's (${want}) and the gap is model minus no-vig from unrounded values (${gap})`, !!row && game.text.includes(want), rows.join(" | ").slice(0, 300));
      check(`${size}: a push is shown beside the model number when there is one`, game.push > 0 ? /push \d/.test(row) : !/push/.test(row), row);
      const sig = await text(p, "#game-body .grid.two > .card:nth-child(2)");
      check(`${size}: the signal carries its issue time and basis, and is not called earlier`, /Issued [A-Z][a-z]{2} \d+, \d+:\d\d [AP]M · P\(win/.test(sig) && !/Earlier model run/.test(sig), sig.slice(-300));
      const foot = await text(p, "#game-body .grid.two > .card:nth-child(1) > .muted.small");
      check(`${size}: the table names its basis, issue time, scan and version`, /P\(win \| decided\)/.test(foot) && /issued [A-Z][a-z]{2} \d+/.test(foot) && /scan \d+/.test(foot) && /iridium \d|version not recorded/.test(foot), foot);
      // two different model runs: the same page when the table's record has moved on from the signal
      await rewrite(p, "/api/event/" + game.id, d => { const m = d.model_sides[game.market][game.side]; m.prob = Math.min(0.99, m.prob + 0.05); d.model_record.issued = new Date(Date.parse(d.model_record.issued) + 3600000).toISOString(); });
      await p.reload(); await p.waitForSelector("#game-body table"); await sleep(500);
      const sig2 = await text(p, "#game-body .grid.two > .card:nth-child(2)");
      check(`${size} two model runs: the signal keeps its own number, is labelled Earlier model run, and both times are shown`, sig2.includes(want) && /Earlier model run · Issued .+ the table shows the run issued /.test(sig2), sig2.slice(0, 400));
      // no model leg: Unavailable, never a number
      await p.unroute(u => new URL(u).pathname === "/api/event/" + game.id);
      await rewrite(p, "/api/event/" + game.id, d => { delete d.model_sides[game.market]; });
      await p.reload(); await p.waitForSelector("#game-body table"); await sleep(500);
      const rows3 = (await p.locator("#game-body table tbody tr").allInnerTexts()).map(t => t.replace(/\s+/g, " ")).filter(t => t.startsWith(game.side));
      check(`${size} no model leg: the model and the gap read Unavailable`, rows3.some(t => (t.match(/Unavailable/g) || []).length === 2), rows3.join(" | "));
    } else check(`${size}: a game with a model signal exists on the fresh slate`, false);
    await ctx.close();
  }
  // ------------------------------------------------------------------ states made in the browser
  {
    // watch-only: nothing playable, nothing expired
    let {ctx, p} = await open(w, h);
    await rewrite(p, "/api/board", d => { d.picks.forEach(x => { if (["eligible", "research_only"].includes(x.current.eligibility)) { x.current.eligibility = "watch_price"; x.current.reasons = ["nonpositive_net_ev"]; x.current.actionable = false; } }); });
    await p.goto(FRESH + "/#/home"); await p.waitForSelector(".hcard"); await sleep(500);
    let card = await text(p, ".hcard"); const nW = Number((/(\d+) (watching price|on the watch list)/.exec(card) || [])[1]);
    check(`${size} watch-only: Home shows the real watch count and View Watch List`, card.startsWith("0") && nW > 0 && /View Watch List/.test(card) && !/No actionable/.test(card), card);
    await p.locator(".hcard a.btn").first().click(); await p.waitForSelector(".toolbar"); await sleep(500);
    check(`${size} watch-only: the button opens exactly that list`, new RegExp(`Watch · ${nW}\\b`).test(await text(p, ".toolbar .seg")) && (await p.locator(rowSel(w)).count()) === nW && (await p.locator('.toolbar .seg [aria-pressed="true"]').innerText()).startsWith("Watch"), await text(p, ".toolbar .seg"));
    await ctx.close();
    // a price with no source time
    ({ctx, p} = await open(w, h));
    await rewrite(p, "/api/board", d => { const x = d.picks.find(x => x.best_venue); x.best_venue.source_ts = null; x.best_venue.price_age_min = null; x.current.offer.price_age_min = null; x.current.offer.status = "unknown"; d.__key = x.selection_key; d.picks = [x]; });
    await p.goto(FRESH + "/#/opportunities?filter=all"); await p.waitForSelector(rowSel(w)); await p.locator(rowSel(w)).first().click(); await p.waitForSelector("#lens .lsum"); await sleep(700);
    const facts = await text(p, "#lens .lq .facts"), sum = await text(p, "#lens .lsum");
    check(`${size} missing price time: it reads "not reported by the feed" and the price is not verified as fresh`, /Price Changed not reported by the feed/i.test(facts) && !/Verified \?? ?Fresh/i.test(sum), facts + " | " + sum.slice(-160));
    await ctx.close();
    // never scanned
    ({ctx, p} = await open(w, h));
    for (const path of ["/api/board", "/api/events", "/api/pinnacle", "/api/arbs"]) await p.route(u => new URL(u).pathname === path, r => r.fulfill({status: 404, json: {detail: "No scan yet. Press Scan to load today's games."}}));
    await rewrite(p, "/api/status", d => { d.last_scan = null; d.scan_id = null; });
    await p.goto(FRESH + "/#/home"); await p.waitForSelector(".hcard"); await sleep(500);
    card = await text(p, ".hcard");
    check(`${size} never scanned: the existing wording stays ("No scan yet"), and nothing scans by itself`, /No scan yet/i.test(card) && /No Scan Yet/i.test(await text(p, ".hboard")), card);
    await ctx.close();
    // failed refresh: the last figures stay, marked, and the first card does not change its claim
    ({ctx, p} = await open(w, h));
    await p.goto(FRESH + "/#/home"); await p.waitForSelector(".hcard"); await sleep(500);
    const before = await text(p, ".hcard");
    await p.route(u => ["/api/status", "/api/board"].includes(new URL(u).pathname), r => r.fulfill({status: 500, json: {detail: "feed down"}}));
    await p.evaluate(() => import("/static/js/core.js").then(m => m.loadAll())); await sleep(600);
    check(`${size} failed refresh: the banner appears and the first card keeps its last figures`, /Status refresh failed/i.test(await text(p, "#page .errbox")) && (await text(p, ".hcard")) === before, await text(p, "#page"));
    await ctx.close();
  }
}

// ------------------------------------------------------------------ the intro: one signature, about 4.2 s
for (const [w, h, size] of SIZES) {
  const ctx = await browser.newContext({viewport: {width: w, height: h}, deviceScaleFactor: 1, reducedMotion: "reduce"});
  await ctx.addInitScript(() => {
    window.__m = {run: 0, out: 0, gone: 0, max: 0, lit: 0, plays: 0, audio: [], flowAtRun: null}; const A = window.Audio;
    window.Audio = function (...a) { const x = new A(...a); const p0 = x.pause.bind(x); x.pause = () => { window.__m.audio.push(["pause", Math.round(performance.now())]); return p0(); }; x.addEventListener("play", () => window.__m.audio.push(["play", Math.round(performance.now())])); return x; };
    const tick = () => { const el = document.getElementById("intro"), t = performance.now(), m = window.__m;
      if (el) { if (!m.run && el.classList.contains("run")) { m.run = t; m.plays++; m.flowAtRun = !!document.getElementById("flow"); } if (!m.out && el.classList.contains("out")) m.out = t;
        const wd = el.querySelector(".word"), mk = el.querySelector("svg.mark"); if (m.run && wd && mk && Number(getComputedStyle(wd).opacity) > 0.3) { const r = wd.getBoundingClientRect(), k = mk.getBoundingClientRect(); m.max = Math.max(m.max, Math.abs((r.left + r.right) / 2 - (k.left + k.right) / 2)); if (!m.lit && getComputedStyle(wd).opacity === "1") m.lit = t; }
      } else if (m.run && !m.gone) m.gone = t;
      requestAnimationFrame(tick); };
    requestAnimationFrame(tick);
  });
  const p = await ctx.newPage(); p.on("pageerror", e => errors.push(e.message));
  await p.goto(FRESH + "/#/research?league=nfl", {waitUntil: "commit"});
  for (let i = 0; i < 90; i++) { await sleep(100); if (await p.evaluate(() => window.__m && window.__m.gone)) break; }
  await sleep(400);
  const m = await p.evaluate(() => ({...window.__m, title: document.getElementById("page-title").textContent, inert: document.getElementById("app").hasAttribute("inert"), plate: !!document.querySelector(".plate"), flowing: document.documentElement.classList.contains("flowing"), focusIn: !!document.activeElement && !document.activeElement.closest("#intro")}));
  const total = m.gone - m.run, lit = m.lit - m.run, out = m.out - m.run;
  check(`${size} intro: one play on a direct Research link, ${Math.round(total)} ms from first frame to gone (about 4.2 s), over the right page`, m.plays === 1 && total > 3900 && total < 4600 && m.title === "Research", JSON.stringify({total, title: m.title}));
  check(`${size} intro: the word is never legible more than 12 px from its place (${m.max.toFixed(1)} px)`, m.max <= 12, String(m.max));
  check(`${size} intro: one light-up after the geometry is still (fully lit ${Math.round(lit)} ms), then a hold of about half a second before the dissolve (${Math.round(out)} ms)`, lit > 2900 && lit < 3400 && out - lit > 400 && out > 3700 && out < 4100, JSON.stringify({lit, out}));
  check(`${size} intro: no plate behind the mark, the app is live afterwards and nothing is trapped`, !m.plate && !m.inert && m.focusIn);
  check(`${size} intro: the cue is not cut when the reveal ends by itself`, !m.audio.some(a => a[0] === "pause"), JSON.stringify(m.audio));
  check(`${size} intro: the moving light starts only after the reveal has left`, m.flowAtRun === false && m.flowing, JSON.stringify({flowAtRun: m.flowAtRun, flowing: m.flowing}));
  await p.evaluate(() => { location.hash = "#/markets"; }); await sleep(900);
  check(`${size} intro: a route change does not replay it`, (await p.evaluate(() => window.__m.plays)) === 1 && (await p.locator("#intro").count()) === 0);
  // Skip stops the cue; Replay plays once more
  await p.evaluate(() => import("/static/js/intro.js").then(x => x.replayIntro())); await sleep(1200);
  await p.keyboard.press("Escape"); await sleep(700);
  check(`${size} intro: Escape skips a replay, stops the cue and returns the app`, (await p.locator("#intro").count()) === 0 && (await p.evaluate(() => window.__m.audio.some(a => a[0] === "pause") && !document.getElementById("app").hasAttribute("inert"))));
  await ctx.close();
}
check("no JavaScript errors", errors.length === 0, errors.slice(0, 4).join(" | "));
await browser.close();
console.log(`\n${R.filter(Boolean).length} of ${R.length} passed`);
process.exit(R.every(Boolean) ? 0 : 1);
