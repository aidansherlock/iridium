// ============================================================================
// Track Record: every call the desk made before a game, read from the sealed decisions table (/api/public-record).
// One figure leads: how often the price paid beat the Pinnacle close, with its sample size. It is a record of price,
// never of profit, and a close that did not qualify reads "Unavailable", never 0.
// ============================================================================
import {S, sportName, esc, act, pct, pts, ptsH, dshort, fmtPt, mktLabel, titleCase, api, latest, isStale, skel, errorBox, on, emit, demoBanner, bookName, roveTabs, minus} from "../core.js";

import {researchResults, clvChart, reliability} from "../recordcharts.js";

export const R = {sport: "", data: null, research: null, error: null, loading: false};
const TABS = [["", "All"], ["nba", "NBA"], ["nfl", "NFL"]];

export async function loadRecord() {
  R.loading = true; R.error = null;
  const url = `/api/public-record?environment=${S.status?.environment || ""}${R.sport ? "&sport=" + R.sport : ""}`;
  researchResults(S.status?.environment || "").then(r => { R.research = r; emit(); }).catch(() => { R.research = {}; });     // the drawings arrive on their own; the ledger does not wait for them
  try { R.data = await latest("record", () => api(url)); R.data._url = url; }
  catch (e) { if (!isStale(e)) { R.error = e.message; if (R.data?._url !== url) R.data = null; } }
  R.loading = false;
}
const na = v => v == null ? "Unavailable" : v;
const prob = v => v == null ? "Unavailable" : pct(v, 2);
const stamp = iso => { if (!iso) return "Unavailable"; const d = new Date(iso); return isNaN(d) ? esc(iso) : `${d.toISOString().slice(0, 10)}<div class="sub">${d.toISOString().slice(11, 16)} UTC</div>`; };   // the date, then the time on its own line
const RESULT = {WIN: ["good", "Win"], LOSS: ["bad", "Loss"], PUSH: ["outline", "Push"]};

export function renderRecord(root) {
  if (!R.data && !R.error && !R.loading) { root.innerHTML = skel.page(skel.tiles(4, "") + skel.rows(6)); loadRecord().then(emit); return; }
  if (R.loading && !R.data) { root.innerHTML = skel.page(skel.tiles(4, "") + skel.rows(6)); return; }
  if (R.error && !R.data) { root.innerHTML = errorBox(R.error, "rec.reload"); return; }
  const real = R.data, d = real.sample || real, s = d.summary, ci = s.beat_interval;      // an empty demo ledger comes with a labelled sample
  const label = real.sample ? `<p class="muted" style="margin-bottom:10px"><b>Synthetic demo data.</b> A sample of what a graded record looks like. None of these calls was made.</p>` : "";
  const range = s.first ? `${dshort(s.first)} to ${dshort(s.last)}` : "no calls yet";
  const brier = s.brier_n ? `${s.brier_entry.toFixed(4)}` : "Unavailable";
  // the average against its own noise, and the wins the prices paid called for: both read "Unavailable" until there is enough to say
  const t = s.clv_t && s.clv_t.t != null ? `t ${minus(s.clv_t.t.toFixed(2))} over ${s.clv_t.n} calls · 2.33 Is the usual bar` : "t Unavailable: too few graded calls";
  const pw = s.price_wins, wins = pw && pw.n ? `${pw.actual_wins} wins against ${pw.expected_wins.toFixed(2)} The prices called for (n ${pw.n})` : "Wins against price: Unavailable";
  const tiles = `<div class="tiles">
    <div class="tile hero"><div class="v">${s.beat_rate == null ? "Unavailable" : pct(s.beat_rate)}</div><div class="l">Beat the close</div><div class="s">${s.graded_close ? `${s.beat_close} of ${s.graded_close}${ci ? `, 95% ${pct(ci.lo, 0)} to ${pct(ci.hi, 0)}` : ""}` : "no qualified close yet"}</div></div>
    <div class="tile"><div class="v">${s.graded_close}</div><div class="l">Graded (n)</div><div class="s">${s.calls} calls, ${s.open} open · ${esc(range)}</div></div>
    <div class="tile"><div class="v">${s.avg_clv_points == null ? "Unavailable" : ptsH(s.avg_clv_points)}</div><div class="l">Average CLV</div><div class="s" title="${esc("Close minus the price paid, after fees. " + t)}">${s.clv_t && s.clv_t.t != null ? `t ${minus(s.clv_t.t.toFixed(2))} (bar 2.33), n ${s.clv_t.n}` : "t unavailable"}</div></div>
    <div class="tile"><div class="v">${brier}</div><div class="l">Brier score</div><div class="s" title="${esc("Pinnacle close on the same games. Lower is closer. " + wins)}">${s.brier_n ? `Pinnacle close ${s.brier_close.toFixed(4)}, n ${s.brier_n}` : "no decided game yet"}</div></div></div>`;
  const draw = R.research ? `<div class="grid two"><div class="card">${clvChart(R.research.clv, "orders", "CLV over time")}</div><div class="card">${reliability(R.research.calibration, x => x.decisions?.market_reference, "Calibration")}</div></div>` : "";
  const tabs = `<div class="subtabs" role="tablist" aria-label="Ledger">${TABS.map(([k, l]) => `<button role="tab" aria-selected="${R.sport === k}" tabindex="${R.sport === k ? 0 : -1}" ${act("rec.sport", k)}>${l}</button>`).join("")}<span class="grow"></span>${real.sample ? "" : `<a class="btn ghost sm" href="/api/public-record.csv?environment=${esc(d.environment)}${R.sport ? "&sport=" + R.sport : ""}" download>Export CSV</a>`}</div>`;
  const rows = d.rows.map(r => { const res = RESULT[r.result];
    return `<tr><td>${stamp(r.signal_at)}</td><td>${esc(r.event)}<div class="sub">${esc(sportName(r.sport))} · ${esc(mktLabel(r.sport, r.market))}</div></td><td>${esc(r.side)}${esc(fmtPt(r.market, r.point))}</td>
      <td>${esc(bookName(r.venue))}</td><td class="num">${prob(r.entry_cost)}</td><td class="num">${prob(r.reference_fair)}</td><td class="num">${prob(r.close_fair)}</td>
      <td class="num">${r.clv_points == null ? "Unavailable" : pts(r.clv_points)}</td><td>${res ? `<span class="chip ${res[0]}">${res[1]}</span>` : '<span class="chip outline">Pending</span>'}</td></tr>`; }).join("");
  const table = d.rows.length ? `<details class="card sdet" id="rec-ledger" ${(document.getElementById("rec-ledger")?.open ?? true) ? "open" : ""}><summary><h2 style="margin:0">Ledger <span class="muted" style="font-weight:500">${d.rows.length} rows</span></h2></summary><div class="tblwrap" style="margin-top:10px" tabindex="0" role="region" aria-label="Signal record"><table class="tbl"><thead><tr><th>Signal time</th><th>Game</th><th>Side</th><th>Venue</th><th class="num" title="The probability the venue price implied">Venue price</th><th class="num" title="Pinnacle no-vig probability at the call">Pinnacle no-vig</th><th class="num" title="Pinnacle no-vig probability at the close">Pinnacle close</th><th class="num">CLV</th><th>Result</th></tr></thead><tbody style="white-space:nowrap">${rows}</tbody></table></div></details>`
    : `<div class="card"><h2>No graded calls yet</h2><p class="muted">${s.calls ? `${s.calls} ${s.calls === 1 ? "call" : "calls"} waiting` : "No calls made"}</p><details class="sdet"><summary>When calls appear</summary><div class="small">A call appears here once its game has started and the settlement job has graded it against the Pinnacle close.</div></details></div>`;
  root.innerHTML = demoBanner() + label + tiles + draw + tabs + table + `<p class="muted small" style="margin-top:12px">${esc(d.note)} ${real.sample ? "The demo ledger itself has no call in it yet." : `${d.environment === "demo" ? "This ledger is the demo's synthetic data." : ""} ${esc(titleCase(d.environment))} ledger.`}</p>` + (real.sample ? "" : `<details class="sdet"><summary>Sealed rows</summary><div class="small">Rows come from the sealed decisions table: an opening field cannot be changed after it is written.</div></details>`);
  roveTabs(root);
}
on("rec.sport", k => { R.sport = k; R.data = null; emit(); });
on("rec.reload", () => { R.data = null; R.error = null; emit(); });
