// 7. Never a blank screen: empty states that say what to do, error states with the next step and Copy Diagnostics, and the
// install check shown in plain words on first launch. Faults are made by answering the app's own requests in the test browser.
export default async function ({BASE, open, call, check, sleep, ready}) {
  { // ---- a desk with no scan: every page says something and offers the next step
    const {ctx, p} = await open();
    await p.goto(BASE + "/#/home"); await sleep(1500); await ready(p);
    await p.route(/\/api\/(board|events|pinnacle|arbs)(\?|$)/, r => r.fulfill({status: 404, json: {detail: "No scan has been run yet."}}));
    const seen = {};
    for (const pg of ["home", "opportunities", "markets", "research", "performance", "journal", "settings"]) {
      await p.goto(BASE + "/#/" + pg); await p.reload(); await sleep(2200);
      seen[pg] = await p.evaluate(() => { const el = document.getElementById("page"); return {chars: el.innerText.trim().length, text: el.innerText.trim().replace(/\s+/g, " ").slice(0, 200), actions: el.querySelectorAll("button, a.btn, a[href^='#/']").length, placeholder: !!el.querySelector(".skpage")}; });
    }
    const blank = Object.entries(seen).filter(([, v]) => v.chars < 15 || !v.actions || v.placeholder).map(([k]) => k);
    check("with no scan yet, none of the seven pages is blank or stuck on a placeholder, and each offers something to press", blank.length === 0, JSON.stringify(blank.length ? seen : {}));
    check("the three pages that need a scan say what a scan is, that demo costs nothing, and offer Scan Now", ["opportunities", "markets", "research"].every(k => /No Scan Yet/.test(seen[k].text) && /reads today's games and prices/.test(seen[k].text) && /costs nothing/.test(seen[k].text) && /Scan Now/.test(seen[k].text)), JSON.stringify(seen.markets));
    await ctx.close();
  }
  { // ---- a page that cannot load, and a page that cannot be drawn
    const {ctx, p} = await open(1440, 900, {intro: "off", motion: "reduced"}, {permissions: ["clipboard-read", "clipboard-write"]});
    await p.goto(BASE + "/#/home"); await sleep(1500);
    let mode = "fail";
    await p.route(/\/api\/journal(\?|$)/, async r => { if (r.request().method() !== "GET" || mode === "ok") return r.continue(); if (mode === "fail") return r.fulfill({status: 500, json: {detail: "the journal could not be read"}}); return r.fulfill({status: 200, json: {entries: null, summary: null}}); });
    await p.goto(BASE + "/#/journal"); await p.waitForSelector("#page .errbox", {timeout: 15000}); await sleep(400);
    const e1 = await p.evaluate(() => { const b = document.querySelector("#page .errbox"); return {text: b.textContent, retry: !!b.querySelector('[data-act="jr.reload"]'), copy: !!b.querySelector('[data-act="nu.copyDiag"]'), role: b.getAttribute("role")}; });
    check("a page that cannot load says what happened, what to do next, and has Retry and Copy Diagnostics", /could not be read/.test(e1.text) && /open it again; otherwise press Retry/.test(e1.text) && e1.retry && e1.copy && e1.role === "alert", JSON.stringify(e1));
    await p.locator('#page [data-act="nu.copyDiag"]').click(); await sleep(900);
    const clip = await p.evaluate(() => navigator.clipboard.readText());
    let d = null; try { d = JSON.parse(clip); } catch (e) {}
    check("Copy Diagnostics puts the sanitized diagnostics on the clipboard, with the error and the page it happened on", d && d.page && /could not be read/.test(d.page.error) && d.page.address === "#/journal" && !/odds_api_key":\s*"[0-9a-f]{16}/.test(clip) && /Diagnostics copied/.test(await p.evaluate(() => document.getElementById("toast").textContent)), clip.slice(0, 160));
    mode = "ok"; await p.locator('#page [data-act="jr.reload"]').click(); await sleep(1500);
    const back = await p.evaluate(() => ({err: document.querySelectorAll("#page .errbox").length, text: document.getElementById("page").innerText.trim().replace(/\s+/g, " ").slice(0, 140), rec: !!document.querySelector('#page [data-act="log.open"]')}));
    check("Retry brings the page back once the fault is gone", back.err === 0 && back.rec, JSON.stringify(back));
    mode = "garbage"; await p.reload(); await sleep(2500);
    const e2 = await p.evaluate(() => { const b = document.querySelector("#page .errbox"); return b ? {text: b.textContent, copy: !!b.querySelector('[data-act="nu.copyDiag"]'), reload: !!b.querySelector('[data-act="reload"]')} : null; });
    check("a page that cannot be drawn is not left blank: it says so, with Reload, the next step and Copy Diagnostics", e2 && /could not be drawn/.test(e2.text) && /Reload usually clears it/.test(e2.text) && e2.copy && e2.reload, JSON.stringify(e2));
    await ctx.close();
  }
  { // ---- the install check
    const {ctx, p} = await open();
    let state = "bad", net = 0;
    const CHECKS = ok => ({ok, problems: ok ? 0 : 1, net: false, checks: [{id: "python", name: "Python", ok: true, level: "ok", plain: "Python 3.14 is running Iridium.", fix: ""}, {id: "data_folder", name: "Data Folder", ok, level: ok ? "ok" : "problem", plain: ok ? "Iridium can save to its data folder." : "Iridium cannot write to its data folder, so scans and bets would not be saved.", fix: ok ? "" : "Move the Iridium folder somewhere you own (for example Documents)."}]});
    await p.route(/\/api\/doctor(\?|$)/, async r => { if (/net=1/.test(r.request().url())) { net++; return r.fulfill({status: 200, json: {...CHECKS(true), net: true}}); } return r.fulfill({status: 200, json: CHECKS(state === "ok")}); });
    await p.goto(BASE + "/#/home"); await sleep(1500);
    await call(p, "POST", "/api/settings", {setup_done: false}); await p.reload(); await p.waitForSelector("#modal-root form", {timeout: 30000}); await sleep(900);
    const first = await p.evaluate(() => { const b = document.querySelector("#modal-root .dbox"); return b ? {text: b.textContent, aboveForm: b.getBoundingClientRect().top < document.querySelector("#modal-root form").getBoundingClientRect().top, role: b.getAttribute("role")} : null; });
    check("first launch: the install check has run, and what is wrong is at the top of the dialog in plain words with the fix", first && /One Thing Needs Fixing/.test(first.text) && /cannot write to its data folder/.test(first.text) && /Move the Iridium folder/.test(first.text) && first.aboveForm && first.role === "alert" && net === 0, JSON.stringify(first));
    await call(p, "POST", "/api/settings", {setup_done: true}); await p.reload(); await sleep(2200);
    const home = await p.evaluate(() => (document.querySelector("#page .dbox") || {}).textContent || "");
    check("the same problem stays on Home until it is fixed", /cannot write to its data folder/.test(home), home.slice(0, 120));
    state = "ok"; await p.reload(); await sleep(2200);
    check("when nothing is wrong, nothing is shown", (await p.locator("#page .dbox").count()) === 0);
    const strip = await p.evaluate(() => [...document.querySelectorAll("#page .hstrip .hcard")].map(c => Math.round(c.getBoundingClientRect().top)));
    check("and Home's four cards are still on one row (the empty holder takes no place in the grid)", strip.length === 4 && new Set(strip).size === 1, JSON.stringify(strip));
    await p.goto(BASE + "/#/settings"); await p.waitForSelector('#page [data-act="nu.doctor"]'); await sleep(300);
    await p.locator('#page [data-act="nu.doctor"]').click(); await p.waitForSelector("#modal-root .dlist", {timeout: 8000}); await sleep(300);
    const dlg = await p.evaluate(() => document.querySelector("#modal-root [role=dialog]").textContent);
    check("Settings has Run Check: it lists every check in plain words and says when all is well", /Health Check/.test(dlg) && /Everything checks out/.test(dlg) && /Python 3\.14 is running Iridium/.test(dlg) && net === 1, dlg.slice(0, 160));
    check("no script errors", p.errors.length === 0, p.errors.join(" | "));
    await ctx.close();
  }
}
