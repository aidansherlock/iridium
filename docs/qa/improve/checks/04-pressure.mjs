// 4. Pressure-test this bet: the detail panel's Explain lists the thesis, the strongest counterargument and what would
// change the call, in that order. The wording per case is tested in iridium/tests/test_features_pressure.py.
export default async function ({BASE, open, check, ready, sleep}) {
  const {ctx, p} = await open(); await p.goto(BASE + "/#/home"); await p.waitForSelector("#page > *"); await ready(p);
  await p.goto(BASE + "/?c=4#/opportunities?filter=all"); await p.waitForSelector("#page tr[data-key]", {timeout: 20000}); await sleep(500);
  await p.locator("#page tr[data-key] td.sel").first().click(); await p.waitForSelector("#lens .lactions");
  const btn = p.locator('#lens .lactions [data-act="opp.explain"]');
  check("the detail panel's button says what it does: Pressure-Test", /pressure-test/i.test(await btn.innerText()) && /counterargument/i.test(await btn.getAttribute("title")));
  await btn.click(); await p.waitForSelector("#modal-root .ptest", {timeout: 20000});
  const heads = (await p.locator(".ptest > li > b").allInnerTexts()).map(t => t.toLowerCase());
  check("three parts in order: thesis, strongest counterargument, what would change the call", heads.join("|") === "thesis|strongest counterargument|what would change the call", heads.join("|"));
  const parts = await p.locator(".ptest > li > span").allInnerTexts();
  check("each part has something to say", parts.every(t => t.trim().length > 20), JSON.stringify(parts.map(t => t.length)));
  check("the thesis and the counterargument cite inputs from the packet", /\[i\d+\]/.test(parts[0]) && (/\[i\d+\]/.test(parts[1]) || /no signal on the other side/i.test(parts[1])), parts[1]);
  check("what would change the call is a list", await p.locator(".ptest > li:nth-child(3) ul li").count() >= 1);
  const rest = await p.locator("#modal-root .explain").innerText();
  check("the rest of the evidence follows, without repeating the counterargument", rest.length > 40 && !/strongest counterargument/i.test(rest) && !/^thesis:/i.test(rest));
  const copied = await p.locator("#modal-root .copybtn").getAttribute("data-arg");
  check("Copy takes the whole thing, the three parts first", /^\{"text":"Thesis: /.test(copied) && /Strongest counterargument: /.test(copied) && /What would change the call: /.test(copied));
  check("the dialog says it was written on this machine", /deterministic writer/i.test(await p.locator("#modal-root [role=dialog]").innerText()));
  check("nothing in it tells the reader to bet", !/you should|bet this|guarantee|sure thing/i.test(await p.locator("#modal-root [role=dialog]").innerText()));
  check("no script errors", !p.errors.length, p.errors.join(" | "));
  await ctx.close();
  const m = await open(390, 844); await m.p.goto(BASE + "/?c=4m#/opportunities?filter=all"); await m.p.waitForSelector("#page .ocw > button", {timeout: 20000}); await sleep(600);
  await m.p.locator("#page .ocw > button").first().click({position: {x: 40, y: 20}}); await m.p.waitForSelector('[data-act="opp.explain"]', {timeout: 15000});
  await m.p.locator('[data-act="opp.explain"]').first().click(); await m.p.waitForSelector("#modal-root .ptest", {timeout: 20000});
  const fit = await m.p.evaluate(() => { const d = document.querySelector("#modal-root [role=dialog]"); return d.scrollWidth - d.clientWidth; });
  check("phone: the three parts fit the width", fit <= 1, String(fit));
  check("phone: no script errors", !m.p.errors.length, m.p.errors.join(" | "));
  await m.ctx.close();
}
