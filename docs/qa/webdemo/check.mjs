// Checks a built web demo in a real browser at 1440 and 390 wide, before it is published and after.
//   node docs/qa/webdemo/check.mjs <demo address, ending in /demo/> <out folder>
// It reports: whether the intro plays and ends, page errors, console errors, files that did not load, any request to
// another host, any request that is not a read, every desk question the recording has no answer for, and whether a
// write is refused with the demo's own sentence. Exit code 1 on any of those except unanswered questions, which are
// listed for a person to judge (some screens ask for things the demo never held).
import {createRequire} from "node:module";
import fs from "node:fs";
const require = createRequire("C:/Users/aidan/AppData/Local/npm-cache/_npx/9833c18b2d85bc59/node_modules/");
const {chromium} = require("playwright-core");
const [base, out] = process.argv.slice(2);
fs.mkdirSync(out, {recursive: true});
const host = new URL(base).host;

// runs before the page's scripts: notes every desk question (window.fetch as the demo replaces it) that comes back refused
const trap = () => {
  const native = window.fetch; let cur = native; window.__miss = [];
  const wrapped = function (i, o) { return cur.call(window, i, o).then(r => { if (r.status >= 400) window.__miss.push(`${r.status} ${(o && o.method) || "GET"} ${typeof i === "string" ? i : i.url}`); return r; }); };
  Object.defineProperty(window, "fetch", {configurable: true, get() { return cur === native ? native : wrapped; }, set(v) { cur = v; }});
};
const ROUTES = ["home", "opportunities?filter=all", "markets", "research", "performance", "journal", "settings", "autopsy", "record", "guard"];
const row = phone => phone ? ".opp-cards [data-key]" : "#page tr[data-key]";
const STATES = [
  ["panel", "opportunities?filter=all", async (p, phone) => { await p.locator(row(phone)).first().click(); await p.waitForSelector(".lens .lactions", {timeout: 8000}); await p.waitForTimeout(2500); }],
  ...["evidence", "risk", "history"].map(tab => [`panel-${tab}`, "opportunities?filter=all", async (p, phone) => { await p.locator(row(phone)).first().click(); await p.waitForSelector(".lens .lactions", {timeout: 8000}); for (const d of await p.locator(".lens details:not([open]) > summary").all()) await d.click().catch(() => {}); await p.locator(`.lens [data-act="lens.tab"][data-arg='"${tab}"']`).first().click(); await p.waitForTimeout(900); }]),
  ["panel-second-row", "opportunities?filter=all", async (p, phone) => { await p.locator(row(phone)).nth(1).click(); await p.waitForSelector(".lens .lactions", {timeout: 8000}); await p.waitForTimeout(1500); }],
  ["bets-day", "journal", async p => { await p.locator("#page [data-act='jr.day']").first().click(); await p.waitForTimeout(500); }],
  ...["markets", "lineups", "stats"].map(tab => [`game-${tab}`, "research", async p => { await p.locator("#page a[href^='#/research/game/']").first().click(); await p.waitForTimeout(900); await p.locator(`#page [data-act="rs.tab"][data-arg='"${tab}"']`).first().click(); await p.waitForTimeout(1200); }]),
  ["markets-row", "markets", async (p, phone) => { await p.locator(phone ? "#page [data-act='mk.open']" : "#page tr [data-act='mk.open'], #page tr[data-act='mk.open']").first().click(); await p.waitForTimeout(1500); }],
  ["record-bet", "home", async p => { await p.locator('[data-act="log.open"]:visible').first().click(); await p.waitForSelector("#modal-root .modal", {timeout: 5000}); }],
  ["settings-open", "settings", async p => { for (const s of await p.locator("#page details:not([open]) > summary").all()) await s.click().catch(() => {}); }],
  ["performance-open", "performance", async p => { for (const s of await p.locator("#page details:not([open]) > summary").all()) await s.click().catch(() => {}); }],
  ["record-open", "record", async p => { for (const s of await p.locator("#page details:not([open]) > summary").all()) await s.click().catch(() => {}); }],
];
const SHOTS = new Set(["opportunities?filter=all", "panel", "home", "game-markets", "record"]);

const b = await chromium.launch({channel: "msedge"});
const bad0 = [];
const res = {base, intro: {}, pageErrors: [], consoleErrors: [], notLoaded: [], otherHosts: [], notReads: [], unanswered: {}, skipped: [], write: null};
for (const [w, h] of [[1440, 960], [390, 844]]) {
  // 1. a first visit: the intro
  let ctx = await b.newContext({viewport: {width: w, height: h}, hasTouch: w < 720});
  let p = await ctx.newPage();
  await p.goto(base);
  await p.locator("#intro-enter").click({timeout: 2500}).catch(() => {});   // the demo waits for a press when the browser refuses sound
  const seen = await p.waitForFunction(() => { const v = document.querySelector("#intro video"); return v && !v.paused && v.currentTime > 0.2; }, null, {timeout: 6000}).then(() => true, () => false);
  if (seen) await p.screenshot({path: `${out}/intro-${w}.png`});
  const ended = await p.waitForFunction(() => { const i = document.querySelector("#intro"); return (!i || getComputedStyle(i).display === "none" || i.hidden) && document.querySelector("#page > *"); }, null, {timeout: 12000}).then(() => true, () => false);
  res.intro[w] = {played: seen, ended, muted: await p.evaluate(() => { const v = document.querySelector("#intro video"); return v ? v.muted : null; })};
  await ctx.close();

  // 2. the desk, intro off
  ctx = await b.newContext({viewport: {width: w, height: h}, hasTouch: w < 720});
  await ctx.addInitScript(() => { try { localStorage.setItem("iridium.prefs", JSON.stringify({intro: "off"})); } catch (e) {} });
  await ctx.addInitScript(trap);
  p = await ctx.newPage();
  p.on("pageerror", e => res.pageErrors.push(`${w}: ${String(e).slice(0, 200)}`));
  p.on("console", m => { if (m.type() === "error") res.consoleErrors.push(`${w}: ${m.text().slice(0, 200)}`); });
  p.on("request", r => { const u = new URL(r.url()); if (!/^https?:$/.test(u.protocol)) return; if (u.host !== host) res.otherHosts.push(r.url().slice(0, 120)); if (r.method() !== "GET") res.notReads.push(`${r.method()} ${r.url()}`); });
  p.on("response", r => { if (r.status() >= 400) res.notLoaded.push(`${r.status()} ${r.url()}`); });
  p.on("requestfailed", r => res.notLoaded.push(`failed ${r.url()}`));
  const miss = async name => { for (const m of await p.evaluate(() => window.__miss.splice(0))) (res.unanswered[m] ||= new Set()).add(`${name}@${w}`); };
  const open = async route => { await p.goto("about:blank"); await p.goto(base + "#/" + route); await p.waitForSelector("#page > *", {timeout: 15000}); await p.waitForTimeout(1300);
    if (await p.locator("#modal-root .modal").count()) { res.welcome = await p.locator("#modal-root h2").first().innerText(); await p.keyboard.press("Escape"); await p.waitForTimeout(400); } };   // the first-visit dialog, closed as a visitor would
  for (const route of ROUTES) { await open(route); await miss(route); if (SHOTS.has(route)) await p.screenshot({path: `${out}/${route.split("?")[0]}-${w}.png`}); }
  for (const [name, route, go] of STATES) { await open(route);
    try { await go(p, w < 720); await p.waitForTimeout(700); if (SHOTS.has(name)) await p.screenshot({path: `${out}/${name}-${w}.png`}); }
    catch (e) { res.skipped.push(`${name}@${w}: ${String(e).split("\n")[0].slice(0, 140)}`); }
    await miss(name); }
  // 3. a write is refused, in the demo's own words, without leaving the page
  await open("home");
  res.write = await p.evaluate(async () => { const r = await fetch("/api/journal", {method: "POST", body: "{}"}); return {status: r.status, said: (await r.json()).detail}; });
  await p.evaluate(() => window.__miss.splice(0));
  // 4. the first-visit dialog's own button, pressed: what the visitor is told
  await p.goto("about:blank"); await p.goto(base + "#/home"); await p.waitForSelector("#modal-root .modal", {timeout: 8000}).catch(() => {});
  const ex = p.locator('[data-act="st.exploreDefaults"]');
  if (await ex.count()) { const pressed = await ex.click({timeout: 5000}).then(() => true, () => false); if (!pressed) bad0.push(`the welcome dialog's button could not be pressed at ${w}`); await p.waitForTimeout(900); (res.explore ||= {})[w] = {dialogLeft: !(await p.locator("#modal-root .modal").count()), said: await p.evaluate(() => [...document.querySelectorAll(".toast, [role=status], [role=alert]")].map(e => e.innerText.trim()).filter(Boolean).join(" | ").slice(0, 200))}; }
  await p.evaluate(() => window.__miss.splice(0));
  res.banner = await p.evaluate(() => { const e = document.querySelector(".irdemo"); return e ? e.innerText.replace(/\s+/g, " ") : null; });
  res.label = await p.evaluate(() => /demo|synthetic/i.test(document.body.innerText));
  await ctx.close();
}
await b.close();
res.unanswered = Object.fromEntries(Object.entries(res.unanswered).map(([k, v]) => [k, [...v].slice(0, 4)]));
fs.writeFileSync(`${out}/check.json`, JSON.stringify(res, null, 1));
const bad = [...bad0];
for (const w of Object.keys(res.intro)) if (!res.intro[w].ended) bad.push(`intro did not end at ${w}`);
for (const k of ["pageErrors", "consoleErrors", "notLoaded", "otherHosts", "notReads"]) if (res[k].length) bad.push(`${k}: ${res[k].length}`);
if (!res.write || res.write.status !== 403) bad.push("a write was not refused");
if (!res.banner) bad.push("no demo banner");
if (res.skipped.length) bad.push(`skipped: ${res.skipped.length}`);
console.log(JSON.stringify({intro: res.intro, pageErrors: res.pageErrors.length, consoleErrors: res.consoleErrors.slice(0, 6), notLoaded: [...new Set(res.notLoaded)].slice(0, 12), otherHosts: res.otherHosts.slice(0, 5), notReads: res.notReads.slice(0, 5), unanswered: res.unanswered, skipped: res.skipped, write: res.write, banner: res.banner, welcome: res.welcome, explore: res.explore}, null, 1));
console.log(bad.length ? "FAIL: " + bad.join("; ") : "PASS");
process.exit(bad.length ? 1 : 0);
