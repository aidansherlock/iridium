// 1. Honest expectations: said once on first run, one click away on Performance and Journal, and easy to turn off.
export default async function ({BASE, open, call, check, sleep, ready}) {
  const {ctx, p} = await open();
  await p.goto(BASE + "/#/home"); await sleep(1500);
  await call(p, "POST", "/api/settings", {setup_done: false, beginner_mode: true}); await p.reload();   // a first run, whatever state the instance is in
  await p.waitForSelector("#modal-root [role=dialog]", {timeout: 30000}); await sleep(400);
  const first = await p.evaluate(() => { const b = document.querySelector("#modal-root #expect"); if (!b) return null; const f = document.querySelector("#modal-root form"); return {points: [...b.querySelectorAll("li b")].map(x => x.textContent), text: b.textContent, aboveForm: b.getBoundingClientRect().top < f.getBoundingClientRect().top}; });
  check("first run: the setup dialog opens with three plain points, above the form", first && first.points.length === 3 && first.aboveForm, JSON.stringify(first));
  check("they say a good bet still loses, a short record proves little, and beating the close is not profit", first && /still loses often/.test(first.text) && /few hundred bets/.test(first.text) && /closing line is not profit/i.test(first.text) && /never guaranteed/.test(first.text), first && first.text.slice(0, 200));
  check("nothing in it claims the picks win", first && !/\b(guaranteed win|will win|winning picks|beat the books)\b/i.test(first.text));
  await ready(p); await p.reload(); await sleep(1500);
  await p.evaluate(async () => { (await import("/static/js/pages/settings.js")).openSetup(); }); await sleep(400);
  check("once setup is saved, the dialog no longer repeats it", (await p.locator("#modal-root #expect").count()) === 0 && (await p.locator("#modal-root form").count()) === 1);
  await p.keyboard.press("Escape"); await sleep(300);
  for (const pg of ["performance", "journal"]) {
    await p.goto(BASE + "/#/" + pg); await sleep(1800);
    const link = p.locator('#page .pagenote [data-act="nu.expect"]');
    const there = await link.count();
    if (there) { await link.click(); await sleep(400); }
    const dlg = await p.evaluate(() => { const d = document.querySelector("#modal-root [role=dialog]"); return d ? {title: d.querySelector("h2").textContent, n: d.querySelectorAll(".expect li").length} : null; });
    check(`${pg}: "What To Expect" is on the page and opens the same three points`, there === 1 && dlg && dlg.title === "What To Expect" && dlg.n === 3, JSON.stringify({there, dlg}));
    await p.keyboard.press("Escape"); await sleep(300);
  }
  // easy to turn off: the Definitions switch
  await call(p, "POST", "/api/settings", {beginner_mode: false}); await p.reload(); await sleep(1800);
  check("with Definitions off the link is gone", (await p.locator("#page .pagenote").count()) === 0);
  await call(p, "POST", "/api/settings", {beginner_mode: true});
  check("no script errors", p.errors.length === 0, p.errors.join(" | "));
  await ctx.close();
}
