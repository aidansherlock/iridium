// Browser checks for the props board (docs/CHANGES.md, Round 17, Phase 7): one demo game, desktop and phone.
//   node docs/qa/props/check.mjs <a FRESH private demo instance, e.g. http://127.0.0.1:8799>
// It runs a demo scan, so it writes: never point it at the owner's own instance. Nothing reaches the network.
// Every rendered prop price must carry its clocks and a freshness chip; every Yes/No row both sides or "not offered";
// every venue row a fee and a settlement chip; no hit rate without its count "(k/n)"; and no script error.
import {createRequire} from "node:module";
const [BASE] = process.argv.slice(2);
if (!BASE || /:(4173|8765)\b/.test(BASE)) { console.error("Give the address of a fresh private demo instance (not 4173 or 8765)."); process.exit(2); }
const require = createRequire((process.env.PLAYWRIGHT || "C:/Users/aidan/AppData/Local/npm-cache/_npx/9833c18b2d85bc59/node_modules") + "/");
const {chromium} = require("playwright-core");
const sleep = ms => new Promise(r => setTimeout(r, ms));
const R = []; const check = (name, ok, info = "") => { R.push(!!ok); console.log((ok ? "PASS " : "FAIL ") + name + (!ok && info ? "  :: " + String(info).slice(0, 400) : "")); };
const browser = await chromium.launch({channel: "msedge", headless: true});
async function open(w, h) {
  const ctx = await browser.newContext({viewport: {width: w, height: h}, ...(w < 600 ? {hasTouch: true, isMobile: true} : {})});
  await ctx.addInitScript(() => { try { if (!localStorage.getItem("qa.seeded")) { localStorage.setItem("iridium.prefs", JSON.stringify({intro: "off", motion: "reduced"})); localStorage.setItem("qa.seeded", "1"); } } catch (e) {} });
  const p = await ctx.newPage(); p.errors = [];
  p.on("pageerror", e => p.errors.push(e.message));
  p.on("console", m => { if (m.type() === "error" && !/favicon|404 \(Not Found\)/.test(m.text())) p.errors.push("console: " + m.text()); });
  return {ctx, p};
}
const call = (p, method, path, body) => p.evaluate(async ([m, u, b]) => { const t = document.querySelector('meta[name="iridium-token"]').content;
  const r = await fetch(u, {method: m, headers: {"X-Iridium-Token": t, "Content-Type": "application/json"}, body: b ? JSON.stringify(b) : undefined}); let j = null; try { j = await r.json(); } catch (e) {} return {status: r.status, json: j}; }, [method, path, body]);
for (let i = 0; i < 60; i++) { try { if ((await fetch(BASE + "/api/status")).ok) break; } catch (e) {} await sleep(500); }

let eventId = null, hockeyId = null;
async function sweep(label, w, h) {
  const {ctx, p} = await open(w, h);
  await p.goto(BASE + "/#/home"); await p.waitForSelector("#page > *", {timeout: 60000});
  if (!eventId) {
    await call(p, "POST", "/api/scan?sports=nfl,nhl,nba&mode=demo");
    await call(p, "POST", "/api/settings", {setup_done: true, bankroll: 1000, unit_size: 10, monthly_goal: 300});
    const got = (await call(p, "GET", "/api/events")).json; const evs = Array.isArray(got) ? got : (got?.events || []);
    eventId = (evs.find(e => e.event.sport === "nfl") || {}).event?.id; hockeyId = (evs.find(e => e.event.sport === "nhl") || {}).event?.id;
    check("the demo scan produced an NFL game and an NHL game", !!eventId && !!hockeyId);
  }
  for (const [id, sport] of [[eventId, "NFL"], [hockeyId, "NHL"]]) {
    await p.goto(BASE + "/?c=" + label + sport + "#/research/game/" + encodeURIComponent(id) + "?tab=lineups");
    await p.waitForSelector('#props-board-body[data-ready="1"]', {timeout: 30000});
    await sleep(2500);                                                  // let the page finish its own re-read and re-draw
    await p.evaluate(() => document.querySelectorAll("#props-board details").forEach(d => { d.open = true; })); await sleep(500);
    await p.locator('[role="tab"][aria-selected="true"]').first().click(); await sleep(1200);      // the page re-draws itself
    check(`${label} ${sport}: ` + "the board keeps its data and its open sections when the page re-draws itself", await p.evaluate(() => document.querySelectorAll("#props-board .pq").length > 20
      && document.querySelectorAll("#props-board details.pbsec").length > 0 && [...document.querySelectorAll("#props-board details.pbsec")].every(d => d.open)));
    await p.evaluate(() => document.querySelectorAll("#props-board details").forEach(d => { d.open = true; })); await sleep(300);
    const s = await p.evaluate(() => {
      const q = sel => [...document.querySelectorAll("#props-board " + sel)];
      const prices = q(".pq");
      const yn = q("tr[data-yn]"), venues = q('tr[data-yn][data-class="prediction"]');
      const hits = [...document.querySelectorAll("[data-hit]")].filter(e => e.dataset.hit !== "none");
      return {
        prices: prices.length,
        noAsOf: prices.filter(e => !e.hasAttribute("data-as-of") || !e.dataset.fetched || (!e.dataset.asOf && !/no book clock/.test(e.textContent))).length,
        noChip: prices.filter(e => !e.querySelector('.age[data-chip="freshness"]') || !e.querySelector('.age[data-chip="freshness"]').textContent.trim()).length,
        yn: yn.length,
        ynBad: yn.filter(r => { const y = r.querySelector('td[data-side="yes"]'), n = r.querySelector('td[data-side="no"]'); return !y || !n || !(n.querySelector(".pq") || /not offered/i.test(n.textContent)) || !(y.querySelector(".pq") || /not offered/i.test(y.textContent)); }).length,
        notOffered: q('[data-part="not-offered"]').map(e => e.textContent.trim()).slice(0, 2),
        venues: venues.length,
        venueBad: venues.filter(r => !r.querySelector("[data-fee]") || !r.querySelector(".rulechip")).length,
        rowsNoRule: yn.filter(r => !r.querySelector(".rulechip")).length,
        hits: hits.length, hitBad: hits.filter(e => !/^\d+% \(\d+\/\d+\)$/.test(e.textContent.trim())).map(e => e.textContent.trim()).slice(0, 3),
        barePct: q(".pbhit").filter(e => /\d+%(?! \(\d+\/\d+\))/.test(e.textContent)).length,
        model: q("[data-model]").map(e => e.textContent.replace(/\s+/g, " ").trim()).slice(0, 1), fair: q('[data-part="fair"]').length, oneSided: q('[data-part="fair-note"]').map(e => e.textContent.trim()).filter(t => /One-sided/.test(t)).length,
        demo: /DEMO/.test(document.querySelector("#props-board .dbanner")?.textContent || ""), grades: !!document.querySelector('#props-board [data-part="grades-empty"], #props-board tr[data-grade]'),
        overflow: document.scrollingElement.scrollWidth - window.innerWidth,
      };
    });
    const t = `${label} ${sport}: `;
    check(t + "the board draws prop prices", s.prices > 20, JSON.stringify(s));
    check(t + `every one of the ${s.prices} prices carries data-as-of, its fetch time and both clocks in words`, s.noAsOf === 0, s.noAsOf);
    check(t + "every price has a freshness chip", s.noChip === 0, s.noChip);
    check(t + `every one of the ${s.yn} Yes/No rows has two cells, each a price or the words "not offered"`, s.yn > 0 && s.ynBad === 0, s.ynBad);
    check(t + "a missing No side names the venue and the time", s.notOffered.length > 0 && /^No side not offered at \S.+\(as of .+\)$/.test(s.notOffered[0]), s.notOffered[0]);
    check(t + `every one of the ${s.venues} venue rows has a fee and a settlement chip`, s.venues > 0 && s.venueBad === 0 && s.rowsNoRule === 0, `${s.venueBad} / ${s.rowsNoRule}`);
    check(t + `no hit rate appears without its count (${s.hits} shown as "33% (4/12)")`, s.hits > 0 && s.hitBad.length === 0 && s.barePct === 0, s.hitBad.join(" | ") + " bare:" + s.barePct);
    check(t + "the model row shows the venue price, the fair probability with its source, the edge and when the price was updated", s.model.length === 1 && /Yes [+-]\d+ · fair \d+\.\d% \(.+vig removed\) · edge [+-]\d+\.\d pts after fee · price updated \d/.test(s.model[0]), s.model[0]);
    check(t + "a one-sided market says it has no fair price", s.oneSided > 0 && s.fair > 0);
    check(t + "the demo label is on the board, and graded results have their place", s.demo && s.grades);
    check(t + "nothing overflows the page sideways", s.overflow <= 1, s.overflow);
  }
  // the settlement chip opens the rule in plain language
  await p.locator('#props-board tr[data-yn][data-class="prediction"] .rulechip').first().click();
  await p.waitForSelector('#modal-root [data-part="rule"] li', {timeout: 10000});
  const rule = await p.evaluate(() => [...document.querySelectorAll('#modal-root [data-part="rule"] li')].map(e => e.textContent));
  check(label + ": the settlement chip opens the rule: source, stat version, did-not-play and overtime", rule.length >= 5 && /^Settled from|^Settlement source/.test(rule[0]) && rule.some(x => /does not play/.test(x)) && rule.some(x => /^Overtime/.test(x)), rule.join(" | "));
  await p.keyboard.press("Escape"); await sleep(300);
  // line history: three demo sweeps
  await p.evaluate(() => document.querySelectorAll("#props-board details").forEach(d => { d.open = true; })); await sleep(300);
  await p.locator('#props-board [data-kind="yn"] [data-act="prop.history"]').first().click();
  await p.waitForSelector("#props-board [data-history]", {timeout: 10000});
  const hist = await p.evaluate(() => [...document.querySelectorAll("#props-board [data-history]")].map(e => ({steps: e.querySelectorAll(".hstep").length, spark: !!e.querySelector("svg.spark polyline")})));
  check(label + ": line history shows the open, each change and the latest, per book, with a sparkline", hist.length >= 2 && hist.every(h => h.spark && h.steps >= 1) && hist.some(h => h.steps >= 2), JSON.stringify(hist));
  // a player page: every hit rate there carries its count too
  const opened = await p.locator("button.pl").first().click({timeout: 15000}).then(() => true).catch(() => false);
  if (opened) {
    await p.waitForSelector(".chipbtn .p", {timeout: 20000}); await sleep(800);
    const pl = await p.evaluate(() => { const els = [...document.querySelectorAll(".chipbtn .p, .tile .v, [data-hit]")].filter(e => /\d+%/.test(e.textContent));
      return {n: els.length, bad: els.filter(e => !/\d+% \(\d+\/\d+\)/.test(e.textContent)).map(e => e.textContent.trim()).slice(0, 3)}; });
    check(label + `: on the player page all ${pl.n} hit rates carry their count`, pl.n > 0 && pl.bad.length === 0, pl.bad.join(" | "));
    await p.locator('[role="tab"]:has-text("Supporting Stats")').first().click(); await sleep(600);
    const sup = await p.evaluate(() => { const els = [...document.querySelectorAll("td [data-hit], td .small")].filter(e => /\d+%/.test(e.textContent)); return {n: els.length, bad: els.filter(e => !/\d+% \(\d+\/\d+\)/.test(e.textContent)).length}; });
    check(label + `: and so do the ${sup.n} in its supporting-stats table`, sup.n > 0 && sup.bad === 0, JSON.stringify(sup));
  } else check(label + ": a player opens from the Lineups tab", false);
  await p.goto(BASE + "/?c=st" + label + "#/settings"); await p.waitForSelector("#prop-budget", {timeout: 20000}); await sleep(1200);
  check(label + ": Settings shows the prop credit budget next to the scan estimate", /Automatic Sweeps Off|Credits Today/.test(await p.locator("#prop-budget").innerText()));
  // Data Health: the prop feed's own section (Phase 8)
  await p.waitForSelector('[data-part="prop-health"]', {timeout: 20000});
  const hp = await p.evaluate(() => Object.fromEntries([...document.querySelectorAll('[data-part="prop-health"] [data-part]')].map(e => [e.dataset.part, e.textContent.replace(/\s+/g, " ").trim()])));
  check(label + ": Data Health shows the prop feed: staleness, books and markets, what came and went, dropped rows, unmatched players, credits",
    ["staleness", "presence", "feed-events", "dropped", "unmatched", "prop-credits-health"].every(k => hp[k]) && /NFL \(DEMO\): \d+ books, \d+ markets across \d+ game/.test(hp.presence) && /\d+ waiting for a link/.test(hp.unmatched), JSON.stringify(hp));
  check(label + ": no script errors", !p.errors.length, p.errors.join(" | "));
  await ctx.close();
}
for (const [label, w, h] of [["desktop", 1440, 900], ["phone", 390, 844]]) {
  try { await sweep(label, w, h); } catch (e) { check(label + ": the sweep ran to the end", false, String(e.message).replace(/\s+/g, " ").slice(0, 300)); }
}
await browser.close();
const bad = R.filter(x => !x).length;
console.log(`\n${R.length - bad} of ${R.length} checks passed`);
process.exit(bad ? 1 : 0);
