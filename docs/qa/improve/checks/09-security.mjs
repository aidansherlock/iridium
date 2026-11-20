// 9. Security pass, the part only a browser can show: a script in a name is drawn as text on every page. The server side of
// the checklist (ids, amounts, paths, the key, SQL, the release zip) is in iridium/tests/test_security_pass.py.
// A hostile name is put everywhere a name can come from: the user's own name, a bet's side, a saved view, the address bar,
// and (by rewriting the app's own answers in this test browser) a team name from the price feed.
export default async function ({BASE, open, call, check, ready, sleep}) {
  const BAD = "<img src=x onerror=window.__xss=1>";      // 35 characters: fits a display name
  const {ctx, p} = await open(); await p.goto(BASE + "/#/home"); await p.waitForSelector("#page > *"); await ready(p);
  const dialogs = []; p.on("dialog", d => { dialogs.push(d.message()); d.dismiss().catch(() => {}); });
  const before = (await call(p, "GET", "/api/status")).json.user.display_name || "";
  await call(p, "POST", "/api/settings", {display_name: BAD});
  const board = (await call(p, "GET", "/api/board")).json, pick = board.picks[0], team = pick.event.home;
  const made = await call(p, "POST", "/api/journal", {event_id: pick.event.id, sport: pick.event.sport, market: "h2h", side: BAD, odds_american: -110, stake: 1, venue: "draftkings", notes: BAD});
  check("a bet whose side and note are a script tag is accepted as plain text", made.status === 200, JSON.stringify(made.json).slice(0, 120));
  // the feed's team name becomes hostile in every answer the page reads
  await p.route("**/api/**", async route => {
    const r = route.request(); if (r.method() !== "GET" || /export\.csv/.test(r.url())) return route.continue();
    try { const res = await route.fetch(); const ct = res.headers()["content-type"] || ""; if (!ct.includes("json")) return route.fulfill({response: res}); return route.fulfill({response: res, body: (await res.text()).split(team).join(BAD)}); }
    catch (e) { return route.continue().catch(() => {}); }
  });
  await p.evaluate(b => { localStorage.setItem("iridium.opp", JSON.stringify({views: [{name: b, filter: "all"}]})); }, BAD);
  const seen = {};
  const look = async tag => { const r = await p.evaluate(b => ({xss: window.__xss, imgs: document.querySelectorAll('img[src="x"], img[onerror]').length, scripts: [...document.scripts].filter(s => !s.src && /__xss/.test(s.textContent)).length, text: document.body.innerText.includes(b)}), BAD); seen[tag] = r; return r; };
  for (const pg of ["home", "opportunities?filter=all", "markets", "research", "performance", "journal", "settings"]) {
    await p.goto(BASE + "/?c=9" + pg.replace(/\W/g, "") + "#/" + pg); await p.waitForSelector("#page > *"); await sleep(1800); await look(pg);
  }
  // deeper: a pick's detail panel, its pressure test, the game's research page, the command menu, the journal's edit dialog
  await p.goto(BASE + "/?c=9lens#/opportunities?filter=all&open=" + encodeURIComponent(pick.selection_key.split(team).join(BAD))); await sleep(2500); await look("detail panel");
  await p.locator('[data-act="opp.explain"]').first().click().catch(() => {}); await sleep(2000); await look("pressure test"); await p.keyboard.press("Escape"); await sleep(400);
  await p.goto(BASE + "/?c=9game#/research/game/" + encodeURIComponent(pick.event.id)); await sleep(2500); await look("game research");
  await p.keyboard.press("/"); await sleep(600); await p.locator("#cmdk-root input").fill("img").catch(() => {}); await sleep(500); await look("command menu"); await p.keyboard.press("Escape"); await sleep(400);
  await p.goto(BASE + "/?c=9j#/journal"); await p.waitForSelector("#page > *"); await sleep(1500);
  await p.locator("#page .jrow, #page tr[data-id], #page [data-act='journal.open'], #page [data-act='j.open']").first().click().catch(() => {}); await sleep(1200); await look("journal entry");
  // the address bar: ids and parameters that are scripts
  for (const h of ["#/research/game/" + encodeURIComponent(BAD), "#/opportunities?open=" + encodeURIComponent(BAD) + "&filter=" + encodeURIComponent(BAD), "#/journal?sport=" + encodeURIComponent(BAD), "#/" + encodeURIComponent(BAD), "#/home?league=" + encodeURIComponent("<script>window.__xss=1</script>")]) {
    await p.goto(BASE + "/?c=9h" + Math.random() + h); await sleep(1500); await look("address " + h.slice(0, 22));
  }
  const all = Object.entries(seen);
  check("no page ran the script: nothing set the flag, on " + all.length + " screens", all.every(([, r]) => r.xss === undefined), JSON.stringify(all.filter(([, r]) => r.xss !== undefined).map(([k]) => k)));
  check("no page turned the name into an element", all.every(([, r]) => r.imgs === 0 && r.scripts === 0), JSON.stringify(all.filter(([, r]) => r.imgs || r.scripts).map(([k]) => k)));
  check("no dialog was opened by injected script", dialogs.length === 0, dialogs.join(" | "));
  const shown = all.filter(([, r]) => r.text).map(([k]) => k);
  check("and the name is on screen as plain text (so it really was drawn, escaped)", shown.length >= 6, "shown on: " + shown.join(", "));
  check("including a team name from the feed, the user's own name, and a bet's side", ["opportunities?filter=all", "journal", "detail panel"].every(k => seen[k] && seen[k].text), JSON.stringify(Object.fromEntries(all.map(([k, r]) => [k, r.text]))));
  const csp = await p.evaluate(async () => (await fetch("/")).headers.get("content-security-policy") || "");
  check("the page's own policy refuses inline script, as a second line", /script-src 'self'/.test(csp) && !/script-src[^;]*unsafe-inline/.test(csp), csp.slice(0, 160));
  check("the API key is in nothing the page can read", await p.evaluate(async () => { const t = document.documentElement.outerHTML + JSON.stringify(await (await fetch("/api/status")).json()) + JSON.stringify(await (await fetch("/api/diagnostics")).json()); return !/ODDS_API_KEY=\w|"odds_api_key"\s*:\s*"\w/.test(t); }));
  const errs = p.errors.filter(e => !/__xss/.test(e));
  check("no script errors from drawing the hostile names", !errs.length, errs.join(" | "));
  await p.unroute("**/api/**");
  if (made.json.entry) await call(p, "DELETE", "/api/journal/" + made.json.entry.id);
  await call(p, "POST", "/api/settings", {display_name: before});
  await p.evaluate(() => localStorage.removeItem("iridium.opp"));
  await ctx.close();
}
