// 10. Visual hierarchy: one primary number per card on Home and Opportunities, the rest quieter. Sizes and weights are read
// from the page as drawn. Nothing is removed and no figure changes.
export default async function ({BASE, open, check, ready, sleep}) {
  const px = s => parseFloat(s);
  const {ctx, p} = await open(); await p.goto(BASE + "/#/home"); await p.waitForSelector("#page > *"); await ready(p);
  await p.goto(BASE + "/?c=10a#/home"); await p.waitForSelector(".hstats"); await sleep(800);
  const hs = await p.evaluate(() => [...document.querySelectorAll(".hstats > div")].map(d => { const s = getComputedStyle(d.querySelector("span")); return {label: d.querySelector("b").textContent, size: parseFloat(s.fontSize), weight: +s.fontWeight}; }));
  check("Home, This Month: four figures are still there", hs.length === 4 && /P&L/.test(hs[0].label), JSON.stringify(hs));
  check("P&L is the one primary number: larger and heavier than ROI, win rate and at-risk", hs.slice(1).every(x => hs[0].size >= x.size * 1.6 && hs[0].weight > x.weight), JSON.stringify(hs));
  const tiles = await p.evaluate(() => [...document.querySelectorAll(".home .hcard, .home .tile")].map(t => { const nums = [...t.querySelectorAll("*")].filter(e => e.children.length === 0 && /[0-9]/.test(e.textContent) && e.textContent.trim().length < 12).map(e => parseFloat(getComputedStyle(e).fontSize)); return nums.sort((a, b) => b - a); }).filter(a => a.length));
  check("each tile at the top of Home has one figure larger than every other", tiles.every(a => a.length === 1 || a[0] > a[1]), JSON.stringify(tiles));
  const hb = await p.evaluate(() => { const r = document.querySelector(".hboard .hrow"); if (!r) return null; const b = getComputedStyle(r.querySelector(".hnum b")), s = getComputedStyle(r.querySelector(".hnum small")); return {ev: parseFloat(b.fontSize), sub: parseFloat(s.fontSize)}; });
  check("Today's Board: a row's EV is larger than the venue and price under it", hb && hb.ev > hb.sub * 1.25, JSON.stringify(hb));
  // ---- Opportunities, the table
  await p.goto(BASE + "/?c=10b#/opportunities?filter=all"); await p.waitForSelector("#page tr[data-key]", {timeout: 20000}); await sleep(600);
  const row = await p.evaluate(() => { const tr = [...document.querySelectorAll("#page tr[data-key]")].find(r => r.querySelector("td.num.pos[data-cell] > b")); if (!tr) return null; const f = e => { const s = getComputedStyle(e); return {size: parseFloat(s.fontSize), weight: +s.fontWeight, text: e.textContent}; }; return {ev: f(tr.querySelector("td.num.pos[data-cell] > b")), fair: f(tr.querySelector("td.num:not([data-cell]) > b")), cols: tr.cells.length}; });
  check("a board row is read for its Net EV: it is the largest and heaviest figure in the row", row && row.ev.size > row.fair.size && row.ev.weight > row.fair.weight, JSON.stringify(row));
  check("the no-vig probability is still there, set as supporting data", row && /%/.test(row.fair.text) && row.fair.weight <= 600);
  check("no column was removed", row && row.cols >= 9, String(row && row.cols));
  check("no script errors", !p.errors.length, p.errors.join(" | "));
  await ctx.close();
  // ---- phone
  const m = await open(390, 844); await m.p.goto(BASE + "/?c=10c#/opportunities?filter=all"); await m.p.waitForSelector("#page .ocw > button", {timeout: 20000}); await sleep(700);
  const card = await m.p.evaluate(() => { const w = [...document.querySelectorAll("#page .ocw")].find(x => x.querySelector(".game > div:nth-child(3) > span.pos")); if (!w) return null; const g = w.querySelector(".game"), st = g.children[2];
    const f = e => { const s = getComputedStyle(e), r = e.getBoundingClientRect(); return {size: parseFloat(s.fontSize), weight: +s.fontWeight, top: Math.round(r.top), left: r.left, right: r.right, bottom: r.bottom, text: e.textContent.trim()}; };
    const ev = f(st.querySelector("span.pos b")), others = [...st.querySelectorAll(":scope > span:not(.pos):not(.neg) b")].map(f), rec = w.querySelector(".cardrec"), rr = rec ? rec.getBoundingClientRect() : null;
    const texts = [...st.querySelectorAll(":scope > span")].map(s => s.getBoundingClientRect());
    const hit = rr ? texts.filter(t => t.right > rr.left + 1 && t.left < rr.right - 1 && t.bottom > rr.top + 1 && t.top < rr.bottom - 1).length : 0;
    return {ev, others, hit, over: g.scrollWidth - g.clientWidth, title: parseFloat(getComputedStyle(g.querySelector(".grow > div")).fontSize)}; });
  check("phone card: EV is the card's one number, on its own line above the rest", card && card.others.length >= 2 && card.others.every(o => card.ev.size >= o.size * 1.6 && card.ev.top < o.top), JSON.stringify(card && {ev: card.ev, others: card.others.map(o => [o.text, o.size, o.top])}));
  check("phone card: no-vig and stake are still on the card, quieter", card && card.others.every(o => o.weight <= 600 && o.text.length > 0));
  check("phone card: the Record button no longer covers any figure (it used to cover the end of the stake)", card && card.hit === 0 && card.over <= 1, JSON.stringify(card && {hit: card.hit, over: card.over}));
  await m.p.goto(BASE + "/?c=10d#/home"); await m.p.waitForSelector(".hboard .hrow", {timeout: 20000}); await sleep(700);
  const hr = await m.p.evaluate(() => [...document.querySelectorAll(".hboard .hrow")].map(r => { const b = r.querySelector(".grow b"); const lh = parseFloat(getComputedStyle(b).lineHeight) || parseFloat(getComputedStyle(b).fontSize) * 1.3; return Math.round(b.getBoundingClientRect().height / lh); }));
  check("phone Home: a team's name on Today's Board takes at most two lines (it used to break into three)", hr.length > 0 && hr.every(n => n <= 2), JSON.stringify(hr));
  const pl = await m.p.evaluate(() => { const d = [...document.querySelectorAll(".hstats > div")]; const a = d[0].getBoundingClientRect(), g = d[0].parentElement.getBoundingClientRect(); return {full: Math.abs(a.width - g.width) < 3, sameRow: new Set(d.slice(1).map(x => Math.round(x.getBoundingClientRect().bottom))).size}; });
  check("phone Home: P&L has the card's width and the three supporting figures share one row under it", pl.full && pl.sameRow === 1, JSON.stringify(pl));
  check("phone: no script errors", !m.p.errors.length, m.p.errors.join(" | "));
  await m.ctx.close();
}
