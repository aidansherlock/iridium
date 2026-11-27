// ============================================================================
// Kalshi order-book logger: a status block at the end of Settings > Data Health. The numbers come from /api/health
// (iridium/engine/orderbook.py, status()). The logger reads Kalshi's public market data and writes data/orderbook.db;
// it places nothing. Counts are for the current UTC day.
// ============================================================================
import {addSlot} from "../slots.js";
import {esc, stamp, SPORT_NAMES} from "../core.js";

const size = b => b >= 1e9 ? (b / 1e9).toFixed(2) + " GB" : b >= 1e6 ? (b / 1e6).toFixed(1) + " MB" : Math.round((b || 0) / 1e3) + " KB";
const n = v => Number(v || 0).toLocaleString();

addSlot("settings.health", h => {
  const o = h && h.orderbook;
  if (!o || o.error) return o && o.error ? `<h3 style="margin:16px 0 8px">Kalshi Order Book Logger</h3><div class="muted small">Status unavailable: ${esc(o.error)}</div>` : "";
  const state = o.running ? `<span class="chip good">Running</span>` : (o.enabled ? `<span class="chip warn">Not Running</span>` : `<span class="chip outline">Off</span>`);
  const none = !o.markets_tracked && !o.log_unmatched ? ` <small class="muted">No tracked game is matched to a Kalshi market yet. Games are tracked when a live scan sees them.</small>` : "";
  const list = (o.unmatched_list || []).length ? `<details style="margin-top:8px"><summary class="small">Unmatched Kalshi games (${n(o.unmatched)})${o.log_unmatched ? " · logged anyway" : " · not logged"}</summary>
    <div class="tblwrap" style="margin-top:6px"><table class="tbl compact"><thead><tr><th>League</th><th>Kalshi Game</th><th>Estimated Start</th><th>Why Not Matched</th></tr></thead><tbody>${o.unmatched_list.map(u =>
      `<tr><td>${esc(SPORT_NAMES[u.sport] || u.sport)}</td><td>${esc(u.title || u.event_ticker)}</td><td>${esc(stamp(u.est_start))}</td><td class="muted">${esc(u.reason || "")}</td></tr>`).join("")}</tbody></table></div>
    ${o.unmatched > o.unmatched_list.length ? `<div class="muted small">First ${o.unmatched_list.length} of ${n(o.unmatched)}, soonest first.</div>` : ""}</details>` : "";
  return `<h3 style="margin:16px 0 8px">Kalshi Order Book Logger</h3>
    <div class="kv"><b>Status</b><span>${state} <small class="muted">public market data only · paper research · places nothing</small></span>
    <b>Last Snapshot</b><span>${o.last_snapshot ? esc(stamp(o.last_snapshot)) : "none yet"}</span>
    <b>Markets Tracked</b><span>${n(o.markets_tracked)} matched${o.log_unmatched ? ` · ${n(o.markets_logged)} logged in all` : ""}${none}</span>
    <b>Unmatched Games</b><span>${n(o.unmatched)}</span>
    <b>Today (UTC)</b><span>${n(o.snapshots_today)} snapshots · ${n(o.trades_today)} trades · ${n(o.gaps_today)} gaps</span>
    <b>File</b><span>${esc(o.file)} · ${size(o.db_bytes)}</span></div>${list}`;
});
