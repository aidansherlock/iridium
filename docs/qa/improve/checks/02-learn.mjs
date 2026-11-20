// 2. Learn mode: four lessons, each with three questions that are graded one by one and explained.
export default async function ({BASE, open, call, check, sleep}) {
  // ---- first run: the setup dialog mentions it, and Home offers it afterwards
  const {ctx, p} = await open(); await p.goto(BASE + "/#/home"); await p.waitForSelector("#page > *");
  await call(p, "POST", "/api/settings", {setup_done: false}); await call(p, "POST", "/api/scan?sports=nba,nhl&mode=demo");
  await p.evaluate(() => { const pr = JSON.parse(localStorage.getItem("iridium.prefs") || "{}"); delete pr.learn; delete pr.learnOffer; localStorage.setItem("iridium.prefs", JSON.stringify(pr)); });
  await p.goto(BASE + "/?c=2a#/home"); await p.waitForSelector("#modal-root form", {timeout: 30000});
  check("the first-run dialog says the lessons exist and where", /four two-minute lessons/i.test(await p.locator("[data-learn-note]").innerText().catch(() => "")));
  await p.locator('#modal-root form button:not([type="button"])').click(); await sleep(1500);
  await p.waitForSelector("[data-learn-offer]", {timeout: 15000}).catch(() => {});
  check("after setup, Home offers the lessons with Start and Not Now", await p.locator("[data-learn-offer] button").count() === 2);
  const box = await p.evaluate(() => { const o = document.querySelector("[data-learn-offer]"), h = document.querySelector(".home"); if (!o || !h) return null; const a = o.getBoundingClientRect(), b = h.getBoundingClientRect(); return [Math.round(a.width), Math.round(b.width)]; });
  check("the offer spans Home and takes no card's place", box && Math.abs(box[0] - box[1]) <= 2, JSON.stringify(box));
  // ---- the lesson list
  await p.locator('[data-learn-offer] [data-act="learn.open"]').click(); await p.waitForSelector(".learnlist");
  check("four lessons: no-vig, EV after fees, closing-line value, Kelly", (await p.locator(".learnrow b").allInnerTexts()).join("|") === "The No-Vig Price|EV After Fees|Closing-Line Value|Kelly Sizing");
  check("each starts as Not Started", (await p.locator(".learnrow .chip").allInnerTexts()).every(t => /not started/i.test(t)));
  // ---- lesson 1: answer one wrong, then the rest right
  await p.locator(".learnrow").first().click(); await p.waitForSelector(".quiz");
  check("a lesson is short: three paragraphs, three questions, three answers each", await p.locator(".lesson p").count() === 3 && await p.locator(".qa").count() === 3 && await p.locator(".opt").count() === 9);
  const wrong = p.locator(".qa").nth(0).locator(".opt").nth(0); await wrong.click(); await sleep(150);
  const q1 = await p.evaluate(() => { const g = document.querySelectorAll(".qa")[0]; return {wrong: g.querySelectorAll(".opt.wrong").length, right: g.querySelector(".opt.right")?.textContent, why: g.querySelector(".why").textContent, disabled: [...g.querySelectorAll(".opt")].every(b => b.disabled)}; });
  check("a wrong answer is marked, the right one is shown, and it says why", q1.wrong === 1 && q1.right === "50%" && /^Not quite\. /.test(q1.why) && /104\.8%/.test(q1.why), JSON.stringify(q1));
  check("an answer is graded once: the question locks", q1.disabled);
  await p.locator(".qa").nth(1).locator(".opt").nth(0).click(); await sleep(100);
  check("a right answer says Right and still explains", /^Right\. /.test(await p.locator(".qa").nth(1).locator(".why").innerText()));
  check("no score until every question is answered", (await p.locator("[data-lscore]").innerText()) === "");
  await p.locator(".qa").nth(2).locator(".opt").nth(2).click(); await sleep(200);
  check("then the score: 2 Of 3, with Try Again and the next lesson", /^2 Of 3/i.test(await p.locator("[data-lscore]").innerText()) && await p.locator('[data-lnext] [data-act="learn.lesson"]').count() === 2, await p.locator("[data-lscore]").innerText());
  // ---- every lesson's keyed answer is the one marked right (the quiz data agrees with itself)
  const KEY = {novig: [1, 0, 2], ev: [0, 2, 1], clv: [1, 0, 2], kelly: [2, 0, 1]};
  for (const [id, key] of Object.entries(KEY)) {
    await p.evaluate(i => document.querySelector(`[data-act="learn.open"]`).click()); await p.waitForSelector(".learnlist");
    await p.locator(".learnrow").nth(Object.keys(KEY).indexOf(id)).click(); await p.waitForSelector(".quiz");
    for (let q = 0; q < 3; q++) { await p.locator(".qa").nth(q).locator(".opt").nth(key[q]).click(); await sleep(60); }
    check(id + ": the three worked answers score 3 Of 3", /^3 Of 3/i.test(await p.locator("[data-lscore]").innerText()), await p.locator("[data-lscore]").innerText());
  }
  check("no lesson promises a win or a profit", !(await p.evaluate(async () => { const m = await import("/static/js/features/learn.js"); return /guarantee|sure thing|easy money|beat the books|always wins|can't lose/i.test(JSON.stringify(m.LESSONS.map(l => [l.body(), l.quiz]))); })));
  await p.keyboard.press("Escape"); await sleep(400);
  check("with all four done the Home offer is gone", await p.locator("[data-learn-offer]").count() === 0);
  // ---- Settings > Help, always
  await p.goto(BASE + "/?c=2b#/settings"); await p.waitForSelector("#page .helprow", {state: "attached"});
  check("Settings > Help has the lessons and shows they are done", /All Four Done/i.test(await p.locator("#page .helprow").first().textContent()));
  await p.evaluate(() => { document.querySelector("#page .helprow").closest("details").open = true; document.querySelector('#page .helprow [data-act="learn.open"]').click(); }); await p.waitForSelector(".learnlist");
  check("the list remembers the best score per lesson", (await p.locator(".learnrow .chip").allInnerTexts()).every(t => /3 Of 3/i.test(t)));
  await p.keyboard.press("Escape"); await sleep(500);      // closing a dialog takes its history entry back out; let that finish before leaving the page
  // ---- Not Now, and an existing desk
  await p.evaluate(() => { const pr = JSON.parse(localStorage.getItem("iridium.prefs") || "{}"); delete pr.learn; pr.learnOffer = "on"; localStorage.setItem("iridium.prefs", JSON.stringify(pr)); });
  await p.goto(BASE + "/?c=2c#/home"); await p.waitForSelector("[data-learn-offer]");
  await p.locator('[data-act="learn.later"]').click(); await sleep(300);
  check("Not Now removes the offer", await p.locator("[data-learn-offer]").count() === 0);
  await p.goto(BASE + "/?c=2d#/home"); await p.waitForSelector(".home"); await sleep(500);
  check("and it stays gone after a reload", await p.locator("[data-learn-offer]").count() === 0);
  await p.evaluate(() => { const pr = JSON.parse(localStorage.getItem("iridium.prefs") || "{}"); delete pr.learn; delete pr.learnOffer; localStorage.setItem("iridium.prefs", JSON.stringify(pr)); });
  await p.goto(BASE + "/?c=2e#/home"); await p.waitForSelector(".home"); await sleep(500);
  check("a desk that finished setup before this version is never shown the offer", await p.locator("[data-learn-offer]").count() === 0);
  check("no script errors", !p.errors.length, p.errors.join(" | "));
  await ctx.close();
  // ---- phone
  const m = await open(390, 844); await m.p.goto(BASE + "/?c=2f#/settings"); await m.p.waitForSelector("#page .helprow", {state: "attached"});
  await m.p.evaluate(() => { document.querySelector("#page .helprow").closest("details").open = true; document.querySelector('#page .helprow [data-act="learn.open"]').click(); });
  await m.p.waitForSelector(".learnlist"); await m.p.locator(".learnrow").nth(1).click(); await m.p.waitForSelector(".quiz");
  const fit = await m.p.evaluate(() => { const d = document.querySelector("#modal-root [role=dialog]"); return {over: d.scrollWidth - d.clientWidth, small: [...d.querySelectorAll(".opt")].filter(b => b.getBoundingClientRect().height < 44).length}; });
  check("phone: the lesson fits the width and every answer is at least 44 px tall", fit.over <= 1 && fit.small === 0, JSON.stringify(fit));
  check("phone: no script errors", !m.p.errors.length, m.p.errors.join(" | "));
  await m.ctx.close();
}
