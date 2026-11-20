// Browser checks for the improvement round (docs/CHANGES.md, Round 15). One file per numbered item in ./checks, run in name order.
//   node docs/qa/improve/check.mjs <a FRESH private demo instance (empty data folder)> [only, e.g. 04]
// It saves settings, runs a demo scan and records bets, so it writes: never point it at the owner's preview.
// A pasted API key is never sent to the real provider from here: checks that paste one answer the app's own request in the
// test browser (see 04), and the instance must have been started with IRIDIUM_ENV_FILE pointing at a scratch file.
import {createRequire} from "node:module";
import {readdirSync} from "node:fs";
import {fileURLToPath, pathToFileURL} from "node:url";
import {join} from "node:path";
const [BASE, only] = process.argv.slice(2);
if (!BASE || /:(4173|8765)\b/.test(BASE)) { console.error("Give the address of a fresh private demo instance (not 4173 or 8765)."); process.exit(2); }
const require = createRequire((process.env.PLAYWRIGHT || "C:/Users/aidan/AppData/Local/npm-cache/_npx/9833c18b2d85bc59/node_modules") + "/");
const {chromium} = require("playwright-core");
const sleep = ms => new Promise(r => setTimeout(r, ms));
const R = []; const check = (name, ok, info = "") => { R.push(!!ok); console.log((ok ? "PASS " : "FAIL ") + name + (!ok && info ? "  :: " + info : "")); };
const browser = await chromium.launch({channel: "msedge", headless: true});
/** A page on the app. `prefs` are the display preferences it starts with (the intro is off unless a check asks for it). */
async function open(w = 1440, h = 900, prefs = {intro: "off", motion: "reduced"}, extra = {}) {
  const ctx = await browser.newContext({viewport: {width: w, height: h}, ...(w < 600 ? {hasTouch: true, isMobile: true} : {}), ...extra});
  await ctx.addInitScript(pr => { try { if (!localStorage.getItem("qa.seeded")) { localStorage.setItem("iridium.prefs", JSON.stringify(pr)); localStorage.setItem("qa.seeded", "1"); } } catch (e) {} }, prefs);   // once per context: what the app saves later survives a reload
  const p = await ctx.newPage(); p.errors = [];
  p.on("pageerror", e => p.errors.push(e.message));
  return {ctx, p};
}
/** Call the app's own API from its page (so the session token is the page's). Returns {status, json}. */
const call = (p, method, path, body) => p.evaluate(async ([m, u, b]) => { const t = document.querySelector('meta[name="iridium-token"]').content; const r = await fetch(u, {method: m, headers: {"X-Iridium-Token": t, "Content-Type": "application/json"}, body: b ? JSON.stringify(b) : undefined}); let j = null; try { j = await r.json(); } catch (e) {} return {status: r.status, json: j}; }, [method, path, body]);
let readied = false;
/** A desk in use: a demo scan and the first-run settings saved. Done once; checks of the first-run dialog run before it. */
async function ready(p) {
  if (readied) return; readied = true;
  await call(p, "POST", "/api/scan?sports=nfl,nba,nhl,mlb&mode=demo");
  await call(p, "POST", "/api/settings", {setup_done: true, bankroll: 1000, unit_size: 10, monthly_goal: 300});
}
for (let i = 0; i < 60; i++) { try { if ((await fetch(BASE + "/api/status")).ok) break; } catch (e) {} await sleep(500); }   // a cold start: wait for the server
{ const {ctx, p} = await open(); await p.goto(BASE + "/#/home"); await p.waitForSelector("#page > *", {timeout: 60000}); await ctx.close(); }   // and for its first page (the first read builds the database)
const t = {BASE, open, call, check, sleep, ready};
const dir = fileURLToPath(new URL("./checks/", import.meta.url));
for (const f of readdirSync(dir).filter(f => f.endsWith(".mjs")).sort()) {
  if (only && !f.startsWith(only)) continue;
  console.log("\n== " + f);
  try { await (await import(pathToFileURL(join(dir, f)).href)).default(t); } catch (e) { check(f + " ran to the end", false, e.message.split("\n")[0]); }
}
await browser.close();
const n = R.filter(Boolean).length; console.log(`\n${n} of ${R.length} passed`); process.exit(n === R.length ? 0 : 1);
