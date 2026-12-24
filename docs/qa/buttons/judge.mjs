// The repeated-button judge. Walks every page and state of the desk in a real browser at 1440 and 390 wide, collects
// every visible control, keys it by WHAT IT DOES (its data-act and argument, or where its link goes), and reports any
// action with more than one visible control in the same view that is not on the allow-list (allow.json: key -> reason).
//   node docs/qa/buttons/judge.mjs <port> <out.json> [allow.json]
// Exit code 1 when a repeat is not on the allow-list. Read only: it clicks to open panels and dialogs and closes them
// with Escape; it never presses a control that writes (Scan, Save, Record's own submit, Delete).
import {createRequire} from "node:module";
import fs from "node:fs";
const require = createRequire("C:/Users/aidan/AppData/Local/npm-cache/_npx/9833c18b2d85bc59/node_modules/");
const {chromium} = require("playwright-core");
const [port, out, allowFile] = process.argv.slice(2);
const allow = allowFile && fs.existsSync(allowFile) ? JSON.parse(fs.readFileSync(allowFile, "utf8")) : {};
const base = `http://127.0.0.1:${port}/`;

// runs in the page: every visible control with what it does and where it sits
const collect = () => {
  const vis = e => { const r = e.getBoundingClientRect(), cs = getComputedStyle(e); if (!r.width || !r.height || cs.visibility === "hidden" || cs.display === "none" || +cs.opacity === 0) return false;
    for (let p = e; p; p = p.parentElement) { if (p.hidden || p.getAttribute("aria-hidden") === "true" && p !== e) return false; if (p.tagName === "DETAILS" && !p.open && !(e.tagName === "SUMMARY" && e.parentElement === p)) return false; } return true; };
  const REGIONS = [["#cmdk-root", "command menu"], ["#modal-root", "dialog"], [".lens", "contract panel"], ["#dock", "dock"], ["nav.side", "rail"], ["header.top", "top bar"], ["#subnav", "section strip"], ["#bottom-nav", "phone bar"], ["#page", "page"]];
  const all = [...document.querySelectorAll('a[href], button, [data-act], [role="button"], [role="tab"], [role="menuitem"], summary, input[type="submit"], input[type="button"]')];
  const top = [document.querySelector("#cmdk-root"), document.querySelector("#modal-root")].find(r => r && r.children.length && vis(r.firstElementChild)) || (() => { const l = document.querySelector(".lens"); return l && vis(l) && getComputedStyle(l).position === "fixed" ? l : null; })();
  const outer = all.filter(e => !top || top.contains(e)).filter(e => !all.some(o => o !== e && o.contains(e) && (o.hasAttribute("data-act") || o.tagName === "A" || o.tagName === "BUTTON")));
  // a control lying under the open panel, dialog or command menu cannot be pressed: it is not on screen for this view
  const under = e => { const r = e.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2; if (x < 0 || y < 0 || x > innerWidth || y > innerHeight) return false;
    const hit = document.elementFromPoint(x, y), cover = hit && hit.closest(".lens, #modal-root, #cmdk-root"); return !!cover && !cover.contains(e); };
  return outer.filter(vis).filter(e => !under(e)).map(e => {
    const label = (e.getAttribute("aria-label") || e.innerText || e.title || e.value || "").replace(/\s+/g, " ").trim().slice(0, 60);
    const a = e.getAttribute("data-act"), arg = e.getAttribute("data-arg"), href = e.tagName === "A" ? e.getAttribute("href") : null;
    const key = a === "log.open" ? "act:log.open" : a === "copy" ? "act:copy:" + (() => { try { return JSON.parse(arg).what; } catch (e) { return ""; } })() : a ? `act:${a}${arg && arg !== "null" ? ":" + arg : ""}` : href ? `go:${href}` : e.tagName === "SUMMARY" ? `open:${label}` : `btn:${e.id || e.className || ""}:${label}`;
    const region = (REGIONS.find(([sel]) => e.closest(sel)) || [null, "elsewhere"])[1];
    const r = e.getBoundingClientRect();
    return {key, label, region, tag: e.tagName.toLowerCase(), disabled: !!e.disabled, x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height), focusable: e.tabIndex >= 0};
  });
};

const ROUTES = ["home", "opportunities?filter=all", "markets", "research", "performance", "journal", "settings", "autopsy", "record", "guard"];
// states reached from a page: [name, route, async page => open it]. Each is left by Escape and a fresh load.
const STATES = [
  ["opportunities + contract panel", "opportunities?filter=all", async (p, phone) => { await p.locator(phone ? ".opp-cards [data-key]" : "#page tr[data-key]").first().click(); await p.waitForSelector(".lens .lactions", {timeout: 8000}); }],
  ["opportunities + contract panel + Details", "opportunities?filter=all", async (p, phone) => { await p.locator(phone ? ".opp-cards [data-key]" : "#page tr[data-key]").first().click(); await p.waitForSelector(".lens .lactions", {timeout: 8000}); for (const s of await p.locator(".lens details:not([open]) > summary").all()) await s.click().catch(() => {}); }],
  ...["evidence", "risk", "history"].map(tab => [`opportunities + contract panel, ${tab} tab`, "opportunities?filter=all", async (p, phone) => { await p.locator(phone ? ".opp-cards [data-key]" : "#page tr[data-key]").first().click(); await p.waitForSelector(".lens .lactions", {timeout: 8000}); for (const s of await p.locator(".lens details:not([open]) > summary").all()) await s.click().catch(() => {}); await p.locator(`.lens [data-act="lens.tab"][data-arg='"${tab}"']`).first().click(); await p.waitForTimeout(500); for (const s of await p.locator(".lens details:not([open]) > summary").all()) await s.click().catch(() => {}); }]),
  ["journal, a day selected", "journal", async p => { await p.locator("#page [data-act='jr.day']").first().click(); await p.waitForTimeout(500); }],
  ...["markets", "lineups", "stats"].map(tab => [`research game, ${tab} tab`, "research", async p => { await p.locator("#page a[href^='#/research/game/']").first().click(); await p.waitForTimeout(900); await p.locator(`#page [data-act="rs.tab"][data-arg='"${tab}"']`).first().click(); await p.waitForTimeout(800); }]),
  ["opportunities, Pro view", "opportunities?filter=all", async (p, phone) => { if (phone) throw new Error("no Pro switch on a phone"); await p.locator('[data-act="opp.mode"]').filter({hasText: "Pro"}).first().click(); }],
  ["markets + open row", "markets", async (p, phone) => { await p.locator(phone ? "#page [data-act='mk.open']" : "#page tr [data-act='mk.open'], #page tr[data-act='mk.open']").first().click(); await p.waitForTimeout(900); }],
  ["research + open game", "research", async p => { await p.locator("#page [data-act='rs.open'], #page a[href^='#/research/'], #page [data-act^='rs.']").first().click(); await p.waitForTimeout(900); }],
  ["command menu", "home", async p => { await p.keyboard.press("Control+k"); await p.waitForSelector("#cmdk-root *", {timeout: 5000}); }],
  ["record bet dialog", "home", async p => { await p.locator('[data-act="log.open"]:visible').first().click(); await p.waitForSelector("#modal-root .modal", {timeout: 5000}); }],
  ["settings, every section open", "settings", async p => { for (const s of await p.locator("#page details:not([open]) > summary").all()) await s.click().catch(() => {}); const all = p.locator('[data-act="st.all"]').first(); if (await all.count()) await all.click().catch(() => {}); }],
  ["journal, first bet open", "journal", async p => { const r = p.locator("#page [data-act='jr.open']").first(); if (await r.count()) await r.click(); await p.waitForTimeout(600); }],
  ["performance, every section open", "performance", async p => { for (const s of await p.locator("#page details:not([open]) > summary").all()) await s.click().catch(() => {}); }],
  ["record, every section open", "record", async p => { for (const s of await p.locator("#page details:not([open]) > summary").all()) await s.click().catch(() => {}); }],
];

const b = await chromium.launch({channel: "msedge"});
const views = [], errors = [];
for (const [w, h] of [[1440, 960], [390, 844]]) {
  const ctx = await b.newContext({viewport: {width: w, height: h}, hasTouch: w < 720});
  await ctx.addInitScript(() => { try { localStorage.setItem("iridium.prefs", JSON.stringify({intro: "off"})); } catch (e) {} });
  const p = await ctx.newPage(); p.on("pageerror", e => errors.push(String(e)));
  const open = async route => { await p.goto("about:blank"); await p.goto(base + "#/" + route); await p.waitForSelector("#page > *", {timeout: 15000}); await p.waitForTimeout(1100); };
  for (const route of ROUTES) { await open(route); views.push({view: route.split("?")[0], width: w, controls: await p.evaluate(collect)}); }
  for (const [name, route, go] of STATES) { await open(route);
    try { await go(p, w < 720); await p.waitForTimeout(700); views.push({view: name, width: w, controls: await p.evaluate(collect)}); }
    catch (e) { views.push({view: name, width: w, controls: [], skipped: String(e).split("\n")[0].slice(0, 160)}); } }
  await ctx.close();
}
await b.close();

// an action with more than one visible control in one view
const repeats = {};
const NAV = new Set(["rail", "section strip", "phone bar"]);
for (const v of views) for (const layer of ["navigation", "content"]) { const by = {};
  for (const c of v.controls) if (c.region === "top bar" || (layer === "navigation") === NAV.has(c.region)) (by[c.key] ||= []).push(c);
  for (const [key, cs] of Object.entries(by)) if (cs.length > 1 && !(repeats[key] || []).some(r => r.view === v.view && r.width === v.width)) (repeats[key] ||= []).push({view: v.view, width: v.width, regions: [...new Set(cs.map(c => c.region))], sameRegion: cs.length > new Set(cs.map(c => c.region)).size, where: cs.map(c => `${c.region}: "${c.label}"`)}); }
const sameWords = {};
for (const v of views) { const by = {}; for (const c of v.controls) if (c.label) (by[c.label.toLowerCase()] ||= new Set()).add(c.key + " @ " + c.region);
  for (const [l, ks] of Object.entries(by)) if (new Set([...ks].map(k => k.split(" @ ")[0])).size > 1) (sameWords[l] ||= {views: [], keys: new Set()}, sameWords[l].views.push(`${v.view} @${v.width}`), ks.forEach(k => sameWords[l].keys.add(k))); }
const rule = (k, r) => (allow.rules || []).find(a => (a.key === k || (a.key.endsWith("*") && k.startsWith(a.key.slice(0, -1)))) && r.regions.every(x => a.regions.includes(x)) && (!r.sameRegion || a.sameRegion));
const open = [], kept = [];
for (const [k, vs] of Object.entries(repeats)) { const bad = vs.filter(r => !rule(k, r)); if (bad.length) open.push([k, bad]); if (bad.length < vs.length) kept.push([k, rule(k, vs.find(r => rule(k, r))).reason]); }
const actions = [...new Set(views.flatMap(v => v.controls.map(c => c.key)))].sort();
const noKeyboard = [...new Set(views.flatMap(v => v.controls.filter(c => !c.focusable && !c.disabled).map(c => c.key)))].filter(k => !views.some(v => v.controls.some(c => c.key === k && c.focusable)));
fs.writeFileSync(out, JSON.stringify({views: views.map(v => ({view: v.view, width: v.width, skipped: v.skipped, count: v.controls.length, controls: v.controls})), actions, repeats, sameWords: Object.fromEntries(Object.entries(sameWords).map(([l, x]) => [l, {keys: [...x.keys], views: x.views}])), notOnAllowList: open.map(([k]) => k), keptByAllowList: Object.fromEntries(kept), noKeyboard, errors}, null, 1));
console.log(`views: ${views.length} (${views.filter(v => v.skipped).length} skipped)  controls seen: ${views.reduce((n, v) => n + v.controls.length, 0)}  distinct actions: ${actions.length}`);
for (const v of views.filter(v => v.skipped)) console.log(`  skipped ${v.view} @${v.width}: ${v.skipped}`);
console.log(`actions repeated in one view: ${Object.keys(repeats).length}  on the allow-list: ${kept.length}  NOT on the allow-list: ${open.length}`);
for (const [k, vs] of open) console.log(`  ${k}\n${vs.map(v => `      ${v.view} @${v.width}: ${v.where.join(" | ")}`).join("\n")}`);
console.log(`same words on controls with different keys in one view (read by hand): ${Object.keys(sameWords).length}`);
for (const [l, x] of Object.entries(sameWords)) console.log(`  "${l}": ${[...x.keys].join("  |  ")}   [${x.views.length} views, e.g. ${x.views[0]}]`);
console.log(`actions with no keyboard-reachable control: ${noKeyboard.length} ${JSON.stringify(noKeyboard.slice(0, 20))}`);
console.log(`page errors: ${errors.length} ${JSON.stringify(errors.slice(0, 3))}`);
process.exit(open.length ? 1 : 0);
