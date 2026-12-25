// ============================================================================
// Maker desk. Three things, all drawn from what the server worked out (iridium/core/ev.py, markets/bridge.py,
// engine/maker_guards.py); this file formats and never prices:
//   1. inside the Price Details receipt (slot "lens.receipt"): the Maker Limit Plan for a resting bid on Kalshi, the
//      Settlement Rules Check, the opt-in after-tax reference line, and Arm Cancel Guard;
//   2. the Active Cancel Guards panel (Home, the board and the Execution Autopsy page);
//   3. the maker desk's five settings in Settings > Edit.
// A guard is the user's note of an order they placed themselves. Iridium never places, changes or cancels an order.
// ============================================================================
import {addSlot} from "../slots.js";
import {S, api, post, create, esc, act, on, emit, onChange, toast, pct, money, minus, amer, fmtAm, fmtPt, when, ageText} from "../core.js";

export const G = {data: null, error: null, loading: false};          // the guards as the server last described them
export async function loadGuards() {
  if (G.loading) return;
  G.loading = true;
  try { G.data = await api("/api/maker-guards"); G.error = null; } catch (e) { G.error = e.message; }
  G.loading = false;
}
const cents = n => n == null ? "Unavailable" : `${n}¢`;
const evp = x => x == null ? "Unavailable" : minus((x >= 0 ? "+" : "") + (100 * x).toFixed(2) + "%");
const trig = (prob, american) => prob == null ? "Unavailable" : `${pct(prob)} / ${minus(fmtAm(american))}`;
const WHY = {missing_inputs: "no reference probability for this side", no_pinnacle_reference: "the reference here is not Pinnacle's, so no trigger can be tied to it",
  reference_stale: "the Pinnacle reference is stale; scan again", reference_expired: "the Pinnacle reference has expired; scan again",
  reference_clock_unknown: "the reference feed gave no update time", settlement_unknown: "this line can tie or push and the contract's tie rule is not declared"};
const REF_WHY = {missing: "no Pinnacle price stored for this game", stale: "the stored Pinnacle price is stale", expired: "the stored Pinnacle price has expired",
  unknown: "the reference gave no update time", line_moved: "Pinnacle's line is no longer this line"};
const sameSel = (g, p) => g.event_id === p.event.id && g.market === p.market && g.side === p.side && (g.point ?? null) === (p.point ?? null);

// ---------------------------------------------------------------- status pills (a word every time, never colour alone)
const PILL = {safe: ["good", "SAFE"], cancel_now: ["bad", "CANCEL NOW"], warning_stale_ref: ["warn", "STALE REF"], tipoff_soon: ["warn", "TIPOFF SOON"]};
const stateOfGuard = g => g.display_status || (g.status === "triggered" ? (/Pinnacle/.test(g.trigger_reason || "") ? "cancel_now" : "tipoff_soon") : g.status);
const pill = g => { const [cls, word] = PILL[stateOfGuard(g)] || ["outline", esc(String(g.status || "").toUpperCase())]; return `<span class="chip ${cls}">${word}</span>`; };
const closeBtns = g => `<span class="mk-acts"><button type="button" class="btn ghost sm" ${act("mk.dismiss", {id: g.id, as: "filled"})} title="The bid was filled; stop watching it">Filled</button><button type="button" class="btn ghost sm" ${act("mk.dismiss", {id: g.id, as: "cancelled"})} title="You took the bid down; stop watching it">Cancelled</button></span>`;

/** Active Cancel Guards: every armed resting bid, the fired ones first. `empty` draws the panel even with none armed. */
export function guardsPanel({empty = false} = {}) {
  const d = G.data;
  const rows = d ? [...d.triggered, ...d.active] : [];
  if (!rows.length) return empty ? `<section class="card mk-guards" aria-labelledby="mk-guards-h"><h2 id="mk-guards-h">Active cancel guards</h2><div class="muted small"${G.error ? "" : ' title="Open a contract on the board and use Arm cancel guard in its price details."'}>${G.error ? "The guards could not be read: " + esc(G.error) : "No guard is armed. Arm one from a contract's price details."}</div></section>` : "";
  const row = g => {
    const now = g.status === "active" ? g.pinnacle_prob : g.last_pinnacle_prob;
    const ref = now != null ? `<b class="numeric">${pct(now)}</b>` : `<span class="miss">Unknown</span>`;
    const why = now == null ? `<span class="sub">${esc(REF_WHY[g.reference_status] || "no reference to compare")}</span>` : (g.status === "triggered" ? `<span class="sub">when it fired</span>` : "");
    return `<tr><td class="sel" data-label=""><b>${esc(g.side)}${esc(fmtPt(g.market, g.point))} @ ${cents(g.limit_price_cents)}</b><span class="sub">${esc(g.event_label || g.event_id)} · ${Math.round(g.contracts)} contracts${g.maker_mult > 0 ? " · maker fee tier" : ""}${g.environment === "demo" ? " · sample data" : ""}</span></td>
      <td data-label="Status">${pill(g)}${g.trigger_reason ? `<span class="sub">${esc(g.trigger_reason)}</span>` : ""}</td>
      <td class="num" data-label="Pinnacle no-vig">${ref}${why}</td><td class="num" data-label="Cancel trigger"><b class="numeric">${trig(g.cancel_trigger_prob, g.cancel_trigger_american)}</b></td>
      <td data-label="Start">${esc(when(g.commence))}<span class="sub">${g.minutes_to_commence != null && g.minutes_to_commence > 0 ? "in " + esc(ageText(g.minutes_to_commence)) + " · " : ""}cancel ${Math.round(g.pre_tipoff_cancel_min)} min before</span></td>
      <td data-label="">${closeBtns(g)}</td></tr>`;
  };
  return `<section class="card flush mk-guards" aria-labelledby="mk-guards-h"><div class="mk-guards-h"><h2 id="mk-guards-h">Active cancel guards</h2><span class="muted small">Checked at each scan against the latest stored Pinnacle price. Iridium never places or cancels an order.</span></div>
    <div class="tblwrap" tabindex="0" role="region" aria-label="Cancel guards table, scrolls sideways when narrow"><table class="tbl compact stack-m"><thead><tr><th scope="col">Resting bid</th><th scope="col">Status</th><th scope="col" class="num">Pinnacle no-vig</th><th scope="col" class="num">Cancel trigger</th><th scope="col">Start</th><th scope="col"><span class="sr-only">Close the guard</span></th></tr></thead><tbody>${rows.map(row).join("")}</tbody></table></div></section>`;
}
on("mk.dismiss", async a => {
  const r = await post(`/api/maker-guards/${a.id}/dismiss`, {as: a.as});
  toast(r.guard.status === "filled" ? "Marked as filled. The guard is closed." : "Marked as cancelled. The guard is closed.");
  await loadGuards(); redraw(); emit();
});
/** The panel in a holder that can be refilled in place. The board does not redraw itself while a contract is open beside it
 *  (nothing is reordered under the reader's eyes), so the maker desk's own parts are redrawn here after a guard changes. */
export const guardsSlot = (empty = false) => `<div data-mk-panel="${empty ? "empty" : ""}">${guardsPanel({empty})}</div>`;
function redraw() {
  for (const el of document.querySelectorAll("[data-mk-panel]")) el.innerHTML = guardsPanel({empty: el.dataset.mkPanel === "empty"});
  for (const el of document.querySelectorAll("[data-mk-receipt]")) { const p = (S.board?.picks || []).find(x => x.selection_key === el.dataset.mkReceipt); if (p) el.innerHTML = receiptHtml(p); }
}
addSlot("home.top", () => guardsSlot());
addSlot("opp.top", () => guardsSlot());
addSlot("app.ready", () => { loadGuards().then(() => { redraw(); emit(); }); });
let seenScan;                                                           // a scan checks the guards, so read them again after one
onChange(() => { const s = S.status?.last_scan; if (s && s !== seenScan) { const first = seenScan === undefined; seenScan = s; if (!first) loadGuards().then(() => { redraw(); emit(); }); } });

// ---------------------------------------------------------------- inside the Price Details receipt
const draft = {};                                                       // an arm form being filled in survives the board's re-reads
document.addEventListener("toggle", ev => { const d = ev.target; if (d instanceof HTMLDetailsElement && d.dataset.mkArm) (draft[d.dataset.mkArm] = draft[d.dataset.mkArm] || {}).open = d.open; }, true);
on("mk.draft", (a, el) => { const f = el.matches("form") ? el : el.form; if (f) draft[f.selection_key.value] = {...Object.fromEntries(new FormData(f).entries()), open: true}; });

function armForm(p, mp) {
  const k = p.selection_key, dr = draft[k] || {}, u = S.status?.user || {};
  const needsTie = (mp.p_tie || 0) > 0 || (mp.p_push || 0) > 0;
  const v = (name, fallback) => esc(dr[name] ?? fallback ?? "");
  const opt = (name, value, label, chosen) => `<option value="${value}" ${String(dr[name] ?? chosen ?? "") === String(value) ? "selected" : ""}>${label}</option>`;
  return `<details class="mk-arm" data-mk-arm="${esc(k)}" ${dr.open ? "open" : ""}><summary>Arm cancel guard</summary>
    <form class="form mk-form" data-submit="mk.arm" data-input="mk.draft"><input type="hidden" name="selection_key" value="${esc(k)}">
      <label class="f">Resting bid (¢)<input name="limit_price_cents" type="number" inputmode="numeric" min="1" max="99" step="1" required value="${v("limit_price_cents", mp.maker_zero?.target_maker_bid_cents)}"></label>
      <label class="f">Contracts<input name="contracts" type="number" inputmode="numeric" min="1" step="1" required value="${v("contracts", Math.round(mp.contracts || u.maker_default_contracts || 100))}"></label>
      <label class="f">Series maker fee<select name="maker_mult">${opt("maker_mult", 0, "None (M = 0)", 0)}${opt("maker_mult", 1, "Fee tier (M = 1)")}${opt("maker_mult", 0.5, "Half tier (M = 0.5)")}</select></label>
      ${needsTie ? `<label class="f">Contract tie rule<select name="tie_rule" required>${opt("tie_rule", "", "Choose from the contract's terms", mp.tie_rule || "")}${opt("tie_rule", "loss", "A tie loses", mp.tie_rule)}${opt("tie_rule", "split", "A tie splits 50-50", mp.tie_rule === "half" ? "split" : null)}${opt("tie_rule", "refund", "A tie refunds the cost", mp.tie_rule === "push" ? "refund" : null)}</select></label>` : ""}
      <label class="f">Cancel before start (Min)<input name="pre_tipoff_cancel_min" type="number" inputmode="numeric" min="0" max="1440" step="1" value="${v("pre_tipoff_cancel_min", u.maker_pre_tipoff_cancel_min ?? 10)}"></label>
      <div class="mk-formfoot"><span class="muted xs">The cancel trigger is worked out on this computer from these numbers and checked at each scan. You place and cancel the order yourself, at the venue.</span><button class="btn sm">Save guard</button></div>
    </form></details>`;
}
on("mk.arm", async d => {
  const p = (S.board?.picks || []).find(x => x.selection_key === d.selection_key);
  if (!p) { toast("That contract is no longer on the board. Scan again, then arm the guard.", true); return; }
  const body = {event_id: p.event.id, market: p.market, side: p.side, point: p.point, limit_price_cents: Number(d.limit_price_cents), contracts: Number(d.contracts),
    maker_mult: Number(d.maker_mult || 0), pre_tipoff_cancel_min: Number(d.pre_tipoff_cancel_min)};
  if (d.tie_rule) body.tie_rule = d.tie_rule;
  const g = (await create("/api/maker-guards", body, "guard:" + d.selection_key)).guard;
  delete draft[d.selection_key];
  toast(`Guard armed at ${cents(g.limit_price_cents)}: cancel if Pinnacle is at or below ${trig(g.cancel_trigger_prob, g.cancel_trigger_american)}, or ${Math.round(g.pre_tipoff_cancel_min)} min before the start.`);
  await loadGuards(); redraw(); emit();
});

addSlot("lens.receipt", p => (p.maker_plan && p.maker_plan.status) ? `<div data-mk-receipt="${esc(p.selection_key)}">${receiptHtml(p)}</div>` : "");   // nothing on a board saved before the maker desk existed
function receiptHtml(p) {
  const mp = p.maker_plan;
  const row = (k, val) => `<div><dt>${k}</dt><dd>${val}</dd></div>`;
  const n = Math.round(mp.contracts || 0), z = mp.maker_zero, t = mp.maker_fee_tier, u = S.status?.user || {};
  const cons = mp.reference_kind === "sharp_consensus", refName = cons ? `the ${mp.reference_books}-book consensus` : "Pinnacle";
  const mine = G.data ? [...G.data.triggered, ...G.data.active].filter(g => sameSel(g, p)) : [];
  const guards = mine.map(g => `<div class="mk-mine">${pill(g)} <span>${cents(g.limit_price_cents)} × ${Math.round(g.contracts)} · trigger ${trig(g.cancel_trigger_prob, g.cancel_trigger_american)}</span>${closeBtns(g)}</div>`).join("");
  let rows;
  if (mp.status !== "ok") {
    rows = row("Target maker bid", `<span class="miss">Unknown: ${esc(WHY[mp.reason] || "an input is missing")}.</span><small>An unknown input is never priced as zero, so no bid and no cancel trigger are shown.</small>`);
  } else {
    const bid = (x, label) => x.target_maker_bid_cents == null ? `<span class="mk-l"><span class="miss">No whole-cent bid clears ${pct(mp.min_ev)}</span> <small>${label}</small></span>`
      : `<span class="mk-l"><span class="numeric">${cents(x.target_maker_bid_cents)}</span> <small>${label} · Maker EV ${evp(x.maker_ev)} · ${(100 * x.maker_all_in_cost).toFixed(2)}¢ all-in</small></span>`;
    const saved = (x, label) => x.fee_saved_total == null ? "" : `<span class="mk-l"><span class="numeric">${minus(money(x.fee_saved_total, 2))}</span> <small>per ${n} contracts, ${label} · a taker pays ${money(x.taker_fee_at_same_price, 2)} at that price for ${evp(x.taker_ev_at_same_price)}</small></span>`;
    const cancel = (x, label) => x.cancel_trigger_prob == null ? "" : `<span class="mk-l">${cons ? `Cancel if ${esc(refName)} drops below` : "Cancel if Pinnacle drops below"} <span class="numeric">${trig(x.cancel_trigger_prob, x.cancel_trigger_american)}</span> <small>${label}</small></span>`;
    rows = row("Target maker bid", bid(z, "no maker fee (M&nbsp;=&nbsp;0)") + bid(t, "maker fee tier (M&nbsp;=&nbsp;1)") + `<small>the highest whole-cent bid that keeps ${pct(mp.min_ev)} after its fee, for ${n} contracts, against ${refName} no-vig ${pct(mp.fair_prob)}${z.taker_max_ask_cents != null ? ` · a taker order clears the same bar only at ${cents(z.taker_max_ask_cents)} or under` : ""}</small>`)
      + row("Fee saved vs taker", (saved(z, "M&nbsp;=&nbsp;0") + saved(t, "M&nbsp;=&nbsp;1")) || `<span class="miss">unavailable</span>`)
      + row("Cancel trigger", (cancel(z, "M&nbsp;=&nbsp;0") + cancel(t, "M&nbsp;=&nbsp;1") || `<span class="miss">unavailable</span>`) + `<small>Cancel ${Math.round(u.maker_pre_tipoff_cancel_min ?? 10)} min before start · at the trigger the resting bid is worth 0% after its fee${mp.tie_rule ? ` · tie rule: ${esc(mp.tie_rule)}` : ""}</small>`);
    if (mp.inventory_lean_pts != null) {
      const leanC = x => x.target_maker_bid_cents != null && x.skewed_maker_bid_cents != null ? x.target_maker_bid_cents - x.skewed_maker_bid_cents : 0;
      const rest = (x, label) => `<span class="mk-l">${x.skewed_maker_bid_cents == null ? `<span class="miss">Unavailable</span>` : `<span class="numeric">${cents(x.skewed_maker_bid_cents)}</span>`} <small>${label}${leanC(x) > 0 ? ` · (${minus("-" + leanC(x))}¢ inventory lean)` : ""}</small></span>`;
      const ask = (x, label) => `<span class="mk-l">${x.unwind_maker_ask_cents == null ? `<span class="miss">Unavailable</span>` : `<span class="numeric">${cents(x.unwind_maker_ask_cents)}</span>`} <small>${label}</small></span>`;
      const util = mp.inventory_utilization || 0, state = util <= 0 ? "FLAT" : mp.reducing_risk ? "REDUCING RISK" : "WITHIN LIMITS";
      rows += row("Target resting bid", rest(z, "M&nbsp;=&nbsp;0") + rest(t, "M&nbsp;=&nbsp;1") + `<small>Ref: ${cons ? `CONSENSUS (${mp.reference_books} books)` : "PINNACLE"} · the target bid, leaned down as your pending bets on this game fill its cap</small>`)
        + row("Unwind resting ask", ask(z, "M&nbsp;=&nbsp;0") + ask(t, "M&nbsp;=&nbsp;1") + `<small>the lowest resting ask that works a held YES share flat at fair value or better after the maker fee · a resting order may not fill</small>`)
        + row("Game inventory", `<span class="mk-inv"><span class="bar ${mp.reducing_risk ? "warn" : "acc"}" role="img" aria-label="${Math.round(100 * util)}% of the game cap used"><i style="width:${Math.min(100, Math.round(100 * util))}%"></i></span><span class="chip ${mp.reducing_risk ? "warn" : "outline"}">${state}</span></span><small><span class="numeric">${money(mp.game_exposure)}</span> of the <span class="numeric">${money(mp.game_cap)}</span> game cap in pending journal bets (${Math.round(100 * util)}%)</small>`);
    }
  }
  rows += row("Cancel guard", `${guards}${armForm(p, mp)}`);
  const warn = p.settlement_warnings || [];
  const rules = warn.length ? `<div class="mk-rules${warn.some(w => w.severity === "warn") ? " has-warn" : ""}" role="note" aria-labelledby="mk-rules-h"><h4 id="mk-rules-h" class="mk-h">Settlement rules check</h4><ul>${warn.map(w => `<li><span class="chip ${w.severity === "warn" ? "warn" : "outline"}">${w.severity === "warn" ? "Check" : "Note"}</span><span><b>${esc(w.title)}.</b> ${esc(w.detail)}</span></li>`).join("")}</ul><p class="muted xs">${esc(warn[0].disclaimer)}</p></div>` : "";
  const tb = p.tax_breakeven;
  const tax = tb ? `<p class="mk-tax muted xs">Sportsbook breakeven after the 90% loss cap: <span class="numeric">${pct(tb.post_tax_be)}</span> at ${minus(amer(tb.decimal_odds))} and a ${Math.round(100 * tb.marginal_tax_rate)}% marginal rate (${pct(tb.pre_tax_be)} before tax), on ${esc(tb.basis)}. ${esc(tb.note)}</p>` : "";
  return `<h4 class="mk-h">Maker limit plan <span class="muted">resting bid on Kalshi · from ${cons ? `a ${mp.reference_books}-book consensus (not Pinnacle)` : "Pinnacle no-vig"} and the published fee schedule</span></h4><dl class="facts receipt mk-plan">${rows}</dl>${rules}${tax}`;
}

// ---------------------------------------------------------------- Settings > Edit
addSlot("setup.more", u => !u.setup_done ? "" : `<div class="mk-set-h" style="grid-column:1/-1">Maker desk</div>
  <label class="f">Order size (Contracts)<input name="maker_default_contracts" type="number" min="1" step="1" value="${esc(u.maker_default_contracts ?? 100)}"></label>
  <label class="f">Edge buffer (% EV)<input name="maker_min_ev_pct" type="number" min="0" max="50" step="0.1" value="${esc(u.maker_min_ev_pct ?? 1.5)}"></label>
  <label class="f">Cancel before start (Min)<input name="maker_pre_tipoff_cancel_min" type="number" min="0" max="1440" step="1" value="${esc(u.maker_pre_tipoff_cancel_min ?? 10)}"></label>
  <label class="f" title="Marginal tax rate">Marginal tax (%)<input name="tax_marginal_rate" type="number" min="0" max="99" step="1" value="${Math.round(100 * (u.tax_marginal_rate ?? 0.24))}"></label>
  <label class="switch" style="grid-column:1/-1"><input type="checkbox" name="show_tax_breakeven" ${u.show_tax_breakeven ? "checked" : ""}>Show the after-tax sportsbook breakeven line (general info under 26 U.S.C. § 165(d), not tax or legal advice)</label>`);
addSlot("setup.save", (d, body) => {
  if (d.maker_default_contracts === undefined) return;                  // the first-run dialog does not carry these fields
  const num = (k, scale = 1) => { const x = Number(d[k]); if (d[k] !== "" && Number.isFinite(x)) body[k] = x * scale; };
  num("maker_default_contracts"); num("maker_min_ev_pct"); num("maker_pre_tipoff_cancel_min"); num("tax_marginal_rate", 0.01);
  body.show_tax_breakeven = d.show_tax_breakeven === "on";
});
