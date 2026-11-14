// ============================================================================
// "Since your last scan": a compact summary derived from ACTUAL differences between the previous board and the new one.
// Prices that changed, selections that became eligible or ineligible, quotes that went stale, newly available research.
// Each item opens in context. Rows never reorder on their own: the existing "new ranking available" step stays deliberate.
// ============================================================================
import {S, esc, act, amer, stamp, ELIG_LABEL, stateOf, fmtPt, hrefTo, on} from "./core.js";

const selText = p => `${p.side}${fmtPt(p.market, p.point)}`;
const quoteState = p => p.current?.offer?.status || p.best_venue?.quote_status || null;
const label = p => `${selText(p)} · ${p.event.away} @ ${p.event.home}`;

/** Compare two board payloads (and their event lists). Returns null when there is no previous board. */
export function diffBoards(prev, next, prevEvents, nextEvents) {
  if (!prev || !next) return null;
  const was = new Map((prev.picks || []).map(p => [p.selection_key, p]));
  const out = {at: next.as_of || new Date().toISOString(), prices: [], eligibility: [], stale: [], research: [], added: [], removed: [], keys: new Set()};
  for (const p of next.picks || []) {
    const q = was.get(p.selection_key);
    if (!q) { out.added.push({key: p.selection_key, label: label(p), to: ELIG_LABEL[stateOf(p)] || stateOf(p)}); continue; }
    const a = q.best_venue, b = p.best_venue;
    if ((a?.decimal || null) !== (b?.decimal || null) || (a?.venue || null) !== (b?.venue || null)) {
      out.prices.push({key: p.selection_key, label: label(p), from: a ? amer(a.decimal) + " " + (a.name || a.venue) : "no price", to: b ? amer(b.decimal) + " " + (b.name || b.venue) : "no price", up: !!(a && b && b.decimal > a.decimal)});
      out.keys.add(p.selection_key);
    }
    if (stateOf(q) !== stateOf(p)) { out.eligibility.push({key: p.selection_key, label: label(p), from: ELIG_LABEL[stateOf(q)] || stateOf(q), to: ELIG_LABEL[stateOf(p)] || stateOf(p), good: stateOf(p) === "eligible"}); out.keys.add(p.selection_key); }
    const qs = quoteState(q), ps = quoteState(p);
    if (qs === "fresh" && ps && ps !== "fresh") { out.stale.push({key: p.selection_key, label: label(p), to: ps}); out.keys.add(p.selection_key); }
    if (Math.abs((q.stake || 0) - (p.stake || 0)) > 0.005) out.keys.add(p.selection_key);
  }
  const now = new Set((next.picks || []).map(p => p.selection_key));
  for (const q of prev.picks || []) if (!now.has(q.selection_key)) out.removed.push({key: q.selection_key, label: label(q)});
  const seen = new Map((prevEvents || []).map(e => [e.event.id, e]));
  for (const e of nextEvents || []) {
    const old = seen.get(e.event.id);
    const gl = (e.coverage?.player_logs?.home || 0) + (e.coverage?.player_logs?.away || 0);
    const glOld = old ? (old.coverage?.player_logs?.home || 0) + (old.coverage?.player_logs?.away || 0) : 0;
    const props = Object.keys(e.props || {}).length, propsOld = old ? Object.keys(old.props || {}).length : 0;
    if (!old) out.research.push({id: e.event.id, label: `${e.event.away} @ ${e.event.home}`, what: "new game in the scan"});
    else if ((e.n_signals || 0) > (old.n_signals || 0)) out.research.push({id: e.event.id, label: `${e.event.away} @ ${e.event.home}`, what: `${e.n_signals - old.n_signals} new signal${e.n_signals - old.n_signals === 1 ? "" : "s"}`});
    else if (gl > glOld) out.research.push({id: e.event.id, label: `${e.event.away} @ ${e.event.home}`, what: "player game logs now available"});
    else if (props > propsOld) out.research.push({id: e.event.id, label: `${e.event.away} @ ${e.event.home}`, what: "player props now available"});
  }
  out.total = out.prices.length + out.eligibility.length + out.stale.length + out.research.length + out.added.length + out.removed.length;
  return out;
}

const SV = {show: null};   // which list is expanded
export function sincePanel() {
  const d = S.sinceScan; if (!d || d.dismissed) return "";
  const chip = (k, n, text, cls = "") => n ? `<button type="button" class="chip ${cls} ${SV.show === k ? "acc" : ""}" ${act("since.show", k)} aria-pressed="${SV.show === k}">${n} ${text}</button>` : "";
  const item = (x, w, extra, actName, arg) => `<button type="button" class="it" ${act(actName, arg)}><span class="w">${esc(w)}</span><span>${esc(x.label)}</span><span class="d">${extra}</span></button>`;
  const lists = {
    prices: d.prices.map(x => item(x, "Price", `${esc(x.from)} → <b class="${x.up ? "pos" : "neg"}">${esc(x.to)}</b>`, "since.open", x.key)),
    eligibility: d.eligibility.map(x => item(x, "Eligibility", `${esc(x.from)} → <b class="${x.good ? "pos" : "warn"}">${esc(x.to)}</b>`, "since.open", x.key)),
    stale: d.stale.map(x => item(x, "Quote", `now <b class="warn">${esc(x.to)}</b>`, "since.open", x.key)),
    research: d.research.map(x => `<a class="it" href="${hrefTo("research", ["game", x.id])}"><span class="w">Research</span><span>${esc(x.label)}</span><span class="d">${esc(x.what)}</span></a>`),
    added: d.added.map(x => item(x, "New", esc(x.to), "since.open", x.key)),
    removed: d.removed.map(x => `<div class="it" style="cursor:default"><span class="w">Gone</span><span>${esc(x.label)}</span><span class="d">Left The Board</span></div>`),
  };
  const body = SV.show && lists[SV.show]?.length ? `<div class="list">${lists[SV.show].join("")}</div>` : "";
  return `<div class="since" role="region" aria-label="Since your last scan"><div class="sh"><b>Since Your Last Scan</b><span class="muted small">· ${esc(stamp(d.at))}${d.total ? "" : " · Nothing Changed"}</span><span class="cnt">${chip("prices", d.prices.length, "Price Change" + (d.prices.length === 1 ? "" : "s"))}${chip("eligibility", d.eligibility.length, "Eligibility Change" + (d.eligibility.length === 1 ? "" : "s"))}${chip("stale", d.stale.length, "Quote" + (d.stale.length === 1 ? "" : "s") + " Went Stale", "warn")}${chip("research", d.research.length, "Research Update" + (d.research.length === 1 ? "" : "s"))}${chip("added", d.added.length, "New On The Board", "good")}${chip("removed", d.removed.length, "Left The Board")}</span><span class="grow"></span><button type="button" class="btn link" ${act("since.dismiss")} aria-label="Dismiss the summary">Dismiss</button></div>${body}</div>`;
}
/** Briefly highlight the cells of rows whose values changed, then let them settle (CSS animation). */
export function flashChanged(root) {
  const d = S.sinceScan; if (!d || !d.keys || !d.keys.size || d.flashed) return;
  d.flashed = true;
  root.querySelectorAll("[data-key]").forEach(el => { if (d.keys.has(el.dataset.key)) el.querySelectorAll("[data-cell]").forEach(c => c.classList.add("changed")); });
}
on("since.show", k => { SV.show = SV.show === k ? null : k; const root = document.getElementById("page"); const el = root && root.querySelector(".since"); if (el) el.outerHTML = sincePanel(); });
on("since.dismiss", () => { if (S.sinceScan) S.sinceScan.dismissed = true; const el = document.querySelector("#page .since"); if (el) el.remove(); });
on("since.open", async key => { const m = await import("./pages/opportunities.js"); m.openPick(key); });
