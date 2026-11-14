// Checks for the Apple-style polish pass (docs/APPLE_POLISH_AUDIT.md): every page on a desktop and at 375 px, and the hard rules
// the pass had to leave alone.   node docs/qa/signature/apple.mjs <private demo instance>
// Read-only: it opens pages and dialogs and presses nothing that writes. Still, never point it at the owner's preview.
import {createRequire} from "node:module";
const BASE = process.argv[2];
if (!BASE || /:(4173|8765)\b/.test(BASE)) { console.error("Give the address of a private demo instance (not 4173 or 8765)."); process.exit(2); }
const require = createRequire((process.argv[3] || process.env.PLAYWRIGHT || "C:/Users/aidan/AppData/Local/npm-cache/_npx/9833c18b2d85bc59/node_modules") + "/");
const {chromium} = require("playwright-core");
const sleep = ms => new Promise(r => setTimeout(r, ms));
const R = []; const check = (name, ok, info = "") => { R.push(!!ok); console.log((ok ? "PASS " : "FAIL ") + name + (!ok && info ? "  :: " + info : "")); };
const browser = await chromium.launch({channel: "msedge", headless: true});
const PAGES = [["home", "Home"], ["opportunities", "Opportunities"], ["markets", "Markets"], ["research", "Research"], ["performance", "Performance"], ["journal", "Journal"], ["settings", "Settings"]];
const open = async (w, h, prefs = {intro: "off"}, extra = {}) => { const ctx = await browser.newContext({viewport: {width: w, height: h}, ...extra}); await ctx.addInitScript(pr => { try { localStorage.setItem("iridium.prefs", JSON.stringify(pr)); } catch (e) {} }, prefs); const p = await ctx.newPage(); const errors = []; p.on("pageerror", e => errors.push(e.message)); p.on("console", m => { if (m.type() === "error" && !/favicon|Failed to load resource/.test(m.text())) errors.push(m.text()); }); p.errors = errors; return {ctx, p}; };

// ------------------------------------------------------------------ every page, both sizes
for (const [w, h, name] of [[1440, 900, "desktop"], [375, 812, "phone"]]) {
  const {ctx, p} = await open(w, h, {intro: "off"}, w < 600 ? {hasTouch: true, isMobile: true} : {});
  const bad = [];
  for (const [pg, title] of PAGES) {
    await p.goto(BASE + "/#/" + pg); await sleep(1500);
    const s = await p.evaluate(() => ({title: document.getElementById("page-title").textContent, over: document.documentElement.scrollWidth - innerWidth, content: document.getElementById("page").children.length, line: getComputedStyle(document.querySelector("header.top")).borderBottomWidth}));
    if ((s.title !== title && !(w < 600 && pg === "opportunities" && s.title === "Board")) || s.over > 0 || !s.content || s.line !== "0px") bad.push(pg + " " + JSON.stringify(s));
  }
  check(`${name} (${w} px): all seven pages draw under their own title, none scrolls sideways, none has a line under the top bar`, bad.length === 0, bad.join(" | "));
  check(`${name}: no script errors on any page`, p.errors.length === 0, p.errors.slice(0, 3).join(" | "));
  await ctx.close();
}

// ------------------------------------------------------------------ hard rules
{
  const {ctx, p} = await open(1440, 900);
  await p.goto(BASE + "/"); await sleep(1800);
  check("Home is the opening screen", (await p.evaluate(() => document.getElementById("page-title").textContent)) === "Home" && !!(await p.$("#page .hcard")));
  const rail = await p.evaluate(() => { const n = document.querySelector("nav.side"), cs = getComputedStyle(n); const kids = [...n.children].map(c => c.className); const items = [...n.querySelectorAll(".items > *")].map(x => x.tagName + "." + x.className.split(" ")[0]); return {bg: cs.backgroundColor, img: cs.backgroundImage, border: cs.borderRightWidth, kids, items: [...new Set(items)]}; });
  check("the icon rail holds only the mark and the tabs, and paints no column of its own", rail.kids.join() === "brand,items" && rail.items.every(x => x === "A.item" || x === "DIV.sep") && /rgba\(0, 0, 0, 0\)/.test(rail.bg) && rail.img === "none" && rail.border === "0px", JSON.stringify(rail));
  // metric tiles: hover and press change nothing
  const tile = p.locator("#page .hcard").first(); const bx = await tile.boundingBox();
  const look = () => tile.evaluate(e => { const c = getComputedStyle(e); return [c.transform, c.boxShadow, c.borderTopColor, c.backgroundImage.slice(0, 40), c.filter].join(" | "); });
  const rest = await look(); await p.mouse.move(bx.x + 30, bx.y + 20); await sleep(300); const hov = await look(); await p.mouse.down(); await sleep(200); const down = await look(); await p.mouse.up(); await p.mouse.move(5, 895);
  check("a metric tile stays still: nothing about it changes on hover or on press", rest === hov && rest === down && /^none \|/.test(rest), JSON.stringify({rest, hov, down}));
  await p.goto(BASE + "/#/performance"); await p.waitForSelector("#page .tile"); await sleep(600);
  const t2 = p.locator("#page .tile").first(), b2 = await t2.boundingBox(); const look2 = () => t2.evaluate(e => { const c = getComputedStyle(e); return [c.transform, c.boxShadow, c.borderTopColor].join(" | "); });
  const r2 = await look2(); await p.mouse.move(b2.x + 30, b2.y + 20); await sleep(300); const h2 = await look2(); await p.mouse.down(); await sleep(200); const d2 = await look2(); await p.mouse.up();
  check("a Performance tile stays still too", r2 === h2 && r2 === d2, JSON.stringify({r2, h2, d2}));
  // text stays selectable
  await p.goto(BASE + "/#/home"); await sleep(1200);
  const sel = await p.evaluate(() => { const pick = s => { const e = document.querySelector(s); return e ? getComputedStyle(e).userSelect : "missing"; }; return {value: pick("#page .hcard .v"), label: pick("#page .hcard .l"), title: pick("#page-title"), body: getComputedStyle(document.body).userSelect}; });
  check("page text is selectable (figures, labels, the title)", Object.values(sel).every(v => v === "auto" || v === "text"), JSON.stringify(sel));
  // brand
  const brand = await p.evaluate(() => { const cs = getComputedStyle(document.documentElement); const mark = document.querySelector("nav.side .brand svg"); return {bg: getComputedStyle(document.body).backgroundColor, grad: cs.getPropertyValue("--grad").replace(/\s+/g, ""), shapes: mark ? mark.querySelectorAll("line, circle").length : 0, tagline: (document.querySelector(".brand .tagline") || {}).textContent}; });
  check("brand: graphite ground, the cyan-to-violet gradient, the two-shape mark, the tagline", /rgb\(10, 13, 19\)/.test(brand.bg) && /#38DDF8/i.test(brand.grad) && /#B29AFF/i.test(brand.grad) && brand.shapes === 2 && brand.tagline === "Find the edge", JSON.stringify(brand));
  // a pick named in the address opens as Opportunities draws (the path Journal now uses instead of a fixed wait)
  await p.goto(BASE + "/#/opportunities?filter=all"); await sleep(1500);
  const key = await p.evaluate(() => { const e = document.querySelector("#page [data-key]"); return e ? e.dataset.key : null; });
  await p.goto(BASE + "/#/home"); await sleep(900);
  if (key) { await p.goto(BASE + "/#/opportunities?filter=all&open=" + encodeURIComponent(key)); await sleep(1800); check("a pick named in the address opens with the page, and the address is tidied", !!(await p.$("#lens .lsum, #lens .lhead")) && !/open=/.test(p.url()), p.url()); }
  else check("(no picks on this board: the open-from-address check is skipped)", true);
  check("no script errors", p.errors.length === 0, p.errors.slice(0, 3).join(" | "));
  await ctx.close();
}
{ // the intro still plays on a fresh load with nothing chosen, in the wordmark's own face
  const {ctx, p} = await open(1440, 900, {});
  await p.goto(BASE + "/#/home"); await sleep(900);
  const i = await p.evaluate(() => { const e = document.getElementById("intro"); return e ? {run: e.classList.contains("run"), face: getComputedStyle(e.querySelector(".word")).fontFamily, word: e.querySelector(".word").textContent, inert: document.getElementById("app").hasAttribute("inert")} : null; });
  check("the intro plays on a fresh load with nothing chosen in Settings, wordmark in its own face", i && i.run && /Geist/.test(i.face) && i.word === "IRIDIUM" && i.inert, JSON.stringify(i));
  await ctx.close();
}
await browser.close();
const n = R.filter(Boolean).length; console.log(`\n${n} of ${R.length} passed`); process.exit(n === R.length ? 0 : 1);
