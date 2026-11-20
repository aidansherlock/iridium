// 5. Depth view for Kalshi and Polymarket, in the detail panel under the venue ladder. The arithmetic is tested in
// iridium/tests/test_features_depth.py. The demo feed only displays prediction-market prices (no order book is read), so
// here the real answer is checked first (it says there is no depth and why), then a book is put in the test browser.
export default async function ({BASE, open, call, check, ready, sleep}) {
  const {ctx, p} = await open(); await p.goto(BASE + "/#/home"); await p.waitForSelector("#page > *"); await ready(p);
  const board = (await call(p, "GET", "/api/board")).json;
  const pm = board.picks.find(x => (x.all_venues || []).some(v => v.raw_price != null)), sb = board.picks.find(x => !(x.all_venues || []).some(v => v.raw_price != null));
  check("the demo board has a selection a prediction market prices", !!pm);
  const openPick = async key => { await p.goto(BASE + "/?c=5" + Math.random() + "#/opportunities?filter=all&open=" + encodeURIComponent(key)); await p.waitForSelector("#lens .lactions", {timeout: 20000}); await sleep(900); };
  await openPick(pm.selection_key);
  await p.waitForSelector("#lens [data-depth] .depthv", {timeout: 15000});
  const real = await p.locator("#lens [data-depth]").innerText();
  check("with no order book read it says so, and shows no invented sizes", /displayed price/i.test(real) && /order book is read on a live scan/i.test(real) && await p.locator("#lens .tbl.depth").count() === 0, real.slice(0, 160));
  const order = await p.evaluate(() => { const hs = [...document.querySelectorAll("#lens h3")].map(h => h.textContent.trim()); return [hs.indexOf("Every Venue, Same Contract"), hs.indexOf("Depth At The Ask")]; });
  check("it sits right under the venue ladder", order[0] >= 0 && order[1] === order[0] + 1, JSON.stringify(order));
  if (sb) { await openPick(sb.selection_key); check("a selection only sportsbooks price has no depth section", await p.locator("#lens [data-depth]").count() === 0); }
  // ---- a read book (the shape /api/depth returns; figures are depth.ladder's own output for a fair price of 55% and Kalshi's fees)
  const L = (price, size, cum, ev, evf, debit) => ({price, size, cum_size: cum, ev, ev_fill: evf, cost: null, debit_fill: debit});
  const book = {selection_key: pm.selection_key, fair_prob: 0.55, note: "Sizes and prices are the asks as read at the scan.", venues: [
    {venue: "kalshi", name: "Kalshi", verification: "book_read", captured_ts: new Date().toISOString(), quote_status: "fresh", fee_known: true, turn: 2, total_levels: 5, total_size: 1500, positive_size: 300, positive_debit: 159.25, more_below: false,
      levels: [L(0.50, 100, 100, 0.062802, 0.062802, 51.75), L(0.52, 200, 300, 0.023256, 0.036107, 159.25), L(0.54, 300, 600, -0.013276, 0.010782, 326.48), L(0.56, 400, 1000, -0.047207, -0.013258, 557.39), L(0.60, 500, 1500, -0.108301, -0.047212, 865.88)]},
    {venue: "polymarket", name: "Polymarket", verification: "book_read", captured_ts: new Date().toISOString(), quote_status: "fresh", fee_known: false, turn: null, total_levels: 2, total_size: 900,
      levels: [L(0.51, 400, 400, null, null, null), L(0.53, 500, 900, null, null, null)]}]};
  await p.route("**/api/depth?*", route => route.fulfill({json: book}));
  await openPick(pm.selection_key); await p.waitForSelector("#lens .tbl.depth", {timeout: 15000});
  const t = await p.evaluate(() => [...document.querySelectorAll("#lens .depthv")].map(v => ({head: v.querySelector(".depth-h").innerText, rows: [...v.querySelectorAll("tbody tr")].map(r => r.classList.contains("dturn") ? "TURN" : [...r.cells].map(c => c.innerText.replace(/\s+/g, " ").trim()).join(" | ")), sum: v.querySelector(".depth-sum").innerText})));
  check("each level shows its ask, its size and the running total", t[0].rows[0].startsWith("$0.50 | 100 | 100 |") && t[0].rows[1].startsWith("$0.52 | 200 | 300 |"), t[0].rows.slice(0, 2).join(" // "));
  check("and two EV figures after fees: at that price, and for the whole order down to it", /\+6\.28% \| \+6\.28% \$51\.75 all-in/.test(t[0].rows[0]) && /-1\.33% \| \+1\.08%/.test(t[0].rows[3]), t[0].rows[3]);
  check("the level where net EV turns negative is marked, between the last good level and the first bad one", t[0].rows[2] === "TURN" && t[0].rows.filter(r => r === "TURN").length === 1, t[0].rows.join(" // "));
  check("the marker says it in words, so it does not rest on colour", /net ev after fees turns negative from here/i.test(await p.locator("#lens .dturn").first().innerText()));
  check("the summary gives the positive size and its all-in cost", /first 300 contracts, about \$159\.25 all-in/i.test(t[0].sum), t[0].sum);
  check("a book with an unknown fee shows sizes but no EV, and never assumes zero", t[1].rows.every(r => /fee unknown \| fee unknown/i.test(r)) && /never assumes a fee is zero/i.test(t[1].sum) && !t[1].rows.includes("TURN"), t[1].rows.join(" // "));
  check("it says the book was read, and when", /book read/i.test(t[0].head));
  check("no script errors", !p.errors.length, p.errors.join(" | "));
  await ctx.close();
  const m = await open(390, 844); await m.p.route("**/api/depth?*", route => route.fulfill({json: book}));
  await m.p.goto(BASE + "/?c=5m#/opportunities?filter=all&open=" + encodeURIComponent(pm.selection_key)); await m.p.waitForSelector(".tbl.depth", {timeout: 20000}); await sleep(500);
  const fit = await m.p.evaluate(() => { const d = document.querySelector("#drawer-root [role=dialog]") || document.getElementById("lens"); const w = document.querySelector(".tbl.depth").closest(".tblwrap"); return {panel: d.scrollWidth - d.clientWidth, wrap: getComputedStyle(w).overflowX}; });
  check("phone: the table scrolls inside its own box, the panel does not scroll sideways", fit.panel <= 1, JSON.stringify(fit));
  check("phone: no script errors", !m.p.errors.length, m.p.errors.join(" | "));
  await m.ctx.close();
}
