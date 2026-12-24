// ============================================================================
// recordcharts: the two drawings on Record and Performance. Both read a result file written by the research folder and
// served as it is by /api/research-results; nothing is computed here beyond placing a number on a scale.
//   clvChart      closing-line value over time: the running mean with its 95% bootstrap interval (resampled by game).
//                 Points sit at their dates, so a day with no graded row is a gap. A point with too few graded rows is drawn
//                 hollow. The series is cumulative, so the interval is dashed and the caption says "too few" only while the
//                 latest point has too few.
//   reliability   forecast against outcome by bin, on the diagonal of a perfect forecast, with n printed on every bin.
//                 A bin with too few calls is drawn hollow and says "too few". No result is described as skill.
// Each drawing has the same figures as a table behind a closed disclosure.
// ============================================================================
import {C, esc, api, minus} from "./core.js";

const pp = (x, d = 2) => x == null ? "Unavailable" : minus((x >= 0 ? "+" : "") + (100 * x).toFixed(d)) + " pp";
const pc = x => x == null ? "Unavailable" : (100 * x).toFixed(0) + "%";
const CACHE = {};
/** The result files for one ledger, asked for once per page view. */
export const researchResults = env => CACHE[env] || (CACHE[env] = api(`/api/research-results?environment=${encodeURIComponent(env || "")}`).catch(e => { delete CACHE[env]; throw e; }));
const none = (what, r) => `<p class="muted small">${esc(what)}: ${esc(r?.why || "no result file")}.</p>`;
const stamp = f => `<span class="muted small">${esc(f.inputs.source || f.inputs.environment)} · ${esc(String(f.inputs.from || "").slice(0, 10))} to ${esc(String(f.inputs.to || "").slice(0, 10))}</span>`;

/** series: {points: [{t, n, n_games, mean, lo, hi, too_few}], final} from clv_bootstrap.v1 (data.orders or data.signals). */
export function clvChart(r, which, title) {
  const f = r?.file; if (!f) return none(title, r);
  const s = f.data[which], pts = (s?.points || []).filter(p => p.mean != null);
  if (!pts.length) return `<h3>${esc(title)}</h3><p class="muted small">No graded call yet${which === "orders" ? " under the preregistered rule" : ""}. ${stamp(f)}</p>`;
  const W = 520, H = 150, Lm = 46, Rm = 10, Tm = 10, Bm = 22;
  const ys = pts.flatMap(p => [p.mean, p.lo, p.hi]).filter(v => v != null).concat([0]); let lo = Math.min(...ys), hi = Math.max(...ys); const pad = (hi - lo || 0.002) * 0.12; lo -= pad; hi += pad;
  const day = p => new Date(p.t).getTime(), span = day(pts[pts.length - 1]) - day(pts[0]);      // time runs true: a point sits at its date, not at its place in the list
  const X = i => span > 0 ? Lm + (W - Lm - Rm) * (day(pts[i]) - day(pts[0])) / span : (Lm + W - Rm) / 2, Y = v => Tm + (H - Tm - Bm) * (hi - v) / (hi - lo);
  const last = s.final || pts[pts.length - 1];
  const band = pts.filter(p => p.lo != null && p.hi != null), few = last.too_few != null ? !!last.too_few : last.n < (f.method.min_n || 30);
  const area = band.length > 1 ? `<path d="M${band.map(p => `${X(pts.indexOf(p)).toFixed(1)} ${Y(p.hi).toFixed(1)}`).join(" L")} L${band.slice().reverse().map(p => `${X(pts.indexOf(p)).toFixed(1)} ${Y(p.lo).toFixed(1)}`).join(" L")} Z" fill="${C.t3}" opacity=".22" stroke="${C.t3}" stroke-width="1" ${few ? 'stroke-dasharray="4 3"' : ""}/>` : "";
  const whisk = band.length === 1 ? `<line x1="${X(0)}" y1="${Y(band[0].lo)}" x2="${X(0)}" y2="${Y(band[0].hi)}" stroke="${C.t3}" stroke-width="2"/>` : "";
  const ticks = [lo + pad, 0, hi - pad].filter((v, i, a) => a.indexOf(v) === i).map(v => `<text class="ax" x="${Lm - 6}" y="${(Y(v) + 4).toFixed(1)}" text-anchor="end">${esc(pp(v, 1).replace(" pp", ""))}</text>`).join("");
  const say = `${title}: ${pts.length} daily points from ${pts[0].t} to ${last.t}. Latest mean ${pp(last.mean)}, 95% interval ${pp(last.lo)} to ${pp(last.hi)}, ${last.n} graded, ${last.n_games} games.${few ? " Fewer than " + (f.method.min_n || 30) + " graded: too few to read." : ""}`;
  return `<h3>${esc(title)}</h3><svg class="rc" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(say)}"><title>${esc(say)}</title>
      <line x1="${Lm}" y1="${Y(0).toFixed(1)}" x2="${W - Rm}" y2="${Y(0).toFixed(1)}" stroke="${C.line2}" stroke-dasharray="2 3"/>${ticks}${area}${whisk}
      <path d="M${pts.map((p, i) => `${X(i).toFixed(1)} ${Y(p.mean).toFixed(1)}`).join(" L")}" fill="none" stroke="${C.t1}" stroke-width="2"/>
      ${pts.map((p, i) => `<circle cx="${X(i).toFixed(1)}" cy="${Y(p.mean).toFixed(1)}" r="3.5" fill="${p.too_few ? C.canvas : C.t1}" stroke="${C.t1}" stroke-width="1.5"/>`).join("")}
      <text class="ax" x="${Lm}" y="${H - 5}">${esc(pts[0].t.slice(5))}</text><text class="ax" x="${W - Rm}" y="${H - 5}" text-anchor="end">${esc(last.t.slice(5))}</text></svg>
    <p class="rc-cap"><b>${esc(pp(last.mean))}</b> · 95% ${esc(pp(last.lo))} to ${esc(pp(last.hi))} · n ${last.n}, ${last.n_games} games${few ? ` · <span class="warn">too few (under ${f.method.min_n || 30})</span>` : ""} · ${stamp(f)}</p>
    <details class="rc-tbl"><summary>Table</summary><div class="tblwrap"><table class="tbl compact"><thead><tr><th>Through</th><th class="num">Graded</th><th class="num">Games</th><th class="num">Mean</th><th class="num">95% low</th><th class="num">95% high</th><th>Note</th></tr></thead><tbody>
      ${pts.map(p => `<tr><td>${esc(p.t)}</td><td class="num">${p.n}</td><td class="num">${p.n_games}</td><td class="num">${esc(pp(p.mean))}</td><td class="num">${esc(pp(p.lo))}</td><td class="num">${esc(pp(p.hi))}</td><td>${p.too_few ? "too few" : ""}</td></tr>`).join("")}</tbody></table></div></details>`;
}

/** table: {n, brier, bins: [{lo, hi, n, forecast_mean, observed_freq, too_few}]} from calibration.v1. */
export function reliability(r, pick, title) {
  const f = r?.file; if (!f) return none(title, r);
  const t = pick(f.data), bins = (t?.bins || []).filter(b => b.n > 0);
  if (!t || !t.n) return `<h3>${esc(title)}</h3><p class="muted small">No decided call yet. ${stamp(f)}</p>`;
  const W = 280, Lm = 38, Bm = 24, Sx = W - Lm - 22, X = v => Lm + Sx * v, Y = v => 8 + Sx * (1 - v), H = 8 + Sx + Bm;
  const say = `${title}: ${t.n} calls. ${bins.map(b => `Forecast ${pc(b.forecast_mean)}, happened ${pc(b.observed_freq)}, n ${b.n}${b.too_few ? ", too few" : ""}`).join(". ")}.`;
  return `<h3>${esc(title)}</h3><svg class="rc sq" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(say)}"><title>${esc(say)}</title>
      <rect x="${Lm}" y="8" width="${Sx}" height="${Sx}" fill="none" stroke="${C.line}"/><line x1="${X(0)}" y1="${Y(0)}" x2="${X(1)}" y2="${Y(1)}" stroke="${C.line2}" stroke-dasharray="3 3"/>
      ${[0, 0.5, 1].map(v => `<text class="ax" x="${X(v)}" y="${H - 8}" text-anchor="middle">${pc(v)}</text><text class="ax" x="${Lm - 5}" y="${Y(v) + 4}" text-anchor="end">${pc(v)}</text>`).join("")}
      ${bins.map(b => `<circle cx="${X(b.forecast_mean).toFixed(1)}" cy="${Y(b.observed_freq).toFixed(1)}" r="5" fill="${b.too_few ? C.canvas : C.t1}" stroke="${C.t1}" stroke-width="1.5"/><text class="ax" x="${(X(b.forecast_mean) + 8).toFixed(1)}" y="${(Y(b.observed_freq) + 4).toFixed(1)}">n ${b.n}</text>`).join("")}</svg>
    <p class="rc-cap">Forecast across, outcome up · n ${t.n}${bins.some(b => b.too_few) ? ` · hollow: <span class="warn">too few (under ${t.min_bin_n})</span>` : ""}${t.brier != null ? ` · Brier ${t.brier.toFixed(4)}` : ""} · ${stamp(f)}</p>
    <details class="rc-tbl"><summary>Table</summary><div class="tblwrap"><table class="tbl compact"><thead><tr><th>Forecast bin</th><th class="num">Calls</th><th class="num">Mean forecast</th><th class="num">Happened</th><th>Note</th></tr></thead><tbody>
      ${(t.bins || []).map(b => `<tr><td>${pc(b.lo)} to ${pc(b.hi)}</td><td class="num">${b.n}</td><td class="num">${b.n ? pc(b.forecast_mean) : ""}</td><td class="num">${b.n ? pc(b.observed_freq) : ""}</td><td>${b.n && b.too_few ? "too few" : (b.n ? "" : "empty")}</td></tr>`).join("")}</tbody></table></div></details>`;
}
