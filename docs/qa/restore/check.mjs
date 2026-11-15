// End-to-end checks through the website address (the forwarder on 4173), the way a person opens it.
//   node docs/qa/restore/check.mjs <address> [--scan]
// Run it against a PRIVATE demo instance (or a forwarder started with IRIDIUM_PORT=<that instance>). --scan also presses Scan, which
// writes a demo scan into that instance's data folder: never use it on the owner's own preview (4173 -> 8765).
import {createRequire} from "node:module";
const require = createRequire("C:/Users/aidan/AppData/Local/npm-cache/_npx/9833c18b2d85bc59/node_modules/");
const {chromium} = require("playwright-core");
const SITE = process.argv.slice(2).find(a => !a.startsWith("--"));
if (!SITE) { console.error("Give the address of a private demo instance, for example http://127.0.0.1:8791"); process.exit(2); }
const sleep = ms => new Promise(r => setTimeout(r, ms));
const R = []; const check = (name, ok, info = "") => { R.push(!!ok); console.log((ok ? "PASS " : "FAIL ") + name + (info ? "  :: " + info : "")); };
const browser = await chromium.launch({channel: "msedge", headless: true});
const errors = [];
// counts every time a reveal starts on this page load (full or still), and when
const COUNT = () => {
  window.__plays = 0; window.__startAt = 0; window.__endAt = 0;
  const seen = new WeakSet();
  const look = () => { const el = document.getElementById("intro"); if (el && (el.classList.contains("run") || el.classList.contains("still")) && !seen.has(el)) { seen.add(el); window.__plays++; window.__startAt = performance.now(); } if (!el && window.__startAt && !window.__endAt) window.__endAt = performance.now(); };
  new MutationObserver(look).observe(document, {subtree: true, childList: true, attributes: true, attributeFilter: ["class"]});
  // the point of light, frame by frame: how far any lit part strays from the path it travels (the slash, then across to the dot),
  // how far the point is from the end of the slash while it draws it, and the aura's strength before the climb, after it and at the flash
  const L = window.__light = {frames: 0, stray: 0, lead: 0, g0: null, g1: null, peak: 0, h0: null, h1: null}; let t0 = 0;
  const seg = (q, a, b) => { const vx = b[0] - a[0], vy = b[1] - a[1], k = Math.max(0, Math.min(1, ((q[0] - a[0]) * vx + (q[1] - a[1]) * vy) / (vx * vx + vy * vy))); return Math.hypot(q[0] - a[0] - k * vx, q[1] - a[1] - k * vy); };
  const tick = () => {
    const el = document.getElementById("intro"), svg = el && el.querySelector("svg.mark");
    if (el && svg && el.classList.contains("run") && !el.classList.contains("out")) {
      if (!t0) t0 = performance.now();
      const t = performance.now() - t0, m = svg.getScreenCTM().inverse(), at = c => { const r = c.getBoundingClientRect(), q = new DOMPoint(r.x + r.width / 2, r.y + r.height / 2).matrixTransform(m); return [q.x, q.y, r.width / 2 * m.a]; };
      for (const c of svg.querySelectorAll(".light circle")) if (+getComputedStyle(c).opacity > 0.02) { const q = at(c); L.stray = Math.max(L.stray, Math.min(seg(q, [91.2, 210.6], [127.4, 58.7]), seg(q, [127.4, 58.7], [181.5, 69.5]))); }
      const head = at(svg.querySelector(".light .head")), halo = svg.querySelector(".light .halo"), drawn = 1 - parseFloat(getComputedStyle(svg.querySelector(".bar")).strokeDashoffset) / 100;
      if (t > 400 && t < 1500) L.lead = Math.max(L.lead, Math.abs((210.6 - head[1]) / 151.9 - drawn) * 156.2);
      const g = +getComputedStyle(el.querySelector(".glow")).opacity, h = [+getComputedStyle(halo).opacity, at(halo)[2]];
      if (t <= 400) { L.g0 = g; L.h0 = h; } if (t <= 1500) { L.g1 = g; L.h1 = h; } L.peak = Math.max(L.peak, g); L.frames++;
    }
    requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
};
async function open(opts = {}) {
  const ctx = await browser.newContext({viewport: {width: 1440, height: 900}, deviceScaleFactor: 1, reducedMotion: "no-preference", ...opts});
  await ctx.addInitScript(COUNT);
  const p = await ctx.newPage();
  p.on("pageerror", e => errors.push(e.message));
  return {ctx, p};
}
const intro = p => p.evaluate(() => { const e = document.getElementById("intro"); if (!e) return null; const r = e.getBoundingClientRect(), cs = getComputedStyle(e); return {run: e.classList.contains("run"), still: e.classList.contains("still"), covers: r.width >= innerWidth && r.height >= innerHeight, opacity: cs.opacity, z: cs.zIndex, inert: document.getElementById("app").hasAttribute("inert"), top: document.elementFromPoint(innerWidth / 2, innerHeight / 2).closest("#intro") !== null}; });
const gone = async (p, ms = 9000) => { const t = Date.now(); while (Date.now() - t < ms) { if (!(await p.evaluate(() => !!document.getElementById("intro")))) return Date.now() - t; await sleep(50); } return -1; };
const plays = p => p.evaluate(() => window.__plays);
const home = p => p.evaluate(() => ({title: document.getElementById("page-title").textContent, side: getComputedStyle(document.querySelector("nav.side")).display !== "none", bottom: getComputedStyle(document.getElementById("bottom-nav")).display !== "none", search: !!document.querySelector("header.top [data-act*=cmdk], header.top .search, header.top button"), kpis: document.querySelectorAll("#page .hstrip .hcard").length, profile: !!document.querySelector("#page .hprofile"), sections: [...document.querySelectorAll("#page section.hact, #page section.hlist")].map(s => ((s.querySelector(".htitle") || {}).textContent || "").trim()), order: [...document.querySelectorAll("#page section.hact, #page section.hlist")].map(s => { const r = s.getBoundingClientRect(); return [Math.round(r.left), Math.round(r.top + scrollY)]; }), recent: document.querySelectorAll("#page .hrecent .hrow").length, next: document.querySelectorAll("#page .hnext .hrow").length, overflow: document.documentElement.scrollWidth - innerWidth}));

// ------------------------------------------------------------------ 1. a fresh tab at the address the user opens
{
  const {ctx, p} = await open();
  const t0 = Date.now();
  await p.goto(SITE + "/?v=9#/home", {waitUntil: "commit"});
  await sleep(900);
  const url = p.url();
  check("the website address lands on the real dashboard, query and route intact", /^http:\/\/127\.0\.0\.1:\d+\/\?v=9#\/home$/.test(url), url);
  const st = await p.evaluate(async () => { const s = await (await fetch("/api/status")).json(); return {product: s.product, version: s.version, token: (document.querySelector('meta[name="iridium-token"]') || {}).content ? "present" : "missing", modules: !!document.querySelector('script[type=module][src*="app.js"]')}; });
  check("it is the Iridium 0.11.0 dashboard served by its own backend, with its session token", st.product === "Iridium" && st.version === "0.11.0" && st.token === "present", JSON.stringify(st));
  const i1 = await intro(p);
  check("the intro is on screen within a second of the load: running, covering the window, on top, with the app inert beneath", i1 && i1.run && i1.covers && i1.top && i1.opacity === "1" && i1.inert, JSON.stringify(i1));
  const assets = await p.evaluate(async () => { const cue = await fetch("/static/audio/intro-cue.m4a"); return {cue: cue.status, type: cue.headers.get("content-type"), font: document.fonts.status, svg: !!document.querySelector("#intro svg.mark"), word: (document.querySelector("#intro .word") || {}).textContent}; });
  check("the intro's assets resolve (mark, wordmark, startup cue)", assets.cue === 200 && assets.svg && /IRIDIUM/i.test(assets.word || ""), JSON.stringify(assets));
  const under = await p.evaluate(() => document.getElementById("page-title").textContent);
  check("the dashboard is already loading underneath", under === "Home", under);
  const took = await gone(p);
  const d = await p.evaluate(() => Math.round(window.__endAt - window.__startAt));
  check("it plays through uninterrupted and dismisses itself after its last hold (about 4.2 s)", took > 0 && d > 3900 && d < 4700, d + " ms from start to removal");
  check("exactly one play on this load", (await plays(p)) === 1, String(await plays(p)));
  const L = await p.evaluate(() => window.__light);
  check("the point of light never shows off its path, and stays on the end of the slash it draws (within 3 units of 256)", L.frames > 60 && L.stray < 3 && L.lead < 3, JSON.stringify({frames: L.frames, stray: +L.stray.toFixed(1), lead: +L.lead.toFixed(1)}));
  check("the aura builds as the point climbs (the glow and the point's halo both brighten, the halo widens), then the flash", L.g0 < 0.15 && L.g1 > L.g0 + 0.3 && L.h1[0] > L.h0[0] + 0.4 && L.h1[1] > L.h0[1] * 2 && L.peak > 0.9 && L.peak > L.g1 + 0.35, JSON.stringify({glow: [L.g0, L.g1, L.peak].map(x => +x.toFixed(2)), halo: [L.h0, L.h1].map(x => x.map(y => +y.toFixed(2)))}));
  const h = await home(p);
  check("Home is the original layout: side rail, top bar, four KPI cards, profile, then This Month / Up Next over Today's Board / Recent Bets", h.title === "Home" && h.side && !h.bottom && h.kpis === 4 && h.profile && h.sections.join("|") === "This Month|Today's Board|Up Next|Recent Bets" && h.overflow <= 0, JSON.stringify(h));
  check("existing records load (Up Next games, Recent Bets rows)", h.next > 0 && h.recent > 0, `${h.next} games, ${h.recent} bets`);
  const cold = d;

  // -------------------------------------------------------------- 2. inside the app nothing replays it
  await p.locator('nav.side a[href^="#/research"]').click(); await sleep(1400);
  check("Research opens from the rail with no intro", (await p.evaluate(() => document.getElementById("page-title").textContent === "Research" && !document.getElementById("intro") && document.querySelectorAll("a.game").length > 0)) && (await plays(p)) === 1);
  await p.locator("button.league").nth(2).click(); await sleep(500);
  check("a filter change is immediate and plays nothing", (await p.evaluate(() => !document.getElementById("intro") && /league=/.test(location.hash))) && (await plays(p)) === 1, await p.evaluate(() => location.hash));
  await p.locator('nav.side a[href^="#/home"]').click(); await sleep(1400);
  check("back to Home with no intro", (await p.evaluate(() => document.getElementById("page-title").textContent === "Home" && !document.getElementById("intro"))) && (await plays(p)) === 1);
  for (const pg of ["opportunities", "markets", "journal", "performance", "settings"]) { await p.locator(`nav.side a[href^="#/${pg}"]`).click(); await sleep(1100); }
  check("Opportunities, Markets, Journal, Performance and Settings all open, still with one play", (await p.evaluate(() => document.getElementById("page-title").textContent === "Settings" && !document.getElementById("intro"))) && (await plays(p)) === 1);
  await p.keyboard.press("Control+k"); await sleep(400);
  const cmdk = await p.evaluate(() => !!document.querySelector(".cmdk input"));
  await p.keyboard.type("jour"); await sleep(300);
  const hits = await p.evaluate(() => document.querySelectorAll(".cmdk [role=option], .cmdk li, .cmdk .row").length);
  await p.keyboard.press("Escape"); await sleep(300);
  check("Search opens with Ctrl+K, finds things, and closes", cmdk && hits > 0 && !(await p.evaluate(() => !!document.querySelector(".cmdk"))), `${hits} results`);
  const demo = await p.evaluate(async () => (await (await fetch("/api/status")).json()).environment === "demo");
  if (demo && process.argv.includes("--scan")) {     // a scan writes records: only on a demo instance AND only when asked for (the owner's own preview on 4173/8765 is a demo instance over shared fixture data: never pass --scan there)
    await p.locator('nav.side a[href^="#/home"]').click(); await sleep(1200);
    await p.locator("header.top button", {hasText: "Scan"}).first().click(); await sleep(4000);
    check("a (demo) scan runs from the top bar and plays nothing", (await p.evaluate(() => !document.getElementById("intro"))) && (await plays(p)) === 1, await p.evaluate(() => (document.querySelector("header.top") || {}).innerText.replace(/\s+/g, " ").slice(0, 80)));
    await p.keyboard.press("Escape"); await sleep(300);
  } else console.log("SKIP scan: " + (demo ? "pass --scan to press Scan (private test instances only)" : "not a demo instance"));

  // -------------------------------------------------------------- 3. refresh in the same tab
  await p.evaluate(() => { location.hash = "#/home"; }); await sleep(900);
  await p.reload({waitUntil: "commit"}); await sleep(900);
  const i2 = await intro(p);
  check("a normal refresh in the same tab plays the intro again", i2 && i2.run && i2.covers && i2.inert, JSON.stringify(i2));
  await gone(p);
  const warm = await p.evaluate(() => Math.round(window.__endAt - window.__startAt));
  check("exactly once on that refresh, and Home is there after it", (await plays(p)) === 1 && (await p.evaluate(() => document.getElementById("page-title").textContent === "Home" && !document.getElementById("app").hasAttribute("inert"))), String(await plays(p)));
  check("cold start and warm refresh play the same length", Math.abs(cold - warm) < 350, `${cold} ms cold, ${warm} ms warm`);
  await p.evaluate(() => { try { sessionStorage.setItem("iridium.intro.played", "1"); } catch (e) {} });
  await p.reload({waitUntil: "commit"}); await sleep(900);
  check("a tab that already carries the old played flag still plays it", !!(await intro(p)) && (await p.evaluate(() => sessionStorage.getItem("iridium.intro.played") === "1")));

  // -------------------------------------------------------------- 4. Skip, Replay, intro off
  await p.locator("#intro .skip").click();
  const skipped = await gone(p, 2000);
  check("Skip dismisses it at once and the app is live", skipped >= 0 && skipped < 700 && !(await p.evaluate(() => document.getElementById("app").hasAttribute("inert"))), skipped + " ms");
  await p.locator('nav.side a[href^="#/settings"]').click(); await sleep(1200);
  await p.locator("button", {hasText: "Replay"}).first().click(); await sleep(900);
  const i3 = await intro(p);
  check("Replay in Settings plays it again", i3 && i3.run && i3.covers, JSON.stringify(i3));
  await p.keyboard.press("Escape"); await gone(p, 2000);
  await p.locator('input[data-change="ap.introOn"]').uncheck(); await sleep(300);
  await p.reload({waitUntil: "commit"}); await sleep(1200);
  check("Play On Launch off: a refresh goes straight to the app", (await intro(p)) === null && (await plays(p)) === 0 && (await p.evaluate(() => document.getElementById("page-title").textContent === "Settings")));
  await p.locator('input[data-change="ap.introOn"]').check(); await sleep(300);
  await p.reload({waitUntil: "commit"}); await sleep(900);
  check("Play On Launch back on: the next refresh plays it", !!(await intro(p)));
  await ctx.close();
}
// ------------------------------------------------------------------ 5. direct entry into Research
{
  const {ctx, p} = await open();
  await p.goto(SITE + "/#/research?league=nfl", {waitUntil: "commit"}); await sleep(900);
  const i = await intro(p);
  await gone(p);
  const r = await p.evaluate(() => ({url: location.href, title: document.getElementById("page-title").textContent, league: (document.querySelector("button.league[aria-pressed=true]") || {}).textContent, games: document.querySelectorAll("a.game").length}));
  check("direct entry into Research: the intro plays once, then Research is there with its league filter", i && i.run && (await plays(p)) === 1 && r.title === "Research" && /NFL/.test(r.league || "") && r.games > 0 && /#\/research\?league=nfl$/.test(r.url), JSON.stringify(r));
  await ctx.close();
}
// ------------------------------------------------------------------ 6. a machine with animation effects off (what this machine's browsers report)
{
  const {ctx, p} = await open({reducedMotion: "reduce"});
  await p.goto(SITE + "/?v=9#/home", {waitUntil: "commit"}); await sleep(900);
  const i = await intro(p);
  check("animation effects off in Windows, nothing chosen in Settings: the full intro still plays and Motion is Full", i && i.run && !i.still && (await p.evaluate(() => document.documentElement.dataset.motion)) === "full", JSON.stringify(i));
  await ctx.close();
}
// ------------------------------------------------------------------ 6b. Motion set to System on that machine
{
  const {ctx, p} = await open({reducedMotion: "reduce"});
  await ctx.addInitScript(() => { try { localStorage.setItem("iridium.prefs", JSON.stringify({motion: "auto"})); } catch (e) {} });
  await p.goto(SITE + "/?v=9#/home", {waitUntil: "commit"}); await sleep(700);
  const i = await intro(p);
  check("Motion set to System there: the intro is skipped entirely and the app is simply there", i === null && (await plays(p)) === 0 && (await p.evaluate(() => document.documentElement.dataset.motion === "reduced" && !document.getElementById("app").hasAttribute("inert") && document.getElementById("page-title").textContent === "Home")), JSON.stringify(i));
  check("reduced motion: Home is there and a page change is immediate", await p.evaluate(async () => { location.hash = "#/markets"; await new Promise(r => setTimeout(r, 150)); return document.getElementById("page-title").textContent === "Markets"; }));
  await ctx.close();
}
// ------------------------------------------------------------------ 7. phone width
{
  const {ctx, p} = await open({viewport: {width: 390, height: 844}, deviceScaleFactor: 2, isMobile: true, hasTouch: true});
  await p.goto(SITE + "/?v=9#/home", {waitUntil: "commit"}); await sleep(900);
  const i = await intro(p);
  await sleep(3300);     // the finished composition, just before it leaves
  const word = await p.evaluate(() => { const w = document.querySelector("#intro .word"); if (!w) return null; const r = w.getBoundingClientRect(); return {left: Math.round(r.left), right: Math.round(r.right), vw: innerWidth}; });
  await gone(p);
  const h = await home(p);
  check("phone: the intro plays and fits the screen", i && i.run && i.covers && word && word.left >= 0 && word.right <= word.vw && Math.abs((word.left + word.right) / 2 - word.vw / 2) < 12, JSON.stringify(word));
  check("phone: Home in the original responsive order, bottom navigation instead of the rail, no sideways scroll", h.title === "Home" && !h.side && h.bottom && h.kpis === 4 && h.sections.join("|") === "This Month|Today's Board|Up Next|Recent Bets" && h.order.every((o, k) => k === 0 || o[1] > h.order[k - 1][1]) && h.overflow <= 0, JSON.stringify({sections: h.sections, order: h.order, overflow: h.overflow}));
  const tabs = await p.evaluate(() => [...document.querySelectorAll("#bottom-nav a")].map(a => a.textContent.trim()));
  if (await p.locator('#bottom-nav a[href^="#/research"]').count()) await p.locator('#bottom-nav a[href^="#/research"]').click();
  else { await p.locator("#bottom-nav a", {hasText: "More"}).click(); await sleep(400); await p.locator('#modal-root a[href^="#/research"]').click(); }
  await sleep(1300);
  console.log("INFO phone bottom navigation: " + tabs.join(", "));
  check("phone: Research opens from the bottom navigation with no intro", (await p.evaluate(() => document.getElementById("page-title").textContent === "Research" && !document.getElementById("intro"))) && (await plays(p)) === 1);
  await ctx.close();
}
check("no JavaScript errors", errors.length === 0, errors.slice(0, 2).join(" | "));
console.log(`\n${R.filter(Boolean).length} passed, ${R.filter(x => !x).length} failed`);
await browser.close();
