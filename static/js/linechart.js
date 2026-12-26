// ============================================================================
// linechart: the line movement chart (Apache ECharts 6.1, bundled in /static/vendor/echarts).
// One question, at a glance: is this venue lagging the market, or has the market itself moved?
//   * Two lines on a PROBABILITY axis and nothing else: the selected venue's break-even (solid) against the no-vig reference
//     (dashed), the gap between them shaded, each line's last price pinned at the right edge, and one callout with the
//     panel's own edge and net EV. Every other sportsbook and the other side are in the Table (Aidan, 25 December 2026:
//     "chart is too cluttered").
//     The axis is labelled in the unit the reader chose (American, decimal or probability); American odds jump at plus and
//     minus 100, so they are only ever labels on the probability scale, never the scale.
//   * Quotes are steps. A quote holds from one observation to the next. Where the feed has no observation (the venue was
//     absent or suspended at a capture, or the captures themselves stop for a silent stretch) a step in the line's own
//     style joins the last price seen to the next one (Aidan's word, 24 December 2026: joined, and solid). The crosshair
//     says "no observation" inside that stretch and the Table gives its length.
//   * Time runs true: the axis is real time, so a silent hour is as wide as a busy one.
//   * The crosshair (a box inside the plot in the panel, the reading line above it elsewhere) reads the value each line shows at that moment (its last stored observation there, with the time of
//     the observation), and the gap between the venue and the reference there.
//   * A journal entry is marked at its own price and time, not on the venue's line.
//   * The same observations are a table, for a screen reader and for a reader who wants the figures.
// Every plotted number is a record of /api/pricepath (quotes as stored, the no-vig benchmark as computed by the engine);
// the marks and the sentence under the chart come from /api/panel. Nothing is smoothed, interpolated or estimated here.
// ============================================================================
import {C, S, esc, api, fmtAm, amerNum, bookName, bookShort, stamp, prefs, setPref, evPct, pts, minus} from "./core.js";

const SILENT = 2;             // a stretch between captures longer than twice the typical gap is silence: the lines stop there
const WINDOWS = [["1h", "1H", 3600e3], ["6h", "6H", 6 * 3600e3], ["24h", "24H", 24 * 3600e3], ["all", "All", Infinity]];
const UNITS = [["american", "American"], ["decimal", "Decimal"], ["prob", "%"]];
const CACHE = {}, LIVE = new Map();
let lib = null, cacheScan = null;

const ms = iso => new Date(iso).getTime();
const eq = (a, b) => (a == null && b == null) || (a != null && b != null && Math.abs(a - b) < 1e-9);
const unit = () => UNITS.some(([k]) => k === prefs().oddsUnit) ? prefs().oddsUnit : "american";
/** A probability in the reader's unit. The only place a plotted value is rounded. */
export const fmtP = (p, u = unit()) => p == null ? "no observation" : (u === "prob" ? (100 * p).toFixed(1) + "%" : (u === "decimal" ? (1 / p).toFixed(2) : fmtAm(amerNum(1 / Math.min(0.995, Math.max(0.005, p))))));
const pp = d => d == null ? "" : (d >= 0 ? "+" : "\u2212") + Math.abs(100 * d).toFixed(1) + " pp";

function loadLib() {
  return lib || (lib = new Promise((res, rej) => {
    const s = document.createElement("script"); s.src = "../static/vendor/echarts/echarts.min.js";
    s.onload = () => res(window.echarts); s.onerror = () => { lib = null; rej(new Error("The chart library did not load.")); };
    document.head.append(s);
  }));
}
export const fetchOnce = url => { const scan = S.status?.scan_id ?? null; if (cacheScan !== scan) { for (const k of Object.keys(CACHE)) delete CACHE[k]; cacheScan = scan; } return CACHE[url] || (CACHE[url] = api(url).catch(e => { delete CACHE[url]; throw e; })); };
export const panelUrl = (key, venue) => `/api/panel?selection_key=${encodeURIComponent(key)}${venue ? "&venue=" + encodeURIComponent(venue) : ""}`;
const pathUrl = (id, market, side) => `/api/pricepath/${encodeURIComponent(id)}?market=${encodeURIComponent(market)}&side=${encodeURIComponent(side)}`;

/** The observations of one series as runs: a run is a stretch of consecutive captures, none silent, at each of which the
 *  series had a value. Inside a run a value holds to the next observation (a step); between runs nothing is drawn. */
export function runsOf(caps, at, silentMs) {
  const runs = []; let cur = null;
  caps.forEach((t, i) => {
    const v = at(t);
    if (v == null || (i > 0 && t - caps[i - 1] > silentMs)) cur = null;
    if (v == null) return;
    if (!cur) runs.push(cur = []);
    cur.push({t, v});
  });
  return runs;
}
/** Everything the chart, the crosshair and the table read, built once from the stored records. */
export function buildModel(rec, other, venue, line) {
  const caps = rec.captures.map(ms);
  const gaps = caps.slice(1).map((t, i) => t - caps[i]).filter(g => g > 60e3).sort((a, b) => a - b);
  const typical = gaps.length ? gaps[Math.floor(gaps.length / 2)] : 0;
  const silentMs = typical ? SILENT * typical : Infinity;
  const ref = new Map(), oth = new Map(), ven = new Map(), sus = [];
  for (const p of rec.benchmark?.points || []) if (eq(p.point, line)) ref.set(ms(p.ts), p.fair);
  for (const p of other?.benchmark?.points || []) if (eq(p.point, line == null ? null : -line) || eq(p.point, line)) oth.set(ms(p.ts), p.fair);
  if (venue) for (const q of rec.quotes) if (q.book === venue && eq(q.point, line)) { if (q.status === "open" && q.break_even != null) ven.set(ms(q.ts), {v: q.break_even, q}); else sus.push(ms(q.ts)); }
  // every other sportsbook with a stored quote on this line gets its own series (the reference's own book is the no-vig line)
  const refBook = rec.benchmark?.source || "pinnacle", books = new Map();
  for (const q of rec.quotes) if (q.book !== venue && q.book !== refBook && eq(q.point, line) && q.status === "open" && q.break_even != null) (books.get(q.book) || books.set(q.book, new Map()).get(q.book)).set(ms(q.ts), q.break_even);
  const series = [
    {key: "ref", id: "ref", name: rec.benchmark?.label || "Pinnacle no-vig", short: "No-vig", runs: runsOf(caps, t => ref.get(t) ?? null, silentMs)},
    ...(venue ? [{key: "venue", id: "venue", name: bookName(venue), short: bookShort(venue), runs: runsOf(caps, t => ven.get(t)?.v ?? null, silentMs)}] : []),
    ...[...books].map(([b, at]) => ({key: "book", id: "book:" + b, name: bookName(b), short: bookShort(b), runs: runsOf(caps, t => at.get(t) ?? null, silentMs)})),
    {key: "other", id: "other", name: "Other side", short: "Other side", runs: runsOf(caps, t => oth.get(t) ?? null, silentMs)},
  ].filter(s => s.runs.length);
  /** The value a series showed at time t: its last observation at or before t inside the run that covers t, else nothing. */
  const valueAt = (s, t) => { for (const r of s.runs) if (t >= r[0].t && t <= r[r.length - 1].t) { let v = null; for (const o of r) { if (o.t <= t) v = o.v; else break; } return v; } return null; };
  const mirror = oth.size > 0 && [...oth].every(([t, v]) => !ref.has(t) || Math.abs(v + ref.get(t) - 1) < 1e-6);      // a two-way market: the other side says nothing this side does not
  return {caps, series, valueAt, mirror, suspended: sus, t0: caps[0], t1: caps[caps.length - 1], silentMs, quoteAt: t => ven.get(t)?.q || null};
}

/** The markup: a slot the chart mounts into. key = event|market|side; opts: venue, line, panelKey (the selection key for marks), h. */
export function lineSlot(key, opts = {}) {
  return `<div class="lc" data-lc="${esc(key)}" data-lc-opts="${esc(JSON.stringify(opts))}"><div class="lc-plot" style="height:${opts.h || 200}px"><div class="skeleton" style="height:100%"></div></div></div>`;
}
export function mountLines(root = document) { root.querySelectorAll("[data-lc]").forEach(el => { if (!el.dataset.lcOn && el.offsetParent) { el.dataset.lcOn = "1"; mount(el).catch(e => { el.innerHTML = `<div class="muted small" role="alert">The chart could not be drawn: ${esc(e.message || String(e))}</div>`; }); } }); }
export function unmountLines(root = document) { for (const [el, kill] of LIVE) if (!document.contains(el) || root.contains(el)) { kill(); LIVE.delete(el); } }

async function mount(el) {
  unmountLines(document.createElement("div"));                    // drop charts whose slot has left the page
  const [id, market, side] = el.dataset.lc.split("|"); const o = JSON.parse(el.dataset.lcOpts || "{}");
  const [rec, panel] = await Promise.all([fetchOnce(pathUrl(id, market, side)), o.panelKey ? fetchOnce(panelUrl(o.panelKey, o.panelVenue)).catch(() => null) : null]);
  const mv = panel?.movement || null;
  const otherName = mv?.other_side || o.other || null;
  const other = otherName ? await fetchOnce(pathUrl(id, market, otherName)).catch(() => null) : null;
  const line = o.line !== undefined ? o.line : rec.default_line;
  const m = buildModel(rec, other, o.venue || null, line);
  // what is drawn: the venue against the reference, and nothing else (Aidan, 25 December 2026: "chart is too cluttered").
  // Every other sportsbook and the other side are a press away, in the Table.
  const ref = m.series.find(s => s.key === "ref") || null, ven = m.series.find(s => s.key === "venue") || null;
  const shown = [ref, ven].filter(Boolean); if (!shown.length && m.series.length) shown.push(m.series[0]);
  const more = m.series.length - shown.length;
  const obs = shown.reduce((n, s) => n + s.runs.reduce((k, r) => k + r.length, 0), 0);
  if (!m.caps.length || !shown.length) { el.innerHTML = `<div class="muted small">No stored observations for this line yet. The chart fills in as scans continue.</div>`; return; }
  const firstOf = s => s.runs[0][0], lastOf = s => s.runs[s.runs.length - 1].slice(-1)[0];
  const win = obs < 2 ? [] : WINDOWS.filter(([, , w]) => w === Infinity || (m.t1 - Math.min(...shown.map(x => firstOf(x).t)) > w && m.caps.filter(t => t >= m.t1 - w).length >= 2));
  const state = {table: false};
  // one line of summary: where the led line opened, where it stands, and how far it moved. Both ends are stored observations.
  // "now" is said only when the last observation is the latest capture; an older one is "last seen", with its time. One observation is not a move.
  const led = ven || shown[0], end0 = lastOf(led), moved = end0.v - firstOf(led).v, ledN = led.runs.reduce((k, r) => k + r.length, 0), old = end0.t < m.t1;
  const seen = old ? stamp(new Date(end0.t).toISOString()) + (m.suspended.some(t => t > end0.t) ? ", suspended since" : ", no observation since") : "";
  const demo = rec.data_label === "demo" ? " Synthetic demo data." : "";
  const sum = ledN < 2 ? `${esc(led.short)} <b>${esc(fmtP(end0.v))}</b> \u00b7 one observation, no move yet`
    : `${esc(led.short)} open <b>${esc(fmtP(firstOf(led).v))}</b> \u2192 ${old ? "last seen" : "now"} <b>${esc(fmtP(end0.v))}</b>${old ? " " + esc(seen) : ""} \u00b7 <span title="Change in the break-even probability, in percentage points">move <b>${esc(pp(moved))}</b></span>`;      // "move" keeps the bar on one row; the label under the pointer and the screen reader text say what moved
  const said = ledN < 2 ? `${led.name} has one observation, ${fmtP(end0.v)}.` : `${led.name} opened at ${fmtP(firstOf(led).v)} and ${old ? `was last seen at ${fmtP(end0.v)}, ${seen}` : `stands at ${fmtP(end0.v)}`}; its break-even moved ${pp(moved)}.`;
  const cls = s => s.key === "ref" || s.key === "venue" ? s.key : "bk";
  el.innerHTML = `<div class="lc-bar"><span class="lc-sum">${sum}</span><span class="grow"></span>
      ${win.length > 1 ? `<div class="seg sm" role="group" aria-label="Time window">${win.map(([k, l]) => `<button type="button" data-lc-win="${k}" aria-pressed="${k === "all"}">${l}</button>`).join("")}</div>` : ""}
      ${o.compact ? "" : `<div class="seg sm" role="group" aria-label="Price unit">${UNITS.map(([k, l]) => `<button type="button" data-lc-unit="${k}" aria-pressed="${k === unit()}">${l}</button>`).join("")}</div>`}
      <button type="button" class="btn link" data-lc-table aria-expanded="false">Table</button></div>
    <div class="lc-plot" style="height:${o.h || 200}px" role="img" aria-label="${esc(`Line movement chart: ${shown.map(s => s.name).join(" against ")}. ${said}${demo} ${mv?.sentence || ""} The Table button shows every observation${more ? ` and ${more} more lines` : ""}.`)}"></div>
    ${mv?.sentence ? `<p class="lc-say">${esc(mv.sentence)}</p>` : ""}
    <div class="lc-tbl" hidden>${tableHtml(m, rec, false)}</div>`;
  const plot = el.querySelector(".lc-plot");
  // the legend sits in a strip at the top of the plot, so the bar above keeps the one row it had
  const legend = `<div class="lc-read">` + shown.map(s => `<span class="lc-k ${cls(s)}"><i></i>${esc(s.short)}</span>`).join("") + (more ? `<span class="lc-t" title="${more} more lines, in the Table">+${more}<span class="${o.compact ? "sr-only" : ""}"> ${o.compact ? "more lines, in the Table" : "in Table"}</span></span>` : "") + (rec.data_label === "demo" ? `<span class="lc-t">Synthetic demo data</span>` : "") + `</div>`;
  if (obs < 2) { plot.innerHTML = `<div class="muted small">One observation so far: ${esc(shown.map(s => s.short + " " + fmtP(s.runs[0][0].v)).join(", "))}. A line needs two.${demo}</div>`; plot.removeAttribute("role"); plot.removeAttribute("aria-label"); plot.style.height = "auto"; wire(); return; }
  const E = await loadLib();
  const T0 = Math.min(...shown.map(s => firstOf(s).t));                                    // the axis starts where the drawn lines start, not at a capture that only another book has
  const span = Math.max(60e3, m.t1 - T0), padMs = span * 0.04;                          // the time axis is real time, so a silent hour is as wide as a busy one
  const font = getComputedStyle(document.body).fontFamily;
  const narrow = plot.clientWidth < 420;                                                  // a phone: the end labels carry the price alone, the legend names the lines
  const GRID = {left: 46, right: narrow ? 60 : 108, top: 28, bottom: 24};                 // room for the price scale (left), the end labels (right) and the time labels (bottom)
  plot.style.setProperty("--lc-r", GRID.right + 4 + "px");
  const entries = (mv?.marks || []).filter(k => k.kind === "entry" && k.prob != null);      // an entry is drawn at its own price, so the scale must hold it
  const vs = shown.flatMap(s => s.runs.flat().map(x => x.v)).concat(entries.map(k => k.prob)), lo = Math.min(...vs), hi = Math.max(...vs), half = Math.max(0.01, 0.6 * (hi - lo));
  const STYLE = {ref: {color: C.t2, width: 2, type: "dashed", chip: C.selected, ink: C.t1, edge: C.line2}, venue: {color: C.cyan, width: 2.5, type: "solid", chip: C.cyan, ink: C.onBright, edge: C.cyan}};
  const styleOf = s => STYLE[s.key] || {...STYLE.ref, color: C.t1, type: "solid"};      // a line that is neither: solid, as its key in the legend is
  // one line per series. A value holds to the next observation (a step). Where the feed had no observation the pieces are
  // joined by a step in the line's own style (the last price seen, then the next one); the crosshair and the Table say
  // nothing was seen. Only the last observation carries a dot, and its price is pinned at the right edge.
  const lines = shown.flatMap(s => {
    const st = styleOf(s), end = lastOf(s);
    const data = s.runs.flatMap((r, ri) => [...r.map(x => ({value: [x.t, x.v], symbolSize: x === end ? 8 : 0})), ...(ri < s.runs.length - 1 ? [[r[r.length - 1].t + 1, null]] : [])]);
    const joins = s.runs.slice(1).flatMap((r, ri) => { const a = s.runs[ri][s.runs[ri].length - 1]; return [[a.t, a.v], [r[0].t, r[0].v], [r[0].t + 1, null]]; });
    const base = {type: "line", step: "end", connectNulls: false, silent: true, itemStyle: {color: st.color}, lineStyle: {color: st.color, width: st.width, type: st.type}};
    return [{...base, id: s.id, name: s.name, data, symbol: "circle", showSymbol: true, showAllSymbol: true, z: s.key === "venue" ? 5 : 4,
        endLabel: {show: true, formatter: () => (narrow ? "" : s.short + "  ") + fmtP(end.v), color: st.ink, backgroundColor: st.chip, borderColor: st.edge, borderWidth: 1, borderRadius: 4, padding: [3, 6], fontFamily: font, fontSize: 11, fontWeight: 600, distance: 8}},
      ...(joins.length ? [{...base, id: s.id + "-join", data: joins, symbol: "none", z: 2}] : [])];
  });
  // the gap between the two lines, shaded only where both were observed: green where the venue's break-even is under the
  // reference, red where it is over. The sign is written in the callout and in the crosshair, never left to the colour.
  const stamps = [...new Set(shown.flatMap(s => s.runs.flat().map(x => x.t)))].sort((a, b) => a - b);
  const shade = [];
  if (ref && ven) for (let i = 0; i < stamps.length - 1; i++) {
    const a = stamps[i], b = stamps[i + 1], mid = (a + b) / 2, r = m.valueAt(ref, a), v = m.valueAt(ven, a);
    if (r == null || v == null || m.valueAt(ref, mid) == null || m.valueAt(ven, mid) == null || r === v) continue;      // a silent stretch has no gap to shade
    const prev = shade[shade.length - 1];
    if (prev && prev.b === a && prev.r === r && prev.v === v) prev.b = b; else shade.push({a, b, r, v});
  }
  const areas = shade.map(x => [{xAxis: x.a, yAxis: Math.min(x.r, x.v), itemStyle: {color: x.r > x.v ? C.good : C.bad, opacity: 0.14}}, {xAxis: x.b, yAxis: Math.max(x.r, x.v)}]);
  // the one mark kept: a journal entry, at its own price and time. The reference's first sight, its moves and its close are in the sentence under the chart.
  // ponytail: an entry made outside the charted span is held at the nearest end of the time axis; widen the axis if entries far from any capture matter
  const marks = entries.map(k => ({value: [Math.max(T0, Math.min(m.t1, ms(k.ts))), k.prob], symbol: "circle", symbolSize: 10, itemStyle: {color: C.volt},
    label: {show: true, position: "left", formatter: () => "entry", color: C.t2, fontFamily: font, fontSize: 11, distance: 6, textBorderColor: C.canvas, textBorderWidth: 3}}));
  const view = {min: T0 - padMs, max: m.t1 + padMs};                                   // the time range on screen: the window buttons change it
  const tick = v => new Date(v).toLocaleString([], view.max - view.min > 20 * 3600e3 ? {weekday: "short", hour: "numeric"} : {hour: "numeric", minute: "2-digit"});
  const chart = E.init(plot, null, {renderer: "canvas"});
  plot.insertAdjacentHTML("beforeend", legend);
  chart.setOption({animation: false, textStyle: {fontFamily: font}, axisPointer: {triggerOn: "mousemove|click"},
    grid: {...GRID, containLabel: false},
    xAxis: {type: "time", min: view.min, max: view.max, splitNumber: narrow ? 3 : 4, axisLine: {show: true, lineStyle: {color: C.line, opacity: 0.45}}, axisTick: {show: false}, splitLine: {show: false}, axisLabel: {color: C.t3, fontSize: 12, formatter: tick, hideOverlap: true},
      axisPointer: {show: true, type: "line", snap: false, triggerTooltip: false, lineStyle: {color: C.line2, type: "dashed"}, label: {show: !o.compact, formatter: p => stamp(new Date(p.value).toISOString()), backgroundColor: C.selected, color: C.t1, fontFamily: font, fontSize: 12}}},
    yAxis: {type: "value", position: "left", min: (lo + hi) / 2 - half, max: (lo + hi) / 2 + half, splitNumber: 4, axisLine: {show: false}, axisTick: {show: false}, axisLabel: {color: C.t3, fontSize: 12, formatter: v => fmtP(v), showMinLabel: false, showMaxLabel: false}, splitLine: {lineStyle: {color: C.line, opacity: 0.3}}, axisPointer: {show: false}},
    series: [{id: "shade", type: "line", data: [], silent: true, z: 1, markArea: {silent: true, data: areas}}, ...lines, {id: "marks", type: "scatter", data: marks, z: 6, silent: true}]});
  const px = t => chart.convertToPixel({xAxisIndex: 0}, t), py = v => chart.convertToPixel({yAxisIndex: 0}, v), tAt = x => chart.convertFromPixel({xAxisIndex: 0}, x);
  // two prices that end close together: their end labels are moved apart, the higher price up and the lower one down, so neither covers the other
  function spread() {
    const inView = s => lastOf(s).t >= view.min;
    chart.setOption({series: shown.map(s => ({id: s.id, endLabel: {show: inView(s)}}))});      // a line that ended before the window has no label to pin
    if (!ref || !ven || !inView(ref) || !inView(ven)) return;
    const yr = py(lastOf(ref).v), yv = py(lastOf(ven).v), need = 24, d = Math.max(0, (need - Math.abs(yr - yv)) / 2), up = yr <= yv ? "ref" : "venue";      // on a tie the reference goes up
    chart.setOption({series: [{id: "ref", endLabel: {offset: [0, up === "ref" ? -d : d]}}, {id: "venue", endLabel: {offset: [0, up === "venue" ? -d : d]}}]});
  }
  // the one callout: the edge and the net EV of this venue, word for word the panel's own verdict (its edge and ev
  // fields, through the formatters the panel uses). Nothing is worked out here, and a venue that is not valued has no callout.
  const vd = panel?.verdict, stale = vd && vd.quote_status && vd.quote_status !== "fresh";
  const valued = !!(ref && ven && vd && vd.venue === o.venue && vd.ev != null && vd.edge != null && panel.spectrum?.fair_source === "pinnacle");      // the edge is against the pick's reference: shown only when that is the line drawn here
  const call = valued ? plot.appendChild(Object.assign(document.createElement("div"), {className: "lc-call " + (stale ? "" : (vd.ev > 0 ? "pos" : (vd.ev < 0 ? "neg" : ""))), hidden: true})) : null;
  if (call) call.innerHTML = `<span>${esc(minus(pts(vd.edge)))} edge</span><span>${esc(minus(evPct(vd.ev)))} Net EV</span>${stale ? `<span>${esc(vd.quote_status)} price</span>` : ""}`;
  /** What a line draws at time t: its last observation at or before t (a silent stretch holds the last price seen); nothing past its last observation. */
  const drawnAt = (s, t) => { if (t > lastOf(s).t) return null; let v = null; for (const x of s.runs.flat()) { if (x.t <= t) v = x.v; else break; } return v; };
  // the callout sits inside the gap, just before its current end, with an arrow toward it. Where the gap is too thin for it,
  // it goes to the clear side above or below both lines; where there is no clear room at all it is left out (the verdict has the figures).
  function place() {
    if (!call) return;
    call.hidden = false; call.classList.remove("in");
    const w = call.offsetWidth, h = call.offsetHeight, H = chart.getHeight(), xEnd = px(Math.min(m.t1, view.max)) - 26, xStart = GRID.left + 6;
    if (xEnd - w < xStart) { call.hidden = true; return; }
    const at = x0 => {      // where the callout can stand with its left edge at x0: inside the gap, else clear above or below both lines
      const x1 = x0 + w, ts = [tAt(x0 - 3), ...stamps.filter(t => t > tAt(x0 - 3) && t < tAt(x1 + 3)), tAt(x1 + 3)];
      const ys = ts.map(t => [drawnAt(ref, t), drawnAt(ven, t)].filter(v => v != null).map(py)).filter(a => a.length);
      if (!ys.length) return null;
      const upper = ys.map(a => Math.min(...a)), lower = ys.map(a => Math.max(...a));       // the higher line and the lower one across the callout's width (pixels grow downward)
      const inTop = Math.max(...upper) + 5, inBot = Math.min(...lower) - 5, above = Math.min(...upper) - 6 - GRID.top, below = H - GRID.bottom - 2 - (Math.max(...lower) + 6);
      if (ys.every(a => a.length === 2) && inBot - inTop >= h) return {y: (inTop + inBot - h) / 2, inside: true};
      if (Math.max(above, below) >= h) return {y: above >= below ? Math.min(...upper) - 6 - h : Math.max(...lower) + 6, inside: false};
      return null; };
    const tries = [xEnd - w, (xStart + xEnd - w) / 2, xStart].map(x0 => ({x0, hit: at(x0)})).filter(t => t.hit), best = tries.find(t => t.hit.inside) || tries[0];
    if (!best) { call.hidden = true; return; }
    call.classList.toggle("in", best.hit.inside); call.style.left = best.x0 + "px"; call.style.top = best.hit.y + "px";
  }
  spread(); place();
  // the crosshair: what each line shows at that moment (its last observation at or before it inside the same run), and the
  // venue's gap to the reference there, in a box inside the plot on the side away from the pointer. The legend above never
  // changes, so nothing moves under the pointer. The time is the observation's own; "none" is a line with no observation there.
  const obsAt = (s, t) => { for (const r of s.runs) if (t >= r[0].t && t <= r[r.length - 1].t) { let hit = null; for (const x of r) { if (x.t <= t) hit = x; else break; } return hit; } return null; };
  const tip = plot.appendChild(Object.assign(document.createElement("div"), {className: "lc-tip", hidden: true}));
  const readAt = t => { const at = Object.fromEntries(shown.map(s => [s.id, obsAt(s, t)])), v = Object.fromEntries(shown.map(s => [s.id, at[s.id]?.v ?? null]));
    const seen = Object.values(at).filter(Boolean).map(x => x.t), when = seen.length ? Math.max(...seen) : t;
    tip.innerHTML = `<span class="lc-t">${esc(seen.length ? stamp(new Date(when).toISOString()) : "no observation")}</span>` + (!seen.length ? "" : shown.map(s => `<span class="lc-k ${cls(s)}"><i></i>${esc(s.short)} <b>${esc(v[s.id] == null ? "none" : fmtP(v[s.id]))}</b></span>`).join("") + (v.venue != null && v.ref != null ? `<span class="lc-gap">gap <b>${esc(pp(v.ref - v.venue))}</b></span>` : ""));
    tip.hidden = false; tip.classList.toggle("r", (t - view.min) / (view.max - view.min) < 0.5); if (call) call.hidden = true; };      // the reading box has the plot to itself
  const quiet = () => { tip.hidden = true; place(); };
  const away = e => { if (!plot.contains(e.target)) quiet(); };      // a tap or click anywhere else puts the box away (touch has no pointer-leave)
  document.addEventListener("pointerdown", away, true);
  // the pointer snaps to an observation within six pixels, so the last dot of a line (and a line of one dot) can be read
  const snap = t => { const tol = 6 * (view.max - view.min) / Math.max(1, chart.getWidth()), near = stamps.reduce((b, x) => Math.abs(x - t) < Math.abs(b - t) ? x : b, stamps[0]); return Math.abs(near - t) <= tol ? near : t; };
  chart.on("updateAxisPointer", e => { const a = (e.axesInfo || []).find(x => x.axisDim === "x"); if (a) readAt(snap(a.value)); else quiet(); });
  chart.getZr().on("globalout", quiet);
  const ro = new ResizeObserver(() => { chart.resize(); spread(); if (tip.hidden) place(); }); ro.observe(plot);
  LIVE.set(el, () => { ro.disconnect(); document.removeEventListener("pointerdown", away, true); try { chart.dispose(); } catch (e) {} });
  function wire() {
    el.querySelectorAll("[data-lc-unit]").forEach(b => b.addEventListener("click", () => { setPref("oddsUnit", b.dataset.lcUnit); el.removeAttribute("data-lc-on"); const kill = LIVE.get(el); if (kill) { kill(); LIVE.delete(el); } el.dataset.lcOn = "1"; mount(el); }));
    const tb = el.querySelector("[data-lc-table]"); tb.addEventListener("click", () => { state.table = !state.table; tb.setAttribute("aria-expanded", String(state.table)); el.querySelector(".lc-tbl").hidden = !state.table; });
    el.querySelectorAll("[data-lc-win]").forEach(b => b.addEventListener("click", () => { const w = WINDOWS.find(x => x[0] === b.dataset.lcWin)[2];
      el.querySelectorAll("[data-lc-win]").forEach(x => x.setAttribute("aria-pressed", String(x === b)));
      const from = w === Infinity ? T0 : Math.max(T0, m.t1 - w), pad = (m.t1 - from) * 0.04;
      view.min = from - pad; view.max = m.t1 + pad;
      chart.setOption({xAxis: {min: view.min, max: view.max}}); spread(); place(); }));
  }
  wire();
  el.lcTest = {model: m, readAt, quiet, drawn: shown.map(s => s.id), shade, verdict: vd || null};      // for the checks in docs/qa: what is drawn, and what the crosshair reads at a time
}

/** The same observations as rows: one per capture, each series as it stood, "no observation" where the feed had none. */
function tableHtml(m, rec, own) {
  const u = unit(), at = (s, t) => { for (const r of s.runs) for (const o of r) if (o.t === t) return o.v; return null; };
  const ven = m.series.find(s => s.key === "venue"), ref = m.series.find(s => s.key === "ref");
  return `<table class="tbl compact lc-table"><caption>Line movement, every stored observation${rec.data_label === "demo" ? " (demo data)" : ""}, local time. Values are ${u === "prob" ? "probabilities" : u + " odds"}; the gap is the reference minus the venue, in percentage points.${own ? " In the chart the other side is drawn on its own scale of the same height." : ""}</caption>
    <thead><tr><th scope="col">Observed</th>${m.series.map(s => `<th scope="col" class="num">${esc(s.name)}</th>`).join("")}${ven && ref ? `<th scope="col" class="num">Gap</th>` : ""}</tr></thead><tbody>
    ${m.caps.map((t, i) => { const silent = i > 0 && t - m.caps[i - 1] > m.silentMs; const vs = m.series.map(s => at(s, t));
      return (silent ? `<tr class="lc-gaprow"><td colspan="${m.series.length + 1 + (ven && ref ? 1 : 0)}">No observation for ${esc(dur(t - m.caps[i - 1]))}</td></tr>` : "") +
        `<tr><th scope="row">${esc(stamp(new Date(t).toISOString()))}</th>${vs.map((v, k) => `<td class="num">${v == null ? (m.series[k].key === "venue" && m.suspended.includes(t) ? "suspended" : "no observation") : esc(fmtP(v, u))}</td>`).join("")}${ven && ref ? `<td class="num">${at(ven, t) != null && at(ref, t) != null ? esc(pp(at(ref, t) - at(ven, t))) : ""}</td>` : ""}</tr>`; }).join("")}
    </tbody></table>`;
}
const dur = d => d >= 3600e3 ? (d / 3600e3).toFixed(1) + " h" : Math.round(d / 60e3) + " min";
