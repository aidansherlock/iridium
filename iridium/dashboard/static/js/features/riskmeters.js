// ============================================================================
// Three risk meters for the money already at risk (iridium/core/risk_shock.py, carried on the board's portfolio summary):
// net cap used, loss under a two standard deviation game-score move, and single-game concentration.
// Shown in the Lens Risk tab and under the board's portfolio summary. This file formats and never prices.
// ============================================================================
import {addSlot} from "../slots.js";
import {S, esc, money} from "../core.js";

const STATE = {within_limits: "WITHIN LIMITS", reducing_risk: "REDUCING RISK", unverified_correlation: "UNVERIFIED CORRELATION"};

function meter(label, pct, of, unknown) {
  if (pct == null) return `<div><div class="k">${label}</div><div class="v">${esc(unknown)}</div><div class="bar" role="img" aria-label="${label}: unknown"><i style="width:0"></i></div></div>`;
  const n = Math.round(100 * pct), hot = pct >= 0.7;
  return `<div><div class="k">${label}</div><div class="v">${n}% ${of}</div><div class="bar ${hot ? "warn" : "acc"}" role="img" aria-label="${label}: ${n}% ${of}"><i style="width:${Math.min(100, n)}%"></i></div></div>`;
}

function html(open) {
  const m = S.board?.portfolio?.meters;
  if (!m) return "";                                                   // a board saved before the meters existed
  const state = STATE[m.risk_state] || "UNKNOWN", sh = m.shock || {};
  const why = sh.unmodeled_count ? (m.risk_state === "unverified_correlation" ? "Unknown · Same-Game Correlation Not Modeled" : "Unknown · A Bet Has No Score Axis") : "Unknown";
  return `<details class="rmeters" ${open ? "open" : ""}><summary><span>Risk Meters</span><span class="chip ${m.risk_state === "within_limits" ? "outline" : "warn"}">${state}</span></summary>
    <div class="rm">${meter("Net Cap Used", m.net?.pct, "of limit", "Unknown")}${meter("Scenario Shock Loss", sh.pct, "of game cap", why)}${meter("Game Concentration", m.concentration?.pct, "of game cap", "Unknown")}</div>
    <p class="muted xs">From the ${money(m.net?.used ?? 0)} in pending journal bets. The shock moves each game's margin or total two standard deviations either way and never offsets one game against another. On a game with one bet it tracks concentration closely; it differs when a game holds bets on both sides. At 70% a meter reads Reducing Risk and the maker desk leans its resting bid down. Stake caps are unchanged.</p></details>`;
}

addSlot("lens.risk", () => html(true));
addSlot("opp.risk", () => html(false));
