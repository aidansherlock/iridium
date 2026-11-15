// Before and after pictures for the new-user round: first-run setup, Home, Opportunities, Journal and Settings, desktop and phone.
//   node docs/qa/newuser/shots.mjs <a FRESH private demo instance (empty data folder)> <before|after>
// It runs a demo scan, saves the first-run settings and seeds the demo dataset, so it writes records: never the owner's preview.
import {createRequire} from "node:module";
import {fileURLToPath} from "node:url";
const [BASE, tag] = process.argv.slice(2);
if (!BASE || !tag || /:(4173|8765)\b/.test(BASE)) { console.error("usage: shots.mjs <private demo instance, not 4173 or 8765> <before|after>"); process.exit(2); }
const require = createRequire((process.env.PLAYWRIGHT || "C:/Users/aidan/AppData/Local/npm-cache/_npx/9833c18b2d85bc59/node_modules") + "/");
const {chromium} = require("playwright-core");
const out = n => fileURLToPath(new URL(`./${tag}-${n}.png`, import.meta.url));
const sleep = ms => new Promise(r => setTimeout(r, ms));
const browser = await chromium.launch({channel: "msedge", headless: true});
const SIZES = [[1440, 900, "desktop"], [390, 844, "phone"]];
const open = async (w, h) => { const ctx = await browser.newContext({viewport: {width: w, height: h}, deviceScaleFactor: 1}); await ctx.addInitScript(() => { try { localStorage.setItem("iridium.prefs", JSON.stringify({intro: "off", motion: "reduced"})); } catch (e) {} }); return {ctx, p: await ctx.newPage()}; };
const call = (p, method, path, body) => p.evaluate(async ([m, u, b]) => { const t = document.querySelector('meta[name="iridium-token"]').content; const r = await fetch(u, {method: m, headers: {"X-Iridium-Token": t, "Content-Type": "application/json"}, body: b ? JSON.stringify(b) : undefined}); return r.status; }, [method, path, body]);

// 1. the first-run dialog, exactly as a new user meets it (nothing saved yet)
for (const [w, h, name] of SIZES) {
  const {ctx, p} = await open(w, h);
  await p.goto(BASE + "/#/home"); await p.waitForSelector("#modal-root [role=dialog]", {timeout: 15000}); await sleep(700);
  await p.screenshot({path: out("setup-" + name), fullPage: false});
  const dlg = p.locator("#modal-root .modal"); await dlg.evaluate(e => { e.scrollTop = e.scrollHeight; }); await sleep(200);
  await p.screenshot({path: out("setup-" + name + "-2")});
  await ctx.close();
}
// 2. a desk in use: a demo scan, settings saved, the demo dataset seeded
{
  const {ctx, p} = await open(1440, 900);
  await p.goto(BASE + "/#/home"); await sleep(1500);
  console.log("scan", await call(p, "POST", "/api/scan?sports=nfl,nba,nhl,mlb&mode=demo"));
  console.log("settings", await call(p, "POST", "/api/settings", {setup_done: true, bankroll: 1000, unit_size: 10, monthly_goal: 300, display_name: ""}));
  console.log("seed", await call(p, "POST", "/api/presentation?action=seed"));
  await ctx.close();
}
for (const [w, h, name] of SIZES) {
  const {ctx, p} = await open(w, h);
  for (const pg of ["home", "opportunities", "journal", "settings"]) {
    await p.goto(BASE + "/#/" + pg + (pg === "opportunities" ? "?filter=all" : "")); await sleep(2200);
    await p.screenshot({path: out(pg + "-" + name), fullPage: true});
  }
  await ctx.close();
}
await browser.close(); console.log("done", tag);
