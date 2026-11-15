// 5. Your history is yours: the Journal says so, and with no key a bet can be recorded and the whole journal exported.
export default async function ({BASE, open, call, check, sleep, ready}) {
  const {ctx, p} = await open();
  await p.goto(BASE + "/#/home"); await sleep(1500); await ready(p);
  await call(p, "POST", "/api/settings", {beginner_mode: true});
  const st = (await call(p, "GET", "/api/status")).json;
  check("this instance has no API key (the check is about working without one)", st.live_possible === false, String(st.live_possible));
  const env = st.environment;
  const made = await call(p, "POST", "/api/journal", {sport: "nba", market: "h2h", side: "QA Keeps Its History", event_label: "QA Away @ QA Home", odds_american: -110, stake: 7, environment: env});
  check("with no key a bet is recorded", made.status === 200 && made.json.ok === true, JSON.stringify(made.json).slice(0, 120));
  await p.goto(BASE + "/#/journal"); await p.waitForSelector("#page .pagenote.yours"); await sleep(900);
  const note = await p.evaluate(() => document.querySelector("#page .pagenote.yours").textContent);
  check("the Journal says the history is yours, works with no key, and exports whole", /Your history is yours/.test(note) && /no key/.test(note) && /Export CSV gives you all of it/.test(note), note);
  const exp = await p.evaluate(async () => { const a = [...document.querySelectorAll("#page a")].find(x => /Export CSV/.test(x.textContent)); if (!a) return null; const r = await fetch(a.getAttribute("href")); const t = await r.text(); return {status: r.status, type: r.headers.get("content-type"), lines: t.trim().split("\n").length, has: t.includes("QA Keeps Its History")}; });
  const n = (await call(p, "GET", "/api/journal?environment=" + env)).json.entries.length;
  check("Export CSV downloads every entry on the page, with no key", exp && exp.status === 200 && /text\/csv/.test(exp.type) && exp.has && exp.lines === n + 1, JSON.stringify({exp, n}));
  await call(p, "DELETE", "/api/journal/" + made.json.entry.id);
  check("no script errors", p.errors.length === 0, p.errors.join(" | "));
  await ctx.close();
}
