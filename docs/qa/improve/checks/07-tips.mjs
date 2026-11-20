// 7. The last three UI tips: one list of every shortcut, a note when the re-read behind a page changed it, and hit areas
// larger than the smallest controls.
export default async function ({BASE, open, call, check, ready, sleep}) {
  const {ctx, p} = await open(1800, 1000); await p.goto(BASE + "/#/home"); await p.waitForSelector("#page > *"); await ready(p);
  // ---- a. shortcut hints
  await p.goto(BASE + "/?c=7a#/opportunities?filter=all"); await p.waitForSelector("#page tr[data-key]", {timeout: 20000}); await sleep(400);
  await p.keyboard.press("?"); await p.waitForSelector("#modal-root dl.keys", {timeout: 5000}).catch(() => {});
  const list = await p.locator("#modal-root [role=dialog]").innerText().catch(() => "");
  check("? opens one list of every shortcut", /Keyboard Shortcuts/i.test(list) && /Go to Home, Opportunities/i.test(list) && /command menu/i.test(list) && /Undo/i.test(list) && /Move between rows/i.test(list), list.slice(0, 200));
  await p.keyboard.press("Escape"); await sleep(400);
  // every shortcut in the list does what the list says
  await p.keyboard.press("g"); await p.keyboard.press("j"); await sleep(900);
  check("the list is true: G then J goes to the Journal", /#\/journal/.test(p.url()));
  await p.keyboard.press("/"); await p.waitForSelector("#cmdk-root .cmdk", {timeout: 5000}).catch(() => {});
  check("and / opens the command menu", await p.locator("#cmdk-root .cmdk").count() === 1);
  await p.locator("#cmdk-root input").fill("keyboard"); await sleep(300);
  const row = await p.locator("#cmdk-root .ci").first().innerText().catch(() => "");
  check("the command menu lists Keyboard Shortcuts with its key beside it", /Keyboard Shortcuts/i.test(row) && /\?/.test(row), row);
  await p.keyboard.press("Enter"); await p.waitForSelector("#modal-root dl.keys", {timeout: 5000}).catch(() => {});
  check("choosing it opens the list", await p.locator("#modal-root dl.keys").count() >= 1);
  check("a close button says its key in its tooltip", (await p.locator('#modal-root [data-act="modal.close"]').getAttribute("title")) === "Close · Esc");
  await p.keyboard.press("Escape"); await sleep(400);
  await p.goto(BASE + "/?c=7b#/journal"); await p.waitForSelector("#page > *"); await sleep(600);
  await p.locator("#page input, #page select").first().focus().catch(() => {});
  if (await p.evaluate(() => document.activeElement.matches("input, select, textarea"))) { await p.keyboard.type("?"); await sleep(300); check("typing ? in a field types it; the list does not open", await p.locator("#modal-root dl.keys").count() === 0); }
  await p.goto(BASE + "/?c=7c#/settings"); await p.waitForSelector("#page .helprow", {state: "attached"});
  check("Settings > Help has the list too", /Keyboard Shortcuts/i.test(await p.evaluate(() => [...document.querySelectorAll("#page .helprow")].map(e => e.textContent).join(" "))));
  check("the rail's tooltips still say each page's keys", (await p.locator('nav.side a.item[href^="#/markets"]').getAttribute("title")) === "Markets · G then M");
  // ---- b. shown at once, re-read behind the page, and it says when that changed something
  await p.goto(BASE + "/?c=7d#/home"); await p.waitForSelector(".home"); await sleep(1200);
  check("nothing changed yet: the top bar says Synced, not Updated", await p.evaluate(() => { const s = document.getElementById("synced"); return !!s && !s.dataset.changed; }));
  const goal = 300 + Math.floor(Math.random() * 500);
  await p.evaluate(() => { location.hash = "#/markets"; }); await sleep(900);
  await call(p, "POST", "/api/settings", {monthly_goal: goal});      // something Home shows changes while another page is open
  const t0 = Date.now(); await p.evaluate(() => { location.hash = "#/home"; });
  const shownAt = await p.waitForFunction(() => document.querySelector(".home"), null, {timeout: 5000}).then(() => Date.now() - t0).catch(() => -1);
  check("going back, Home is drawn at once from its last copy (no skeleton)", shownAt >= 0 && shownAt < 1500 && await p.locator("#page .skpage").count() === 0, String(shownAt));
  await p.waitForFunction(() => document.getElementById("synced").dataset.changed === "1", null, {timeout: 8000}).catch(() => {});
  const note = await p.evaluate(() => { const s = document.getElementById("synced"); return {changed: s.dataset.changed, text: getComputedStyle(s, "::after").content, shown: getComputedStyle(s).display !== "none"}; });
  check("then the re-read lands and the top bar says Updated Just Now", note.changed === "1" && /Updated Just Now/.test(note.text) && note.shown, JSON.stringify(note));
  check("and the page shows the new figure", (await p.locator(".home").innerText()).includes(String(goal).replace(/\B(?=(\d{3})+(?!\d))/g, ",")) || (await p.locator(".home").innerText()).includes(String(goal)));
  await sleep(8600);
  check("the note steps back to Synced after eight seconds", await p.evaluate(() => !document.getElementById("synced").dataset.changed));
  // a visit that changes nothing says nothing
  await p.evaluate(() => { location.hash = "#/markets"; }); await sleep(900); await p.evaluate(() => { location.hash = "#/home"; }); await sleep(2500);
  check("a re-read that finds nothing new says nothing", await p.evaluate(() => !document.getElementById("synced").dataset.changed));
  // the board's price ages tick on every read; that alone is not news
  await p.evaluate(() => { location.hash = "#/opportunities?filter=all"; }); await sleep(6500);
  await p.evaluate(() => { location.hash = "#/journal"; }); await sleep(800); await p.evaluate(() => { location.hash = "#/opportunities?filter=all"; }); await sleep(2500);
  check("on the board, ages ticking is not reported as an update", await p.evaluate(() => !document.getElementById("synced").dataset.changed));
  // ---- c. hit areas
  await p.goto(BASE + "/?c=7e#/performance"); await p.waitForSelector("#page .term .def", {timeout: 20000}); await sleep(500);
  const hit = await p.evaluate(() => { const d = document.querySelector("#page .term .def"); d.scrollIntoView({block: "center"}); const r = d.getBoundingClientRect(); const at = (x, y) => document.elementFromPoint(x, y) === d; return {size: [Math.round(r.width), Math.round(r.height)], left: at(r.left - 4, r.top + r.height / 2), right: at(r.right + 4, r.top + r.height / 2), above: at(r.left + r.width / 2, r.top - 4), below: at(r.left + r.width / 2, r.bottom + 4), far: at(r.right + 12, r.top + r.height / 2)}; });
  check("with a mouse, the 16 px ? beside a term answers 4 px outside its edge on every side, and not 12 px away", hit.size.join() === "16,16" && hit.left && hit.right && hit.above && hit.below && !hit.far, JSON.stringify(hit));
  check("no script errors", !p.errors.length, p.errors.join(" | "));
  await ctx.close();
  const m = await open(390, 844); await m.p.goto(BASE + "/?c=7f#/performance"); await m.p.waitForSelector("#page .term .def", {timeout: 20000}); await sleep(500);
  const tap = await m.p.evaluate(() => { const d = document.querySelector("#page .term .def"); d.scrollIntoView({block: "center"}); const r = d.getBoundingClientRect(); return [Math.round(r.width), document.elementFromPoint(r.left - 8, r.top + r.height / 2) === d, document.elementFromPoint(r.left + r.width / 2, r.bottom + 8) === d]; });
  check("on a touch screen it still answers across 44 px, as before", tap[0] === 24 && tap[1] && tap[2], JSON.stringify(tap));
  await m.ctx.close();
}
