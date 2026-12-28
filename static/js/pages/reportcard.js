// ============================================================================
// Report Card: the user's whole Kalshi and Polymarket US history, graded (iridium/engine/reportcard.py). Drawn inside the Autopsy page.
// Every figure is the server's, worked out from rows stored on this computer. This file only formats them and sets the length of a bar.
// ============================================================================
import {S, api, post, del, esc, act, on, emit, toast, modal, closeDialogs, money, minus, pct, pts, titleCase, SPORT_NAMES, dshort} from "../core.js";

export const R = {card: null, demo: null,           // demo null: not decided yet (see loadCard)
  venue: "", table: "market_type", balance: "", asking: null};
const TABLES = [["market_type", "Type"], ["sport", "Sport"], ["price", "Price"], ["timing", "Entry"], ["role", "Order"], ["exit", "Exit"], ["hour", "Hour"], ["day", "Bets A Day"], ["legs", "Legs"]];
const miss = `<span class="miss">Unknown</span>`;
const usd = x => x == null ? miss : minus(money(x, 0));
const count = n => n.toLocaleString();
const tone = x => x == null || !x ? "" : x > 0 ? "pos" : "neg";
const points = x => x == null ? miss : minus(pts(x, 1));
const name = k => SPORT_NAMES[k] || (/[A-Z¢]/.test(k) ? k : titleCase(k));
const width = (v, most) => `${most > 0 ? Math.max(1.5, Math.min(100, 100 * Math.abs(v) / most)).toFixed(1) : 0}%`;
const mostOf = list => Math.max(0, ...list.map(v => Math.abs(v || 0)));

// Is this a demo desk? The page can open before the desk's status has arrived, so it is asked for when it is not here yet.
export const demoDesk = async () => (S.status ?? await api("/api/status")).environment === "demo";

export async function loadCard() {
  const get = () => {
    const q = new URLSearchParams();
    if (R.demo) q.set("demo", "1");
    if (R.venue) q.set("venue", R.venue);
    if (R.balance !== "") q.set("balance", R.balance);
    return api("/api/trades/card" + (q.size ? "?" + q : ""));
  };
  R.card = await get();
  // a demo desk with no trades of the user's own opens on the labelled sample (badged DEMO DATA), not on an empty card
  if (R.demo == null) {
    R.demo = !R.card.totals.venues.length && await demoDesk();
    if (R.demo) { const c = await get(); if (c.totals.venues.length) R.card = c; else R.demo = false; }
  }
  if (!R.asking) { const f = await api("/api/trades/fetch"); if (f.running) watch(f); }
}
const reload = async () => { try { await loadCard(); } catch (e) { toast(e.message, true); } emit(); };
export const hasTrades = () => !!R.card && R.card.totals.venues.length > 0;

// ---------------------------------------------------------------- asking the venues for results
async function watch(state) {
  while (state.running) {
    R.asking = state;
    const el = document.querySelector("[data-rc-asking]"); if (el) el.textContent = asked(); else emit();
    await new Promise(r => setTimeout(r, 1500));
    try { state = await api("/api/trades/fetch"); } catch (e) { break; }
  }
  R.asking = null;
  const l = state.last;
  if (l) toast(l.refused || `${l.fetched} markets read${l.failed ? `, ${l.failed} to ask again` : ""}.`, !!l.refused);
  reload();
}
const asked = () => R.asking.total ? `${R.asking.done} of ${R.asking.total} Markets` : "Asking…";
on("rc.ask", async () => { if (R.asking) return; try { watch(await post("/api/trades/fetch")); } catch (e) { toast(e.message, true); } });
on("rc.venue", v => { R.venue = v; reload(); });
on("rc.table", (a, el) => { R.table = el.value; emit(); });
on("rc.mine", () => { R.demo = false; R.venue = ""; reload(); });
on("rc.balance", (a, el) => { R.balance = el.value.trim(); reload(); });
on("rc.forget", () => modal(`<h2>Delete your trade history?</h2><p class="muted small">Every imported trade, cash row and file report on this computer. This cannot be undone. Your exported files and your venue accounts are not touched.</p><div class="flex" style="justify-content:flex-end"><button class="btn ghost" ${act("modal.close")}>Cancel</button><button class="btn bad" ${act("rc.forgetYes")}>Delete history</button></div>`, "narrow", "Delete your trade history"));

// ---------------------------------------------------------------- the card
// The counts both views share (engine/execution_summary.py), so the Report card and the Fill detail never show two totals for one file.
export const counts = s => s ? `<p class="muted small">${count(s.fills_total)} fills · ${count(s.pregame_pinnacle_matched_fills)} of ${count(s.entry_fills)} graded</p>` : "";

export function reportCard() {
  const c = R.card, t = c.totals;
  return head(c, t) + counts(c.execution_summary) + tiles(c, t) + cash(c.cash)
    + `<div class="grid two rc-grid"><div>${leaks(c.leaks)}${close(c)}${howLong(c.how_long)}${whatIf(c.what_if)}</div><div>${tableCard(c.tables)}${luck(c.luck)}</div></div>`;
}

function head(c, t) {
  const seg = t.venues.length > 1 ? `<div class="seg" role="group" aria-label="Venue">${[["", "Both"], ...t.venues.map(v => [v.key, v.name])].map(([k, l]) => `<button type="button" aria-pressed="${R.venue === k}" ${act("rc.venue", k)}>${esc(l)}</button>`).join("")}</div>` : "";
  const ask = c.fetch.waiting && !c.is_demo ? (c.fetch.allowed
    ? `<button type="button" class="btn sm" ${act("rc.ask")} ${R.asking ? "disabled" : ""} title="Asks Kalshi and Polymarket US how these markets settled and what they cost before the start. Only market names are sent."><span data-rc-asking>${R.asking ? asked() : "Get results"}</span></button>`
    : `<span class="chip outline" title="${esc(c.fetch.why)}">Results from your file only</span>`) : "";
  return `<div class="rc-head"><h2>Report card</h2>${c.is_demo ? `<span class="chip warn">DEMO DATA</span>` : ""}<span class="muted small">${dshort(t.first)} to ${dshort(t.last)}</span>${seg}<span class="rc-end">${ask}${c.is_demo ? `<button type="button" class="btn ghost sm" ${act("rc.mine")}>Close sample</button>` : `<button type="button" class="btn ghost sm" ${act("rc.forget")}>Delete history</button>`}</span></div>`;
}

function tiles(c, t) {
  const v = c.closing.venue, l = c.luck.overall;
  const tile = (value, label, sub) => `<div class="tile"><div class="v">${value}</div><div class="l">${label}</div><div class="s">${sub}</div></div>`;
  return `<div class="tiles rc-tiles">
    ${tile(`<span class="${tone(t.pnl)}">${usd(t.pnl)}</span>`, "Profit after fees", `${count(t.known)} of ${count(t.bets)} bets settled`)}
    ${tile(usd(c.fees.paid), "Fees paid", `${count(c.fees.maker_fills)} of ${count(c.fees.maker_fills + c.fees.taker_fills)} fills rested`)}
    ${tile(v.beat_share == null ? miss : pct(v.beat_share), "Beat the venue close by more than the fee", `${v.beat_by_fee} of ${v.fills} pre-start fills`)}
    ${tile(l ? pct(l.win_rate) : miss, "Held bets that paid", l ? `needed ${pct(l.price_needed)} · n = ${l.n}` : "no held bet has a result")}</div>`;
}

function cash(x) {
  if (!x) return "";
  const cell = (v, l) => `<div><span>${l}</span><b>${v}</b></div>`;
  const gap = x.gap == null ? "" : Math.abs(x.gap) < 1 ? `<span class="chip good">Matches your cash record</span>` : `<span class="chip warn">Gap ${minus(money(x.gap, 2))}</span>`;
  return `<section class="card rc-cash" aria-label="Kalshi cash check"><b class="rc-t">Kalshi cash check</b>${cell(usd(x.deposits), "Deposits")}${cell(usd(x.withdrawals), "Withdrawals")}${cell(usd(x.deposit_fees), "Deposit fees")}${cell(usd(x.trades), "Trades")}
    ${cell(x.implied_balance == null ? `${miss} <span class="sub">${x.unsettled} bets have no result</span>` : minus(money(x.implied_balance, 2)), "Balance this implies")}
    <label><span>Your balance</span><input type="number" step="0.01" inputmode="decimal" value="${esc(R.balance)}" data-change="rc.balance" placeholder="0.00"></label>${gap}</section>`;
}

const card = (id, title, body) => `<section class="card" aria-labelledby="rc-${id}"><h2 id="rc-${id}">${title}</h2>${body}</section>`;
const none = text => `<div class="muted small">${text}</div>`;

function leaks(list) {
  const most = mostOf(list.map(x => x.cost));
  return card("leaks", "What cost you most", list.length ? `<ol class="rc-leaks">${list.map(x => `<li><div class="flex between"><b>${esc(x.name)}</b><b class="neg">${usd(-x.cost)}</b></div><div class="bar bad"><i style="width:${width(x.cost, most)}"></i></div><p>${esc(x.evidence)}</p><p class="rc-rule">${esc(x.rule)}</p></li>`).join("")}</ol><p class="muted xs">These overlap</p>` : none("No pattern here lost money."));
}

function tableCard(tables) {
  const rows = tables[R.table] || [], most = mostOf(rows.map(r => r.pnl));
  const pick = `<select data-change="rc.table" aria-label="Split your bets by">${TABLES.map(([k, l]) => `<option value="${k}" ${k === R.table ? "selected" : ""}>${l}</option>`).join("")}</select>`;
  const shown = [...rows].sort((a, b) => R.table === "market_type" || R.table === "sport" ? a.pnl - b.pnl : 0);
  const row = r => `<tr><td>${esc(name(r.key))}<span class="sub">n = ${r.n}${r.days ? ` · ${r.days} days` : ""}${r.unknown ? ` · ${r.unknown} unknown` : ""}</span></td><td class="rc-bar"><div class="rc-two"><i class="${tone(r.pnl)}" style="width:${width(r.pnl, 2 * most)}"></i></div></td><td class="num"><b class="${tone(r.pnl)}">${usd(r.pnl)}</b></td><td class="num">${r.roi == null ? miss : minus(pct(r.roi, 0))}<span class="sub">${r.roi_lo == null ? "one bet" : minus(`${pct(r.roi_lo, 0)} to ${pct(r.roi_hi, 0)}`)}</span></td></tr>`;
  return card("where", "Where the money went", `<div class="rc-pick">${pick}</div><div class="tblwrap" tabindex="0" role="region" aria-label="Profit by group, scrolls sideways when narrow"><table class="tbl compact"><thead><tr><th scope="col">Group</th><th scope="col"></th><th scope="col" class="num">Profit</th><th scope="col" class="num">Return (95% Range)</th></tr></thead><tbody>${shown.map(row).join("")}</tbody></table></div>`);
}

// A range on a line: the shaded part is the range, the mark is the figure, the thin line is zero.
function range(lo, at, hi, extra = []) {
  const all = [0, lo, at, hi, ...extra].filter(v => v != null), a = Math.min(...all), b = Math.max(...all), x = v => (4 + 92 * (v - a) / ((b - a) || 1)).toFixed(1);
  return `<div class="rc-range" aria-hidden="true"><u style="left:${x(0)}%"></u>${lo == null ? "" : `<i style="left:${x(lo)}%;width:${(x(hi) - x(lo)).toFixed(1)}%"></i>`}<em class="${tone(at)}" style="left:${x(at)}%"></em></div>`;
}

function close(c) {
  const one = (title, g) => {
    if (!g.bets) return `<div class="rc-close"><b>${title}</b>${none("No bet has a recorded close.")}</div>`;
    const line = (l, e) => `<div class="rc-line"><span>${l}</span>${range(e.lo, e.mean, e.hi, [g.before_fee.lo, g.before_fee.hi, g.after_fee.lo, g.after_fee.hi])}<b class="${tone(e.mean)}">${points(e.mean)}</b><span class="sub">${e.lo == null ? "one bet" : minus(`${pts(e.lo, 1)} to ${pts(e.hi, 1)}`)}</span></div>`;
    return `<div class="rc-close"><b>${title}</b><span class="sub" title="${esc(g.name)}">n = ${g.bets} bets</span>${line("Before fee", g.before_fee)}${line("After fee", g.after_fee)}</div>`;
  };
  const k = c.closing;
  return card("close", "Your price against the close", one("Venue close", k.venue) + one("Pinnacle close", k.pinnacle) + `<p class="muted xs">Not graded: ${k.bets_started_live} after the start, ${k.bets_with_no_start} with no start time</p>`);
}

function luck(l) {
  if (!l.overall) return card("luck", "Luck or edge", none("No held bet has a result yet."));
  const row = x => `<div class="rc-line"><span>${x.key === "all" ? "All held bets" : esc(name(x.key))}<span class="sub">n = ${x.n}</span></span>${range(x.lo, x.actual, x.hi)}<b class="${tone(x.actual)}">${usd(x.actual)}</b><span class="sub">above ${pct(x.percentile, 0)} of replays</span></div>`;
  return card("luck", "Luck or edge", `<p class="muted small" title="Each held bet replayed at the chance its price implied. Shaded: where 95% of replays landed. Mark: you.">${count(l.replays)} replays · shaded 95% · mark: you</p>${row(l.overall)}${l.by_type.filter(x => x.n >= 10).map(row).join("")}`);
}

function whatIf(list) {
  const most = mostOf(list.map(x => x.pnl));
  return card("whatif", `With one rule on <span class="chip outline">Hindsight</span>`, list.length ? list.map(x => `<div class="rc-line rc-what"><span>${esc(x.name)}<span class="sub">${count(x.bets)} bets</span></span><div class="bar ${x.pnl < 0 ? "bad" : "good"}"><i style="width:${width(x.pnl, most)}"></i></div><b class="${tone(x.pnl)}">${usd(x.pnl)}</b><span class="sub">${x.change >= 0 ? "+" : ""}${usd(x.change)}</span></div>`).join("") : none("No bet has a result yet."));
}

function howLong(h) {
  const row = (l, have, need, unit) => `<div class="rc-line rc-what"><span>${l}</span><div class="bar"><i style="width:${need ? width(have, need) : "0%"}"></i></div><b>${count(have)}</b><span class="sub">${need == null ? miss : `of ${count(need)} ${unit}`}</span></div>`;
  return card("long", "How many bets until we know", h.edge == null ? none("This needs bets with a closing price.") : `<p class="muted small" title="Bets needed to tell this edge, a bet and after fees, from noise.">${points(h.edge)} a bet, after fees</p>${row("From results", h.have_results, h.from_results, "held bets")}${row("From closing prices", h.have_closes, h.from_closes, "graded bets")}`);
}

export async function forget(after) {
  try { await del("/api/trades"); R.demo = false; R.venue = ""; R.balance = ""; closeDialogs(); await loadCard(); toast("Trade history deleted."); await after(); } catch (e) { toast(e.message, true); }
  emit();
}
