// 3. Why testers stop: asked once on launch after a week without a scan, two taps, kept locally, in the feedback diagnostics.
// When to ask is the server's decision and is tested in iridium/tests/test_features_away.py. Here the answer to "ask?" is
// set in the test browser (a desk cannot be made a week old through the API); everything the dialog does is real.
export default async function ({BASE, open, call, check, ready, sleep}) {
  const {ctx, p} = await open(); await p.goto(BASE + "/#/home"); await p.waitForSelector("#page > *"); await ready(p);
  const REASONS = [{key: "setup", label: "Too hard to set up"}, {key: "feature", label: "Missing a feature"}, {key: "value", label: "Didn't find value"}, {key: "other", label: "Other"}];
  let ask = false; const posts = [];
  await p.route("**/api/away", async route => { const r = route.request(); if (r.method() === "GET") return route.fulfill({json: {ask, days: 9, reasons: REASONS}}); posts.push(JSON.parse(r.postData() || "{}")); return route.continue(); });
  await p.goto(BASE + "/?c=3a#/home"); await p.waitForSelector(".home"); await sleep(1200);
  check("a desk that scanned this week is not asked anything", await p.locator("#modal-root [role=dialog]").count() === 0);
  ask = true;
  await p.goto(BASE + "/?c=3b#/home"); await p.waitForSelector("#modal-root .awayopts", {timeout: 15000});
  const txt = await p.locator("#modal-root [role=dialog]").innerText();
  check("after a week away the next launch asks, saying how long it has been", /It Has Been 9 Days/i.test(txt), txt.slice(0, 80));
  check("four reasons, one tap each", (await p.locator(".awayopts button").allInnerTexts()).join("|").toLowerCase() === "too hard to set up|missing a feature|didn't find value|other");
  check("it says where the answer goes and that it will not ask again for a month", /kept on this computer/i.test(txt) && /nothing is sent by itself/i.test(txt) && /not be asked again for a month/i.test(txt));
  await sleep(300);
  check("showing it is recorded at once, so closing it without answering still counts", posts.some(b => b.shown === true), JSON.stringify(posts));
  await p.locator(".awayopts button").nth(1).click(); await sleep(700);
  check("one tap on a reason saves it and closes the dialog", posts.some(b => b.reason === "feature") && await p.locator("#modal-root [role=dialog]").count() === 0, JSON.stringify(posts));
  // Other: one text line
  await p.goto(BASE + "/?c=3c#/home"); await p.waitForSelector("#modal-root .awayopts");
  check("the text line is hidden until Other is tapped", await p.locator(".awayother").isHidden());
  await p.locator(".awayopts button").nth(3).click(); await sleep(200);
  check("Other opens one text line with the cursor in it", await p.locator(".awayother").isVisible() && await p.evaluate(() => document.activeElement.id === "away-text"));
  await p.locator("#away-text").fill("could not find my sportsbook in the list"); await p.keyboard.press("Enter"); await sleep(700);
  check("Enter sends it", posts.some(b => b.reason === "other" && /sportsbook/.test(b.text)) && await p.locator("#modal-root [role=dialog]").count() === 0);
  const diag = await call(p, "GET", "/api/diagnostics");
  const got = (diag.json.away_answers || []).map(a => a.reason + ":" + a.text);
  check("both answers are in the diagnostics a tester copies into feedback", got.includes("feature:") && got.some(g => g.startsWith("other:could not find")), JSON.stringify(got));
  // a first-run desk is never asked
  await call(p, "POST", "/api/settings", {setup_done: false});
  await p.goto(BASE + "/?c=3d#/home"); await p.waitForSelector("#modal-root form", {timeout: 30000}); await sleep(800);
  check("a desk still in first-run setup gets the setup dialog, not this question", await p.locator("#modal-root .awayopts").count() === 0);
  await call(p, "POST", "/api/settings", {setup_done: true});
  check("no script errors", !p.errors.length, p.errors.join(" | "));
  await ctx.close();
  const m = await open(390, 844); let once = true;
  await m.p.route("**/api/away", route => route.request().method() === "GET" ? route.fulfill({json: {ask: once, days: 12, reasons: REASONS}}) : route.fulfill({json: {ok: true}}));
  await m.p.goto(BASE + "/?c=3e#/home"); await m.p.waitForSelector("#modal-root .awayopts", {timeout: 15000});
  const fit = await m.p.evaluate(() => { const d = document.querySelector("#modal-root [role=dialog]"); return {over: d.scrollWidth - d.clientWidth, small: [...d.querySelectorAll(".awayopts button")].filter(b => b.getBoundingClientRect().height < 44).length}; });
  check("phone: the question fits and each reason is at least 44 px tall", fit.over <= 1 && fit.small === 0, JSON.stringify(fit));
  await m.ctx.close();
}
