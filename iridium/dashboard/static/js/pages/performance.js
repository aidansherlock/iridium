// ============================================================================
// Performance: one cohort bar (environment, sport, policy version) and three separate scopes:
// Recommendations (the board's own eligible decisions, paper results), Signals (movement scores
// graded by close and result), Your Bets (the journal summary). Never blended into one number.
// ============================================================================
import {S, SPORTS, SPORT_NAMES, esc, act, pct, signed, pts, money, when, dshort, abbr, fmtPt, mktLabel, T, titleCase, api, latest, isStale, skel, errorBox, on, emit, demoBanner, post, toast, bookName, ptsH, PP, C, roveTabs, minus} from "../core.js";
import {slot} from "../slots.js";
import {researchResults, clvChart, reliability as relDiagram} from "../recordcharts.js";

export const P = {scope: "journal", env: null, sport: "", since: "", until: "", data: null, error: null, loading: false, extra: {}};

export async function loadPerformance() {
  const env = P.env || S.status?.environment || "";
  P.loading = true; P.error = null;
  const url = `/api/performance?environment=${env}${P.sport ? "&sport=" + P.sport : ""}${P.since ? "&since=" + P.since : ""}${P.until ? "&until=" + P.until : ""}`;
  try { P.data = await latest("perf", () => api(url)); P.data._url = url; }
  catch (e) { if (!isStale(e)) { P.error = e.message; if (P.data?._url !== url) P.data = null; } }
  P.loading = false;
}
/** The page's own shape while its first read is on the way: cohort line, scope tabs, four tiles, two tables. */
const perfSkeleton = () => skel.page(`<div class="skline">${skel.bar(52, 32)}</div><div class="skline">${skel.bar(44, 34)}</div>${skel.tiles(4, "")}<div class="grid two">${skel.card(6, 300)}${skel.card(6, 300)}</div>`);
export function renderPerformance(root) {
  if (S.route.params.scope) { P.scope = S.route.params.scope; delete S.route.params.scope; }   // consumed once: a tab click afterwards must win
  if (!P.data && !P.error && !P.loading) { root.innerHTML = perfSkeleton(); loadPerformance().then(emit); return; }
  if (P.loading && !P.data) { root.innerHTML = perfSkeleton(); return; }
  if (P.error && !P.data) { root.innerHTML = errorBox(P.error, "pf.reload"); return; }
  const d = P.data;
  const cohort = `<div class="cohort" role="group" aria-label="Cohort"><label>Environment<select data-change="pf.env">${["live", "demo", "replay"].map(x => `<option value="${x}" ${d.environment === x ? "selected" : ""}>${titleCase(x)}</option>`).join("")}</select></label>
    <label>Sport<select data-change="pf.sport"><option value="">All</option>${SPORTS.map(x => `<option value="${x}" ${P.sport === x ? "selected" : ""}>${SPORT_NAMES[x]}</option>`).join("")}</select></label>
    <label>From<input type="date" value="${esc(P.since)}" data-change="pf.since" aria-label="Bets placed from"></label><label>To<input type="date" value="${esc(P.until)}" data-change="pf.until" aria-label="Bets placed until"></label>
    <span class="grow"></span><button class="btn ghost sm" ${act("pf.settle")}>Run settlement</button></div>`;
  const tabs = `<div class="subtabs" role="tablist" aria-label="Performance scopes">${[["journal", "Your bets"], ["signals", "Signals"], ["recommendations", "Paper orders"], ["model", "Model (Experimental)"], ["execution", "Bet CLV"], ["portfolio", "Portfolio"]].map(([k, l]) => `<button role="tab" aria-selected="${P.scope === k}" tabindex="${P.scope === k ? 0 : -1}" ${act("pf.scope", k)}>${l}</button>`).join("")}</div>`;
  let body = "";
  if (P.scope === "recommendations") body = recommendations(d);
  else if (P.scope === "journal") body = journalScope(d);
  else if (["model", "execution", "portfolio"].includes(P.scope)) body = extraScope(P.scope, d);
  else body = signals(d);
  root.innerHTML = demoBanner() + slot("page.note", "performance") + cohort + tabs + body;
  roveTabs(root);
}
const EXTRA_URL = {model: "/api/calibration", execution: "/api/execution", portfolio: "/api/portfolio"};
const asking = new Set();
function extraScope(scope, d) {
  const key = `${scope}:${d.environment}:${P.sport}`;
  const x = P.extra[key];
  if (!x) { if (!asking.has(key)) { asking.add(key); api(`${EXTRA_URL[scope]}?environment=${encodeURIComponent(d.environment)}${P.sport ? "&sport=" + P.sport : ""}`).then(r => { P.extra[key] = r; }).catch(e => { P.extra[key] = {error: e.message}; }).finally(() => { asking.delete(key); emit(); }); }   // one request per scope: a redraw while it is on the way does not send another
    return skel.page(skel.tiles(4, "") + skel.rows(5)); }
  if (x.error) return errorBox(x.error, "pf.reload");
  if (scope === "model") return modelScope(x);
  if (scope === "execution") return executionScope(x);
  return portfolioScope(x);
}
function reliability(sc) {
  if (!sc || !sc.n) return '<div class="muted small">nothing graded yet</div>';
  const W = 360, H = 200, L = 36, B = 28;
  const X = v => L + (W - L - 10) * v, Y = v => 10 + (H - 10 - B) * (1 - v);
  const bars = sc.bins.map(b => { const x = X(b.lo), w = X(b.hi) - X(b.lo); const yo = Y(b.observed), lo = Y(b.interval ? b.interval.lo : b.observed), hi = Y(b.interval ? b.interval.hi : b.observed);
    return `<rect x="${(x + 1).toFixed(1)}" y="${yo.toFixed(1)}" width="${Math.max(1, w - 2).toFixed(1)}" height="${(Y(0) - yo).toFixed(1)}" fill="${C.blue}" opacity=".55"/><line x1="${(x + w / 2).toFixed(1)}" x2="${(x + w / 2).toFixed(1)}" y1="${hi.toFixed(1)}" y2="${lo.toFixed(1)}" stroke="${C.t1}" stroke-width="1.5"/><text x="${(x + w / 2).toFixed(1)}" y="${H - 14}" text-anchor="middle">${b.n}</text>`; }).join("");
  return `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Reliability diagram: predicted probability against observed frequency, with sample sizes"><line x1="${X(0)}" y1="${Y(0)}" x2="${X(1)}" y2="${Y(1)}" stroke="${C.t3}" stroke-dasharray="3 4"/>${[0, .25, .5, .75, 1].map(v => `<text x="${L - 6}" y="${(Y(v) + 3).toFixed(1)}" text-anchor="end">${Math.round(100 * v)}%</text><line x1="${L}" x2="${W - 10}" y1="${Y(v).toFixed(1)}" y2="${Y(v).toFixed(1)}" stroke="${C.line}"/>`).join("")}${bars}<text x="${(L + (W - L) / 2).toFixed(0)}" y="${H - 2}" text-anchor="middle">predicted (bins) · bar = observed · line = 95% range · number = sample</text></svg>`;
}
function modelScope(x) {
  const block = (title, sc) => `<div class="card"><h2>${title}</h2><div class="kv" style="margin-bottom:10px"><b>Decided games</b><span>${sc.games ?? sc.n ?? 0}</span><b>Observations</b><span>${sc.observations ?? sc.n ?? 0}</span><b>Brier score</b><span>${sc.brier ?? "Unavailable"}</span><b>Log loss</b><span>${sc.log_loss ?? "Unavailable"}</span></div>${reliability(sc)}</div>`;
  const h = x.holdout || {}, a = x.all || {}, sp = x.split || {}, pr = x.promotion || {}, df = x.definition || {};
  return `<div class="tiles"><div class="tile"><div class="v">${h.model?.log_loss ?? "Unavailable"}</div><div class="l">Model log loss (Holdout)</div><div class="s">No-vig reference ${h.market_reference?.log_loss ?? "Unavailable"}</div></div>
    <div class="tile"><div class="v">${h.model?.brier ?? "Unavailable"}</div><div class="l">Model Brier score (Holdout)</div><div class="s">No-vig reference ${h.market_reference?.brier ?? "Unavailable"}</div></div>
    <div class="tile"><div class="v">${sp.holdout_games ?? 0} <span class="muted" style="font-size:var(--fs-14)">of ${pr.min_n ?? 200}</span></div><div class="l">Holdout games</div><div class="s">${sp.frozen ? `Frozen v${sp.version} · ${esc(dshort(sp.frozen_at))}` : "Not frozen yet"}${sp.unassigned_games ? ` · ${sp.unassigned_games} Newer games unassigned` : ""}</div></div>
    <div class="tile"><div class="v ${pr.eligible ? "pos" : ""}">${pr.eligible ? "Yes" : "No"}</div><div class="l">Promotable</div><div class="s">${esc(titleCase(String(pr.reason || "").replace(/_/g, " ")))}</div></div></div>
    <div class="card soft small flex between" style="gap:10px"><span><b>Holdout</b> · ${esc(sp.method || "")}${sp.note ? ` · ${esc(sp.note)}` : ""}</span><button class="btn ghost sm" ${act("pf.freeze")}>${sp.frozen ? "Freeze next version" : "Freeze holdout"}</button></div>
    <div class="grid two">${block("Holdout · No-vig reference", h.market_reference || {})}${block("Holdout · Experimental model", h.model || {})}</div>
    <div class="grid two">${block("All graded · No-vig reference", a.market_reference || {})}${block("All graded · Experimental model", a.model || {})}</div>
    <details class="card soft"><summary style="cursor:pointer"><b>Method and sample definition</b></summary><div class="small" style="margin-top:8px;line-height:1.7"><b>Sample</b> · Observation: ${esc(df.observation || "")} · Horizon: ${esc(df.horizon || "")} · Cohort: ${esc(df.cohort || "")} · Threshold: ${esc(df.threshold || "")}<br><b>Holdout</b> · ${esc(sp.method || "")}: ${sp.train_games || 0} train games, ${sp.holdout_games || 0} holdout games, ${x.games || 0} distinct games, ${x.observations || 0} paired observations from ${x.decisions || 0} stored decisions. ${esc(pr.note || "")} The model is labelled experimental everywhere and never sizes a stake.</div></details>`;
}
function executionScope(x) {
  return `<div class="tiles"><div class="tile"><div class="v">${ptsH(x.wager_clv_avg_points)}</div><div class="l">${T("wager_clv", "Avg. Bet CLV (pp)")}</div><div class="s">${x.wager_clv_n || 0} qualified closes · Beat the close ${x.beat_close_rate != null ? pct(x.beat_close_rate, 0) : "Unavailable"}</div></div>
    <div class="tile"><div class="v">${x.price_drift_avg != null ? signed(x.price_drift_avg, 2) : "Unavailable"}</div><div class="l">${T("price_drift", "Price drift")}</div></div>
    <div class="tile"><div class="v">${x.fill_ratio_avg != null ? x.fill_ratio_avg.toFixed(2) : "Unavailable"}</div><div class="l">${T("stake_ratio", "Stake ratio")}</div></div>
    <div class="tile"><div class="v">${x.partial_fills || 0} · ${x.rejections || 0}</div><div class="l">Under · Zero stake</div><div class="s">Of ${x.bets || 0} bets</div></div></div>
    ${Object.keys(x.unavailable || {}).length ? `<div class="card soft small" style="line-height:1.7"><b>Not qualified · ${Object.values(x.unavailable).reduce((a, b) => a + b, 0)} bets</b> <span class="muted">· no Pinnacle close inside ${x.definition?.close_window_min ?? S.status?.quote_policy?.close_window_min ?? 180} min of the start</span>${Object.entries(x.unavailable).sort((a, b) => b[1] - a[1]).map(([k, n]) => `<div class="brow" style="grid-template-columns:40px 1fr"><span class="num">${n}</span><span>${esc(x.unavailable_text?.[k] || k)}</span></div>`).join("")}</div>` : ""}
    <div class="card flush"><div class="tblwrap" tabindex="0" role="region" aria-label="Logged bets"><table class="tbl compact"><thead><tr><th>Placed</th><th>Selection</th><th>Venue</th><th class="num">Modelled</th><th class="num">Placed</th><th class="num">Drift</th><th class="num">Stake ratio</th><th class="num">Close (No-Vig)</th><th class="num">Bet CLV (${PP})</th></tr></thead><tbody>
      ${(x.rows || []).map(r => `<tr><td class="muted">${esc(r.placed_on || "")}</td><td><b>${r.side ? esc(r.side) + esc(fmtPt(r.market, r.point)) : esc(r.selection_key || "")}</b>${r.event_label ? `<span class="sub">${esc(r.event_label)}${r.market ? " · " + esc(mktLabel(r.sport, r.market)) : ""}</span>` : ""}</td><td>${esc(r.venue ? bookName(r.venue) : "")}</td><td class="num">${r.modelled_decimal ? Number(r.modelled_decimal).toFixed(3) : "Unavailable"}</td><td class="num">${r.placed_decimal ? Number(r.placed_decimal).toFixed(3) : "Unavailable"}</td><td class="num ${r.price_drift > 0 ? "pos" : (r.price_drift < 0 ? "neg" : "")}">${r.price_drift != null ? signed(r.price_drift, 2) : "Unavailable"}</td><td class="num">${r.fill_ratio != null ? r.fill_ratio.toFixed(2) : "Unavailable"}</td><td class="num">${r.close_fair != null ? pct(r.close_fair) : `<span class="muted xs" title="${esc(r.close_note || "")}">Unavailable · ${esc(r.close_note || "not qualified")}</span>`}</td><td class="num ${r.wager_clv_points > 0 ? "pos" : (r.wager_clv_points < 0 ? "neg" : "")}">${ptsH(r.wager_clv_points)}</td></tr>`).join("") || '<tr><td colspan="9" class="empty"><b>No recorded bets</b></td></tr>'}</tbody></table></div></div>`;
}
function portfolioScope(x) {
  const list = (title, obj) => `<div class="card"><h2>${title}</h2>${Object.entries(obj || {}).length ? Object.entries(obj).sort((a, b) => b[1] - a[1]).slice(0, 12).map(([k, v]) => `<div class="brow" style="grid-template-columns:1fr 60px"><span class="lbl">${esc(k)}</span><span class="num">${money(v, 2)}</span></div>`).join("") : '<div class="muted small">nothing open</div>'}</div>`;
  return `<div class="tiles"><div class="tile"><div class="v">${money(x.open_total, 2)}</div><div class="l">Capital tied up</div><div class="s">${x.open_positions || 0} Open · ${x.capital_tied_up_pct != null ? pct(x.capital_tied_up_pct) : "Unavailable"} of bankroll</div></div>
    <div class="tile"><div class="v">${money(x.remaining_total, 2)}</div><div class="l">Risk budget left</div><div class="s">Cap ${money(x.caps?.max_exposure_pct || 0)}</div></div>
    <div class="tile"><div class="v ${x.max_drawdown ? "neg" : ""}">${x.max_drawdown ? money(-x.max_drawdown, 2) : "$0"}</div><div class="l">${T("drawdown", "Max drawdown")}</div><div class="s">Settled bets, By settlement date</div></div></div>
    <div class="card"><h2>${T("stress", "Stress scenarios")}</h2>${(x.scenarios || []).map(sc => `<div class="brow" style="grid-template-columns:1fr 80px 60px"><span class="lbl">${esc(sc.scenario)}</span><span class="num neg">${money(-sc.loss, 2)}</span><span class="num muted">${sc.pct_bankroll != null ? pct(sc.pct_bankroll) : ""}</span></div>`).join("") || '<div class="muted small">nothing open</div>'}</div>
    <div class="grid two">${list("By team", x.by_team)}${list("By venue", x.by_venue)}</div>`;
}
const iv = r => r?.win_interval ? `<span class="sub">${pct(r.win_interval.lo, 0)} to ${pct(r.win_interval.hi, 0)}</span>` : "";

/** Saved tickets against the Pinnacle close, after the fee, by score band, and posted bids beside prices taken. */
function ticketBands(t) {
  if (!t) return "";
  const range = c => c.mean == null ? "Unavailable" : `${ptsH(c.mean)}${c.lo != null ? `<span class="sub">${pts(c.lo)} to ${pts(c.hi)}</span>` : ""}`;
  const r = t.resting, rest = [["Price taken", r.taken], ["Posted bid, Reached", r.reached], ["Posted bid, Missed", r.missed]];
  return `<div class="card"><h2>Ticket score bands</h2><div class="tblwrap" tabindex="0" role="group" aria-label="Table"><table class="tbl compact keep"><thead><tr><th>Score</th><th class="num">Tickets</th><th class="num">Graded</th><th class="num">Beat close, after fee</th><th class="num">Avg. vs close</th></tr></thead><tbody>
      ${t.bands.map(b => `<tr><td><b>${esc(b.band)}</b>${b.unproven ? ' <span class="chip warn">Unproven</span>' : ""}</td><td class="num">${b.alerts}</td><td class="num">${b.graded} of ${t.needed}</td><td class="num">${b.graded ? pct(b.beat / b.graded, 0) : "Unavailable"}</td><td class="num">${range(b.clv)}</td></tr>`).join("")}
      </tbody></table></div>
    ${r.taken.n ? `<div class="tblwrap" tabindex="0" role="group" aria-label="Table"><table class="tbl compact keep"><thead><tr><th>Posted or taken</th><th class="num">Tickets</th><th class="num">Avg. vs close</th></tr></thead><tbody>${rest.map(([l, c]) => `<tr><td>${l}</td><td class="num">${c.n}</td><td class="num">${range(c)}</td></tr>`).join("")}</tbody></table></div>` : ""}</div>`;
}
function signals(d) {
  const o = d.signals.overall || {};
  const rr = P.extra["research:" + d.environment];
  if (!rr && !asking.has("research:" + d.environment)) { asking.add("research:" + d.environment); researchResults(d.environment).then(r => { P.extra["research:" + d.environment] = r; }).catch(() => { P.extra["research:" + d.environment] = {}; }).finally(() => { asking.delete("research:" + d.environment); emit(); }); }
  const draw = rr ? `<div class="grid two"><div class="card">${clvChart(rr.clv, "signals", "Signal CLV over time")}</div><div class="card">${relDiagram(rr.calibration, x => x.signals?.pinnacle_at_fire, "Pinnacle at signal vs outcome")}</div></div>` : "";
  const range = o.first_fired ? `${esc(dshort(o.first_fired))} to ${esc(dshort(o.last_fired))}` : "No signals yet";
  return `<div class="tiles"><div class="tile hero"><div class="v">${o.beat_close_rate != null ? pct(o.beat_close_rate, 0) : "Unavailable"}</div><div class="l">${T("clv", "Beat the close rate")}</div><div class="s">${o.graded_close || 0} qualified, ${o.close_unqualified || 0} unqualified</div></div>
    <div class="tile"><div class="v">${ptsH(o.avg_clv_points)}</div><div class="l">${T("signal_clv", "Avg. Signal CLV (pp)")}</div><div class="s">n ${o.graded_close || 0}</div></div>
    <div class="tile"><div class="v">${o.win_rate != null ? pct(o.win_rate, 0) : "Unavailable"}</div><div class="l">Win rate</div><div class="s">${o.results || 0} decided, pushes excluded</div></div>
    <div class="tile"><div class="v">${o.fired || 0}</div><div class="l">Signals fired</div><div class="s">${range}</div></div></div>
    ${draw}
    ${ticketBands(d.tickets)}
    <div class="grid two"><div class="card"><h2>${T("bands", "Rating bands")}</h2><div class="tblwrap" tabindex="0" role="group" aria-label="Table"><table class="tbl compact keep"><thead><tr><th>Band</th><th class="num">Fired</th><th class="num">Record</th><th class="num">Win rate</th><th class="num">Beat the close</th><th class="num">Avg. Signal CLV (${PP})</th></tr></thead><tbody>
      ${(d.signals.bands || []).map(b => `<tr><td><b>${esc(b.label)}</b></td><td class="num">${b.fired}</td><td class="num">${b.results ? b.wins + "-" + b.losses : "Unavailable"}</td><td class="num" style="white-space:nowrap">${b.win_rate != null ? pct(b.win_rate, 0) : "Unavailable"}${b.small_sample && b.results ? ' <span class="chip warn">Small sample</span>' : ""}${iv(b)}</td><td class="num">${b.beat_rate != null ? pct(b.beat_rate, 0) + `<span class="sub">Of ${b.graded_close}</span>` : "Unavailable"}</td><td class="num">${ptsH(b.avg_clv_points)}</td></tr>`).join("")}</tbody></table></div></div>
    <div class="card"><h2>${T("cumulative", "Cumulative thresholds")}</h2><div class="tblwrap" tabindex="0" role="group" aria-label="Table"><table class="tbl compact keep"><thead><tr><th>Rating</th><th class="num">Fired</th><th class="num">Record</th><th class="num">Win rate</th><th class="num">Beat the close</th><th class="num">Pending</th></tr></thead><tbody>
      ${(d.signals.by_rating || []).map(b => `<tr><td><b>${esc(b.label)}</b></td><td class="num">${b.fired}</td><td class="num">${b.results ? b.wins + "-" + b.losses : "Unavailable"}</td><td class="num">${b.win_rate != null ? pct(b.win_rate, 0) : "Unavailable"}${iv(b)}</td><td class="num">${b.beat_rate != null ? pct(b.beat_rate, 0) : "Unavailable"}</td><td class="num muted">${b.pending}</td></tr>`).join("")}</tbody></table></div></div></div>
    <div class="card"><h2>By signal tier</h2><div class="recs">${(d.signals.by_tier || []).map(t => `<div class="rec"><div class="k">${esc(titleCase(t.tier.toLowerCase()))}</div><div class="w">${t.beat_rate != null ? pct(t.beat_rate, 0) : "Unavailable"}</div><div class="s">${t.graded_close || t.results ? `${t.graded_close} closes · Win ${t.win_rate != null ? pct(t.win_rate, 0) : "Unavailable"} of ${t.results}` : "No closes yet"}</div></div>`).join("")}</div>
</div>`;
}
function recommendations(d) {
  const r = d.recommendations || {}; const o = d.observations || {}; const c = r.clv || {};
  return `<div class="tiles"><div class="tile hero"><div class="v ${r.roi > 0 ? "pos" : (r.roi < 0 ? "neg" : "")}">${r.roi != null ? signed(r.roi) : "Unavailable"}</div><div class="l">Net ${T("roi", "ROI")} (Paper)</div><div class="s">${money(r.profit, 2)} On ${money(r.staked)} · ${r.settled || 0} settled · Fees included · Drawdown ${money(-(r.max_drawdown || 0))}</div></div>
    <div class="tile"><div class="v">${r.settled ? r.wins + "-" + r.losses + (r.pushes ? "-" + r.pushes : "") : "Unavailable"}</div><div class="l">Record</div><div class="s">${r.open || 0} Open · Win rate ${r.win_rate != null ? pct(r.win_rate, 0) : "Unavailable"} of ${r.settled || 0} settled</div></div>
    <div class="tile"><div class="v">${r.orders || 0}</div><div class="l">Paper orders</div><div class="s">${r.games || 0} games · ${r.first_order ? esc(dshort(r.first_order)) + " To " + esc(dshort(r.last_order)) : "No orders yet"}</div></div>
    <div class="tile"><div class="v">${ptsH(c.mean_clv_points)}</div><div class="l">${T("paper_clv", "Avg. Paper CLV")}</div><div class="s">${c.n_with_qualified_close ? `${c.n_with_qualified_close} of ${c.n_orders || 0} With A Close · Median ${pts(c.median_clv_points)} · Beat ${c.beat_close_share != null ? pct(c.beat_close_share, 0) : "Unavailable"} · 95% ${c.ci95 ? pts(c.ci95[0]) + " To " + pts(c.ci95[1]) : "Not enough data"}` : `No qualified closes yet · ${c.n_orders || 0} Orders`}</div></div>
    <div class="tile"><div class="v">${o.n || 0}</div><div class="l">${T("observations", "Observations")}</div><div class="s">${r.observed_games || 0} games</div></div></div>
    <div class="card flush"><div class="flex between" style="padding:14px 18px 6px"><h2 style="margin:0">${T("paper_orders", "Paper orders")}</h2></div><div class="tblwrap" tabindex="0" role="region" aria-label="Paper orders"><table class="tbl compact"><thead><tr><th>Opened</th><th>Selection</th><th class="num">Price</th><th class="num">Stake</th><th>Venue</th><th>Result</th><th class="num">Profit</th></tr></thead><tbody>
      ${(r.rows || []).map(x => `<tr><td class="muted">${esc(when(x.created))}</td><td><b>${esc(x.side)}${esc(fmtPt(x.market, x.point))}</b><span class="sub">${esc(SPORT_NAMES[x.sport] || x.sport)} · ${esc(mktLabel(x.sport, x.market))} · ${esc(x.selection_key || "")}</span></td><td class="num">${x.decimal ? esc(String(Number(x.decimal).toFixed(3))) : "Unavailable"}<span class="sub">${x.quote_source_ts ? "quote " + esc(when(x.quote_source_ts)) : ""}</span></td><td class="num">${money(x.stake, 2)}</td><td>${esc(x.venue ? bookName(x.venue) : "")}${x.tie_rule && x.tie_rule !== "push" ? `<span class="sub">tie: ${esc(x.tie_rule)}</span>` : ""}</td><td>${x.result ? `<span class="chip ${x.result === "WIN" ? "good" : (x.result === "LOSS" ? "bad" : "outline")}">${esc(x.result)}</span>${x.result_version > 1 ? `<span class="sub">score v${x.result_version}</span>` : ""}` : '<span class="muted small">open</span>'}</td><td class="num ${x.profit > 0 ? "pos" : (x.profit < 0 ? "neg" : "")}">${x.profit != null ? money(x.profit, 2) : ""}</td></tr>`).join("") || `<tr><td colspan="7" class="empty"><b>No paper orders</b><span class="sub">One opens at a selection's first eligible scan</span></td></tr>`}</tbody></table></div></div>
    <details class="card soft"><summary style="cursor:pointer"><b>${T("observations", "Decision observations")} · ${o.n || 0}</b></summary><div class="tblwrap" style="margin-top:10px"><table class="tbl compact"><thead><tr><th>Seen</th><th>Selection</th><th class="num">Price</th><th class="num">No-Vig</th><th class="num">Net EV</th><th class="num">Stake</th><th>Status</th></tr></thead><tbody>
      ${(o.rows || []).slice(0, 100).map(x => `<tr><td class="muted">${esc(when(x.created))}</td><td><b>${esc(x.side)}${esc(fmtPt(x.market, x.point))}</b><span class="sub">${esc(SPORT_NAMES[x.sport] || x.sport)} · ${esc(x.selection_key || "")}</span></td><td class="num">${x.decimal ? esc(String(Number(x.decimal).toFixed(3))) : "Unavailable"}<span class="sub">${esc(x.venue ? bookName(x.venue) : "")}</span></td><td class="num">${pct(x.fair_prob)}</td><td class="num ${x.ev > 0 ? "pos" : "neg"}">${signed(x.ev)}</td><td class="num">${money(x.stake)}</td><td><span class="elig ${esc(x.eligibility)}">${esc(x.eligibility.replace("_", " "))}</span></td></tr>`).join("") || `<tr><td colspan="7" class="empty">No observations.</td></tr>`}</tbody></table></div></details>`;
}
// The desk's calls, split by whether a bet was logged on them: did your own choosing beat the calls you let go.
function passAudit(a) {
  if (!a) return "";
  const na = "Unavailable", row = c => { const w = c.price_wins || {};
    return `<tr><td>${esc(c.cohort)}</td><td class="num">${c.n}</td><td class="num">${w.expected_wins == null ? na : w.expected_wins.toFixed(2)}</td><td class="num">${w.n ? w.actual_wins : na}</td><td class="num">${c.beat_rate == null ? na : pct(c.beat_rate, 0)}<div class="sub">n ${c.graded_close}</div></td><td class="num">${c.avg_clv_points == null ? na : minus(pts(c.avg_clv_points))}<div class="sub" style="white-space:nowrap">${c.clv_t && c.clv_t.t != null ? `t ${minus(c.clv_t.t.toFixed(2))}` : "t unavailable"}</div></td></tr>`; };
  const cut = a.note.indexOf("A small count"), el = document.getElementById("pf-pass");   // the notice stays on screen in the server's words; only the definitions before it go under the disclosure. No such sentence: the whole note stays on screen
  return `<details class="card sdet" id="pf-pass" style="margin-top:14px" ${(el ? el.open : a.cohorts.some(c => c.n)) ? "open" : ""}><summary><h2 style="margin:0">Passed vs taken</h2></summary><div class="tblwrap" style="margin-top:10px" tabindex="0" role="group" aria-label="Passed and taken calls"><table class="tbl compact keep"><thead><tr><th>Cohort</th><th class="num">Calls (n)</th><th class="num">Expected wins</th><th class="num">Actual wins</th><th class="num">Beat close</th><th class="num">Average CLV</th></tr></thead><tbody style="white-space:nowrap">${a.cohorts.map(row).join("")}</tbody></table></div>${cut > 0 ? `<div class="small">${esc(a.note.slice(0, cut).trim())}</div>` : ""}</details><p class="muted small" style="margin-top:8px">${esc(cut > 0 ? a.note.slice(cut) : a.note)}</p>`;
}
function journalScope(d) {
  const j = d.journal || {};
  const range = j.first_date ? `${esc(dshort(j.first_date))} to ${esc(dshort(j.last_date))}` : "No bets yet";
  return `<div class="tiles"><div class="tile hero"><div class="v ${j.profit > 0 ? "pos" : (j.profit < 0 ? "neg" : "")}">${money(j.profit, 2)}</div><div class="l">Total P&amp;L</div><div class="s">${j.settled || 0} of ${j.n || 0} settled, ${j.first_date ? "placed " + range : "no bets yet"}</div></div>
    <div class="tile"><div class="v ${j.roi > 0 ? "pos" : (j.roi < 0 ? "neg" : "")}">${j.roi != null ? signed(j.roi) : "Unavailable"}</div><div class="l">${T("roi", "ROI")}</div><div class="s">On ${money(j.staked)}, ${j.wins}-${j.losses}${j.pushes ? "-" + j.pushes : ""}</div></div>
    <div class="tile"><div class="v">${j.win_rate != null ? pct(j.win_rate, 0) : "Unavailable"}</div><div class="l">Win rate</div><div class="s">${j.win_interval ? "95% " + pct(j.win_interval.lo, 0) + " to " + pct(j.win_interval.hi, 0) : "Nothing settled"}</div></div>
    <div class="tile"><div class="v ${j.max_drawdown ? "neg" : ""}">${j.max_drawdown ? money(-j.max_drawdown) : "$0"}</div><div class="l">${T("drawdown", "Max drawdown")}</div></div>
    <div class="tile"><div class="v">${money(j.exposure)}</div><div class="l">${T("exposure", "Open exposure")}</div><div class="s">${j.pending || 0} pending</div></div></div>
    ${passAudit(d.pass_audit)}<a class="btn ghost sm" href="#/journal">Open journal</a>`;
}
const reload = async () => { P.extra = {}; await loadPerformance(); emit(); };
on("pf.reload", reload);
on("pf.scope", k => { P.scope = k; emit(); });
on("pf.env", (a, el) => { P.env = el.value; reload(); });
on("pf.sport", (a, el) => { P.sport = el.value; reload(); });
on("pf.since", (a, el) => { P.since = el.value; reload(); });
on("pf.until", (a, el) => { P.until = el.value; reload(); });
on("pf.freeze", async () => { const r = await post(`/api/calibration/freeze?environment=${P.env || S.status?.environment || ""}`); toast(`Holdout frozen: version ${r.version}, ${(r.holdout_games || []).length} holdout games, ${(r.train_games || []).length} train games.`); await reload(); });
on("pf.settle", async () => { const r = await post(`/api/settle?environment=${P.env || S.status?.environment || ""}`); toast(`Settlement done: ${r.graded_close} closes, ${r.graded_results} results, ${r.decisions_settled} decisions, ${r.journal_settled} journal bets.`); await reload(); });
