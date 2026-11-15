// 9. A safer starting size: a new desk is offered half size in the first-run dialog and can change it; a desk that already
// finished setup sees the numbers it always used. (The instance must not have KELLY_FRACTION or MAX_STAKE_PCT set in its
// environment, or every desk counts as having chosen its own size.)
export default async function ({BASE, open, call, check, sleep, ready}) {
  const {ctx, p} = await open();
  await p.goto(BASE + "/#/home"); await sleep(1500); await ready(p);
  const dialog = () => p.evaluate(() => { const f = document.querySelector("#modal-root form"); if (!f) return null; const k = f.elements.kelly_fraction, m = f.elements.max_stake_pct; const n = [...document.querySelectorAll("#modal-root .nunote")].map(x => x.textContent).find(t => /half size/.test(t)) || ""; return {kelly: k ? k.value : null, kellyText: k ? k.options[k.selectedIndex].text : null, options: k ? [...k.options].map(o => o.text) : [], max: m ? m.value : null, note: n}; });
  const sizingRows = () => p.evaluate(() => { const row = t => { const s = [...document.querySelectorAll("#page .srows > div > span")].find(x => x.textContent === t); return s ? s.parentElement.querySelector("b").textContent.trim() : ""; }; return {kelly: row("Kelly Fraction"), max: row("Max Bet"), how: (document.querySelector("#page details.sdet .small") || {}).textContent || ""}; });
  // ---- a new desk: nothing chosen yet
  await call(p, "POST", "/api/settings", {setup_done: false, kelly_fraction: null, max_stake_pct: null}); await p.reload(); await p.waitForSelector("#modal-root form", {timeout: 30000}); await sleep(600);
  const st = (await call(p, "GET", "/api/status")).json;
  check("a new desk prices at half the standard size: one-eighth Kelly, 1.5% max bet", st.kelly_fraction === 0.125 && st.max_stake_pct === 0.015 && st.sizing.kelly_source === "starter", JSON.stringify(st.sizing));
  const d1 = await dialog();
  check("the first-run dialog shows the two numbers as fields, set to One-Eighth Kelly and 1.5", d1 && d1.kelly === "0.125" && d1.kellyText === "One-Eighth Kelly" && d1.max === "1.5" && d1.options.join("|") === "One-Eighth Kelly|Quarter Kelly|Half Kelly", JSON.stringify(d1));
  check("and says so in plain words: you start at half size, and can raise it", /You start at half size/.test(d1.note) && /one-eighth Kelly/.test(d1.note) && /1\.5% of your bankroll/.test(d1.note) && /Raise it here/.test(d1.note), d1.note);
  await p.locator('#modal-root form button:not([type="button"])').click(); await sleep(1500);
  const saved = (await call(p, "GET", "/api/settings")).json;
  check("saving setup unchanged keeps the starter size, now as the user's own choice", saved.setup_done === true && saved.kelly_fraction === 0.125 && saved.max_stake_pct === 0.015, JSON.stringify({k: saved.kelly_fraction, m: saved.max_stake_pct}));
  await p.goto(BASE + "/?r=9a#/settings"); await p.waitForSelector("#page .srows"); await sleep(900);
  const s1 = await sizingRows();
  check("Settings shows them exactly: 0.125× and 1.5% Of Bankroll (not rounded to 0.13 or 2%)", s1.kelly === "0.125×" && /^1\.5% Of Bankroll/.test(s1.max) && /Change the Kelly fraction and the max bet with Edit/.test(s1.how) && !/\.env/.test(s1.how), JSON.stringify(s1));
  // ---- raising it later, from Settings > Edit
  await p.locator('#page [data-act="settings.open"]').nth(1).click(); await p.waitForSelector("#modal-root form"); await sleep(400);
  await p.locator('#modal-root select[name="kelly_fraction"]').selectOption("0.25"); await p.locator('#modal-root input[name="max_stake_pct"]').fill("3");
  await p.locator('#modal-root form button:not([type="button"])').click(); await sleep(1500);
  const raised = (await call(p, "GET", "/api/status")).json;
  await p.goto(BASE + "/?r=9b#/settings"); await p.waitForSelector("#page .srows"); await sleep(900);
  const s2 = await sizingRows();
  check("the size can be raised in Settings > Edit, with no file to open", raised.kelly_fraction === 0.25 && raised.max_stake_pct === 0.03 && raised.sizing.kelly_source === "yours" && s2.kelly === "0.25×" && /^3% Of Bankroll/.test(s2.max), JSON.stringify({raised: raised.sizing, s2}));
  // ---- a desk that finished setup before this version: no saved numbers, not new
  await call(p, "POST", "/api/settings", {setup_done: true, kelly_fraction: null, max_stake_pct: null}); await p.goto(BASE + "/?r=9c#/settings"); await p.waitForSelector("#page .srows"); await sleep(900);
  const old = (await call(p, "GET", "/api/status")).json;
  await p.locator('#page [data-act="settings.open"]').nth(1).click(); await p.waitForSelector("#modal-root form"); await sleep(400);
  const d3 = await dialog();
  check("an existing desk keeps the standard size it always had, and is not told it is starting small", old.kelly_fraction === 0.25 && old.max_stake_pct === 0.03 && old.sizing.kelly_source === "standard" && d3.kelly === "0.25" && d3.max === "3" && d3.note === "", JSON.stringify({sizing: old.sizing, d3}));
  await p.keyboard.press("Escape"); await sleep(300);
  await call(p, "POST", "/api/settings", {kelly_fraction: 0.125, max_stake_pct: 0.015});   // left as a new user would have it
  check("no script errors", p.errors.length === 0, p.errors.join(" | "));
  await ctx.close();
}
