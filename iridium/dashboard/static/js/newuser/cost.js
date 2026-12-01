// ============================================================================
// 3. What it costs, with no surprises. Billing traps are the top complaint about the paid tools. So setup and Settings say
// in plain words that Iridium is free in the beta, with no subscription and no card on file; what one scan costs in Odds API
// credits; how many scans the feed's free 500 a month covers; and, before a live scan that would run past what is left,
// the scan stops and says so first. The numbers are the server's arithmetic (GET /api/cost): asking spends nothing.
// ============================================================================
import {addSlot} from "../slots.js";
import {S, on, act, esc, api, modal, closeDialogs, go} from "../core.js";

const FREE = "Iridium is free in the beta. No subscription, no card on file.";
let C = null, key = null;                                        // the last answer, and the scan scope it was for
const scope = () => { let saved = {}; try { saved = JSON.parse(localStorage.getItem("iridium.scan") || "{}"); } catch (e) {} return (Array.isArray(saved.sports) ? saved.sports : (S.status?.sports || [])).join(","); };
async function load() { const k = scope(); if (C && key === k) return C; try { C = await api("/api/cost?sports=" + encodeURIComponent(k)); key = k; } catch (e) { C = null; } for (const el of document.querySelectorAll("[data-cost]")) el.innerHTML = line(); return C; }
/** One sentence: what a scan costs and what the free plan covers. */
function line() {
  if (!C || key !== scope()) return `<span class="muted">working out the cost of a scan…</span>`;
  if (!C.per_scan) return "No leagues are selected, so a scan costs nothing.";
  const n = C.free_scans_per_month, w = C.free_scans_per_week;
  return `A scan of your ${C.leagues} league${C.leagues === 1 ? "" : "s"} costs about <b>${C.per_scan} credits</b>. The feed's free plan is ${C.free_tier} a month: about <b>${n} scan${n === 1 ? "" : "s"}</b>${w ? `, or ${w} a week` : ""}.`;
}
const auto = () => C?.automation ? `<div><span>Automatic Scans</span><b><span class="${C.automation.over_free_tier ? "chip warn" : "chip outline"}">Up To ${Number(C.automation.monthly_up_to).toLocaleString()} A Month</span> <small>one scan every ${C.automation.every_min} min${C.automation.over_free_tier ? ` · more than the free ${C.free_tier}` : ""}</small></b></div>` : "";

addSlot("setup.feed", u => u.setup_done ? "" : `<div class="nunote" style="grid-column:1/-1"><b>${FREE}</b> Demo data costs nothing. Live prices come from The Odds API, which has a free plan. <span data-cost>${(load(), line())}</span></div>`);
addSlot("settings.data", () => `<div><span>Price</span><b>Free In The Beta <small>No subscription · no card on file · Iridium never bills you</small></b></div>
  <div><span>Free Odds Plan</span><b class="costline"><small data-cost style="font-size:inherit">${(load(), line())}</small></b></div>${auto()}`);

// Before a live scan: if it needs more credits than are left, or would break the reserve, say so first.
const isLive = sel => sel.mode === "live" || (!sel.mode && S.status?.mode === "live");
addSlot("scan.before", async sel => {
  if (!isLive(sel)) return true;
  let c; try { c = await api("/api/cost?sports=" + encodeURIComponent(sel.sports.join(","))); } catch (e) { return true; }   // an estimate that fails never blocks a scan
  if (!c.warn) return true;
  const plan = c.free_plan ? `the free ${c.free_tier}` : "your plan";
  const why = c.short ? `This scan needs about <b>${c.per_scan} credits</b> and <b>${c.remaining}</b> of ${plan} are left this month.` : `This scan needs about <b>${c.per_scan} credits</b>. That would leave ${c.remaining - c.per_scan}, under the ${c.reserve} you keep in reserve.`;
  return new Promise(done => {
    let answered = false; const answer = v => { if (answered) return; answered = true; watch.disconnect(); done(v); };
    on("nu.costCancel", () => { closeDialogs("modal"); answer(false); });
    on("nu.costLeagues", () => { closeDialogs("modal"); answer(false); go("settings"); });
    modal(`<h2 style="margin:0">Not Enough Credits For This Scan</h2>
      <p class="small" style="margin:10px 0">${why}</p>
      <p class="muted small" style="margin:0 0 14px">${c.free_plan ? "On the free plan the feed stops answering when credits run out; it does not charge you, and neither does Iridium. Credits renew each month." : "Iridium never bills you. Anything past your plan is between you and The Odds API."} Scanning fewer leagues costs less.</p>
      <div class="flex" style="justify-content:flex-end;gap:10px"><button type="button" class="btn ghost" ${act("nu.costLeagues")}>Choose Leagues</button><button type="button" class="btn" ${act("nu.costCancel")}>Do Not Scan</button></div>`, "narrow", "Not enough credits");
    const root = document.getElementById("modal-root");
    const watch = new MutationObserver(() => { if (!root.querySelector("[role=dialog]")) answer(false); });   // closed another way (Escape, Back): no scan
    watch.observe(root, {childList: true});
  });
});
