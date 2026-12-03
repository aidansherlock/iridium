// ============================================================================
// charts: odds movement (straight segments, dots, gradient fill, hover + keyboard tooltip),
// hit-rate bars, P&L, strike-zone heat maps. Pure SVG strings + a registry for interaction.
// ============================================================================
import {C, esc, act, attr, amerNum, fmtAm, pct, clock, stamp, dshort, abbr, money, shortTeam, T, S, evOf, on, ELIG_LABEL, when} from "./core.js";

const CHARTS = {};
let cid = 0;
const gid = () => "g" + (++cid).toString(36);
const niceStep = x => { if (x <= 0) return 1; const p = Math.pow(10, Math.floor(Math.log10(x))); const f = x / p; const m = f <= 1 ? 1 : (f <= 2 ? 2 : (f <= 2.5 ? 2.5 : (f <= 5 ? 5 : 10))); const s = m * p; return s < 1 ? (s <= 0.25 ? 0.25 : 0.5) : s; };

/** Pinnacle series for one side: [{t, src, p (fair), s (soft), pt (line), pin (decimal), best, bestBook}] */
export function seriesFor(ev, market, side) {
  const hist = (ev.pinnacle_history || {})[market];
  if (!hist || !hist.length) return [];
  return hist.map(h => ({t: new Date(h.ts).getTime(), src: h[side + "__src"] ? new Date(h[side + "__src"]).getTime() : null, p: h[side], s: h[side + "__soft"], pt: h[side + "__point"], pin: h[side + "__pin"], best: h[side + "__best"], bestBook: h[side + "__best_book"]})).filter(x => x.p != null);
}
export function otherSide(ev, market, side) {
  const sides = Object.keys(ev.markets?.[market]?.sides || {});
  if (market === "totals") return side.toLowerCase() === "over" ? "Under" : "Over";
  return sides.find(s => s !== side && s !== "Draw") || null;
}

/**
 * Odds movement chart (the shape from the reference: straight segments between observations, dots, gradient area).
 * view: "odds" (Pinnacle price, American labels on an implied-probability axis), "fair" (devigged %, with soft consensus), "line" (handicap/total).
 */
export function oddsChart(ev, market, side, opts = {}) {
  const W = opts.W || 560, H = opts.H || 170, big = !!opts.big, view = opts.view || "odds";
  const pts = seriesFor(ev, market, side).filter(x => view === "line" ? x.pt != null : x.pin != null);
  if (pts.length < 2) return `<div class="muted small">Not enough Pinnacle observations yet (${pts.length}). The chart fills in as scans continue.</div>`;
  const other = otherSide(ev, market, side);
  const opts2 = other ? seriesFor(ev, market, other).filter(x => x.pin != null) : [];
  const L = big ? 58 : 46, R = big ? 16 : 12, Tm = big ? 22 : 14, B = big ? 34 : 24;
  const t0 = pts[0].t, t1 = pts[pts.length - 1].t || t0 + 1;
  const val = x => view === "odds" ? 1 / x.pin : (view === "fair" ? x.p : x.pt);
  const oval = x => 1 / x.pin;
  let vals = pts.map(val).concat(view === "fair" ? pts.map(x => x.s).filter(v => v != null) : []).concat(view === "odds" ? opts2.map(oval) : []);
  let lo = Math.min(...vals), hi = Math.max(...vals);
  const pad = view === "line" ? Math.max(0.5, (hi - lo) * 0.3) : Math.max(0.012, (hi - lo) * 0.28);
  lo -= pad; hi += pad;
  const X = t => L + (W - L - R) * ((t - t0) / Math.max(1, (t1 - t0)));
  const Y = v => Tm + (H - Tm - B) * (1 - (v - lo) / (hi - lo));
  const label = v => view === "odds" ? fmtAm(amerNum(1 / Math.min(0.995, Math.max(0.01, v)))) : (view === "fair" ? (100 * v).toFixed(0) + "%" : (market === "spreads" ? (v > 0 ? "+" : "") + v.toFixed(1) : v.toFixed(1)));
  const id = gid();
  // grid
  let grid = "";
  const steps = big ? 5 : 3;
  for (let i = 0; i <= steps; i++) { const v = lo + (hi - lo) * i / steps; const y = Y(v); grid += `<line x1="${L}" y1="${y.toFixed(1)}" x2="${W - R}" y2="${y.toFixed(1)}" stroke="${C.line}" stroke-dasharray="3 4"/><text x="${L - 6}" y="${(y + 3.5).toFixed(1)}" text-anchor="end">${label(v)}</text>`; }
  const nT = Math.min(big ? 6 : 4, pts.length);
  for (let i = 0; i < nT; i++) { const t = t0 + (t1 - t0) * i / Math.max(1, nT - 1); grid += `<line x1="${X(t).toFixed(1)}" y1="${Tm}" x2="${X(t).toFixed(1)}" y2="${H - B}" stroke="${C.line}"/><text x="${X(t).toFixed(1)}" y="${H - 8}" text-anchor="${i === 0 ? "start" : (i === nT - 1 ? "end" : "middle")}">${clock(new Date(t).toISOString())}</text>`; }
  // main line (straight segments) + area
  const P = pts.map(x => [X(x.t), Y(val(x))]);
  const d = view === "line" ? P.map((p, i) => (i ? `L${p[0].toFixed(1)},${P[i - 1][1].toFixed(1)} L${p[0].toFixed(1)},${p[1].toFixed(1)}` : `M${p[0].toFixed(1)},${p[1].toFixed(1)}`)).join(" ") : P.map((p, i) => (i ? "L" : "M") + p[0].toFixed(1) + "," + p[1].toFixed(1)).join(" ");
  const area = `${d} L${P[P.length - 1][0].toFixed(1)},${H - B} L${P[0][0].toFixed(1)},${H - B} Z`;
  // other side / soft consensus (dotted orange)
  let dotted = "", dotdots = "";
  if (view === "odds" && opts2.length >= 2) {
    const Q = opts2.map(x => [X(x.t), Y(oval(x))]);
    dotted = `<path d="${Q.map((p, i) => (i ? "L" : "M") + p[0].toFixed(1) + "," + p[1].toFixed(1)).join(" ")}" fill="none" stroke="${C.warn}" stroke-width="${big ? 2.2 : 1.8}" stroke-dasharray="2 4" stroke-linecap="round"/>`;
    dotdots = Q.map(p => `<circle cx="${p[0].toFixed(1)}" cy="${p[1].toFixed(1)}" r="${big ? 4 : 3}" fill="${C.warn}" stroke="${C.canvas}" stroke-width="1.5"/>`).join("");
  } else if (view === "fair") {
    const sp = pts.filter(x => x.s != null);
    if (sp.length >= 2) dotted = `<path d="${sp.map((x, i) => (i ? "L" : "M") + X(x.t).toFixed(1) + "," + Y(x.s).toFixed(1)).join(" ")}" fill="none" stroke="${C.warn}" stroke-width="${big ? 2.2 : 1.8}" stroke-dasharray="2 4"/>` + sp.map(x => `<circle cx="${X(x.t).toFixed(1)}" cy="${Y(x.s).toFixed(1)}" r="${big ? 4 : 3}" fill="${C.warn}" stroke="${C.canvas}" stroke-width="1.5"/>`).join("");
  }
  // line-change markers and observation gaps
  let marks = "";
  for (let i = 1; i < pts.length; i++) {
    if (view !== "line" && pts[i].pt != null && pts[i - 1].pt != null && pts[i].pt !== pts[i - 1].pt) marks += `<line x1="${X(pts[i].t).toFixed(1)}" y1="${Tm}" x2="${X(pts[i].t).toFixed(1)}" y2="${H - B}" stroke="${C.violet}" stroke-dasharray="2 3" opacity=".9"/>${big ? `<text x="${(X(pts[i].t) + 4).toFixed(1)}" y="${Tm + 10}" fill="${C.violet}">line ${esc(String(pts[i].pt))}</text>` : ""}`;
    const gapMin = (pts[i].t - pts[i - 1].t) / 60000;
    if (gapMin >= 120) marks += `<rect x="${X(pts[i - 1].t).toFixed(1)}" y="${Tm}" width="${(X(pts[i].t) - X(pts[i - 1].t)).toFixed(1)}" height="${H - Tm - B}" fill="rgba(146,158,178,.06)"/>${big ? `<text x="${((X(pts[i].t) + X(pts[i - 1].t)) / 2).toFixed(1)}" y="${H - B - 6}" text-anchor="middle" fill="${C.context}">no observations for ${Math.round(gapMin)} min</text>` : ""}`;
  }
  const dots = P.map((p, i) => i === P.length - 1 ? `<circle cx="${p[0].toFixed(1)}" cy="${p[1].toFixed(1)}" r="${big ? 9 : 7}" fill="none" stroke="#fff" stroke-opacity=".22"/><circle cx="${p[0].toFixed(1)}" cy="${p[1].toFixed(1)}" r="${big ? 5 : 4}" fill="#fff" stroke="${C.canvas}" stroke-width="1.4" data-i="${i}"/>` : `<circle cx="${p[0].toFixed(1)}" cy="${p[1].toFixed(1)}" r="${big ? 5 : 3.8}" fill="${C.cyan}" stroke="${C.canvas}" stroke-width="1.6" data-i="${i}"/>`).join("");
  const last = pts[pts.length - 1];
  const svg = `<svg class="chart" viewBox="0 0 ${W} ${H}" preserveAspectRatio="${big ? "xMidYMid meet" : "none"}" aria-hidden="true"><defs><linearGradient id="${id}l" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="${C.cyan}"/><stop offset="1" stop-color="${C.violet}"/></linearGradient><linearGradient id="${id}a" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${C.cyan}" stop-opacity=".32"/><stop offset="1" stop-color="${C.cyan}" stop-opacity=".02"/></linearGradient></defs>
    ${grid}${marks}<path d="${area}" fill="url(#${id}a)"/>${dotted}<path d="${d}" fill="none" stroke="url(#${id}l)" stroke-width="${big ? 3 : 2.4}" stroke-linejoin="round" stroke-linecap="round"/>${dotdots}${dots}
    <text x="${(X(pts[0].t)).toFixed(1)}" y="${(Y(val(pts[0])) - 10).toFixed(1)}" fill="${C.context}">First Observed</text>
    <text x="${(X(last.t) - 6).toFixed(1)}" y="${(Y(val(last)) - 10).toFixed(1)}" text-anchor="end" fill="${C.t1}" font-weight="700" font-size="${big ? 13 : 11}">${label(val(last))}</text>
    <line class="cursor" x1="0" y1="${Tm}" x2="0" y2="${H - B}" stroke="${C.t1}" stroke-opacity=".5" style="display:none"/><g class="selpt" style="display:none"><circle class="halo" r="${big ? 13 : 10}" fill="none" stroke="#fff" stroke-opacity=".35"/><circle r="${big ? 5.5 : 4.5}" fill="#fff" stroke="${C.canvas}" stroke-width="1.5"/></g></svg>`;
  for (const k of Object.keys(CHARTS)) if (!document.querySelector(`.oc[data-chart="${k}"]`)) delete CHARTS[k];      // charts no longer on the page are forgotten: every redraw used to leave its points behind
  CHARTS[id] = {pts, P, W, H, view, market, side, other, L, R, Tm, B, events: opts.events || [], tl: !!opts.timeline, label};
  const legend = `<div class="legend"><span><i style="background:${C.cyan}"></i>${view === "line" ? esc(market === "totals" ? "Pinnacle total" : "Pinnacle line for " + shortTeam(side)) : "Pinnacle " + (view === "fair" ? "fair % for " : "price for ") + esc(shortTeam(side))}</span>${dotted ? `<span><i style="background:${C.warn};height:2px;border-top:2px dotted ${C.warn};background:none"></i>${view === "fair" ? "soft-book consensus" : esc(other ? shortTeam(other) : "other side")}</span>` : ""}${marks.includes(C.violet) ? `<span><i style="background:${C.violet}"></i>line changed</span>` : ""}<span class="muted">${pts.length} observations · ${stamp(new Date(t0).toISOString())} to ${stamp(new Date(t1).toISOString())}${view === "odds" ? " · up = shorter price" : ""}</span></div>`;
  return `<div class="oc" data-chart="${id}" tabindex="0" role="img" aria-label="Odds movement for ${esc(side)}: ${pts.length} observations from ${label(val(pts[0]))} to ${label(val(last))}"><div class="octip" role="status"></div>${svg}</div>${opts.legend === false ? "" : legend}${opts.timeline ? timeline(id) : ""}`;
}

// hover + keyboard tooltips for every .oc chart on the page
function showTip(oc, i) {
  const c = CHARTS[oc.dataset.chart]; if (!c) return;
  const x = c.pts[i]; const tip = oc.querySelector(".octip"); const svg = oc.querySelector("svg"); const cur = svg.querySelector(".cursor");
  const px = c.P[i][0] / c.W; const rect = oc.getBoundingClientRect();
  const first = i === 0;
  const src = x.src ? `<div class="muted">Pinnacle updated ${stamp(new Date(x.src).toISOString())}</div>` : "";
  tip.innerHTML = `<b>${c.view === "line" ? esc(String(x.pt)) : fmtAm(amerNum(x.pin))}</b> <span class="muted">Pinnacle${first ? " · first observed" : ""}</span><div>${esc(c.side)}${x.pt != null && c.market !== "h2h" ? " " + esc(String(x.pt)) : ""}</div><div>Implied ${pct(1 / x.pin)} · fair ${pct(x.p)}${x.s != null ? " · soft " + pct(x.s) : ""}</div><div class="muted">Captured ${stamp(new Date(x.t).toISOString())}</div>${src}${x.best ? `<div class="muted">Best book then: ${fmtAm(amerNum(x.best))} (${esc(x.bestBook || "")})</div>` : ""}`;
  tip.style.display = "block";
  const left = Math.min(Math.max(8, px * rect.width - 75), rect.width - 160);
  tip.style.left = left + "px"; tip.style.top = "6px";
  cur.setAttribute("x1", c.P[i][0]); cur.setAttribute("x2", c.P[i][0]); cur.style.display = "";
  oc.dataset.i = i;
}
function hideTip(oc) { const tip = oc.querySelector(".octip"); if (tip) tip.style.display = "none"; const cur = oc.querySelector("svg .cursor"); if (cur) cur.style.display = "none"; }
document.addEventListener("pointermove", e => {
  const oc = e.target.closest && e.target.closest(".oc"); if (!oc) return;
  const c = CHARTS[oc.dataset.chart]; if (!c) return;
  const rect = oc.querySelector("svg").getBoundingClientRect();
  const x = (e.clientX - rect.left) / rect.width * c.W;
  let best = 0, bd = Infinity; c.P.forEach((p, i) => { const d = Math.abs(p[0] - x); if (d < bd) { bd = d; best = i; } });
  showTip(oc, best);
}, {passive: true});
document.addEventListener("pointerleave", e => { const oc = e.target.closest && e.target.closest(".oc"); if (oc) hideTip(oc); }, true);
document.addEventListener("keydown", e => {
  const oc = e.target.closest && e.target.closest(".oc"); if (!oc) return;
  const c = CHARTS[oc.dataset.chart]; if (!c) return;
  let i = Number(oc.dataset.i ?? c.pts.length - 1);
  if (e.key === "ArrowLeft") i = Math.max(0, i - 1); else if (e.key === "ArrowRight") i = Math.min(c.pts.length - 1, i + 1); else if (e.key === "Home") i = 0; else if (e.key === "End") i = c.pts.length - 1; else if (e.key === "Escape") { hideTip(oc); return; } else return;
  e.preventDefault(); showTip(oc, i);
});
document.addEventListener("focusout", e => { const oc = e.target.closest && e.target.closest(".oc"); if (oc && !oc.contains(e.relatedTarget)) hideTip(oc); });

// ---- timeline scrubber: move through the STORED observations; every readout is a stored value or absent
function timeline(id) {
  const c = CHARTS[id]; const n = c.pts.length; const t0 = c.pts[0].t, t1 = c.pts[n - 1].t || t0 + 1;
  const X = t => Math.max(0, Math.min(100, 100 * (t - t0) / Math.max(1, t1 - t0)));
  let lane = c.pts.map(x => `<i class="obs" style="left:${X(x.t).toFixed(2)}%" title="observation ${stamp(new Date(x.t).toISOString())}"></i>`).join("");
  for (let i = 1; i < n; i++) { const gap = (c.pts[i].t - c.pts[i - 1].t) / 60000; if (gap >= 120) lane += `<i class="gap" style="left:${X(c.pts[i - 1].t).toFixed(2)}%;width:${(X(c.pts[i].t) - X(c.pts[i - 1].t)).toFixed(2)}%" title="no observations for ${Math.round(gap)} min"></i>`; }
  lane += (c.events || []).filter(e => e.t >= t0 - 60000 && e.t <= t1 + 60000).map(e => `<i class="${e.kind === "jr" ? "jr" : "dec"}" style="left:${X(e.t).toFixed(2)}%" title="${esc(e.label)}"></i>`).join("");
  return `<div class="tl" data-tl="${id}"><div class="tlh"><span class="tlstate"><b>Latest Observation</b> · ${esc(stamp(new Date(t1).toISOString()))}</span><button type="button" class="btn ghost sm" ${act("chart.latest", id)} hidden>Return To Latest</button></div>
    <div class="lane" aria-hidden="true">${lane}</div>
    <input type="range" min="0" max="${n - 1}" value="${n - 1}" step="1" data-input="chart.scrub" data-arg="${attr(id)}" aria-label="Move through stored observations" aria-valuetext="${esc(stamp(new Date(t1).toISOString()))}">
    <div class="ro"></div>
    <div class="tlk"><span><i style="background:var(--t3);border-radius:50%"></i>observation</span><span><i style="background:${C.violet};transform:rotate(45deg)"></i>saved decision</span><span><i style="background:${C.warn};border-radius:50%"></i>journal entry</span><span><i style="background:repeating-linear-gradient(90deg,rgba(146,158,178,.6) 0 3px,transparent 3px 5px)"></i>gap in coverage</span></div></div>`;
}
export function scrubTo(id, i, el) {
  const c = CHARTS[id]; if (!c) return;
  const box = el || document.querySelector(`[data-tl="${id}"]`); if (!box) return;
  i = Math.max(0, Math.min(c.pts.length - 1, Number(i)));
  const x = c.pts[i]; const latest = i === c.pts.length - 1;
  const oc = box.previousElementSibling?.classList?.contains("legend") ? box.previousElementSibling.previousElementSibling : box.previousElementSibling;
  const svg = oc && oc.querySelector("svg"); const g = svg && svg.querySelector(".selpt");
  if (g) { g.style.display = latest ? "none" : ""; g.setAttribute("transform", `translate(${c.P[i][0].toFixed(1)},${c.P[i][1].toFixed(1)})`); }
  if (oc) { if (latest) hideTip(oc); else showTip(oc, i); }
  const range = box.querySelector("input[type=range]"); if (range && Number(range.value) !== i) range.value = i;
  if (range) range.setAttribute("aria-valuetext", stamp(new Date(x.t).toISOString()));
  box.querySelector("[data-act='chart.latest']").hidden = latest;
  const prev = i > 0 ? c.pts[i - 1] : null; const gapMin = prev ? (x.t - prev.t) / 60000 : 0;
  box.querySelector(".tlstate").innerHTML = latest ? `<b>Latest Observation</b> · ${esc(stamp(new Date(x.t).toISOString()))}` : `<span class="histbadge">Historical</span> observation ${i + 1} of ${c.pts.length} · ${esc(when(new Date(x.t).toISOString()))}`;
  // the decision recorded at or before this observation (never a later one), and journal entries up to it
  const decs = (c.events || []).filter(e => e.kind === "dec" && e.t <= x.t + 1000).sort((a, b) => b.t - a.t);
  const d = decs[0]; const jr = (c.events || []).filter(e => e.kind === "jr" && e.t <= x.t + 1000).length;
  const after = (c.events || []).filter(e => e.kind === "dec" && e.t > x.t + 1000).length;
  box.querySelector(".ro").innerHTML = `<div><b>Captured</b><span>${esc(stamp(new Date(x.t).toISOString()))}</span></div><div><b>Pinnacle Updated</b><span>${x.src ? esc(stamp(new Date(x.src).toISOString())) : "not reported"}</span></div>
    <div><b>Pinnacle Price</b><span>${x.pin ? fmtAm(amerNum(x.pin)) + " (" + pct(1 / x.pin) + ")" : "N/A"}</span></div><div><b>No-Vig</b><span>${pct(x.p)}</span></div><div><b>Soft Consensus</b><span>${x.s != null ? pct(x.s) : "not stored"}</span></div>
    ${x.pt != null ? `<div><b>Line</b><span>${esc(String(x.pt))}</span></div>` : ""}<div><b>Best Book Then</b><span>${x.best ? fmtAm(amerNum(x.best)) + " · " + esc(x.bestBook || "") : "not stored"}</span></div>
    <div><b>Recorded Eligibility</b><span>${d ? `${esc(ELIG_LABEL[d.data.eligibility] || d.data.eligibility)} · ${esc(stamp(new Date(d.t).toISOString()))}${d.data.stake ? " · stake $" + d.data.stake : ""}` : "no decision saved at or before this observation"}</span></div>
    ${jr ? `<div><b>Journal</b><span>${jr} entr${jr === 1 ? "y" : "ies"} by then</span></div>` : ""}${after && !latest ? `<div><b>Later</b><span>${after} decision${after === 1 ? "" : "s"} after this point (not shown)</span></div>` : ""}
    ${gapMin >= 120 ? `<div><b>Coverage</b><span class="warn">gap of ${Math.round(gapMin)} min before this observation</span></div>` : ""}`;
}
on("chart.scrub", (id, el) => scrubTo(id, el.value, el.closest(".tl")));
on("chart.latest", id => scrubTo(id, Infinity));
/** Fill the readout of every timeline inside `root` (call after inserting chart HTML). */
export function initTimelines(root = document) { root.querySelectorAll("[data-tl]").forEach(box => scrubTo(box.dataset.tl, Infinity, box)); }

/** Per-game bars against a threshold. `success` decides which side counts as green (over or under). Pushes are neutral. */
export function barChart(bars, line, opts = {}) {
  const W = opts.W || 760, H = opts.H || 230, L = 44, R = 10, Tm = 18, B = 44;
  if (!bars || !bars.length) return `<div class="empty">No games in this sample.</div>`;
  const success = opts.success || "over";
  const vals = bars.map(b => b.value);
  const rawHi = Math.max(...vals, line != null ? line : 0, 1) * 1.18;
  const step = niceStep(rawHi / 4); const hi = Math.ceil(rawHi / step) * step;
  const n = bars.length, slot = (W - L - R) / n, bw = Math.max(4, Math.min(34, slot * 0.68));
  const Y = v => Tm + (H - Tm - B) * (1 - v / hi);
  const yl = line != null ? Y(line) : null;
  let g = ""; for (let v = 0; v <= hi + 1e-9; v += step) g += `<line x1="${L}" y1="${Y(v).toFixed(1)}" x2="${W - R}" y2="${Y(v).toFixed(1)}" stroke="${C.line}"/><text x="4" y="${(Y(v) + 4).toFixed(1)}">${step % 1 ? v.toFixed(1) : v}</text>`;
  const every = n <= 14 ? 1 : (n <= 28 ? 2 : (n <= 45 ? 3 : 5));
  const fs = n <= 14 ? 10 : 9;
  const colOf = b => { if (line == null) return C.blue; if (b.hit == null) return C.t3; const good = success === "over" ? b.hit === true : b.hit === false; return good ? C.good : C.bad; };
  const rects = bars.map((b, i) => { const x = L + slot * i + (slot - bw) / 2; const y = Y(b.value); const col = colOf(b);
    const title = `${dshort(b.date)} ${b.home === false ? "@" : "vs"} ${b.opponent || ""}: ${b.value}${line != null ? " (line " + line + ")" : ""}${b.meta?.result ? " · " + b.meta.result : ""}${b.push ? " · push" : ""}`;
    return `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${bw.toFixed(1)}" height="${Math.max(1, (H - B - y)).toFixed(1)}" rx="3" fill="${col}" opacity=".92"><title>${esc(title)}</title></rect>
      ${bw >= 9 ? `<text class="v" x="${(x + bw / 2).toFixed(1)}" y="${(y - 4).toFixed(1)}" text-anchor="middle" font-size="${fs}">${b.value % 1 ? b.value.toFixed(1) : b.value}</text>` : ""}
      ${(i % every === (n - 1) % every) ? `<text x="${(x + bw / 2).toFixed(1)}" y="${H - B + 13}" text-anchor="middle" font-size="${fs}">${esc(dshort(b.date))}</text><text x="${(x + bw / 2).toFixed(1)}" y="${H - B + 25}" text-anchor="middle" fill="${C.t3}" font-size="${fs}">${esc((b.home === false ? "@" : "") + abbr(b.opponent))}</text>` : ""}`; }).join("");
  const lineEl = yl != null ? `<line x1="${L}" y1="${yl.toFixed(1)}" x2="${W - R}" y2="${yl.toFixed(1)}" stroke="${C.t1}" stroke-dasharray="6 4" stroke-width="1.5" opacity=".9"/><text x="${L + 4}" y="${(yl - 5).toFixed(1)}" fill="${C.t1}" font-weight="700">line ${line}</text>` : "";
  return `<div class="bars"><svg viewBox="0 0 ${W} ${H}" width="100%" preserveAspectRatio="xMidYMid meet" style="display:block" role="img" aria-label="${esc(n + " games against line " + line)}">${g}${lineEl}${rects}</svg></div>`;
}

export function pnlChart(pts, period, opts = {}) {
  const W = 760, H = 250, L = 54, R = 14, Tm = 14, B = 34;
  if (!pts.length) return `<div class="empty">No settled bets in this range yet.</div>`;
  const sel = opts.selected || null; const interactive = !!opts.action;
  const hit = (p, extra = "") => interactive ? `${act(opts.action, p.label)} data-period="${esc(p.label)}" tabindex="0" role="button" aria-label="${esc(p.label)}: ${money(p.v, 2)}" ${extra}` : "";
  const vals = pts.map(p => p.v); let lo = Math.min(0, ...vals), hi = Math.max(0, ...vals); if (hi === lo) { hi += 10; lo -= 10; } const pad = (hi - lo) * 0.12; lo -= pad; hi += pad;
  const n = pts.length; const X = i => L + (W - L - R) * (n > 1 ? i / (n - 1) : 0.5), Y = v => Tm + (H - Tm - B) * (1 - (v - lo) / (hi - lo)); const y0 = Y(0);
  let grid = ""; const step = niceStep((hi - lo) / 5); for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) grid += `<line x1="${L}" y1="${Y(v).toFixed(1)}" x2="${W - R}" y2="${Y(v).toFixed(1)}" stroke="${C.line}"/><text x="4" y="${(Y(v) + 4).toFixed(1)}">${money(v)}</text>`;
  const labels = pts.filter((_, i) => n <= 8 || i % Math.ceil(n / 8) === 0 || i === n - 1).map(p => `<text x="${X(pts.indexOf(p)).toFixed(1)}" y="${H - 10}" text-anchor="middle">${esc(dshort(p.label.length === 7 ? p.label + "-01" : p.label))}</text>`).join("");
  if (period === "all") {
    const line = pts.map((p, i) => (i ? "L" : "M") + X(i).toFixed(1) + "," + Y(p.v).toFixed(1)).join(" ");
    const area = `M${X(0).toFixed(1)},${y0.toFixed(1)} ` + pts.map((p, i) => "L" + X(i).toFixed(1) + "," + Y(p.v).toFixed(1)).join(" ") + ` L${X(n - 1).toFixed(1)},${y0.toFixed(1)} Z`;
    const id = gid();
    return `<svg viewBox="0 0 ${W} ${H}" width="100%" preserveAspectRatio="xMidYMid meet" class="chart" style="display:block" role="img" aria-label="Cumulative profit"><defs><clipPath id="${id}a"><rect x="0" y="0" width="${W}" height="${y0.toFixed(1)}"/></clipPath><clipPath id="${id}b"><rect x="0" y="${y0.toFixed(1)}" width="${W}" height="${H}"/></clipPath><linearGradient id="${id}g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${C.good}" stop-opacity=".5"/><stop offset="1" stop-color="${C.good}" stop-opacity=".03"/></linearGradient><linearGradient id="${id}r" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${C.bad}" stop-opacity=".03"/><stop offset="1" stop-color="${C.bad}" stop-opacity=".5"/></linearGradient></defs>
      ${grid}<line x1="${L}" y1="${y0.toFixed(1)}" x2="${W - R}" y2="${y0.toFixed(1)}" stroke="${C.t3}" stroke-dasharray="4 4"/>
      <path d="${area}" fill="url(#${id}g)" clip-path="url(#${id}a)"/><path d="${area}" fill="url(#${id}r)" clip-path="url(#${id}b)"/>
      <path d="${line}" fill="none" stroke="${C.t1}" stroke-width="2.4" stroke-linejoin="round"/>
      ${pts.map((p, i) => `<circle class="ppt ${sel === p.label ? "selected" : ""}" cx="${X(i).toFixed(1)}" cy="${Y(p.v).toFixed(1)}" r="${sel === p.label ? 5 : (i === pts.length - 1 ? 4.5 : 3)}" fill="${i === pts.length - 1 && sel !== p.label ? "#fff" : (p.v >= 0 ? C.good : C.bad)}" stroke="${C.canvas}" stroke-width="1.5" ${hit(p)}><title>${esc(p.label)}: ${money(p.v, 2)}</title></circle>`).join("")}${labels}</svg>`;
  }
  const slot = (W - L - R) / n, bw = Math.max(6, Math.min(40, slot * 0.7));
  return `<svg viewBox="0 0 ${W} ${H}" width="100%" preserveAspectRatio="xMidYMid meet" class="chart" style="display:block" role="img" aria-label="Profit per period">${grid}<line x1="${L}" y1="${y0.toFixed(1)}" x2="${W - R}" y2="${y0.toFixed(1)}" stroke="${C.t3}"/>
    ${pts.map((p, i) => { const x = L + slot * i + (slot - bw) / 2; const y = Y(p.v); const top = Math.min(y, y0), h = Math.abs(y - y0); return `<rect class="pbar ${sel === p.label ? "selected" : ""}" x="${x.toFixed(1)}" y="${top.toFixed(1)}" width="${bw.toFixed(1)}" height="${Math.max(1, h).toFixed(1)}" rx="3" fill="${p.v >= 0 ? C.good : C.bad}" opacity="${sel && sel !== p.label ? ".45" : ".9"}" ${hit(p)}><title>${esc(p.label)}: ${money(p.v, 2)}</title></rect>`; }).join("")}${labels}</svg>`;
}

export const seqStrip = (seq, good) => `<div class="seqstrip" aria-hidden="true">${(seq && seq.length ? seq : Array(10).fill("-")).map(x => `<i class="${x === "-" ? "" : (good.includes(x) ? "w" : "l")}"></i>`).join("")}</div>`;

// ---- strike zones
export function heatColor(h) { if (h == null) return "#1a1f2b"; const stops = [[0, [63, 75, 216]], [0.5, [109, 74, 156]], [1, [184, 57, 45]]]; let a = stops[0], b = stops[stops.length - 1]; for (let i = 0; i < stops.length - 1; i++) { if (h >= stops[i][0] && h <= stops[i + 1][0]) { a = stops[i]; b = stops[i + 1]; break; } } const t = (h - a[0]) / ((b[0] - a[0]) || 1); const c = a[1].map((v, i) => Math.round(v + (b[1][i] - v) * t)); return `rgb(${c[0]},${c[1]},${c[2]})`; }
export function zoneSvg(cells, isBatter, stand) {
  const W = 380, H = 290, x0 = stand === "R" ? 118 : 12, y0 = 20, Sz = 250, inset = 52, cs = (Sz - 2 * inset) / 3;
  const val = c => isBatter ? (c.avg != null ? c.avg.toFixed(3).replace(/^0/, "") : "N/A") : ((100 * c.pct).toFixed(1) + "%");
  const rect = (x, y, w, h, c, big, anchor, tx, ty) => `<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${heatColor(c.heat)}" stroke="${C.canvas}" stroke-width="${big ? 2 : 1.5}" rx="${big ? 6 : 2}"><title>${esc(c.label || "")}</title></rect><text x="${tx}" y="${ty}" text-anchor="${anchor}" class="v ${big ? "ov" : ""}">${val(c)}</text><text x="${tx}" y="${ty + 15}" text-anchor="${anchor}" class="c ${big ? "oc" : ""}">${esc(c.label || "")}</text>`;
  const q = Sz / 2;
  let g = "";
  g += rect(x0, y0, q, q, cells["11"], true, "start", x0 + 14, y0 + 30);
  g += rect(x0 + q, y0, q, q, cells["12"], true, "end", x0 + Sz - 14, y0 + 30);
  g += rect(x0, y0 + q, q, q, cells["13"], true, "start", x0 + 14, y0 + Sz - 24);
  g += rect(x0 + q, y0 + q, q, q, cells["14"], true, "end", x0 + Sz - 14, y0 + Sz - 24);
  [1, 2, 3, 4, 5, 6, 7, 8, 9].forEach((z, i) => { const cx = x0 + inset + (i % 3) * cs, cy = y0 + inset + Math.floor(i / 3) * cs; g += rect(cx, cy, cs, cs, cells[String(z)], false, "middle", cx + cs / 2, cy + cs / 2 - 2); });
  g += `<rect x="${x0 + inset}" y="${y0 + inset}" width="${cs * 3}" height="${cs * 3}" fill="none" stroke="${C.canvas}" stroke-width="2.5"/>`;
  const sil = stand === "R" ? silhouette(2, y0 + 34, 1) : silhouette(W - 2, y0 + 34, -1);
  return `<svg viewBox="0 0 ${W} ${H}" width="100%" preserveAspectRatio="xMidYMid meet" style="display:block;max-width:420px;margin:0 auto" role="img" aria-label="Strike zone heat map">${sil}${g}</svg>`;
}
function silhouette(x, y, dir) {
  const f = C.line;
  return `<g transform="translate(${x},${y}) scale(${dir * 0.92},0.92)" fill="${f}" stroke="none" opacity=".95"><circle cx="44" cy="18" r="15"/><path d="M28 34 C18 42 12 60 14 86 L20 150 C22 170 20 190 26 230 L44 230 L44 160 L56 160 L60 230 L78 230 L74 150 C80 120 84 92 74 62 C66 44 52 34 28 34 Z"/><path d="M62 60 L96 42 L104 52 L70 76 Z"/><path d="M92 44 L124 -12" stroke="${f}" stroke-width="9" stroke-linecap="round"/></g>`;
}
