// 3. What it costs: free in the beta said plainly, the credits arithmetic, and a warning before a scan that cannot be covered.
export default async function ({BASE, open, call, check, sleep, ready}) {
  const {ctx, p} = await open();
  let scans = 0;
  await p.route("**/api/scan?**", async r => { if (r.request().method() === "POST") scans++; await r.continue(); });
  await p.goto(BASE + "/#/home"); await sleep(1500); await ready(p);
  const c = (await call(p, "GET", "/api/cost")).json;
  // setup
  await call(p, "POST", "/api/settings", {setup_done: false}); await p.reload(); await p.waitForSelector("#modal-root form", {timeout: 30000}); await sleep(900);
  const setup = await p.evaluate(() => [...document.querySelectorAll("#modal-root .nunote")].map(x => x.textContent).find(t => /free in the beta/.test(t)) || "");
  check("setup says Iridium is free in the beta, with no subscription and no card on file", /free in the beta/.test(setup) && /No subscription/.test(setup) && /no card on file/.test(setup), setup);
  check("and what a scan costs against the free 500 a month", new RegExp(`about ${c.per_scan} credits`).test(setup) && /500 a month/.test(setup) && new RegExp(`about ${c.free_scans_per_month} scans?`).test(setup), setup);
  await call(p, "POST", "/api/settings", {setup_done: true}); await p.reload(); await sleep(1500);
  // Settings
  await p.goto(BASE + "/#/settings"); await p.waitForSelector("#page .costline"); await sleep(900);
  const rows = await p.evaluate(() => { const row = t => { const s = [...document.querySelectorAll("#page .srows > div > span")].find(x => x.textContent === t); return s ? s.parentElement.textContent : ""; }; return {price: row("Price"), plan: row("Free Odds Plan")}; });
  check("Settings > Data Connections: Price is Free In The Beta, no subscription, no card, never billed by Iridium", /Free In The Beta/.test(rows.price) && /No subscription/.test(rows.price) && /no card on file/.test(rows.price) && /never bills you/.test(rows.price), rows.price);
  check("and the free plan in scans: the cost of one, and how many 500 covers", new RegExp(`about ${c.per_scan} credits`).test(rows.plan) && new RegExp(`about ${c.free_scans_per_month} scans?`).test(rows.plan), rows.plan);
  // fewer leagues, a smaller number: the line follows the leagues chosen
  const before = rows.plan;
  await p.locator('#page .scanbox input[type=checkbox]:checked').first().click(); await sleep(1500);            // the page redraws on the change
  const after = await p.evaluate(() => { const s = [...document.querySelectorAll("#page .srows > div > span")].find(x => x.textContent === "Free Odds Plan"); return s ? s.parentElement.textContent : ""; });
  check("unticking a league changes the cost on the spot", after !== before && /credits/.test(after), JSON.stringify({before, after}));
  await p.locator('#page .scanbox input[type=checkbox]:not(:checked)').first().click(); await sleep(800);
  // a demo scan is never interrupted
  await p.goto(BASE + "/#/home"); await sleep(1200);
  // a live scan that cannot be covered: the page is told it is live and that 5 credits are left (nothing real is asked of the feed)
  await p.route("**/api/status", async r => { const res = await r.fetch(); const j = await res.json(); j.mode = "live"; j.live_possible = true; await r.fulfill({response: res, json: j}); });
  await p.route("**/api/cost?**", async r => { const res = await r.fetch(); const j = await res.json(); await r.fulfill({response: res, json: {...j, remaining: 5, used: 495, free_plan: true, short: true, under_reserve: false, warn: true}}); });
  await p.reload(); await sleep(1800);
  const n0 = scans;
  await p.locator("#scan-btn").click(); await p.waitForSelector("#modal-root [role=dialog]", {timeout: 8000}); await sleep(300);
  const dlg = await p.evaluate(() => document.querySelector("#modal-root [role=dialog]").textContent);
  check("a live scan that needs more credits than are left stops first and says so in numbers", /Not Enough Credits/.test(dlg) && new RegExp(`about ${c.per_scan} credits`).test(dlg) && /5 of the free 500 are left/.test(dlg) && scans === n0, dlg.slice(0, 220));
  check("it says nobody is charged: not by the feed's free plan, not by Iridium", /does not charge you, and neither does Iridium/.test(dlg), dlg);
  await p.locator('#modal-root [data-act="nu.costCancel"]').click(); await sleep(700);
  check("Do Not Scan closes it and no scan is sent", (await p.locator("#modal-root [role=dialog]").count()) === 0 && scans === n0 && (await p.evaluate(() => document.getElementById("scan-btn").textContent)) === "Scan", String(scans - n0));
  await p.locator("#scan-btn").click(); await p.waitForSelector("#modal-root [role=dialog]"); await p.keyboard.press("Escape"); await sleep(700);
  check("Escape is also a no: nothing is sent", scans === n0);
  check("no script errors", p.errors.length === 0, p.errors.join(" | "));
  await ctx.close();
}
