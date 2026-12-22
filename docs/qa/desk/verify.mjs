// usage: node verify.mjs <port> <outdir>   Acceptance checks for the desk edit against a private demo copy.
import {createRequire} from "node:module";
const require = createRequire("C:/Users/aidan/AppData/Local/npm-cache/_npx/9833c18b2d85bc59/node_modules/");
const {chromium} = require("playwright-core");
const [port, out] = process.argv.slice(2);
const base = `http://127.0.0.1:${port}`;
const browser = await chromium.launch({channel: "msedge"});
let pass = 0, fail = 0;
const check = (name, ok, detail = "") => { ok ? pass++ : fail++; console.log(`${ok ? "PASS" : "FAIL"}  ${name}${detail ? "  [" + String(detail).slice(0, 420) + "]" : ""}`); };
const open = async (w, h, dsf = 1, extra = {}) => { const ctx = await browser.newContext({viewport: {width: w, height: h}, deviceScaleFactor: dsf, reducedMotion: "reduce", ...extra});
  await ctx.addInitScript(() => { try { localStorage.setItem("iridium.prefs", JSON.stringify({intro: "off"})); } catch (e) {} });
  const page = await ctx.newPage(); const errs = []; page.on("pageerror", e => errs.push(String(e))); return {ctx, page, errs}; };
const board = async (page, w) => { await page.goto(base + "/#/opportunities?filter=all"); await page.waitForSelector(w > 1023 ? "#page .rowbtn" : "#page .opp-cards .game", {timeout: 20000}); await page.waitForTimeout(700); await page.evaluate(() => document.fonts.ready); };
const txt = async (page, sel) => ((await page.locator(sel).first().innerText().catch(() => "")) || "").replace(/\s+/g, " ").trim();
/** Rewrite the board the page receives (never the database). */
const rewrite = (page, fn) => page.route("**/api/board*", async route => { const r = await route.fetch(); const d = await r.json(); fn(d); await route.fulfill({response: r, json: d}); });

// ---------- 1. the font the browser really uses, tabular figures, the test numbers at 100% and 200%
for (const [label, w, h, dsf] of [["100%", 1440, 900, 1], ["200% zoom", 720, 450, 2]]) {
  const {ctx, page, errs} = await open(w, h, dsf);
  const fonts = []; page.on("response", r => { if (/woff2/.test(r.url())) fonts.push(r.status() + " " + r.url().split("/").pop()); });
  await board(page, w);
  const m = await page.evaluate(() => {
    const host = document.createElement("table"); host.className = "tbl desk"; host.style.cssText = "width:auto;position:absolute;left:8px;top:8px;background:#11161F;z-index:99";
    const vals = ["11.11", "88.88", "\u22120.04", "+0.12", "0.00", "Unavailable"];
    host.innerHTML = "<tbody>" + vals.map(v => `<tr><td class="num" style="height:auto"><span>${v}</span></td></tr>`).join("") + "</tbody>"; document.body.appendChild(host);
    const spans = [...host.querySelectorAll("span")]; const wd = spans.map(s => +s.getBoundingClientRect().width.toFixed(2)); const rights = spans.map(s => +s.getBoundingClientRect().right.toFixed(1));
    const cells = [...host.querySelectorAll("td")]; const clipped = cells.some((c, i) => c.scrollWidth > c.clientWidth + 1 || spans[i].getBoundingClientRect().left < c.getBoundingClientRect().left);
    const cs = getComputedStyle(spans[0]);
    const probe = (fam, t) => { const s = document.createElement("span"); s.style.cssText = `font:400 14px ${fam};position:absolute;visibility:hidden;white-space:nowrap`; s.textContent = t; document.body.appendChild(s); const x = s.getBoundingClientRect().width; s.remove(); return x; };
    const r = {wd, rights, clipped, family: cs.fontFamily, size: cs.fontSize, weight: cs.fontWeight, fvn: cs.fontVariantNumeric,
      loaded: [...document.fonts].filter(f => f.status === "loaded").map(f => f.family.replace(/"/g, "") + " " + f.weight),
      plexVsSegoe: [probe('"IBM Plex Sans"', "Contract 0123456789"), probe('"Segoe UI"', "Contract 0123456789"), probe("Arial", "Contract 0123456789")],
      overflow: document.documentElement.scrollWidth - window.innerWidth, minFont: Math.min(...[...document.querySelectorAll("#page *, header.top *, nav *")].filter(e => e.offsetParent && [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())).map(e => parseFloat(getComputedStyle(e).fontSize)))};
    host.remove(); return r; });
  check(`${label}: the three IBM Plex Sans files are served from this machine (200) and loaded`, ["Regular", "Medium", "SemiBold"].every(n => fonts.some(f => f === `200 IBMPlexSans-${n}.woff2`)) && ["400", "500", "600"].every(wt => m.loaded.includes("IBM Plex Sans " + wt)), fonts.join(", ") + " | " + m.loaded.join(", "));
  check(`${label}: the rendered face is Plex, not the fallback (its width differs from Segoe UI and Arial)`, Math.abs(m.plexVsSegoe[0] - m.plexVsSegoe[1]) > 1 && Math.abs(m.plexVsSegoe[0] - m.plexVsSegoe[2]) > 1, m.plexVsSegoe.map(x => x.toFixed(1)).join(" / "));
  check(`${label}: figures are tabular: 11.11 and 88.88 are equally wide, as are \u22120.04 and +0.12`, Math.abs(m.wd[0] - m.wd[1]) < 0.1 && Math.abs(m.wd[2] - m.wd[3]) < 0.1 && /tabular-nums/.test(m.fvn) && /lining-nums/.test(m.fvn), JSON.stringify(m.wd) + " " + m.fvn);
  check(`${label}: the column is right-aligned: every value, the missing one included, ends at the same pixel`, new Set(m.rights).size === 1, JSON.stringify(m.rights));
  check(`${label}: no figure is clipped (the minus sign included), no page-wide sideways scroll, nothing under 12 px`, !m.clipped && m.overflow <= 0 && m.minFont >= 12, `overflow ${m.overflow}, smallest ${m.minFont}px`);
  check(`${label}: no script error`, errs.length === 0, errs.join(" | "));
  await page.screenshot({path: `${out}/zoom-${label.replace(/\W+/g, "")}.png`});
  await ctx.close();
}

// ---------- 2. states from a rewritten board: long name, negative and unavailable numbers, stale, fee unknown
{
  const {ctx, page, errs} = await open(1440, 900);
  await rewrite(page, d => { const ps = d.picks.sort((a, b) => b.ev - a.ev);
    ps[0].event.home = "Borussia Verein f\u00fcr Leibes\u00fcbungen M\u00f6nchengladbach Athletic Association Reserves"; ps[0].side = ps[0].event.home;
    ps[1].best_venue = null; ps[1].best_anywhere = null; ps[1].stake = 0; ps[1].reason_codes = ["no_price"]; if (ps[1].current) { ps[1].current.reasons = ["no_price"]; ps[1].current.eligibility = "watch_price"; ps[1].current.actionable = false; }
    const pm = (ps[2].all_venues || []).find(v => v.raw_price != null && v.fee_known === false) || (ps[2].all_venues || []).find(v => v.raw_price != null);
    if (pm) { ps[2].best_venue = pm; } ps[2].stake = 0; ps[2].reason_codes = ["quote_stale"]; ps[2].eligibility = "stale"; if (ps[2].current) { ps[2].current.reasons = ["quote_stale"]; ps[2].current.eligibility = "stale"; ps[2].current.actionable = false; ps[2].current.offer.status = "stale"; ps[2].current.offer.verified_age_min = 41; ps[2].current.offer.price_age_min = 41; }
    ps[3].ev = -0.0004; ps[3].edge = -0.0002; ps[4].ev = 0.0012; ps[5].ev = 0; ps[5].edge = 0;
    d.__keys = ps.slice(0, 6).map(p => p.selection_key); });
  await board(page, 1440);
  const rows = await page.locator("#page table.desk tbody tr").evaluateAll(trs => trs.map(t => t.innerText.replace(/\s+/g, " ")));
  const find = s => rows.find(r => r.includes(s)) || "";
  const long = find("M\u00f6nchengladbach");
  check("long event name: it wraps inside its cell and the page still does not scroll sideways", !!long && await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth) && await page.evaluate(() => { const c = document.querySelector("#page table.desk tbody th.contract"); return c.scrollWidth <= c.clientWidth + 1; }), long.slice(0, 160));
  const noPrice = rows.find(r => /No venue quotes it/.test(r)) || "";
  check("unavailable numbers say so: no price reads Unavailable for price, size, EV and stake, never 0 or N/A", /No venue quotes it Unavailable Unavailable \d+\.\d% Pinnacle Unavailable .*Unavailable No Price No quote/.test(noPrice) && !/N\/A|\$0 /.test(noPrice), noPrice);
  const stale = rows.find(r => /Stale/.test(r)) || "";
  check("stale quote: the state is a word, the stake reads Unavailable with its reason, and the limit comes from the policy", /Unavailable [^$]*stale/i.test(stale) && /Stale 41 min ago .* limit \d+ min/.test(stale) && /Stale Price/.test(stale), stale);
  check("a prediction-market quote names its unit (a share) and what it implies after fees", /\$0\.\d\d a share \d+\.\d% with fees/.test(stale), stale);
  check("negative, small positive and zero EV keep two decimals and a real minus sign", rows.some(r => /\u22120\.04% edge \u22120\.02 pp/.test(r)) && rows.some(r => /\+0\.12%/.test(r)) && rows.some(r => /\+0\.00%/.test(r)), rows.filter(r => /0\.04%|0\.12%|0\.00%/.test(r)).map(r => r.match(/[\u2212+]0\.\d\d%[^$]*/)?.[0]).join(" | "));
  await page.screenshot({path: `${out}/states-1440.png`});
  // the receipt of the stale, fee-unknown row
  const staleBtn = page.locator("#page table.desk tbody tr", {hasText: "Stale"}).first().locator(".rowbtn");
  await staleBtn.click(); await page.waitForSelector("#lens .rcpt"); await page.waitForTimeout(900);
  const rc = await txt(page, "#lens .rcpt");
  check("receipt, stale and fee unknown: it says the fee is unknown and not assumed zero, the status and why", /Fee unknown · not assumed to be zero/i.test(rc) && /Status Stale Price The offer is older than the freshness limit/i.test(rc) && /prediction market/.test(rc), rc.slice(0, 700));
  check("receipt: quote time carries its zone and its age, the reference names venue, method and that it is not a close", /Availability Verified [A-Z][a-z]{2} \d+, \d+:\d\d [AP]M \(\d+ min ago\) [A-Z]{2,5}/.test(rc) && /Reference Pinnacle no-vig \d+\.\d% power devig/.test(rc) && /not a closing price/.test(rc), "");
  await page.locator("#lens .rcpt").scrollIntoViewIfNeeded(); await page.screenshot({path: `${out}/receipt-stale-1440.png`});
  check("states page: no script error", errs.length === 0, errs.join(" | "));
  await ctx.close();
}

// ---------- 3. empty filtered list and its reset; keyboard and the disclosure's announced state
{
  const {ctx, page, errs} = await open(1440, 900);
  await board(page, 1440);
  await page.fill("#page input[type=search]", "zzzz-no-such-team"); await page.waitForTimeout(400);
  const empty = await txt(page, "#page table.desk td.empty");
  check("empty filtered list: it says no contracts match these filters, not no data", /No contracts match these filters/.test(empty) && /Reset filters/i.test(empty), empty);
  await page.screenshot({path: `${out}/empty-1440.png`});
  await page.locator("#page td.empty button").click(); await page.waitForSelector("#page .rowbtn");
  check("Reset filters brings every contract back and clears the search", await page.locator("#page table.desk tbody tr[data-key]").count() > 5 && (await page.inputValue("#page input[type=search]")) === "");
  // tab order from the search field to the first row
  await page.focus("#page input[type=search]");
  const stops = [];
  for (let i = 0; i < 14; i++) { await page.keyboard.press("Tab"); stops.push(await page.evaluate(() => { const e = document.activeElement; return (e.getAttribute("aria-label") || e.textContent || e.tagName).trim().replace(/\s+/g, " ").slice(0, 34) + (e.matches(":focus-visible") ? "" : " (no ring)"); })); if (stops[stops.length - 1].startsWith("Price details")) break; }
  check("tab order: filters, column sorts, then the first row's disclosure button, each with a visible focus ring", stops[stops.length - 1].startsWith("Price details") && !stops.some(s => /no ring/.test(s)), stops.join(" > "));
  const ring = await page.evaluate(() => { const s = getComputedStyle(document.activeElement); return s.outlineStyle + " " + s.outlineWidth + " " + s.outlineColor; });
  check("the focused disclosure button shows an outline", /solid [23]px/.test(ring), ring);
  const before = await page.evaluate(() => document.activeElement.getAttribute("aria-expanded"));
  await page.keyboard.press("Enter"); await page.waitForSelector("#lens .rcpt"); await page.waitForTimeout(700);
  const st = await page.evaluate(() => { const e = document.activeElement; return {cls: e.className, exp: e.getAttribute("aria-expanded"), ctl: e.getAttribute("aria-controls"), lens: !!document.getElementById(e.getAttribute("aria-controls") || "x"), heading: document.querySelector("#lens .rcpt h3")?.textContent}; });
  check("Enter on the button opens the detail; the button reports expanded, names the panel it controls and keeps focus", before === "false" && st.exp === "true" && st.ctl === "lens" && st.lens && st.cls === "rowbtn" && /Price Details/i.test(st.heading), JSON.stringify(st));
  await page.keyboard.press("ArrowDown"); const down = await page.evaluate(() => document.activeElement.className + "|" + [...document.querySelectorAll("#page tr[data-key]")].indexOf(document.activeElement.closest("tr")));
  check("ArrowDown moves to the next row's button", down === "rowbtn|1", down);
  await page.keyboard.press("ArrowUp"); await page.keyboard.press("Enter"); await page.waitForTimeout(600);
  const closed = await page.evaluate(() => ({lens: !!document.getElementById("lens"), exp: document.activeElement.getAttribute("aria-expanded"), cls: document.activeElement.className}));
  check("Enter again on the open row closes the detail, reports collapsed and keeps focus on the button", !closed.lens && closed.exp === "false" && closed.cls === "rowbtn", JSON.stringify(closed));
  // the row itself still works for the mouse and for the older keyboard path (focus on the row, Enter)
  await page.locator("#page tr[data-key]").first().focus(); await page.keyboard.press("Enter"); await page.waitForSelector("#lens .lbrief");
  check("the row still opens the detail with Enter and stays focused (the earlier behaviour)", await page.evaluate(() => document.activeElement.matches("tr[data-act='opp.open']")) && await page.locator(".lens-list tr[data-key][aria-selected='true']").count() === 1);
  await page.keyboard.press("Escape"); await page.waitForTimeout(400);
  check("Escape closes the detail", await page.locator("#lens").count() === 0);
  const sem = await page.evaluate(() => { const t = document.querySelector("#page table.desk"); return {caption: t.caption?.textContent.slice(0, 80), cols: [...t.tHead.rows[0].cells].map(c => c.scope + ":" + (c.getAttribute("aria-sort") ?? "-") + ":" + !!c.querySelector("button")), rowHeaders: [...t.tBodies[0].rows].every(r => r.cells[0].tagName === "TH" && r.cells[0].scope === "row")}; });
  check("semantics: a caption, column headers with scope, a row header per contract, aria-sort only on columns that sort", !!sem.caption && sem.rowHeaders && sem.cols.every(c => { const [scope, sort, btn] = c.split(":"); return scope === "col" && ((sort === "-") === (btn === "false")); }), JSON.stringify(sem));
  check("keyboard page: no script error", errs.length === 0, errs.join(" | "));
  await ctx.close();
}

// ---------- 4. contrast of the text in the table and the receipt (WCAG relative luminance, against the surface it sits on)
{
  const {ctx, page} = await open(1440, 900);
  await board(page, 1440); await page.locator("#page .rowbtn").first().click(); await page.waitForSelector("#lens .rcpt"); await page.waitForTimeout(600);
  const low = await page.evaluate(() => {
    const rgb = s => (s.match(/[\d.]+/g) || []).map(Number);
    const lum = ([r, g, b]) => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }; return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b); };
    const over = (top, bot) => { const a = top[3] ?? 1; return [0, 1, 2].map(i => top[i] * a + bot[i] * (1 - a)); };
    const bgOf = e => { let layers = []; for (let n = e; n; n = n.parentElement) { const c = rgb(getComputedStyle(n).backgroundColor); if (c.length && (c[3] ?? 1) > 0) { layers.push(c); if ((c[3] ?? 1) === 1) break; } } let base = [24, 32, 48];   /* the lightest panel surface (--bg2): the hardest case for light text */
      for (const l of layers.reverse()) base = over(l, base); return base; };
    const out = {};
    for (const e of document.querySelectorAll("#page table.desk *, #page table.desk caption, #lens .rcpt *, #page .toolbar *")) {
      if (!e.offsetParent || ![...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) continue;
      const fg = rgb(getComputedStyle(e).color), bg = bgOf(e); const L1 = lum(over(fg, bg)), L2 = lum(bg); const cr = (Math.max(L1, L2) + 0.05) / (Math.min(L1, L2) + 0.05);
      const k = getComputedStyle(e).color + " on " + bg.map(Math.round).join(","); if (!(k in out) || cr < out[k].cr) out[k] = {cr: +cr.toFixed(2), eg: e.textContent.trim().slice(0, 18)};
    }
    return Object.entries(out).map(([k, v]) => ({k, ...v})).sort((a, b) => a.cr - b.cr);
  });
  check("contrast: every text colour in the toolbar, the table and the receipt is at least 4.5:1 on its surface", low.length > 5 && low[0].cr >= 4.5, low.slice(0, 5).map(x => `${x.cr} ${x.k} (${x.eg})`).join(" ; "));
  await ctx.close();
}

// ---------- 5. external requests blocked: the demo still works and the text is in the bundled face
{
  const {ctx, page, errs} = await open(1440, 900);
  const blocked = []; await ctx.route(u => !u.href.startsWith(base) && !u.href.startsWith("data:") && !u.href.startsWith("blob:"), r => { blocked.push(r.request().url()); r.abort(); });
  await board(page, 1440); await page.locator("#page .rowbtn").first().click(); await page.waitForSelector("#lens .rcpt");
  const ok = await page.evaluate(() => document.fonts.check('14px "IBM Plex Sans"') && document.querySelectorAll("#page tr[data-key]").length > 5);
  await page.goto(base + "/overview"); await page.waitForTimeout(500);
  const img = await page.evaluate(() => { const i = document.querySelector(".shot img"); return i ? i.complete && i.naturalWidth > 0 : null; });
  check("with every request to another host blocked: the table and receipt render in Plex, the overview image loads, and nothing tried to leave", ok && img !== false && blocked.length === 0 && errs.length === 0, `blocked ${blocked.length} ${blocked.slice(0, 2)} img ${img} ${errs.join("|")}`);
  await ctx.close();
}

// ---------- 6. phone: contract, price and state stay; the receipt is one tap away; no sideways scroll
{
  const {ctx, page, errs} = await open(390, 844, 2, {hasTouch: true, isMobile: true});
  await board(page, 390);
  const card = await txt(page, "#page .opp-cards .game");
  check("phone card keeps the contract, the price and the state", /Moneyline|Spread|Total/.test(card) && /[+\u2212-]\d{3}|\$0\.\d\d/.test(card) && /(Research Only|Watch Price|Eligible|Stale|Expired)/.test(card) && /fresh|stale|expired/.test(card), card.slice(0, 160));
  check("phone card says it opens a dialog", (await page.locator("#page .opp-cards .game").first().getAttribute("aria-haspopup")) === "dialog");
  await page.locator("#page .opp-cards .game").first().tap(); await page.waitForSelector("#lens .rcpt"); await page.waitForTimeout(700);
  const o = await page.evaluate(() => ({over: document.documentElement.scrollWidth - window.innerWidth, rc: document.querySelector("#lens .rcpt").scrollWidth - document.querySelector("#lens .rcpt").clientWidth, min: Math.min(...[...document.querySelectorAll("#lens .rcpt *")].map(e => parseFloat(getComputedStyle(e).fontSize)))}));
  check("phone receipt: label over value, nothing wider than the screen, nothing under 12 px", o.over <= 0 && o.rc <= 0 && o.min >= 12, JSON.stringify(o));
  await page.locator("#lens .rcpt").scrollIntoViewIfNeeded(); await page.waitForTimeout(300); await page.screenshot({path: `${out}/receipt-390.png`});
  check("phone: no script error", errs.length === 0, errs.join(" | "));
  await ctx.close();
}
console.log(`\n${pass} passed, ${fail} failed`);
await browser.close();
