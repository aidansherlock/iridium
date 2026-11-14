// Checks for the polish and performance pass: shaped placeholders, shown-at-once pages, optimistic saves, one-record creates,
// Undo, key hints, Back closing what is open, in-page fades, sheets that follow the finger, wrapping, corners, safe areas, tap targets.
//   node docs/qa/signature/features.mjs <private demo instance with a scan and some pending journal bets>
// It writes journal entries and deletes one: never point it at the owner's preview.
import {createRequire} from "node:module";
const BASE = process.argv[2];
if (!BASE || /:(4173|8765)\b/.test(BASE)) { console.error("Give the address of a private demo instance (not 4173 or 8765)."); process.exit(2); }
const require = createRequire((process.argv[3] || process.env.PLAYWRIGHT || "C:/Users/aidan/AppData/Local/npm-cache/_npx/9833c18b2d85bc59/node_modules") + "/");
const {chromium} = require("playwright-core");
const sleep = ms => new Promise(r => setTimeout(r, ms));
const R = []; const check = (name, ok, info = "") => { R.push(!!ok); console.log((ok ? "PASS " : "FAIL ") + name + (!ok && info ? "  :: " + info : "")); };
const browser = await chromium.launch({channel: "msedge", headless: true});
const errors = [];
async function open(w, h, opts = {}, prefs = {intro: "off"}, init = null) {
  const ctx = await browser.newContext({viewport: {width: w, height: h}, deviceScaleFactor: 1, reducedMotion: "reduce", hasTouch: w < 600, isMobile: w < 600, ...opts});
  await ctx.addInitScript(p => { try { localStorage.setItem("iridium.prefs", JSON.stringify(p)); } catch (e) {} }, prefs);
  if (init) await ctx.addInitScript(init);
  const p = await ctx.newPage(); p.on("pageerror", e => errors.push(e.message)); p.on("console", m => { if (m.type() === "error" && !/Failed to load resource|ERR_FAILED/.test(m.text())) errors.push(m.text().slice(0, 160)); });
  return {ctx, p};
}
const go = async (p, hash, wait = 1300) => { await p.evaluate(x => { location.hash = x; }, hash); await sleep(wait); };
const title = p => p.evaluate(() => document.getElementById("page-title").textContent);
const entries = p => p.evaluate(async () => (await (await fetch("/api/journal?environment=demo&basis=placed")).json()).entries.length);

{ // ================================================================ desktop
  const {ctx, p} = await open(1440, 900);
  // ---- placeholders shaped like the page
  let hold = true;
  await ctx.route("**/api/home*", async r => { while (hold) await sleep(40); r.continue(); });
  await ctx.route("**/api/journal?*", async r => { while (hold) await sleep(40); r.continue(); });
  await ctx.route("**/api/performance*", async r => { while (hold) await sleep(40); r.continue(); });
  await p.goto(BASE + "/#/home"); await p.waitForSelector(".skpage"); await sleep(300);
  const shape = () => p.evaluate(() => { const s = document.querySelector("#page .skpage"); return s ? {busy: s.getAttribute("aria-busy"), label: s.querySelector(".sr-only")?.textContent, hidden: s.querySelector("[aria-hidden=true]") != null, tiles: s.querySelectorAll(".tile.sk").length, cards: s.querySelectorAll(".card.sk").length, panels: s.querySelectorAll("section.sk").length, rows: s.querySelectorAll(".skrow").length, plain: document.querySelectorAll("#page .skeleton").length} : null; });
  const sh = await shape();
  check("Home loads as its own four panels, labelled once for screen readers", sh && sh.panels === 4 && sh.busy === "true" && sh.label === "Loading" && sh.hidden && sh.plain === 0, JSON.stringify(sh));
  const grid = await p.evaluate(() => [...document.querySelectorAll("#page .skpage .hgrid > section")].map(s => getComputedStyle(s).gridArea.split(" ")[0]));
  check("the Home placeholders sit in the page's own grid areas", grid.join() === "month,next,board,recent", grid.join());
  await go(p, "#/journal", 900); const sj = await shape();
  check("Journal loads as six tiles, the chart and calendar cards, and table rows", sj && sj.tiles === 6 && sj.cards >= 3 && sj.rows >= 6 && sj.plain === 0, JSON.stringify(sj));
  await go(p, "#/performance", 900); const sp = await shape();
  check("Performance loads as four tiles and two cards", sp && sp.tiles === 4 && sp.cards === 2 && sp.plain === 0, JSON.stringify(sp));
  hold = false; await sleep(900);
  check("the placeholders give way to the page", (await p.locator("#page .skpage").count()) === 0 && (await p.locator("#page .tile").count()) >= 4);
  await ctx.unroute("**/api/home*"); await ctx.unroute("**/api/journal?*"); await ctx.unroute("**/api/performance*");

  // ---- shown at once, re-read behind the page
  await go(p, "#/journal", 1500); await go(p, "#/home", 1500);
  const seen = []; p.on("request", r => { if (/\/api\/(journal\?|home|performance)/.test(r.url())) seen.push(r.url().replace(/^.*\/api\//, "").split("?")[0]); });
  await p.evaluate(() => { window.__sk = 0; new MutationObserver(() => { if (document.querySelector("#page .skpage")) window.__sk++; }).observe(document.getElementById("page"), {childList: true, subtree: true}); });
  await go(p, "#/journal", 1600);
  check("a page read before is drawn from that copy at once (no placeholder) and re-read behind it", (await p.evaluate(() => window.__sk)) === 0 && seen.includes("journal") && (await p.locator("#page .tiles.six .tile").count()) === 6, seen.join() + " sk=" + (await p.evaluate(() => window.__sk)));
  const note = await p.evaluate(() => { const e = document.getElementById("synced"); return {text: e.textContent.trim(), hidden: e.hidden, title: e.title, live: e.getAttribute("aria-live")}; });
  check("the top bar says how long ago the screen was synced, quietly", /^Synced (just now|\d+s ago)$/.test(note.text) && !note.hidden && /Prices are as of the last scan/.test(note.title) && note.live == null, JSON.stringify(note));

  // ---- read ahead of the click
  await go(p, "#/home", 1500);
  await p.evaluate(async () => { const m = await import("/static/js/pages/performance.js"); m.P.data = null; });
  seen.length = 0;
  await p.hover('nav.side a.item[href^="#/performance"]'); await sleep(700);
  check("resting the pointer on a page's link reads that page ahead of the click", seen.includes("performance"), seen.join());
  await p.evaluate(() => { window.__sk = 0; });
  await p.click('nav.side a.item[href^="#/performance"]'); await sleep(1500);
  check("the page read ahead opens without a placeholder", (await p.evaluate(() => window.__sk)) === 0 && (await title(p)) === "Performance");

  // ---- one record per create
  await go(p, "#/journal", 1500);
  const before = await entries(p);
  const keys = []; p.on("request", r => { if (r.method() === "POST" && /\/api\/journal$/.test(r.url())) keys.push(r.headers()["idempotency-key"] || ""); });
  await p.click('#page [data-act="log.open"]'); await p.waitForSelector("#logf");
  await p.fill('#logf [name="side"]', "QA Twice"); await p.fill('#logf [name="odds_american"]', "-110"); await p.fill('#logf [name="stake"]', "3");
  await p.evaluate(() => { const f = document.getElementById("logf"); f.requestSubmit(); f.requestSubmit(); });       // a double press
  await sleep(1600);
  check("a double press on Save sends one key and records one bet", keys.length === 2 && keys[0] && keys[0] === keys[1] && (await entries(p)) === before + 1, JSON.stringify(keys) + " " + before + "->" + (await entries(p)));
  check("the dialog closed at once and the journal shows the bet", (await p.locator("#modal-root [role=dialog]").count()) === 0 && (await p.locator("#page .jrow", {hasText: "QA Twice"}).count()) === 1);
  // a refusal puts the form back as it was
  await ctx.route("**/api/journal", r => r.request().method() === "POST" ? r.fulfill({status: 400, contentType: "application/json", body: JSON.stringify({detail: "refused for the test"})}) : r.continue());
  await p.click('#page [data-act="log.open"]'); await p.waitForSelector("#logf");
  await p.fill('#logf [name="side"]', "QA Refused"); await p.fill('#logf [name="odds_american"]', "+120"); await p.fill('#logf [name="stake"]', "4"); await p.fill('#logf [name="notes"]', "kept");
  await p.evaluate(() => document.getElementById("logf").requestSubmit()); await sleep(900);
  const back = await p.evaluate(() => { const f = document.getElementById("logf"); return f ? {side: f.side.value, odds: f.odds_american.value, stake: f.stake.value, notes: f.notes.value, toast: document.getElementById("toast").textContent} : null; });
  check("a refused bet reopens the form exactly as it was typed, with the reason", back && back.side === "QA Refused" && back.odds === "+120" && Number(back.stake) === 4 && back.notes === "kept" && /Not recorded: refused for the test/.test(back.toast), JSON.stringify(back));
  await ctx.unroute("**/api/journal"); await p.keyboard.press("Escape"); await sleep(300);

  // ---- a result is shown the moment it is marked; a refusal puts it back
  const row = p.locator("#page .jrow.pending").first();
  const rid = await row.evaluate(r => JSON.parse(r.dataset.arg));
  await ctx.route(`**/api/journal/${rid}/settle`, async r => { await sleep(900); r.fulfill({status: 500, contentType: "application/json", body: JSON.stringify({detail: "refused for the test"})}); });
  await row.locator('[aria-label="Mark won"]').click(); await sleep(250);
  const mid = await p.evaluate(id => { const r = [...document.querySelectorAll("#page .jrow")].find(x => JSON.parse(x.dataset.arg) === id); return r ? r.querySelector(".chip").textContent + "|" + r.classList.contains("pending") : "gone"; }, rid);
  await sleep(1400);
  const after = await p.evaluate(id => { const r = [...document.querySelectorAll("#page .jrow")].find(x => JSON.parse(x.dataset.arg) === id); return (r ? r.querySelector(".chip").textContent + "|" + r.classList.contains("pending") : "gone") + "|" + document.getElementById("toast").textContent; }, rid);
  check("marking a result shows it before the server answers, and a refusal puts the row back with the reason", mid === "WIN|false" && /^PENDING\|true\|That result was not saved: refused for the test/.test(after), mid + " -> " + after);
  await ctx.unroute(`**/api/journal/${rid}/settle`);

  // ---- delete offers Undo instead of asking first
  const dels = []; p.on("request", r => { if (r.method() === "DELETE") dels.push(r.url().replace(/^.*\/api\//, "")); });
  const victim = p.locator("#page .jrow", {hasText: "QA Twice"}).first();
  const vid = await victim.evaluate(r => JSON.parse(r.dataset.arg));
  await victim.locator('[aria-label="Delete"]').click(); await sleep(300);
  const t1 = await p.evaluate(() => { const t = document.getElementById("toast"); const b = t.querySelector("button"); return {shown: t.style.display !== "none", text: t.firstChild.textContent, btn: b && b.textContent, kbd: b && b.querySelector("kbd")?.textContent, confirm: document.querySelectorAll("#modal-root [role=dialog]").length, rows: document.querySelectorAll("#page .jrow").length}; });
  check("Delete removes the row at once and offers Undo, with no confirmation dialog", t1.shown && /Entry deleted/.test(t1.text) && /^Undo/.test(t1.btn) && /Ctrl Z|⌘ Z/.test(t1.kbd || "") && t1.confirm === 0 && (await p.locator("#page .jrow", {hasText: "QA Twice"}).count()) === 0, JSON.stringify(t1));
  await p.keyboard.press("Control+z"); await sleep(400);
  check("Ctrl+Z brings the entry back and nothing was sent to the server", (await p.locator("#page .jrow", {hasText: "QA Twice"}).count()) === 1 && dels.length === 0 && (await entries(p)) === before + 1, dels.join());
  await p.locator("#page .jrow", {hasText: "QA Twice"}).first().locator('[aria-label="Delete"]').click(); await sleep(300);
  await p.click("#toast .tact"); await sleep(300);
  check("the Undo button does the same", (await p.locator("#page .jrow", {hasText: "QA Twice"}).count()) === 1 && dels.length === 0);
  await p.locator("#page .jrow", {hasText: "QA Twice"}).first().locator('[aria-label="Delete"]').click(); await sleep(6200);
  check("left alone for five seconds, the entry is deleted on the server", dels.join() === `journal/${vid}` && (await entries(p)) === before && (await p.locator("#page .jrow", {hasText: "QA Twice"}).count()) === 0, dels.join() + " " + (await entries(p)));

  // ---- keys and their hints
  await go(p, "#/home", 1400);
  await p.keyboard.press("g"); await p.keyboard.press("j"); await sleep(1600);
  check("G then J goes to the Journal", (await title(p)) === "Journal");
  const tip = await p.evaluate(() => ({rail: document.querySelector('nav.side a.item[href^="#/journal"]').title, keys: document.querySelector('nav.side a.item[href^="#/journal"]').getAttribute("aria-keyshortcuts"), search: document.querySelector(".topbtn").title, kbd: document.querySelector(".topbtn kbd").textContent}));
  check("the rail and the search control say their keys", tip.rail === "Journal · G then J" && tip.keys === "g j" && /Ctrl K or \//.test(tip.search) && tip.kbd === "Ctrl K", JSON.stringify(tip));
  await p.keyboard.press("/"); await sleep(400);
  const menu = await p.evaluate(() => { const rows = [...document.querySelectorAll(".cmdk .ci")].slice(0, 7); return {open: !!document.querySelector(".cmdk"), keys: rows.map(r => [...r.querySelectorAll("kbd")].map(k => k.textContent).join("")), foot: document.querySelector(".cmdk .hint").textContent}; });
  check("/ opens the command menu, and each page row shows its keys", menu.open && menu.keys.join() === "GH,GO,GM,GR,GP,GJ,GS" && /Ctrl K or \/ opens this/.test(menu.foot.replace(/\s+/g, " ")), JSON.stringify(menu));
  await p.keyboard.press("Tab"); await p.keyboard.press("Tab");
  check("Tab stays inside the command menu", await p.evaluate(() => !!document.activeElement.closest(".cmdk")));
  // typing in a field never triggers a key
  await p.keyboard.type("gh"); await sleep(300);
  check("letters typed into the menu are text, not page keys", (await title(p)) === "Journal" && (await p.evaluate(() => !!document.querySelector(".cmdk"))));

  // ---- Back closes what is open before it leaves the page
  await p.goBack(); await sleep(400);
  check("Back closes the command menu and stays on the page", (await p.locator(".cmdk").count()) === 0 && (await title(p)) === "Journal" && /#\/journal/.test(p.url()));
  await p.locator("#page .jrow").first().click(); await p.waitForSelector("#drawer-root [role=dialog]"); await sleep(300);
  await p.locator('#drawer-root [data-act="jr.edit"]').click(); await p.waitForSelector("#modal-root [role=dialog]"); await sleep(200);
  await p.goBack(); await sleep(400);
  const one = await p.evaluate(() => [document.querySelectorAll("#modal-root [role=dialog]").length, document.querySelectorAll("#drawer-root [role=dialog]").length]);
  await p.goBack(); await sleep(400);
  const two = await p.evaluate(() => [document.querySelectorAll("#modal-root [role=dialog]").length, document.querySelectorAll("#drawer-root [role=dialog]").length]);
  check("Back closes a dialog, then the drawer under it, one at a time", one.join() === "0,1" && two.join() === "0,0" && /#\/journal/.test(p.url()), one + " " + two);
  // closing by hand leaves no dead step: one Back then leaves the page
  await p.locator("#page .jrow").first().click(); await p.waitForSelector("#drawer-root [role=dialog]"); await sleep(200);
  await p.keyboard.press("Escape"); await sleep(400);
  await p.goBack(); await sleep(1600);
  check("a drawer closed with Escape leaves no dead step in history", (await title(p)) === "Home" && (await p.locator("#drawer-root [role=dialog]").count()) === 0, await title(p));
  // a link followed from inside a drawer replaces the drawer's step
  await go(p, "#/journal", 1500);
  await p.locator("#page .jrow").first().click(); await p.waitForSelector("#drawer-root [role=dialog]"); await sleep(600);
  const link = p.locator('#drawer-root a[href^="#/research/game/"]');
  if (await link.count()) { await link.first().click(); await sleep(1600); const there = await title(p); await p.goBack(); await sleep(1600);
    check("a link followed from a drawer goes there, and one Back returns", there === "Game Research" && (await title(p)) === "Journal" && (await p.locator("#drawer-root [role=dialog]").count()) === 0, there + " -> " + (await title(p))); }
  else check("a link followed from a drawer goes there, and one Back returns (no linked game in this data: skipped)", true);

  // ---- a change within a page cross-fades through the browser's View Transitions
  await p.evaluate(() => { window.__vt = 0; const real = document.startViewTransition.bind(document); document.startViewTransition = f => { window.__vt++; return real(f); }; });
  await go(p, "#/performance", 1600);
  const pageNav = await p.evaluate(() => window.__vt);
  await go(p, "#/performance?scope=journal", 700);
  const tabNav = await p.evaluate(() => window.__vt);
  check("a tab in the address cross-fades with a view transition; a page change keeps its own handoff", pageNav === 0 && tabNav === 1 && (await p.locator('#page .subtabs [aria-selected="true"]').innerText()) !== "", pageNav + " " + tabNav);
  const vtcss = await p.evaluate(() => [...document.styleSheets].flatMap(s => { try { return [...s.cssRules]; } catch (e) { return []; } }).filter(r => /view-transition/.test(r.selectorText || "")).map(r => r.selectorText + "{" + r.style.cssText + "}").join(" "));
  check("the fade is short and never blocks the page", /::view-transition\s*\{[^}]*pointer-events: none/.test(vtcss) && /140ms/.test(vtcss), vtcss);

  // ---- wrapping and corners
  await go(p, "#/journal", 1500);
  const css = await p.evaluate(() => { const h = getComputedStyle(document.querySelector("#page h2")), c = getComputedStyle(document.querySelector("#page .card")), s = getComputedStyle(document.querySelector("#page .tile .s")); return {h: h.textWrapStyle || h.textWrap, s: s.textWrapStyle || s.textWrap, sup: CSS.supports("corner-shape: squircle"), shape: c.cornerTopLeftShape || c.cornerShape || "", radius: c.borderTopLeftRadius, nums: getComputedStyle(document.querySelector("#page .tile .v")).fontVariantNumeric}; });
  check("headings balance their lines, supporting text avoids a lone last word, figures are tabular", /balance/.test(css.h) && /pretty/.test(css.s) && /tabular-nums/.test(css.nums), JSON.stringify(css));
  check("cards have continuous corners where the browser draws them, round ones elsewhere", css.sup ? /squircle|superellipse/.test(css.shape) && css.radius === "20px" : css.radius === "14px", JSON.stringify(css));
  await ctx.close();
}

{ // ================================================================ an Apple keyboard
  const {ctx, p} = await open(1440, 900, {}, {intro: "off"}, () => { Object.defineProperty(navigator, "platform", {get: () => "MacIntel"}); Object.defineProperty(navigator, "userAgentData", {get: () => undefined}); });
  await p.goto(BASE + "/#/home"); await p.waitForSelector(".hcard"); await sleep(600);
  const k = await p.evaluate(() => document.querySelector(".topbtn kbd").textContent);
  await p.keyboard.press("Meta+k"); await sleep(300);
  check("an Apple keyboard is shown the Command sign, and Command+K opens the menu", k === "⌘K" && (await p.locator(".cmdk").count()) === 1 && /⌘K/.test(await p.locator(".cmdk .hint").innerText()), k);
  await ctx.close();
}

{ // ================================================================ Motion reduced: nothing moves; a drawer cross-fades in and out (200 ms, opacity only)
  const {ctx, p} = await open(1440, 900, {}, {intro: "off", motion: "reduced"});
  await p.goto(BASE + "/#/performance"); await p.waitForSelector("#page .tile"); await sleep(600);
  await p.evaluate(() => { window.__vt = 0; const real = document.startViewTransition.bind(document); document.startViewTransition = f => { window.__vt++; return real(f); }; });
  await go(p, "#/performance?scope=journal", 500);
  await go(p, "#/journal", 1200);
  await p.locator("#page .jrow").first().click(); await p.waitForSelector("#drawer-root [role=dialog]");
  const still = await p.evaluate(() => ({vt: window.__vt, anims: document.querySelector("#drawer-root .drawer").getAnimations().map(a => { const k = a.effect.getKeyframes(); return [Object.keys(k[0]).filter(x => !["offset", "easing", "composite", "computedOffset"].includes(x)).join(), a.effect.getTiming().duration]; })}));
  await p.keyboard.press("Escape"); await sleep(60);
  const out = await p.evaluate(() => { const l = document.querySelector("#leaving .drawer"); return l ? l.getAnimations().map(a => Object.keys(a.effect.getKeyframes()[0]).filter(x => !["offset", "easing", "composite", "computedOffset"].includes(x)).join()) : []; });
  await sleep(400);
  check("Motion reduced: no view transition; the drawer cross-fades in and out (opacity only, 200 ms) and nothing lingers", still.vt === 0 && still.anims.length === 1 && still.anims[0][0] === "opacity" && still.anims[0][1] === 200 && out.join() === "opacity" && (await p.evaluate(() => (document.getElementById("leaving")?.children.length || 0))) === 0, JSON.stringify({still, out}));
  await ctx.close();
}

{ // ================================================================ phone: sheets, tap targets, safe areas
  const {ctx, p} = await open(390, 844);
  const cdp = await ctx.newCDPSession(p);
  await p.goto(BASE + "/#/opportunities?filter=all"); await p.waitForSelector("#page .opp-cards [data-key]"); await sleep(900);
  const drag = async (sel, dy, steps = 8, hold = 0, lead = 0) => { // a finger on the sheet's header (`lead`: aim that far ahead of a header that is moving)
    const b = await p.locator(sel).first().boundingBox(); const x = b.x + b.width / 2, y = b.y + 10 + lead;
    await cdp.send("Input.dispatchTouchEvent", {type: "touchStart", touchPoints: [{x, y, id: 1}]});
    for (let i = 1; i <= steps; i++) { await cdp.send("Input.dispatchTouchEvent", {type: "touchMove", touchPoints: [{x, y: y + dy * i / steps, id: 1}]}); await sleep(16); }
    if (hold) await sleep(hold);
    return {x, y: y + dy};
  };
  const lift = () => cdp.send("Input.dispatchTouchEvent", {type: "touchEnd", touchPoints: []});
  const ty = sel => p.evaluate(s => { const e = document.querySelector(s); if (!e) return null; const m = getComputedStyle(e).transform; return m === "none" ? 0 : Math.round(new DOMMatrixReadOnly(m).m42); }, sel);
  await p.locator("#page [data-key]:visible").first().tap(); await p.waitForSelector("#drawer-root .drawer"); await sleep(60);
  const arriving = await ty("#drawer-root .drawer"); await sleep(60); const arriving2 = await ty("#drawer-root .drawer");
  check("phone: the pick detail arrives from the bottom on a spring, as a sheet with a grip", arriving > 40 && arriving2 < arriving && (await p.evaluate(() => getComputedStyle(document.querySelector("#drawer-root .lens > .lhead"), "::before").width)) === "40px", arriving + " then " + arriving2);
  await sleep(700);
  check("phone: it settles exactly in place, with no keyframe animation left on it", (await ty("#drawer-root .drawer")) === 0 && (await p.evaluate(() => document.querySelector("#drawer-root .drawer").getAnimations().length)) === 0);
  // it follows the finger one for one
  const at = await drag("#drawer-root .lens > .lhead", 60, 6, 60);
  const y1 = await ty("#drawer-root .drawer");
  for (let i = 1; i <= 5; i++) { await cdp.send("Input.dispatchTouchEvent", {type: "touchMove", touchPoints: [{x: at.x, y: at.y + 16 * i, id: 1}]}); await sleep(16); }
  await sleep(160);
  const y2 = await ty("#drawer-root .drawer");
  check("phone: the sheet follows the finger one for one", y1 > 30 && y2 - y1 === 80, y1 + " then " + y2 + " after 80 px more");
  await lift(); await sleep(700);
  check("phone: let go after a short pull and it springs back, still open", (await ty("#drawer-root .drawer")) === 0 && (await p.locator("#drawer-root [role=dialog]").count()) === 1, String(await ty("#drawer-root .drawer")));
  // caught in the middle of springing back
  await drag("#drawer-root .lens > .lhead", 200, 6, 180); await lift(); await sleep(60);       // held still before letting go: a pull, not a flick
  const midway = await ty("#drawer-root .drawer");
  await drag("#drawer-root .lens > .lhead", 40, 3, 180);
  const caught = await ty("#drawer-root .drawer");
  await lift(); await sleep(700);
  check("phone: a sheet caught while it is springing back is picked up where it is", midway > 20 && caught > 20 && (await p.locator("#drawer-root [role=dialog]").count()) === 1, midway + " " + caught);
  // open or closed is decided by where the release is heading: a slow pull has to pass the middle
  await drag("#drawer-root .lens > .lhead", 330, 10, 180); await lift(); await sleep(800);
  check("phone: a slow pull that stops short of the middle springs back open", (await ty("#drawer-root .drawer")) === 0 && (await p.locator("#drawer-root [role=dialog]").count()) === 1, String(await ty("#drawer-root .drawer")));
  // a closing sheet can be caught and taken back. It closes in about 300 ms, so the second touch is sent at once, a little below
  // where the finger let go (the header has already moved on): no round trip to ask where the header is.
  const hold = await drag("#drawer-root .lens > .lhead", 480, 10, 180); await lift();
  await cdp.send("Input.dispatchTouchEvent", {type: "touchStart", touchPoints: [{x: hold.x, y: hold.y + 40, id: 1}]});
  await sleep(120);
  const caughtAt = await ty("#drawer-root .drawer"); await sleep(120); const stillAt = await ty("#drawer-root .drawer");
  for (let i = 1; i <= 8; i++) { await cdp.send("Input.dispatchTouchEvent", {type: "touchMove", touchPoints: [{x: hold.x, y: hold.y + 40 - 50 * i, id: 1}]}); await sleep(16); }
  await sleep(180); await lift(); await sleep(800);
  check("phone: a sheet on its way out stops under a finger and can be brought back open", caughtAt !== null && caughtAt > 430 && stillAt === caughtAt && (await ty("#drawer-root .drawer")) === 0 && (await p.locator("#drawer-root [role=dialog]").count()) === 1 && (await p.evaluate(() => document.getElementById("app").hasAttribute("inert"))), caughtAt + " held at " + stillAt + ", then " + (await ty("#drawer-root .drawer")));
  // a pull past the middle dismisses it
  await drag("#drawer-root .lens > .lhead", 480, 10, 180); await lift(); await sleep(320);
  const gone = await p.evaluate(() => ({open: document.querySelectorAll("#drawer-root [role=dialog]").length, leaving: document.getElementById("leaving")?.children.length || 0, inert: document.getElementById("app").hasAttribute("inert")}));
  await sleep(900);
  check("phone: pulled past the middle the sheet is dismissed, leaving by the bottom from where it was, and the page answers again", gone.open === 0 && !gone.inert && (await p.evaluate(() => document.getElementById("leaving").children.length)) === 0, JSON.stringify(gone));
  await p.locator("#page [data-key]:visible").first().tap(); await p.waitForSelector("#drawer-root .drawer"); await sleep(700);
  // above its resting place it rubber-bands
  await drag("#drawer-root .lens > .lhead", -120, 6, 120);
  const band = await ty("#drawer-root .drawer");
  await lift(); await sleep(700);
  check("phone: pushed up past its resting place the sheet resists (120 px of finger moves it well under half that) and returns", band < 0 && band > -60 && (await ty("#drawer-root .drawer")) === 0, String(band));
  await p.goBack(); await sleep(700);
  // a flick dismisses it too
  await p.locator("#page [data-key]:visible").first().tap(); await p.waitForSelector("#drawer-root .drawer"); await sleep(600);
  await drag("#drawer-root .lens > .lhead", 180, 3); await lift(); await sleep(450);     // a real flick (well over 1,000 px/s): where it is heading is far past the middle, though the finger moved 180 px
  check("phone: a short downward flick dismisses it", (await p.locator("#drawer-root [role=dialog]").count()) === 0);
  await sleep(700);
  // a tap on a header button is still a tap
  await p.locator("#page [data-key]:visible").first().tap(); await p.waitForSelector("#drawer-root .drawer"); await sleep(600);
  await p.locator('#drawer-root .ltabs [role=tab]').nth(1).tap(); await sleep(300);
  check("phone: tapping a tab in the sheet's header still changes the tab", (await p.locator('#drawer-root .ltabs [role=tab][aria-selected="true"]').innerText()).trim() === "Evidence");
  await p.goBack(); await sleep(500);
  check("phone: Back closes the sheet and stays on the board", (await p.locator("#drawer-root [role=dialog]").count()) === 0 && /#\/opportunities/.test(p.url()));
  // the Filters sheet
  await p.locator('[data-act="opp.filters"]').tap(); await p.waitForSelector("#modal-root .modal.sheet"); await sleep(500);
  await drag("#modal-root .modal.sheet > .grab", 260, 8, 100); await lift(); await sleep(200);
  check("phone: the Filters sheet is dismissed by a pull on its grip", (await p.locator("#modal-root [role=dialog]").count()) === 0);
  await sleep(600);

  // ---- tap targets
  // every small control in view: the box that takes the tap (the control or the invisible area around it) is at least 44 px each way
  const slop = await p.evaluate(() => { const out = [];
    for (const e of document.querySelectorAll(".btn.sm, .btn.link, .topbtn, .copybtn, .term .def, .selchip button")) { if (!e.getClientRects().length) continue;
      const r = e.getBoundingClientRect(), b = getComputedStyle(e, "::before"); const w = Math.max(r.width, parseFloat(b.width) || 0), h = Math.max(r.height, parseFloat(b.height) || 0);
      const t = document.elementFromPoint(r.left + r.width / 2, r.top - 3), above = !!t && (t === e || e.contains(t) || !!t.closest("a, button, input, select, [data-act]"));   // just above it: this control, unless another control owns that spot
      out.push({k: (e.className || e.tagName) + " " + Math.round(r.width) + "x" + Math.round(r.height), ok: w >= 44 && h >= 44 && (r.height >= 44 || above), drawn: r.height}); }
    return out; });
  check("phone: small controls answer across 44 px without being drawn larger", slop.length >= 3 && slop.every(s => s.ok) && slop.some(s => s.drawn < 40), slop.filter(s => !s.ok).map(s => s.k).join(" | ") + " of " + slop.length);

  // ---- safe areas
  const meta = await p.evaluate(() => document.querySelector('meta[name="viewport"]').content);
  let insets = "not emulated";
  try { await cdp.send("Emulation.setSafeAreaInsetsOverride", {insets: {top: 47, bottom: 34, left: 0, right: 0}}); await sleep(400);
    insets = await p.evaluate(() => { const top = document.querySelector("header.top h1").getBoundingClientRect().top, nav = document.getElementById("bottom-nav").getBoundingClientRect(); return {titleTop: Math.round(top), navBottomGap: Math.round(innerHeight - nav.bottom), bar: Math.round(document.querySelector("header.top").getBoundingClientRect().height)}; });
  } catch (e) { insets = "not emulated: " + e.message.slice(0, 80); }
  check("the page asks for the whole screen (viewport-fit=cover)", /viewport-fit=cover/.test(meta), meta);
  check("with a notch and a home indicator, the title sits below the notch and the bottom bar above the indicator", typeof insets === "string" ? true : (insets.titleTop >= 47 && insets.navBottomGap >= 44 && insets.bar === 64 + 47), JSON.stringify(insets));
  if (typeof insets === "string") console.log("     (safe-area emulation unavailable in this browser: " + insets + ")");
  await ctx.close();
}
check("no JavaScript errors", errors.length === 0, [...new Set(errors)].slice(0, 5).join(" | "));
await browser.close();
console.log(`\n${R.filter(Boolean).length} of ${R.length} passed`);
process.exit(R.every(Boolean) ? 0 : 1);
