// ============================================================================
// Player props (docs/CHANGES.md, Round 17). Everything the props build adds to the pages comes through this file and
// the slots in ../slots.js.
//   2. Credits: Settings > Data Connections shows what an automated prop sweep may spend today, what it has spent, and
//      estimated against actual credits on the last prop call (GET /api/prop-credits, engine/propcredits.py).
// ============================================================================
import {addSlot} from "../slots.js";
import {S, api, esc, stamp} from "../core.js";

const P = {budget: null, at: 0};
async function loadBudget() {
  if (P.budget && Date.now() - P.at < 30000) return;
  try { P.budget = await api("/api/prop-credits"); P.at = Date.now(); } catch (e) { return; }
  const el = document.getElementById("prop-budget"); if (el) el.innerHTML = budgetHtml();
}
function budgetHtml() {
  const b = P.budget; if (!b) return `<span class="muted">reading…</span>`;
  const per = Object.entries(b.per_game || {}).filter(([, n]) => n).map(([s, n]) => `${esc(s.toUpperCase())} ${n}`).join(" · ");
  const last = b.last ? ` · last call estimated ${b.last.estimated}, actual ${b.last.actual} (${esc(stamp(b.last.ts))})` : "";
  return (b.automated ? `${b.spent_today} Of ${b.daily_budget} Credits Today` : "Automatic Sweeps Off")
    + ` <small data-part="prop-credits">${b.automated ? `every ${b.sweep_min} min · ` : "set PROP_DAILY_CREDITS to turn them on · "}per game: ${per || "n/a"}${last}</small>`;
}
addSlot("settings.scan", () => { loadBudget(); return `<div><span>Player Props</span><b id="prop-budget">${budgetHtml()}</b></div>`; });
