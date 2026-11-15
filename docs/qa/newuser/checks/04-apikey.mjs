// 4. Paste your Odds API key: the field in setup and in Settings. The app's own POST /api/key is answered here, in the test
// browser, so no key (real or made up) ever reaches the server, the .env file or The Odds API from this check. What the
// server does with a key is covered by iridium/tests/test_newuser_apikey.py.
const KEY = "0123456789abcdef0123456789abcdef";
export default async function ({BASE, open, call, check, sleep, ready}) {
  const {ctx, p} = await open();
  let posts = [], live = false, answer = "ok", elsewhere = [];
  await p.route("**/api/key", async r => { posts.push(r.request().postDataJSON()); if (answer === "ok") { live = true; await r.fulfill({status: 200, json: {ok: true, live_possible: true, mode: "live", credits_remaining: 487, saved_to: ".env"}}); } else await r.fulfill({status: 400, json: {detail: "The Odds API does not recognise that key. Copy it again from the email they sent you; it is 32 letters and digits."}}); });
  await p.route("**/api/status", async r => { const res = await r.fetch(); const j = await res.json(); if (live) { j.live_possible = true; j.mode = "live"; } await r.fulfill({response: res, json: j}); });
  p.on("request", rq => { if (rq.url().includes(KEY)) elsewhere.push(rq.url()); });
  await p.goto(BASE + "/#/home"); await sleep(1500); await ready(p);
  // ---- first run
  await call(p, "POST", "/api/settings", {setup_done: false}); await p.reload(); await p.waitForSelector("#modal-root form", {timeout: 30000}); await sleep(500);
  const f = await p.evaluate(() => { const i = document.querySelector('#modal-root input[data-nukey="setup"]'); if (!i) return null; return {type: i.type, name: i.name, auto: i.autocomplete, note: i.closest(".nunote").textContent, inForm: !!i.closest("form")}; });
  check("setup has an optional \"Paste your Odds API key\" field: a password field with no form name", f && f.type === "password" && f.name === "" && f.auto === "off" && /Optional/.test(f.note), JSON.stringify(f));
  check("it says where the key goes: the .env file on this computer, and only The Odds API", f && /Saved only in the \.env file on this computer/.test(f.note) && /Sent only to The Odds API/.test(f.note), f && f.note);
  await p.locator('#modal-root input[data-nukey="setup"]').fill(KEY);
  await p.locator('#modal-root input[data-nukey="setup"]').press("Enter"); await sleep(900);
  const s1 = await p.evaluate(() => ({dialog: !!document.querySelector("#modal-root form"), val: (document.querySelector('#modal-root input[data-nukey="setup"]') || {}).value, toast: getComputedStyle(document.getElementById("toast")).display !== "none" ? document.getElementById("toast").textContent : ""}));
  const setupDone = (await call(p, "GET", "/api/settings")).json.setup_done;
  check("Enter in the field checks the key: it does not submit the setup form", posts.length === 1 && posts[0].key === KEY && setupDone === false && s1.dialog, JSON.stringify({posts: posts.length, setupDone, dialog: s1.dialog}));
  check("on success the page keeps no copy of the key and says live is on", (s1.val === "" || s1.val === undefined) && /Key checked and saved/.test(s1.toast) && /Live is on/.test(s1.toast) && /487 credits left/.test(s1.toast), JSON.stringify(s1));
  await call(p, "POST", "/api/settings", {setup_done: true}); live = false; await p.reload(); await sleep(1500);
  // ---- Settings
  await p.goto(BASE + "/#/settings"); await p.waitForSelector('#page input[data-nukey="settings"]'); await sleep(500);
  const row = await p.evaluate(() => { const i = document.querySelector('#page input[data-nukey="settings"]'); return {text: i.closest(".srows > div").textContent, feed: [...document.querySelectorAll("#page .srows > div > span")].find(x => x.textContent === "Odds Feed").parentElement.textContent}; });
  check("Settings > Data Connections has the same field, next to an Odds Feed that says No API Key", /Odds API Key/.test(row.text) && /Free at the-odds-api\.com/.test(row.text) && /No API Key/.test(row.feed), JSON.stringify(row));
  // nothing typed
  await p.locator('#page [data-act="nu.keySave"]').click(); await sleep(400);
  check("pressing the button with nothing pasted asks for the key and sends nothing", posts.length === 1 && /Paste your Odds API key first/.test(await p.evaluate(() => document.getElementById("toast").textContent)));
  // a key the provider rejects
  answer = "no";
  await p.locator('#page input[data-nukey="settings"]').fill("deadbeefdeadbeefdeadbeefdeadbeef"); await p.locator('#page [data-act="nu.keySave"]').click(); await sleep(900);
  const bad = await p.evaluate(() => ({toast: document.getElementById("toast").textContent, cls: document.getElementById("toast").className, val: document.querySelector('#page input[data-nukey="settings"]').value, feed: [...document.querySelectorAll("#page .srows > div > span")].find(x => x.textContent === "Odds Feed").parentElement.textContent, btn: document.querySelector('#page [data-act="nu.keySave"]').textContent}));
  check("a rejected key says why in plain words, stays in the field to be fixed, and nothing changes", /does not recognise that key/.test(bad.toast) && bad.cls === "bad" && bad.val.length === 32 && /No API Key/.test(bad.feed) && bad.btn === "Check And Save", JSON.stringify(bad));
  // a good key
  answer = "ok";
  await p.locator('#page input[data-nukey="settings"]').fill(KEY); await p.locator('#page [data-act="nu.keySave"]').click(); await sleep(1200);
  const good = await p.evaluate(() => ({toast: document.getElementById("toast").textContent, val: document.querySelector('#page input[data-nukey="settings"]').value, feed: [...document.querySelectorAll("#page .srows > div > span")].find(x => x.textContent === "Odds Feed").parentElement.textContent, note: document.querySelector('#page input[data-nukey="settings"]').closest(".srows > div").textContent, pill: document.querySelector("header.top .pill").textContent}));
  check("a good key: the feed says Connected, the field is empty again, and the note says a key is saved", /Key checked and saved/.test(good.toast) && good.val === "" && /Connected/.test(good.feed) && /A key is saved/.test(good.note), JSON.stringify(good));
  check("the top bar still says DEMO: the data on screen is demo until a live scan replaces it", /DEMO/.test(good.pill), good.pill);
  check("the key was sent to this app's own /api/key and nowhere else, never in an address", posts.every(b => Object.keys(b).join() === "key") && elsewhere.length === 0, JSON.stringify(elsewhere));
  check("no script errors", p.errors.length === 0, p.errors.join(" | "));
  await ctx.close();
}
