// 10. Support in sight: Feedback and the beta Discord on Home, in every error state and in Settings, with an honest note.
export default async function ({BASE, open, call, check, sleep, ready}) {
  const {ctx, p} = await open();
  await p.goto(BASE + "/#/home"); await sleep(1500); await ready(p);
  const sup = (await call(p, "GET", "/api/status")).json.support;
  await p.goto(BASE + "/?r=10a#/home"); await p.waitForSelector("#page .hsupport"); await sleep(600);
  const home = await p.evaluate(() => { const b = document.querySelector("#page .hsupport"), a = b.querySelector("a[href]"); return {text: b.textContent, fb: !!b.querySelector('[data-act="nu.feedback"]'), href: a && a.getAttribute("href"), target: a && a.target, rel: a && a.rel, wide: Math.round(b.getBoundingClientRect().width) >= Math.round(document.querySelector("#page .home").getBoundingClientRect().width) - 2}; });
  check("Home has Send Feedback and the beta Discord link at its foot, across the page", home.fb && home.href === sup.discord && /^https:\/\/discord\.gg\//.test(home.href) && home.wide, JSON.stringify(home));
  check("the Discord link opens in a new tab and gives the other site no handle on this page", home.target === "_blank" && /noopener/.test(home.rel) && /noreferrer/.test(home.rel), JSON.stringify({t: home.target, r: home.rel}));
  check("next to them is one honest sentence about replies, with no time promised", home.text.includes(sup.note) && /Replies are not instant/.test(home.text) && !/within|24 hours|same day/i.test(home.text), home.text);
  // Feedback is no longer a dead end
  await p.locator('#page .hsupport [data-act="nu.feedback"]').click(); await p.waitForSelector("#modal-root [role=dialog]"); await sleep(400);
  const dlg = await p.evaluate(() => { const d = document.querySelector("#modal-root [role=dialog]"); return {text: d.textContent, copy: !!d.querySelector(".copybtn"), link: (d.querySelector('a[href^="https://discord"]') || {}).href || null}; });
  check("Feedback opens a dialog that copies the diagnostics and says where to post them (it used to say no contact address is configured)", /Copy Diagnostics/.test(dlg.text) && /#feedback on the beta Discord/.test(dlg.text) && dlg.copy && dlg.link === sup.discord && !/No contact address is configured/.test(dlg.text), dlg.text.slice(0, 260));
  check("it says what the diagnostics leave out and that nothing is sent automatically", /no credentials and none of your bankroll, stakes or profit/.test(dlg.text) && /Nothing is sent automatically/.test(dlg.text));
  await p.keyboard.press("Escape"); await sleep(400);
  // Settings
  await p.goto(BASE + "/#/settings"); await p.waitForSelector("#page .srows"); await sleep(700);
  const set = await p.evaluate(() => { const row = t => { const s = [...document.querySelectorAll("#page .srows > div > span")].find(x => x.textContent === t); return s ? s.parentElement : null; }; const d = row("Beta Discord"), f = row("Feedback"); return {discord: d ? d.textContent : "", href: d ? (d.querySelector("a") || {}).href : null, feedback: f ? f.textContent : ""}; });
  check("Settings has a Beta Discord row, and its Feedback row no longer says no address is configured", /Beta Discord/.test(set.discord) && set.href === sup.discord && /post them in the beta Discord/.test(set.feedback) && !/No contact address configured/.test(set.feedback), JSON.stringify(set));
  await p.locator('#page [data-act="st.feedback"]').click(); await p.waitForSelector("#modal-root [role=dialog]"); await sleep(300);
  check("Settings' own Send Feedback opens the same dialog", /#feedback on the beta Discord/.test(await p.evaluate(() => document.querySelector("#modal-root [role=dialog]").textContent)));
  await p.keyboard.press("Escape"); await sleep(300);
  // every error state
  await p.route(/\/api\/journal(\?|$)/, r => r.request().method() === "GET" ? r.fulfill({status: 500, json: {detail: "the journal could not be read"}}) : r.continue());
  await p.goto(BASE + "/?r=10b#/journal"); await p.waitForSelector("#page .errbox", {timeout: 15000}); await sleep(400);
  const err = await p.evaluate(() => { const b = document.querySelector("#page .errbox"); return {text: b.textContent, fb: !!b.querySelector('[data-act="nu.feedback"]'), href: (b.querySelector('a[href^="https://discord"]') || {}).href || null}; });
  check("an error state has Send Feedback, the Discord link and the same honest note", err.fb && err.href === sup.discord && err.text.includes(sup.note), JSON.stringify(err));
  await p.unroute(/\/api\/journal(\?|$)/);
  // the link switched off (DISCORD_URL=off): no link anywhere, Feedback still works
  await p.route("**/api/status", async r => { const res = await r.fetch(); const j = await res.json(); j.support = {...j.support, discord: null}; await r.fulfill({response: res, json: j}); });
  await p.goto(BASE + "/?r=10c#/home"); await p.waitForSelector("#page .hsupport"); await sleep(600);
  const off = await p.evaluate(() => { const b = document.querySelector("#page .hsupport"); return {links: b.querySelectorAll("a[href]").length, fb: !!b.querySelector('[data-act="nu.feedback"]')}; });
  check("with the link switched off there is no link, and Send Feedback is still there", off.links === 0 && off.fb, JSON.stringify(off));
  check("no script errors", p.errors.length === 0, p.errors.join(" | "));
  await ctx.close();
}
