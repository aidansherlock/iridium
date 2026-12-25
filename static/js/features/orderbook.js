// ============================================================================
// Kalshi order-book logger: a status block at the end of Settings > Data Health. The numbers come from /api/health
// (iridium/engine/orderbook.py, status()). The logger reads Kalshi's public market data and writes data/orderbook.db;
// it places nothing. Counts are for the current UTC day.
// ============================================================================
import {addSlot} from "../slots.js";
import {esc, stamp, SPORT_NAMES} from "../core.js";

const n = v => Number(v || 0).toLocaleString();

addSlot("settings.health", h => {
  const o = h && h.orderbook;
  if (!o || o.error) return o && o.error ? `<h3 style="margin:16px 0 8px">Kalshi order book logger</h3><div class="muted small">Status unavailable: ${esc(o.error)}</div>` : "";
  const state = o.running ? `<span class="chip good">Running</span>` : (o.enabled ? `<span class="chip warn">Not running</span>` : `<span class="chip outline">Off</span>`);
  const list = (o.unmatched_list || []).length ? `<details style="margin-top:8px"><summary class="small">Unmatched Kalshi games (${n(o.unmatched)})${o.log_unmatched ? " · logged anyway" : " · not logged"}</summary>
    <div class="tblwrap" style="margin-top:6px"><table class="tbl compact"><thead><tr><th>League</th><th>Kalshi game</th><th>Estimated start</th><th>Why not matched</th></tr></thead><tbody>${o.unmatched_list.map(u =>
      `<tr><td>${esc(SPORT_NAMES[u.sport] || u.sport)}</td><td>${esc(u.title || u.event_ticker)}</td><td>${esc(stamp(u.est_start))}</td><td class="muted">${esc(u.reason || "")}</td></tr>`).join("")}</tbody></table></div>
    ${o.unmatched > o.unmatched_list.length ? `<div class="muted small">First ${o.unmatched_list.length} of ${n(o.unmatched)}, soonest first.</div>` : ""}</details>` : "";
  return `<h3 style="margin:16px 0 8px" title="Kalshi order book logger">Kalshi logger</h3>
    <div class="kv"><b>Status</b><span>${state} <small class="muted">Public data · paper only · places nothing</small></span>
    <b title="Last snapshot">Snapshot</b><span>${o.last_snapshot ? esc(stamp(o.last_snapshot)) : "None yet"}</span>
    <b>Mode</b><span>${o.log_unmatched ? "All open games" : "Matched games"}</span>
    <b title="Markets logged">Markets</b><span title="${n(o.markets_tracked)} matched to a tracked game${o.why_none ? ". " + esc(o.why_none) : ""}">${n(o.markets_logged)} now · ${n(o.markets_tracked)} matched</span></div>${list}`;
});
