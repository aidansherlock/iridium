// 8. Every zero stake explained: a sentence with the row's own numbers for a beginner, the reason code kept in the details.
// The states a fresh demo scan does not have (an old price, an old reference, a started game) are made by changing the
// board's answer in the test browser; the sentences are then checked against the numbers in that same answer.
export default async function ({BASE, open, call, check, sleep, ready}) {
  const {ctx, p} = await open();
  await p.goto(BASE + "/#/home"); await sleep(1500); await ready(p);
  await call(p, "POST", "/api/settings", {beginner_mode: true, limited_books: []});
  const real = (await call(p, "GET", "/api/board")).json;
  const base = real.picks.filter(x => x.best_venue).slice(0, 6);
  const CASES = [
    ["quote_stale", x => { x.current.offer = {...x.current.offer, status: "stale", price_age_min: 47, verified_age_min: 12}; }, /^Price is 47 min old, too stale to bet$/],
    ["quote_expired", x => { x.current.offer = {...x.current.offer, status: "expired", price_age_min: 200, verified_age_min: 190}; }, /^Price is 3\.3 h old: it has expired$/],
    ["reference_stale", x => { x.current.reference = {...x.current.reference, status: "stale", age_min: 95}; }, /^True odds are 1\.6 h old, too stale to trust$/],
    ["nonpositive_net_ev", x => { x.min_price_american = 124; }, /^No edge at this price: needs \+124 or better$/],
    ["event_started", x => {}, /^The game has started$/],
    ["no_price_at_my_books", x => {}, /^None of your books offers this$/],
  ];
  await p.route(/\/api\/board(\?|$)/, async r => { try { const res = await r.fetch(); const j = await res.json(); CASES.forEach(([code, change], i) => { const x = j.picks.find(q => q.selection_key === base[i].selection_key); if (!x) return; x.current = {...x.current, reasons: [code], actionable: false, eligibility: code === "event_started" ? "expired" : "watch_price"}; change(x); }); await r.fulfill({response: res, json: j}); } catch (e) { console.log("route handler failed:", String(e.message).slice(0, 160)); await r.continue().catch(() => {}); } });
  await p.goto(BASE + "/?r=8a#/opportunities?filter=all"); await p.waitForSelector("#page tr[data-key]"); await sleep(1200);   // a new query string is a full load, so the board is read again with the filter in the address
  const cell = k => p.evaluate(key => { const tr = document.querySelector(`#page tr[data-key="${CSS.escape(key)}"]`); if (!tr) return null; const td = [...tr.querySelectorAll("td")].find(t => t.querySelector("b") && t.querySelector("b").textContent.trim() === "0"); return td ? td.querySelector(".sub").textContent.trim() : "(no zero-stake cell)"; }, k);
  const got = []; for (let i = 0; i < CASES.length; i++) got.push(await cell(base[i].selection_key));
  const bad = CASES.map(([code, , re], i) => re.test(got[i] || "") ? null : `${code}: "${got[i]}"`).filter(Boolean);
  check("with Definitions on, a zero stake reads as a sentence with the row's own numbers (a stale price's age, the price it needs)", bad.length === 0, bad.join(" | "));
  check("no sentence is the engine's shorthand or a raw code", got.every(g => g && !/_/.test(g) && !/^(price stale|price expired|reference stale|no value at this price|game started|not at your books)$/.test(g)), JSON.stringify(got));
  // the detail panel keeps the code, under the full sentence
  await p.evaluate(k => document.querySelector(`#page tr[data-key="${CSS.escape(k)}"]`).click(), base[0].selection_key); await p.waitForSelector("#lens .lactions"); await sleep(500);
  await p.evaluate(() => { const t = [...document.querySelectorAll('#lens [role="tab"]')].find(x => /Risk/.test(x.textContent)); if (t) t.click(); }); await sleep(700);
  const risk = await p.evaluate(() => { const r = document.querySelector("#lens .rcode"); return r ? {code: r.textContent, row: r.closest(".erow").textContent} : null; });
  check("the detail panel (Risk) shows the reason code under the sentence, for experienced users and bug reports", risk && risk.code === "code: quote_stale" && /older than the freshness limit/.test(risk.row), JSON.stringify(risk));
  // experienced users: Definitions off brings the short form back on the row; the code stays in the details
  await call(p, "POST", "/api/settings", {beginner_mode: false});
  await p.goto(BASE + "/?r=8b#/opportunities?filter=all"); await p.waitForSelector("#page tr[data-key]"); await sleep(1200);
  const short = await cell(base[0].selection_key);
  check("with Definitions off the row keeps the short form it always had", short === "price stale", short);
  await call(p, "POST", "/api/settings", {beginner_mode: true});
  // a phone card used to say "Stake 0" and nothing else
  const ph = await open(390, 844);
  await ph.p.route(/\/api\/board(\?|$)/, async r => { const res = await r.fetch(); const j = await res.json(); const x = j.picks.find(q => q.selection_key === base[0].selection_key); if (x) { x.current = {...x.current, reasons: ["quote_stale"], actionable: false, eligibility: "watch_price", offer: {...x.current.offer, status: "stale", price_age_min: 47, verified_age_min: 12}}; } await r.fulfill({response: res, json: j}); });
  await ph.p.goto(BASE + "/?r=8c#/opportunities?filter=all"); await ph.p.waitForSelector("#page .opp-cards [data-key]"); await sleep(1200);
  const card = await ph.p.evaluate(k => { const c = document.querySelector(`#page .opp-cards [data-key="${CSS.escape(k)}"]`); return c ? (c.querySelector(".cardwhy") || {}).textContent || "" : null; }, base[0].selection_key);
  check("phone: a card with no stake says why in the same sentence", card === "Price is 47 min old, too stale to bet", String(card));
  check("no script errors", p.errors.length === 0 && ph.p.errors.length === 0, [...p.errors, ...ph.p.errors].join(" | "));
  await ph.ctx.close(); await ctx.close();
}
