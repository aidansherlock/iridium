// Checks for the polish pass: typeface, quiet "N/A", command menu, settings layout, phone tables, the two small motions.
//   node docs/qa/signature/polish.mjs <private demo instance with a scan that includes MLB and some journal bets>
import {createRequire} from "node:module";
const BASE = process.argv[2];
const require = createRequire((process.argv[3] || process.env.PLAYWRIGHT || "C:/Users/aidan/AppData/Local/npm-cache/_npx/9833c18b2d85bc59/node_modules") + "/");
const {chromium} = require("playwright-core");
const sleep = ms => new Promise(r => setTimeout(r, ms));
const R = []; const check = (name, ok, info = "") => { R.push(!!ok); console.log((ok ? "PASS " : "FAIL ") + name + (!ok && info ? "  :: " + info : "")); };
const browser = await chromium.launch({channel: "msedge", headless: true});
const errors = [];
async function open(w, h, prefs = {intro: "off"}, opts = {}) {
  const ctx = await browser.newContext({viewport: {width: w, height: h}, deviceScaleFactor: 1, reducedMotion: "reduce", hasTouch: w < 600, ...opts});
  await ctx.addInitScript(p => { try { localStorage.setItem("iridium.prefs", JSON.stringify(p)); } catch (e) {} window.__csp = []; document.addEventListener("securitypolicyviolation", e => window.__csp.push(e.violatedDirective)); }, prefs);
  const p = await ctx.newPage(); p.on("pageerror", e => errors.push(e.message)); p.on("console", m => { if (m.type() === "error") errors.push(m.text().slice(0, 160)); });
  return {ctx, p};
}
const go = async (p, hash, wait = 1200) => { await p.evaluate(x => { location.hash = x; }, hash); await sleep(wait); };

{ // ---------------------------------------------------------------- desktop
  const {ctx, p} = await open(1440, 900);
  await p.goto(BASE + "/#/home"); await p.waitForSelector(".hcard"); await sleep(1200);
  const f = await p.evaluate(async () => { await document.fonts.ready; const c = document.createElement("canvas").getContext("2d"); await document.fonts.load('600 40px "Geist Mono"'); c.font = '600 40px "Geist Mono"'; const d = [..."0123456789+-"].map(x => c.measureText(x).width);
    return {body: getComputedStyle(document.body).fontFamily, loaded: document.fonts.check("600 14px Geist") && document.fonts.check('600 14px "Geist Mono"'), tabular: Math.max(...d) - Math.min(...d) < 0.01, adjust: getComputedStyle(document.body).fontSizeAdjust, faces: [...document.fonts].map(x => x.family.replace(/"/g, "") + " " + x.weight).sort()}; });
  check("the interface is set in Geist, loaded from the app itself, with figures and signs of one width in Geist Mono", /^"?Geist/.test(f.body) && f.loaded && f.tabular && f.adjust === "none", JSON.stringify(f));
  check("two font faces and no others: Geist and Geist Mono, every weight in each", f.faces.join() === "Geist 100 900,Geist Mono 100 900", f.faces.join(", "));
  const rail = await p.evaluate(() => [...document.querySelectorAll("nav.side a.item")].map(a => { const s = a.querySelector("span"), r = a.getBoundingClientRect(), t = s.getBoundingClientRect(); return {label: s.textContent, room: Math.round(Math.min(t.left - r.left, r.right - t.right))}; }));
  check("every rail label has room inside its box", rail.every(x => x.room >= 3), JSON.stringify(rail));
  // the command menu
  await p.keyboard.press("Control+K"); await sleep(60);
  const anim = await p.evaluate(() => ({n: document.querySelector(".cmdk").getAnimations({subtree: true}).length, box: document.querySelector(".cmdk .box").getAnimations().length}));
  await sleep(400);
  const menu = await p.evaluate(() => { const rows = [...document.querySelectorAll(".cmdk .ci")]; const pages = rows.slice(0, 7); return {tags: rows.map(r => (r.querySelector(".k") || {}).textContent || "").filter(Boolean), icons: new Set(pages.map(r => r.querySelector("svg").outerHTML)).size, labels: pages.map(r => r.querySelector("span").textContent), text: document.querySelector(".cmdk .res").innerText}; });
  check("command menu: no row repeats its heading as a tag (Page, Filter, Saved View, Lighting, Rows And Padding, Cinematic)", !menu.tags.some(t => /^(Page|Filter|Saved View|Lighting|Rows And Padding|Cinematic)$/.test(t)), menu.tags.slice(0, 8).join(" | "));
  check("command menu: each of the seven pages shows its own icon", menu.icons === 7 && menu.labels.join() === "Home,Opportunities,Markets,Research,Performance,Journal,Settings", menu.icons + " " + menu.labels.join());
  check("command menu: no instruction row sits among the commands", !/Players appear here/.test(menu.text));
  check("command menu: it arrives with a short fade and rise", anim.n >= 2 && anim.box >= 1, JSON.stringify(anim));
  await p.keyboard.type("perf"); await sleep(250); await p.keyboard.press("Enter"); await sleep(1500);
  check("command menu: typing and Enter still open the page, and the menu is gone at once", (await p.evaluate(() => document.getElementById("page-title").textContent)) === "Performance" && (await p.locator(".cmdk").count()) === 0);
  // quiet N/A
  const na = await p.evaluate(() => { const els = [...document.querySelectorAll("#page *")].filter(e => e.childNodes.length === 1 && e.firstChild.nodeType === 3 && e.textContent.trim() === "N/A"); const marked = els.filter(e => e.classList.contains("na")); const cs = marked[0] && getComputedStyle(marked[0]); const tile = document.querySelector("#page .tile .v.na"); return {found: els.length, marked: marked.length, weight: cs && cs.fontWeight, tile: tile && getComputedStyle(tile).color, real: getComputedStyle([...document.querySelectorAll("#page .tile .v")].find(e => /\d/.test(e.textContent))).fontWeight}; });
  check("unavailable values are drawn quietly on Performance, and real figures keep their weight", na.found > 10 && na.marked === na.found && na.weight === "500" && na.tile === "rgb(143, 167, 196)" && Number(na.real) >= 700, JSON.stringify(na));
  check("a tier with nothing graded says No Closes Yet", /No Closes Yet/.test(await p.locator("#page .recs").innerText()) && !/Win N\/A Of 0/.test(await p.locator("#page").innerText()));
  await go(p, "#/performance?scope=portfolio", 1600);
  const stress = await p.locator("#page").innerText();
  check("stress scenarios never show the internal word 'manual' as a game", !/every bet on manual loses/i.test(stress), stress.slice(0, 200));
  // settings
  await go(p, "#/settings", 1300);
  const st = await p.evaluate(() => { const card = t => [...document.querySelectorAll("#page .card.sc")].find(c => c.querySelector("h2").textContent.startsWith(t)).getBoundingClientRect(); const d = card("Display"), b = card("Backup"), dc = card("Data Connections"); return {sameCol: Math.abs(d.left - b.left) < 2, stacked: b.top > d.bottom, dH: Math.round(d.height), dcH: Math.round(dc.height), right: d.left > dc.right}; });
  check("Settings: Display sits above Backup in the right-hand column and is not stretched", st.sameCol && st.stacked && st.right && st.dH < st.dcH * 0.7, JSON.stringify(st));
  // bars rise once
  const id = await p.evaluate(async () => { const es = await (await fetch("/api/events")).json(); return (es.find(e => e.event.sport === "mlb" && Object.keys(e.markets || {}).length) || es.find(e => Object.keys(e.markets || {}).length)).event.id; });
  await p.evaluate(i => { location.hash = "#/research/game/" + encodeURIComponent(i) + "?tab=stats"; }, id);
  await p.waitForSelector(".bars svg rect"); await sleep(30);
  const rise = () => p.evaluate(() => { const svg = document.querySelector(".bars svg"); return svg ? svg.getAnimations({subtree: true}).filter(a => a.playState === "running" || a.playState === "pending").length : -1; });
  const first = await rise(); await sleep(900);
  check("bars rise when a chart first appears", first > 5 && (await rise()) === 0, String(first));
  await p.locator('.linectl button[aria-label="Raise the line"]').first().click(); await p.waitForSelector(".bars svg rect"); await sleep(120);
  check("stepping the line re-draws the same chart without replaying the rise", (await rise()) === 0);
  const halo = await p.evaluate(() => { const t = document.querySelector(".bars svg text.v"); const cs = getComputedStyle(t); return cs.paintOrder + " " + cs.strokeWidth; });
  check("chart labels carry a halo so they read across the line", /stroke/.test(halo) && /3px/.test(halo), halo);
  check("no content-security-policy violations on the pages visited", (await p.evaluate(() => window.__csp.length)) === 0, JSON.stringify(await p.evaluate(() => window.__csp)));
  await ctx.close();
}
{ // ---------------------------------------------------------------- Motion reduced: neither addition moves
  const {ctx, p} = await open(1440, 900, {intro: "off", motion: "reduced"});
  await p.goto(BASE + "/#/home"); await p.waitForSelector(".hcard"); await sleep(800);
  await p.keyboard.press("Control+K"); await sleep(60);
  const cm = await p.evaluate(() => document.querySelector(".cmdk").getAnimations({subtree: true}).map(a => Object.keys(a.effect.getKeyframes()[0]).filter(k => !["offset", "easing", "composite", "computedOffset"].includes(k)).join() + "/" + a.effect.getTiming().duration));
  check("Motion reduced: the command menu cross-fades in (opacity only, 200 ms); nothing scales or slides", cm.join() === "opacity/200", cm.join());
  await p.keyboard.press("Escape");
  const id = await p.evaluate(async () => { const es = await (await fetch("/api/events")).json(); return es.find(e => Object.keys(e.markets || {}).length).event.id; });
  await p.evaluate(i => { location.hash = "#/research/game/" + encodeURIComponent(i) + "?tab=stats"; }, id); await p.waitForSelector(".bars svg rect"); await sleep(30);
  check("Motion reduced: bars are simply there", (await p.evaluate(() => document.querySelector(".bars svg").getAnimations({subtree: true}).length)) === 0);
  await ctx.close();
}
{ // ---------------------------------------------------------------- phone
  const {ctx, p} = await open(390, 844);
  await p.goto(BASE + "/#/performance"); await p.waitForSelector("#page .tbl.keep"); await sleep(1200);
  const t = await p.evaluate(() => { const th = [...document.querySelectorAll("#page .tbl.keep th")], first = [...document.querySelectorAll("#page .tbl.keep td:first-child")]; const one = e => { const r = document.createRange(); r.selectNodeContents(e); const tops = new Set([...r.getClientRects()].map(x => Math.round(x.top))); return tops.size <= 1; }; const h1 = document.querySelector("header.top h1"); return {headers: th.every(one), labels: first.every(one), page: document.documentElement.scrollWidth, title: h1.scrollWidth <= h1.clientWidth + 1}; });
  check("phone Performance: every table header and band label is on one line, the page itself does not scroll sideways, and the title is not cut", t.headers && t.labels && t.page <= 390 && t.title, JSON.stringify(t));
  await ctx.close();
}
{ // ---------------------------------------------------------------- the reveal keeps its wordmark
  const {ctx, p} = await open(1440, 900, {});
  await p.goto(BASE + "/#/home", {waitUntil: "commit"}); await p.waitForSelector("#intro.run"); await sleep(3300);
  const w = await p.evaluate(() => { const e = document.querySelector("#intro .word"); return e ? getComputedStyle(e).fontFamily + " | " + document.fonts.check("800 40px Geist") : "gone"; });
  check("the IRIDIUM wordmark in the reveal is still drawn in Geist 800", /^Geist/.test(w) && /true$/.test(w), w);
  await ctx.close();
}
check("no JavaScript errors", errors.length === 0, [...new Set(errors)].slice(0, 4).join(" | "));
await browser.close();
console.log(`\n${R.filter(Boolean).length} of ${R.length} passed`);
process.exit(R.every(Boolean) ? 0 : 1);
