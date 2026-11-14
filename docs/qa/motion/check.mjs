// Motion checks for the dashboard. Start a demo instance first, then:
//   node docs/qa/motion/check.mjs http://127.0.0.1:8799 [path to a node_modules folder that has playwright-core]
// Drives the installed Edge. Needs a scan that includes MLB (the checks open the Phillies game) and a finished first-run setup.
import {createRequire} from "node:module";
const BASE = process.argv[2] || "http://127.0.0.1:8765";
const require = createRequire((process.argv[3] || process.env.PLAYWRIGHT || "C:/Users/aidan/AppData/Local/npm-cache/_npx/9833c18b2d85bc59/node_modules") + "/");
const {chromium} = require("playwright-core");
const sleep = ms => new Promise(r => setTimeout(r, ms));
const R = []; const check = (name, ok, info = "") => { R.push(!!ok); console.log((ok ? "PASS " : "FAIL ") + name + (!ok && info ? "  :: " + info : "")); };
// The reveal plays on every page load, so these checks switch it off the way a person would (Settings > Play On Launch); docs/qa/interaction_qa.py covers the reveal itself.
const NO_INTRO = () => { try { const p = JSON.parse(localStorage.getItem("iridium.prefs") || "{}"); if (!("intro" in p)) { p.intro = "off"; localStorage.setItem("iridium.prefs", JSON.stringify(p)); } } catch (e) {} };
const browser = await chromium.launch({channel: "msedge", headless: true});
const errors = [];
async function open(opts = {}) {
  const ctx = await browser.newContext({viewport: {width: 1440, height: 900}, deviceScaleFactor: 1, ...opts});
  await ctx.addInitScript(NO_INTRO);
  const p = await ctx.newPage();
  p.on("pageerror", e => errors.push(e.message));
  return {ctx, p};
}
const idle = async p => { for (let i = 0; i < 80; i++) { if (await p.evaluate(() => document.getElementById("page").getAnimations().length === 0)) return; await sleep(40); } };
/** The bare ambient light: how much of the window is violet, how much cyan, how much graphite, and where each colour sits. */
async function field(p) {
  const h = await p.addStyleTag({content: "#app,#bottom-nav,#dock{visibility:hidden !important}"});
  await sleep(600);    // with Motion reduced every element carries a near-zero transition, so an inherited change takes a frame per level of the tree
  const shot = (await p.screenshot({type: "png"})).toString("base64");
  await h.evaluate(n => n.remove());
  return p.evaluate(async d => {
    const i = new Image(); i.src = "data:image/png;base64," + d; await i.decode();
    const c = document.createElement("canvas"); c.width = 288; c.height = 180;
    const x = c.getContext("2d"); x.drawImage(i, 0, 0, 288, 180);
    const q = x.getImageData(0, 0, 288, 180).data, n = q.length / 4, data = [];
    let v = 0, ic = 0, g = 0, mixed = 0, volt = 0, vx = 0, ix = 0, vy = 0, iy = 0;
    for (let k = 0; k < q.length; k += 4) {
      const r = q[k], gr = q[k + 1], b = q[k + 2], lit = Math.max(r, gr, b) > 38;   // clearly lit; the dim falloff of a shape counts as graphite
      data.push(r, gr, b);
      if (lit && r > gr && b > r + 10) { v++; vx += (k / 4) % 288; vy += Math.floor(k / 4 / 288); }
      else if (lit && gr > r + 8 && b > gr) { ic++; ix += (k / 4) % 288; iy += Math.floor(k / 4 / 288); }
      else if (gr > b + 8 && r > b + 4 && gr > 30) volt++;                              // the accent: green over red over blue, the one colour with blue lowest
      else if (!lit) g++; else mixed++;
    }
    return {violet: +(v / n).toFixed(3), ice: +(ic / n).toFixed(3), graphite: +(g / n).toFixed(3), mixed: +(mixed / n).toFixed(3), volt: +(volt / n).toFixed(4), violetX: v ? Math.round(vx / v) : -1, iceX: ic ? Math.round(ix / ic) : -1, violetY: v ? Math.round(vy / v) : -1, iceY: ic ? Math.round(iy / ic) : -1, data};
  }, shot);
}
const change = (a, b) => { let s = 0; for (let i = 0; i < a.data.length; i++) s += Math.abs(a.data[i] - b.data[i]); return s / a.data.length; };
const brief = f => JSON.stringify({violet: f.violet, ice: f.ice, graphite: f.graphite, mixed: f.mixed, volt: f.volt, violet_at: [f.violetX, f.violetY], ice_at: [f.iceX, f.iceY]});

// ------------------------------------------------------------------ the ambient light: the original two sources, flowing
// 2 = both sources are moving: drawn by js/flow.js on #flow (html.flowing), or, without WebGL, drifting as the stylesheet's two layers
const swell = p => p.evaluate(() => { const f = document.getElementById("flow"); if (f && document.documentElement.classList.contains("flowing") && getComputedStyle(f).display !== "none") return 2; return document.getAnimations().filter(a => a.effect && a.effect.pseudoElement === "::before" && a.playState === "running").length; });
{
  const {ctx, p} = await open();
  await p.goto(BASE + "/#/home"); await sleep(2200);
  const st = await p.evaluate(() => ({motion: document.documentElement.dataset.motion, canvases: document.querySelectorAll("canvas").length, cyan: getComputedStyle(document.body, "::before").backgroundImage, violet: getComputedStyle(document.documentElement, "::before").backgroundImage}));
  check("Motion resolves to Full and the light is the stylesheet's two sources, cyan and violet, carried by the one flow canvas behind the app", st.motion === "full" && st.canvases === 1 && /56, 221, 248/.test(st.cyan) && /178, 154, 255/.test(st.violet), JSON.stringify(st).slice(0, 300));
  const a = await field(p); await sleep(3000); const b = await field(p); await sleep(7000); const c = await field(p);
  console.log("INFO light at 0 s " + brief(a) + " | at 10 s " + brief(c) + " | change over 3 s " + change(a, b).toFixed(2) + ", over 10 s " + change(a, c).toFixed(2));
  check("cyan keeps the left of the page and violet the right, each holding its own area (the forms now travel the whole height)", a.ice > 0.02 && a.violet > 0.02 && a.iceX < 130 && a.violetX > 158, brief(a));
  check("the space between and below them stays graphite, and little of the window is an in-between tint", a.graphite > 0.55 && a.mixed < 0.08, brief(a));   // 0.6 until 2026-11-14, when the light was made slightly brighter at the owner's request
  check("pointer parked: the gradient is visibly moving within three seconds, and still unhurried", (await swell(p)) === 2 && change(a, b) > 1.5 && change(a, b) < 12 && change(a, c) > 3, change(a, b).toFixed(2) + " then " + change(a, c).toFixed(2));
  check("the interface's accent is not in the light: no volt anywhere at any sample", a.volt === 0 && b.volt === 0 && c.volt === 0, [a.volt, b.volt, c.volt].join(" "));
  check("ten seconds on each colour is still on its own side, and the two have not run together", c.ice > 0.04 && c.violet > 0.03 && c.iceX < 130 && c.violetX > 165 && c.mixed < 0.08 && c.graphite > 0.5, brief(c));
  const edge = await p.evaluate(() => { const ring = el => getComputedStyle(el, "::before"); const cards = [...document.querySelectorAll("#page .hcard, #page .hact, #page .hlist")]; return {n: cards.length, ok: cards.every(c => { const r = c.getBoundingClientRect(), pos = ring(c).backgroundPosition.split(" ").map(parseFloat); return /56, 221, 248/.test(ring(c).backgroundImage) && /178, 154, 255/.test(ring(c).backgroundImage) && Math.abs(pos[0] + r.left) < 2 && Math.abs(pos[1] + r.top) < 22 && ring(c).pointerEvents === "none"; })}; });
  check("every Home card carries the reflective edge, lit from the same two sources at their place in the window, and never in the way of a click", edge.n === 8 && edge.ok, JSON.stringify(edge));

  // ---------------------------------------------------------------- a tab change: the light surges, carries on, the page lands
  const clockAt = () => p.evaluate(async () => (await import("/static/js/motion.js")).lightClock());
  const pace0 = await clockAt(); await sleep(1000); const pace = (await clockAt()) - pace0;
  const tab0 = await clockAt();
  await p.locator('nav.side a[href^="#/markets"]').click(); await sleep(40);      // the old page is gone in 120 ms (it was 350): look while it is still leaving
  const early = await p.evaluate(() => ({nav: document.querySelector("nav.side a[aria-current]").getAttribute("href"), op: Number(getComputedStyle(document.getElementById("page")).opacity), home: !!document.querySelector("#page .home")}));
  check("a tab change: the rail marks the destination at once while the old page is still leaving", /markets/.test(early.nav) && early.home && early.op < 1, JSON.stringify(early));
  await sleep(350);
  check("the light carries on through the tab change", (await swell(p)) === 2);
  await sleep(530); const surged = (await clockAt()) - tab0;                    // one second after the click
  await sleep(2500); const s0 = await clockAt(); await sleep(1000); const calm = (await clockAt()) - s0;
  check("a sidebar tab sends the light ahead: several times its own pace in the second after the click, back to its own pace three seconds later", pace > 0.8 && pace < 1.3 && surged > pace * 4 && surged < pace * 9 && calm < pace * 1.15, [pace, surged, calm].map(x => x.toFixed(2)).join(" / "));
  const in0 = await clockAt(); await p.evaluate(() => { location.hash = "#/markets?league=nfl"; }); await sleep(1000); const inPage = (await clockAt()) - in0;
  const cm0 = await clockAt(); await p.evaluate(() => { location.hash = "#/journal"; }); await sleep(1000); const other = (await clockAt()) - cm0;
  check("only the sidebar does it: a change within the page, and a page reached another way, leave the light at its own pace", inPage < pace * 1.15 && other < pace * 1.15, [inPage, other].map(x => x.toFixed(2)).join(" / "));
  await p.evaluate(() => { location.hash = "#/markets?league=all"; }); await sleep(1500);      // back where the next check expects to be, every league in view
  await idle(p); await sleep(150); await idle(p);
  check("Markets lands", await p.evaluate(() => document.getElementById("page-title").textContent === "Markets" && getComputedStyle(document.getElementById("page")).opacity === "1"));

  // ---------------------------------------------------------------- into Game Research: one short handoff, nothing travelling
  await p.goto(BASE + "/#/research"); await sleep(1500);
  if (!(await p.locator('a.game[aria-label*="Phillies"]').count())) {      // demo instances only: bring MLB into the slate
    const demo = await p.evaluate(async () => { const st = await (await fetch("/api/status")).json(); if (st.environment !== "demo") return false; const token = document.querySelector('meta[name="iridium-token"]').content; await fetch("/api/scan?sports=mlb,nfl,nba,nhl&mode=demo", {method: "POST", headers: {"X-Iridium-Token": token}}); return true; });
    if (!demo) throw new Error("no Phillies game in view and this is not a demo instance");
    await p.reload(); await sleep(2500);
  }
  await p.locator("input[type=search]").fill("phil"); await sleep(300);
  await p.keyboard.press("Tab"); await sleep(400);     // leave the search box first: the list redraws when it loses focus, which swallows a click made in the same gesture (so does the original build)
  const listed = await p.locator("a.game").count();
  await p.evaluate(() => {
    window.__big = 0;
    new MutationObserver(ms => { for (const m of ms) for (const n of m.addedNodes) {
      if (n.nodeType !== 1) continue;
      const r = n.getBoundingClientRect(), cs = getComputedStyle(n);
      if (cs.position === "fixed" && r.width * r.height > innerWidth * innerHeight * 0.15) window.__big++;
      if (/carrier|ghost/.test(String(n.className))) window.__big += 100;
    } }).observe(document.body, {childList: true});
  });
  const t0 = Date.now();
  await p.locator('a.game[aria-label*="Phillies"]').click({noWaitAfter: true});
  const ack = await p.evaluate(() => { const a = document.querySelector('a.game[aria-label*="Phillies"]'); return !!a && a.classList.contains("ack") && /191, 228, 255/.test(getComputedStyle(a).boxShadow); });
  check("the chosen game is acknowledged at once with an ice-blue edge", ack);
  let landed = 0, header = null;
  for (let i = 0; i < 40 && !landed; i++) {
    header = await p.evaluate(() => ({title: document.getElementById("page-title").textContent, vs: !!document.querySelector("#page .vs"), board: !!document.querySelector("#page .onboard"), body: !!document.getElementById("game-body")}));
    if (header.vs) landed = Date.now() - t0; else await sleep(20);
  }
  check("the real Research heading, the matchup and the known quotes arrive together, within 400 ms of the click", landed > 0 && landed < 400 && header.title === "Game Research" && header.vs && header.board && header.body, JSON.stringify({landed, header}));
  await idle(p);
  const settled = Date.now() - t0, big = await p.evaluate(() => window.__big);
  check("the detail has settled within 600 ms, and no rectangle or travelling text was ever put on the page", settled < 600 && big === 0, JSON.stringify({settled, big}));
  await sleep(700);
  check("the rest of the research fills in under the header", await p.evaluate(() => document.querySelectorAll("#game-body .card").length > 0 && !document.querySelector("#game-body .skeleton")));
  await p.goBack(); await idle(p); await sleep(200); await idle(p);
  const back = await p.evaluate(() => { const r = document.activeElement.getBoundingClientRect(); return {hash: location.hash, q: (document.querySelector("input[type=search]") || {}).value, cards: document.querySelectorAll("a.game").length, focus: document.activeElement.getAttribute("aria-label") || document.activeElement.tagName, inView: r.top >= 0 && r.bottom <= innerHeight}; });
  check("Back returns to the originating game with its filter and focus restored", /^#\/research/.test(back.hash) && back.q === "phil" && back.cards === listed && /Phillies/.test(back.focus) && back.inView, JSON.stringify(back));
  await p.locator("input[type=search]").fill(""); await sleep(200); await p.keyboard.press("Tab"); await sleep(400);
  // scroll position: open a game from further down the list
  const far = p.locator("a.game").nth((await p.locator("a.game").count()) - 2);
  await far.scrollIntoViewIfNeeded(); await sleep(200);
  const y0 = await p.evaluate(() => scrollY), label = await far.getAttribute("aria-label");
  await far.click(); await idle(p); await sleep(300);
  await p.goBack(); await idle(p); await sleep(300); await idle(p);
  const back2 = await p.evaluate(() => ({y: scrollY, focus: document.activeElement.getAttribute("aria-label")}));
  check("Back restores the scroll position of the list", y0 > 100 && Math.abs(back2.y - y0) < 4 && back2.focus === label, JSON.stringify({y0, ...back2}));
  // rapid clicks: three games in quick succession
  const hrefs = await p.evaluate(() => [...document.querySelectorAll("a.game")].slice(0, 3).map(a => a.getAttribute("href")));
  await p.evaluate(async hs => { for (const h of hs) { location.hash = h; await new Promise(r => setTimeout(r, 45)); } }, hrefs);
  await idle(p); await sleep(250); await idle(p);
  check("rapid clicks land on the last game chosen", await p.evaluate(h => location.hash === h && !!document.querySelector("#page .vs") && getComputedStyle(document.getElementById("page")).opacity === "1", hrefs[2]));
  await ctx.close();
}
// ------------------------------------------------------------------ a machine that asks for reduced motion (as this one does)
{
  const {ctx, p} = await open({reducedMotion: "reduce"});
  await p.goto(BASE + "/#/home"); await sleep(1500);
  check("nothing chosen on a reduced-motion machine: Motion is still Full and the light moves", (await p.evaluate(() => document.documentElement.dataset.motion)) === "full" && (await swell(p)) === 2);
  await ctx.close();
}
// ------------------------------------------------------------------ Motion: System on that machine (or Reduced anywhere)
{
  const {ctx, p} = await open({reducedMotion: "reduce"});
  await ctx.addInitScript(() => { try { localStorage.setItem("iridium.prefs", JSON.stringify({intro: "off", motion: "auto"})); } catch (e) {} });
  await p.goto(BASE + "/#/home"); await sleep(1500);
  const a = await field(p); await sleep(1200); const b = await field(p);
  const rm = await p.evaluate(() => document.documentElement.dataset.motion);
  check("reduced motion: Motion resolves to Reduced and the light rests, same two colours in the same places", rm === "reduced" && (await swell(p)) === 0 && change(a, b) < 0.02 && a.ice > 0.04 && a.violet > 0.03 && a.iceX < a.violetX, rm + " " + change(a, b).toFixed(4) + " " + brief(a));
  await p.evaluate(() => { location.hash = "#/markets"; }); await sleep(120);
  check("reduced motion: a page change is immediate", await p.evaluate(() => document.getElementById("page-title").textContent === "Markets" && !!document.querySelector("#page .tbl, #page .card")));
  await ctx.close();
}
check("no JavaScript errors", errors.length === 0, errors.slice(0, 2).join(" | "));
console.log(`\n${R.filter(Boolean).length} passed, ${R.filter(x => !x).length} failed`);
await browser.close();
