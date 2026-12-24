// ============================================================================
// linechart: the line movement chart (TradingView Lightweight Charts 5.4, bundled in /static/vendor/lightweight-charts).
// One question, at a glance: is this venue lagging the market, or has the market itself moved?
//   * Two series on a PROBABILITY axis: the no-vig reference and the selected venue's break-even. The other side is drawn
//     (dotted, on its own scale, and the legend says so) only in the full chart of a market where it is not simply one minus
//     this side; in a two-way market it is the mirror image and is left to the Table.
//     The axis is labelled in the unit the reader chose (American, decimal or probability); American odds jump at plus and
//     minus 100, so they are only ever labels on the probability scale, never the scale.
//   * Quotes are steps. A quote holds from one observation to the next. Where the feed has no observation (the venue was
//     absent or suspended at a capture, or the captures themselves stop for a silent stretch) the line stops and a gap is
//     left: two quotes are never joined across a silent period.
//   * Time runs true: every observation is placed on an even grid of time slots, so a silent hour is as wide as a busy one.
//   * The crosshair reads the values the lines show at that time slot (the same numbers that were plotted, with the time of
//     the observation), and the gap between the venue and the reference there.
//   * A journal entry is marked at its own price and time, not on the venue's line.
//   * The same observations are a table, for a screen reader and for a reader who wants the figures.
// Every plotted number is a record of /api/pricepath (quotes as stored, the no-vig benchmark as computed by the engine);
// the marks and the sentence under the chart come from /api/panel. Nothing is smoothed, interpolated or estimated here.
// ============================================================================
import {C, S, esc, api, fmtAm, amerNum, bookName, bookShort, stamp, prefs, setPref} from "./core.js";

const PAD = 8;                // empty slots at each end, so a mark on the first or last observation has room
const SLOTS = 240;            // time slots across the chart: an observation is drawn within span / 240 of its true time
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
    const s = document.createElement("script"); s.src = "/static/vendor/lightweight-charts/lightweight-charts.standalone.production.js";
    s.onload = () => res(window.LightweightCharts); s.onerror = () => { lib = null; rej(new Error("The chart library did not load.")); };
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
  const series = [
    {key: "ref", name: rec.benchmark?.label || "Pinnacle no-vig", short: "No-vig", runs: runsOf(caps, t => ref.get(t) ?? null, silentMs)},
    ...(venue ? [{key: "venue", name: bookName(venue), short: bookShort(venue), runs: runsOf(caps, t => ven.get(t)?.v ?? null, silentMs)}] : []),
    {key: "other", name: "Other side", short: "Other side", runs: runsOf(caps, t => oth.get(t) ?? null, silentMs)},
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
  const shown = m.series.filter(s => s.key !== "other" || !(o.compact || m.mirror)), own = shown.some(s => s.key === "other") && shown.length > 1;      // what is drawn; the Table keeps every series
  const obs = shown.reduce((n, s) => n + s.runs.reduce((k, r) => k + r.length, 0), 0);
  if (!m.caps.length || !shown.length) { el.innerHTML = `<div class="muted small">No stored observations for this line yet. The chart fills in as scans continue.</div>`; return; }
  const win = WINDOWS.filter(([, , w]) => w === Infinity || (m.t1 - m.t0 > w && m.caps.filter(t => t >= m.t1 - w).length >= 2));
  const state = {win: "all", table: false};
  el.innerHTML = `<div class="lc-bar"><span class="lc-read" role="status" aria-live="off"></span><span class="grow"></span>
      ${win.length > 1 ? `<div class="seg sm" role="group" aria-label="Time window">${win.map(([k, l]) => `<button type="button" data-lc-win="${k}" aria-pressed="${k === "all"}">${l}</button>`).join("")}</div>` : ""}
      ${o.compact ? "" : `<div class="seg sm" role="group" aria-label="Price unit">${UNITS.map(([k, l]) => `<button type="button" data-lc-unit="${k}" aria-pressed="${k === unit()}">${l}</button>`).join("")}</div>`}
      <button type="button" class="btn link" data-lc-table aria-expanded="false">Table</button></div>
    <div class="lc-plot" style="height:${o.h || 200}px" role="img" aria-label="${esc(`Line movement chart: ${shown.map(s => s.name).join(", ")}.${own ? " The other side is drawn on its own scale of the same height." : ""} ${mv?.sentence || ""} The Table button shows every observation.`)}"></div>
    ${mv?.sentence ? `<p class="lc-say">${esc(mv.sentence)}</p>` : ""}
    <div class="lc-tbl" hidden>${tableHtml(m, rec, own)}</div>`;
  const read = el.querySelector(".lc-read"), plot = el.querySelector(".lc-plot");
  const rest = () => { read.innerHTML = shown.map(s => `<span class="lc-k ${s.key}"><i></i>${esc(o.compact ? s.short : s.name)}${s.key === "other" && own ? " (own scale)" : ""}</span>`).join(""); };
  rest();
  if (obs < 2) { plot.innerHTML = `<div class="muted small">One observation so far: ${esc(shown.map(s => s.short + " " + fmtP(s.runs[0][0].v)).join(", "))}. A line needs two.</div>`; plot.removeAttribute("role"); plot.removeAttribute("aria-label"); plot.style.height = "auto"; wire(); return; }
  const L = await loadLib();
  // the even time grid: slot i is t0 + i * step; the library's clock is seconds
  const step = Math.max(1000, Math.ceil((m.t1 - m.t0) / SLOTS / 1000) * 1000), slot = t => Math.round((t - m.t0) / step), sec = i => Math.floor(m.t0 / 1000) + i * Math.round(step / 1000);
  const iOf = s => Math.round((s - Math.floor(m.t0 / 1000)) / Math.round(step / 1000)), tOf = s => m.t0 + iOf(s) * step;
  const words = !o.compact || (o.h || 200) >= 160;                                       // a plot under 160 px has no room for words on its marks
  const margins = words ? {top: 0.2, bottom: 0.24} : {top: 0.1, bottom: 0.1};
  const chart = L.createChart(plot, {autoSize: true, layout: {background: {type: L.ColorType.Solid, color: "transparent"}, textColor: C.t3, fontFamily: getComputedStyle(document.body).fontFamily, fontSize: 12, attributionLogo: true},
    grid: {vertLines: {visible: false}, horzLines: {color: C.line, style: L.LineStyle.Dotted}}, rightPriceScale: {borderVisible: false, scaleMargins: margins},
    timeScale: {borderVisible: false, timeVisible: true, secondsVisible: false, tickMarkFormatter: s => new Date(tOf(s)).toLocaleString([], m.t1 - m.t0 > 20 * 3600e3 ? {weekday: "short", hour: "numeric"} : {hour: "numeric", minute: "2-digit"})},
    localization: {timeFormatter: s => stamp(new Date(tOf(s)).toISOString()), priceFormatter: p => fmtP(p)},
    crosshair: {mode: L.CrosshairMode.Magnet, vertLine: {color: C.line2, labelBackgroundColor: C.selected}, horzLine: {visible: false, labelVisible: false}}, handleScroll: false, handleScale: false});
  const frame = chart.addSeries(L.LineSeries, {color: "transparent", lineWidth: 1, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false});
  frame.setData(Array.from({length: slot(m.t1) + 1 + 2 * PAD}, (_, i) => ({time: sec(i - PAD)})));
  const entries = (mv?.marks || []).filter(k => k.kind === "entry" && k.prob != null);      // an entry is drawn at its own price, so the scale must hold it
  const ext = keys => { const vs = shown.filter(s => keys.includes(s.key)).flatMap(s => s.runs.flat().map(x => x.v)).concat(keys.includes("ref") ? entries.map(k => k.prob) : []); return vs.length ? [Math.min(...vs), Math.max(...vs)] : null; };
  const eMain = ext(["ref", "venue"]) || ext(["other"]), eOth = ext(["other"]) || eMain, half = Math.max(0.01, 0.6 * Math.max(eMain[1] - eMain[0], eOth[1] - eOth[0]));
  const scaleOf = e => () => ({priceRange: {minValue: (e[0] + e[1]) / 2 - half, maxValue: (e[0] + e[1]) / 2 + half}});
  const STYLE = {ref: {color: C.t1, lineWidth: 2}, venue: {color: C.cyan, lineWidth: 3}, other: {color: C.violet, lineWidth: 1, lineStyle: L.LineStyle.Dotted}};
  const drawn = {};
  const custom = {type: "custom", minMove: 0.0001, formatter: p => fmtP(p)};
  for (const s of shown) drawn[s.key] = s.runs.map((r, ri) => {
    const data = new Map(); r.forEach(x => data.set(slot(x.t), x));                         // two observations inside one slot: the later one stands
    const apart = own && s.key === "other";
    const ser = chart.addSeries(L.LineSeries, {...STYLE[s.key], ...(apart ? {priceScaleId: "other"} : {}), autoscaleInfoProvider: scaleOf(apart ? eOth : eMain), lineType: L.LineType.WithSteps, priceLineVisible: false, crosshairMarkerVisible: false, pointMarkersVisible: true, pointMarkersRadius: s.key === "other" ? 2 : 3,      // a dot on every stored observation, so each step shows where the price was read
     
      lastValueVisible: !apart && ri === s.runs.length - 1, priceFormat: custom});
    ser.setData([...data].map(([i, x]) => ({time: sec(i), value: x.v})));
    return {ser, r, slots: [...data.keys()], data};
  });
  // marks: each sits on the observation it describes (the reference's, or the venue's for an entry or a suspension)
  const SHAPE = {first: ["circle", "aboveBar", C.t2], move: ["arrowUp", "belowBar", C.t1], suspension: ["square", "aboveBar", C.warn], entry: ["circle", "belowBar", C.volt], close: ["square", "aboveBar", C.t2]};
  const byRun = new Map();
  for (const k of mv?.marks || []) {
    if (k.kind === "entry") continue;                                                       // drawn below, at the entry's own price
    const t = ms(k.ts), key = k.kind === "suspension" && drawn.venue ? "venue" : "ref";
    const hit = (drawn[key] || []).map(d => ({d, near: d.r.reduce((b, x) => Math.abs(x.t - t) < Math.abs(b.t - t) ? x : b, d.r[0])})).sort((a, b) => Math.abs(a.near.t - t) - Math.abs(b.near.t - t))[0];
    if (!hit) continue;
    const [shape, position, color] = SHAPE[k.kind] || SHAPE.move;
    const up = k.kind === "move" && /^[\u2212-]/.test(k.label || "");
    (byRun.get(hit.d) || byRun.set(hit.d, []).get(hit.d)).push({time: sec(slot(hit.near.t)), position, shape: up ? "arrowDown" : shape, color, text: !words ? "" : (k.kind === "move" ? (k.label || "") : ({first: "first", close: "close", suspension: "off"}[k.kind] || ""))});
  }
  for (const [d, marks] of byRun) L.createSeriesMarkers(d.ser, marks.sort((a, b) => a.time - b.time));
  for (const k of entries) {
    // ponytail: an entry made outside the charted span is held at the nearest end of the time axis; widen the axis if entries far from any capture matter
    const time = sec(Math.max(-PAD, Math.min(slot(m.t1) + PAD, slot(ms(k.ts)))));
    const ser = chart.addSeries(L.LineSeries, {color: C.volt, lineVisible: false, autoscaleInfoProvider: scaleOf(eMain), priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false, priceFormat: custom});
    ser.setData([{time, value: k.prob}]);
    L.createSeriesMarkers(ser, [{time, position: "inBar", shape: "circle", color: C.volt, text: o.compact ? "" : "entry"}]);
  }
  chart.priceScale("other").applyOptions({visible: false, scaleMargins: margins});
  chart.timeScale().fitContent();
  // the crosshair: what each line shows at that slot (the observation plotted there, or the last one before it inside the same
  // run), and the venue's gap to the reference there. The time is the observation's own. The short panel chart leaves the time
  // to the axis label and says "none" for a line with no observation there, so the readout stays on the legend's one row and
  // the plot does not move under the pointer.
  const plotted = (key, i) => { for (const d of drawn[key] || []) if (i >= d.slots[0] && i <= d.slots[d.slots.length - 1]) { let hit = null; for (const k of d.slots) { if (k <= i) hit = d.data.get(k); else break; } return hit; } return null; };
  const readSlot = i => { const at = Object.fromEntries(shown.map(s => [s.key, plotted(s.key, i)])), v = Object.fromEntries(shown.map(s => [s.key, at[s.key]?.v ?? null]));
    const seen = Object.values(at).filter(Boolean).map(x => x.t), t = seen.length ? Math.max(...seen) : m.t0 + i * step;
    if (o.compact && !seen.length) { read.innerHTML = `<span class="lc-t">no observation</span>`; return; }      // said once, so the row cannot wrap
    read.innerHTML = (o.compact ? "" : `<span class="lc-t">${esc(stamp(new Date(t).toISOString()))}</span>`) + shown.map(s => `<span class="lc-k ${s.key}"><i></i>${esc(s.short)} <b>${esc(o.compact && v[s.key] == null ? "none" : fmtP(v[s.key]))}</b></span>`).join("") + (v.venue != null && v.ref != null ? `<span class="lc-gap">gap <b>${esc(pp(v.ref - v.venue))}</b></span>` : ""); };
  const readAt = t => readSlot(slot(t));
  chart.subscribeCrosshairMove(p => { if (p.time == null || !p.point) rest(); else readSlot(iOf(p.time)); });
  LIVE.set(el, () => { try { chart.remove(); } catch (e) {} });
  function wire() {
    el.querySelectorAll("[data-lc-unit]").forEach(b => b.addEventListener("click", () => { setPref("oddsUnit", b.dataset.lcUnit); el.removeAttribute("data-lc-on"); const kill = LIVE.get(el); if (kill) { kill(); LIVE.delete(el); } el.dataset.lcOn = "1"; mount(el); }));
    const tb = el.querySelector("[data-lc-table]"); tb.addEventListener("click", () => { state.table = !state.table; tb.setAttribute("aria-expanded", String(state.table)); el.querySelector(".lc-tbl").hidden = !state.table; });
    el.querySelectorAll("[data-lc-win]").forEach(b => b.addEventListener("click", () => { const w = WINDOWS.find(x => x[0] === b.dataset.lcWin)[2];
      el.querySelectorAll("[data-lc-win]").forEach(x => x.setAttribute("aria-pressed", String(x === b)));
      if (w === Infinity) chart.timeScale().fitContent(); else chart.timeScale().setVisibleRange({from: sec(slot(Math.max(m.t0, m.t1 - w))), to: sec(slot(m.t1))}); }));
  }
  wire();
  el.lcTest = {model: m, readAt, sec, slot};                         // for the checks in docs/qa: what the crosshair reads at a time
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
