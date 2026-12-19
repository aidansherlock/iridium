// ============================================================================
// The bet ticket, at the top of Price Details: is this contract still worth taking, up to what price, and for how much. Every
// figure is worked out on the server from the last scan (iridium/engine/ticket.py, GET /api/ticket); this file only shows it.
// Change the venue or the size and it is worked out again. Iridium never places the order.
// The parlay check under it multiplies the legs' no-vig probabilities and shows what a quote keeps (POST /api/parlay).
// ============================================================================
import {addSlot, slot} from "../slots.js";
import {S, api, post, esc, act, on, pct, money, minus, amer, fmtPt, ageText, toast} from "../core.js";

const cache = new Map(), asked = new Map();
const scanOf = p => p.selection_key + "|" + (S.status?.last_scan || "") + "|" + (S.board?.scope || "") + "|" + (S.guardTick || 0);
const c1 = x => x == null ? "Unknown" : `${+(100 * x).toFixed(1)}¢`;
const points = x => x == null ? "Unknown" : `${x < 0 ? "−" : "+"}${Math.abs(100 * x).toFixed(1)} pts`;
const fact = (label, value, sub = "", cls = "", box = "") => `<div class="${box}"><b>${label}</b><span class="${cls}">${value}</span>${sub ? `<small>${sub}</small>` : ""}</div>`;

function body(t) {
  const x = t.price, r = t.reference, s = t.score, m = t.maker, contract = x.kind === "contract";
  const state = !t.eligible || t.guard?.length ? "warn" : t.stake.amount > 0 ? "ok" : "";
  const form = `<form class="watchform tk-form" data-submit="ticket.price" aria-label="Price another venue or size"><input type="hidden" name="key" value="${esc(t.selection_key)}">
    <label><span>Venue</span><select name="venue">${t.venues.filter(v => v.venue !== "pinnacle" || v.venue === t.venue).map(v => `<option value="${esc(v.venue)}" ${v.venue === t.venue ? "selected" : ""}>${esc(v.name)}</option>`).join("")}</select></label>
    <label><span>Size In Dollars</span><input name="size" type="number" min="1" max="1000000" step="any" inputmode="decimal" value="${esc(x.asked ?? "")}"></label>
    <button type="submit" class="btn ghost sm">Price It</button></form>`;
  return `<div class="tk-head"><b>${esc(minus(t.break_even?.text || "No Price On This Contract"))}</b><span class="chip ${state}">${esc(t.guard?.length && t.eligible ? `Session Guard: ${t.guard[0].name}` : t.verdict)}</span></div>
    ${t.recheck ? `<p class="small" role="note"><b>Recheck: a gap of 10 points or more.</b> Check the lineup, the age of both prices and the settlement rules before sizing.</p>` : ""}
    <div class="facts tk-facts">
      ${fact("Suggested Stake", money(t.stake.amount, 2), esc(t.stake.note || (t.stake.pct ? `${pct(t.stake.pct, 2)} of ${money(t.stake.bankroll)} · Cap ${pct(t.stake.cap_pct, 1)}` : "")), t.stake.amount > 0 ? "pos" : "")}
      ${fact("Edge After Costs", points(t.edge.points), `${t.edge.dollars == null ? "" : `${minus(money(t.edge.dollars, 2))} on ${money(x.total, 2)} · `}Room For Error ${points(t.edge.room)}`, t.edge.points > 0 ? "pos" : t.edge.points < 0 ? "neg" : "miss")}
      ${fact("You Pay", contract ? c1(x.cost) : minus(amer(x.decimal)), !contract ? "No fee on top" : x.fee == null ? `Ask ${c1(x.ask)} · Fee unknown` : `${Math.round(x.quantity)} contracts at ${c1(x.fill)} · Fee ${money(x.fee, 2)}`)}
      ${fact(r.source === "pinnacle" ? "Pinnacle No-Vig" : "No Pinnacle Price", pct(r.fair), `${r.age_min == null ? "Age unknown" : r.age_min < 1 ? "Just now" : `${esc(ageText(r.age_min))} old`} · Doubt ${r.uncertainty == null ? "unknown" : `${(100 * r.uncertainty).toFixed(1)} pts`}${r.power == null ? "" : `<br>Proportional ${pct(r.proportional)} · Power ${pct(r.power)} · Shin ${pct(r.shin)}`}`)}
      ${m ? fact("Or Post A Bid At", c1(m.price), `Saves ${money(m.fee_saved, 2)} in fees${t.venue === "kalshi" ? ` where makers pay none${m.price_if_fee !== m.price ? `; ${m.price_if_fee == null ? "no bid works" : c1(m.price_if_fee)} where they pay` : ""}` : ""}. Posted bids fill less often when you are right.`, "", "wide") : ""}
    </div>
    <div class="tk-score"><div class="flex between"><b>Score ${s.passed} Of ${s.of}</b><span class="chip ${s.unproven ? "warn" : ""}">${s.unproven ? "Unproven · " : ""}${s.graded} Of ${s.needed} Graded</span></div>
      <ul>${s.checks.map(k => `<li class="${k.pass === true ? "pos" : k.pass === false ? "neg" : "muted"}"><i aria-hidden="true"></i>${esc(k.label)}<span class="sr-only">: ${k.pass === true ? "yes" : k.pass === false ? "no" : "unknown"}</span></li>`).join("")}</ul></div>
    ${form}${slot("ticket.foot", t)}`;
}
const draw = (k, html) => { for (const el of document.querySelectorAll("[data-ticket]")) if (el.dataset.ticket === k) el.innerHTML = html; };
const failed = (e, key) => `<div class="errbox" role="alert">The ticket could not be worked out: ${esc(e.message)} <button type="button" class="btn ghost sm" ${act("ticket.retry", key)}>Retry</button></div>`;

async function load(p, want = {}) {
  const k = scanOf(p), turn = (asked.get(k) || 0) + 1;
  asked.set(k, turn);
  const q = new URLSearchParams({selection_key: p.selection_key, ...(S.board?.scope ? {scope: S.board.scope} : {}), ...(want.venue ? {venue: want.venue} : {}), ...(want.size ? {size: want.size} : {})});
  let html;
  try { html = body(await api(`/api/ticket?${q}`)); } catch (e) { html = failed(e, p.selection_key); }
  if (asked.get(k) !== turn) return;                        // a later question was asked while this one was away
  cache.set(k, html); draw(k, html);
}
const pickOf = key => (S.board?.picks || []).find(p => p.selection_key === key);
on("ticket.price", d => { const p = pickOf(d.key); if (p) return load(p, {venue: d.venue, size: d.size}); });
on("ticket.retry", key => { const p = pickOf(key); if (p) return load(p); });

// ------------------------------------------------------------------ the parlay check
const name = p => `${p.side}${fmtPt(p.market, p.point)} · ${p.event.away} @ ${p.event.home}`;
const legSelect = (i, chosen) => `<label><span>Leg ${i}</span><select name="leg"><option value="">None</option>${(S.board?.picks || []).filter(p => p.fair_source === "pinnacle").map(p => `<option value="${esc(p.selection_key)}" ${p.selection_key === chosen ? "selected" : ""}>${esc(name(p))}</option>`).join("")}</select></label>`;
const parlayForm = p => `<details class="deep"><summary>Parlay Check</summary><div class="dbody"><form class="watchform tk-legs" data-submit="ticket.parlay" aria-label="Check a parlay quote">
    ${[p.selection_key, "", "", ""].map((k, i) => legSelect(i + 1, k)).join("")}
    ${S.status?.license?.mode === "personal" ? `<label><span>Or A Kalshi Combo Ticker</span><input name="ticker" type="text" autocomplete="off" spellcheck="false"></label>` : ""}
    <label><span>Quoted Price In Cents</span><input name="price" type="number" min="1" max="99" step="any" inputmode="decimal" required></label>
    <button type="submit" class="btn ghost sm">Check Quote</button></form><div data-parlay aria-live="polite"></div></div></details>`;
on("ticket.parlay", async (d, f) => {
  const price = Number(d.price) / 100, ticker = (d.ticker || "").trim();
  const legs = [...f.querySelectorAll("[name=leg]")].map(s => s.value).filter(Boolean);
  if (!(price > 0 && price < 1)) return toast("Enter the quoted price in cents, from 1 to 99", true);
  if (!ticker && new Set(legs).size < 2) return toast("Choose two or more different legs", true);
  const box = f.parentElement.querySelector("[data-parlay]");
  try {
    const r = await post("/api/parlay", ticker ? {ticker, price} : {legs, price});
    box.innerHTML = `${r.text ? `<div class="tk-head"><b>${esc(r.text)}</b></div>` : ""}${r.fair != null ? `<div class="facts tk-facts">${fact("Quoted", c1(r.quote))}${fact("Legs Multiplied", c1(r.fair), `${r.legs.length} legs`)}${fact("Suggested Stake", money(r.stake, 2), `At most the single-bet cap divided by ${r.legs.length}`)}</div>` : ""}${r.note ? `<p class="small muted">${esc(r.note)}</p>` : ""}`;
  } catch (e) { box.innerHTML = `<div class="errbox" role="alert">${esc(e.message)}</div>`; }
});

addSlot("lens.top", p => {
  const k = scanOf(p);
  if (!cache.has(k) && !asked.has(k)) load(p);
  return `<section class="tk" aria-labelledby="tk-h"><h3 id="tk-h">Bet Ticket</h3><div data-ticket="${esc(k)}">${cache.get(k) || `<div class="skeleton" style="min-height:180px"></div>`}</div>${parlayForm(p)}</section>`;
});
