// 6. Record a bet fast: from a board row it is Record, the stake, Save. Prefilled from the row; no sportsbook login, ever.
export default async function ({BASE, open, call, check, sleep, ready}) {
  for (const [w, h, name] of [[1440, 900, "desktop"], [390, 844, "phone"]]) {
    const {ctx, p} = await open(w, h);
    let taps = 0;
    await p.goto(BASE + "/#/home"); await sleep(1500); await ready(p);
    await p.goto(BASE + "/#/opportunities?filter=all"); await p.waitForSelector(w < 600 ? "#page .opp-cards [data-key]" : "#page tr[data-key]"); await sleep(900);
    const env = (await call(p, "GET", "/api/status")).json.environment;
    const before = (await call(p, "GET", "/api/journal?environment=" + env)).json.entries.map(e => e.id);
    const pick = (await call(p, "GET", "/api/board")).json.picks.find(x => x.best_venue);
    const sel = w < 600 ? `#page .opp-cards .ocw:has([data-key="${pick.selection_key.replace(/"/g, '\\"')}"]) .cardrec` : `#page tr[data-key="${pick.selection_key.replace(/"/g, '\\"')}"] .rowrec`;
    const btn = p.locator(sel);
    check(`${name}: every row has its own Record button`, (await btn.count()) === 1 && (await p.locator(w < 600 ? "#page .cardrec" : "#page .rowrec").count()) === (await p.locator(w < 600 ? "#page .opp-cards [data-key]" : "#page tr[data-key]").count()));
    if (w < 600) await btn.tap(); else await btn.click(); taps++;
    await p.waitForSelector("#modal-root #logf", {timeout: 8000}); await sleep(400);
    const form = await p.evaluate(() => { const f = document.getElementById("logf"), v = n => f.elements[n] ? f.elements[n].value : null; return {side: v("side"), odds: v("odds_american"), venue: v("venue"), game: v("event_id"), label: v("event_label"), market: v("market"), point: v("point"), stake: v("stake"), focus: document.activeElement.name, text: document.querySelector("#modal-root .modal").textContent, lens: !!document.querySelector("#lens .lactions, #drawer-root [role=dialog]")}; });
    const want = await p.evaluate(async d => (await import("/static/js/core.js")).amer(d), pick.best_venue.decimal);       // the app's own American price for that quote
    check(`${name}: one tap opens Record Bet already filled in from that row (game, side, book and its price)`, form.side === pick.side && form.venue === pick.best_venue.venue && form.game === pick.event.id && form.market === pick.market && form.odds === want && form.label.includes(pick.event.home) && !form.lens, JSON.stringify({form: {...form, text: undefined}, want: [pick.side, pick.best_venue.venue, want]}));
    check(`${name}: the cursor is already in the stake`, form.focus === "stake", form.focus);
    check(`${name}: the form says nothing is sent to a sportsbook and no sportsbook login is ever asked for`, /Nothing is sent to a sportsbook/.test(form.text) && /never asks for a sportsbook login/.test(form.text));
    await p.keyboard.type("6.50");
    const save = p.locator('#logf button:not([type="button"])');
    if (w < 600) await save.tap(); else await save.click(); taps++;
    await sleep(1500);
    const after = (await call(p, "GET", "/api/journal?environment=" + env)).json.entries.filter(e => !before.includes(e.id));
    const e = after[0] || {};
    check(`${name}: two taps and the stake record the bet (what was typed replaced the prefilled stake), bound to the row's exact quote`, taps === 2 && after.length === 1 && e.side === pick.side && Number(e.stake) === 6.5 && e.venue === pick.best_venue.venue && e.event_id === pick.event.id && e.price_source === "book_quote" && (await p.locator("#modal-root [role=dialog]").count()) === 0, JSON.stringify({taps, n: after.length, e: {side: e.side, stake: e.stake, venue: e.venue, price_source: e.price_source}}));
    for (const x of after) await call(p, "DELETE", "/api/journal/" + x.id);
    check(`${name}: no script errors`, p.errors.length === 0, p.errors.join(" | "));
    await ctx.close();
  }
}
