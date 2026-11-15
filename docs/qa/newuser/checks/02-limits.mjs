// 2. Sportsbook limits: the warning in setup and in the detail panel, and marking a book as limited in Settings.
export default async function ({BASE, open, call, check, sleep, ready}) {
  const {ctx, p} = await open();
  await p.goto(BASE + "/#/home"); await sleep(1500); await ready(p);
  await call(p, "POST", "/api/settings", {limited_books: [], beginner_mode: true});          // a known start, whatever ran before
  // the first-run dialog carries the warning (setup is reopened as a first run for this check, then put back)
  await call(p, "POST", "/api/settings", {setup_done: false}); await p.reload(); await p.waitForSelector("#modal-root form", {timeout: 20000}); await sleep(300);
  const note = await p.evaluate(() => [...document.querySelectorAll("#modal-root .nunote")].map(x => x.textContent).find(t => /limit accounts/.test(t)) || "");
  check("setup: a short note says books limit winning accounts, and where to mark one", /limit accounts that win/.test(note) && /within days/.test(note) && /mark it in Settings/i.test(note), note);
  await call(p, "POST", "/api/settings", {setup_done: true}); await p.reload(); await sleep(1500);
  // which book prices the top of the board
  const board = (await call(p, "GET", "/api/board")).json;
  const top = board.picks.find(x => x.best_venue && x.best_venue.raw_price == null && x.current.actionable !== false) || board.picks.find(x => x.best_venue);
  const book = top.best_venue.venue, key = top.selection_key;
  // Settings > Profile
  await p.goto(BASE + "/#/settings"); await p.waitForSelector('#page [data-act="nu.limited"]'); await sleep(400);
  const row0 = await p.evaluate(() => document.querySelector('#page [data-act="nu.limited"]').closest("div").textContent);
  check("Settings > Profile has a Limited Books row, empty to start", /Limited Books/.test(row0) && /None/.test(row0) && /Mark A Book/.test(row0), row0);
  await p.locator('#page [data-act="nu.limited"]').click(); await p.waitForSelector("#modal-root .bookpick"); await sleep(300);
  await p.locator(`#modal-root input[data-arg='${JSON.stringify(book)}']`).check();
  await p.locator('#modal-root [data-act="nu.limitedSave"]').click(); await sleep(1500);
  const row1 = await p.evaluate(() => document.querySelector('#page [data-act="nu.limited"]').closest("div").textContent);
  const saved = (await call(p, "GET", "/api/settings")).json.limited_books;
  check("ticking a book and saving stores it and shows it on the row", saved.length === 1 && saved[0] === book.toLowerCase() && /Change/.test(row1) && !/None/.test(row1), JSON.stringify({saved, row1}));
  // the board, at once, with no new scan
  await p.goto(BASE + "/#/opportunities?filter=all"); await p.waitForSelector("#page tr[data-key]"); await sleep(800);
  const rows = await p.evaluate(b => { const pk = k => document.querySelector(`#page tr[data-key="${CSS.escape(k)}"]`); return {html: pk(b) ? pk(b).textContent : null}; }, key);
  const now = (await call(p, "GET", "/api/board")).json.picks.filter(x => x.best_venue && x.best_venue.venue === book);
  check("its rows lose their stake at once, with no new scan: not actionable, and the row says none of your books offers it", now.length > 0 && now.every(x => x.current.actionable === false && x.current.reasons.includes("no_price_at_my_books")) && rows.html && /not at your books|None of your books offers this/.test(rows.html), JSON.stringify({n: now.length, row: (rows.html || "").slice(0, 160)}));
  // the detail panel's note (a sportsbook price, Definitions on)
  const sb = (await call(p, "GET", "/api/board")).json.picks.find(x => x.best_venue && x.best_venue.raw_price == null);
  await p.locator(`#page tr[data-key="${sb.selection_key.replace(/"/g, '\\"')}"]`).click(); await p.waitForSelector("#lens .lactions"); await sleep(500);
  const ln = await p.evaluate(() => (document.querySelector("#lens .lnote") || {}).textContent || "");
  check("the detail panel says books limit winners and offers to mark this one", /limit accounts that win/.test(ln) && /Mark It/.test(ln), ln);
  await call(p, "POST", "/api/settings", {beginner_mode: false});
  await p.goto(BASE + "/#/home"); await sleep(600); await p.reload(); await sleep(1500);     // as after flipping the switch in Settings and coming back
  await p.goto(BASE + "/#/opportunities?filter=all"); await p.waitForSelector("#page tr[data-key]"); await sleep(800);
  if (!(await p.locator("#lens .lactions").count())) await p.evaluate(k => document.querySelector(`#page tr[data-key="${CSS.escape(k)}"]`).click(), sb.selection_key);
  await p.waitForSelector("#lens .lactions"); await sleep(400);
  check("with Definitions off the note is gone (the setting stays in Settings)", (await p.locator("#lens .lnote").count()) === 0);
  await call(p, "POST", "/api/settings", {beginner_mode: true});
  // untick: the book comes back
  await call(p, "POST", "/api/settings", {limited_books: []});
  const back = (await call(p, "GET", "/api/board")).json.picks.filter(x => x.best_venue && x.best_venue.venue === book);
  check("unticking brings the book back", back.length > 0 && back.every(x => !x.current.reasons.includes("no_price_at_my_books") || x.reason_codes.includes("no_price_at_my_books")));
  check("no script errors", p.errors.length === 0, p.errors.join(" | "));
  await ctx.close();
}
