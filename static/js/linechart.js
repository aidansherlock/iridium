// ============================================================================
// linechart: the line movement chart (Apache ECharts 6.1, bundled in /static/vendor/echarts).
// One question, at a glance: is this venue lagging the market, or has the market itself moved?
//   * One line per sportsbook on a PROBABILITY axis: the no-vig reference, the selected venue's break-even (the thick one)
//     and up to two other sportsbooks' break-evens (four in the full chart), each named in the legend. The other side is drawn
//     (dotted, on its own scale, and the legend says so) only in the full chart of a market where it is not simply one minus
//     this side; in a two-way market it is the mirror image and is left to the Table.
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
import {C, S, esc, api, fmtAm, amerNum, bookName, bookShort, stamp, prefs, setPref} from "./core.js";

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
  const CAP = o.compact ? 2 : 4, PAL = [[C.blue, "solid"], [C.warn, "solid"], [C.context, "dashed"], [C.t3, "dotted"]];      // other sportsbooks drawn: each has its own colour AND stroke, and is named in the legend and the reading
  const bookIds = m.series.filter(s => s.key === "book").map(s => s.id), hidden = Math.max(0, bookIds.length - CAP);
  const shown = m.series.filter(s => s.key === "book" ? bookIds.indexOf(s.id) < CAP : (s.key !== "other" || !(o.compact || m.mirror))), own = shown.some(s => s.key === "other") && shown.length > 1;      // what is drawn; the Table keeps every series
  const pal = s => s.key === "book" ? PAL[bookIds.indexOf(s.id)] : null, tint = s => pal(s)?.[0] || null, swatch = s => pal(s) ? ` style="border-top-color:${pal(s)[0]};border-top-style:${pal(s)[1]}"` : "";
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
  const rest = () => { read.innerHTML = shown.map(s => `<span class="lc-k ${s.key === "book" ? "bk" : s.key}"><i${swatch(s)}></i>${esc(s.short)}${s.key === "other" && own ? " (own scale)" : ""}${o.compact || s.key === "book" || s.key === "other" ? "" : ` <b>${esc(fmtP(s.runs[s.runs.length - 1].slice(-1)[0].v))}</b>`}</span>`).join("") + (hidden ? `<span class="lc-t" title="${hidden} more sportsbooks, in the Table">+${hidden}<span class="${o.compact ? "sr-only" : ""}"> ${o.compact ? "more sportsbooks, in the Table" : "in Table"}</span></span>` : ""); };
  rest();
  if (obs < 2) { plot.innerHTML = `<div class="muted small">One observation so far: ${esc(shown.map(s => s.short + " " + fmtP(s.runs[0][0].v)).join(", "))}. A line needs two.</div>`; plot.removeAttribute("role"); plot.removeAttribute("aria-label"); plot.style.height = "auto"; wire(); return; }
  const E = await loadLib();
  const span = Math.max(60e3, m.t1 - m.t0), padMs = span * 0.04;                          // the time axis is real time, so a silent hour is as wide as a busy one
  const words = !o.compact || (o.h || 200) >= 160;                                       // a plot under 160 px has no room for words on its marks
  const font = getComputedStyle(document.body).fontFamily;
  const entries = (mv?.marks || []).filter(k => k.kind === "entry" && k.prob != null);      // an entry is drawn at its own price, so the scale must hold it
  const ext = keys => { const vs = shown.filter(s => keys.includes(s.key)).flatMap(s => s.runs.flat().map(x => x.v)).concat(keys.includes("ref") ? entries.map(k => k.prob) : []); return vs.length ? [Math.min(...vs), Math.max(...vs)] : null; };
  const eMain = ext(["ref", "venue", "book"]) || ext(["other"]), eOth = ext(["other"]) || eMain, half = Math.max(0.01, 0.6 * Math.max(eMain[1] - eMain[0], eOth[1] - eOth[0]));
  const range = e => ({min: (e[0] + e[1]) / 2 - half, max: (e[0] + e[1]) / 2 + half});      // both scales are the same height, each centred on its own series
  const STYLE = {ref: {color: C.t1, width: 2.5, type: "solid", dot: 7}, venue: {color: C.cyan, width: 3, type: "solid", dot: 8}, other: {color: C.violet, width: 1.5, type: "dotted", dot: 4}};
  // one line per series. A value holds to the next observation (a step). A dot and the price sit on each observation where
  // the price changed, so every step shows what it moved to. Where the feed had no observation the pieces are joined by a
  // step in the line's own style (the last price seen, then the next one); the crosshair and the Table say nothing was seen.
  const halo = {textBorderColor: C.canvas, textBorderWidth: 3};      // a dark edge on every label, so a line crossing behind it does not strike it through
  const lead = s => s.key === "ref" || s.key === "venue";                                 // the two lines whose steps carry their price
  const changes = shown.filter(lead).reduce((n, s) => n + s.runs.flat().filter((x, i, a) => i && fmtP(x.v) !== fmtP(a[i - 1].v)).length, 0);      // a step is a change in the price as it is written
  const priced = words && changes <= 16;                                                  // more steps than that and the prices would sit on each other
  const lines = shown.flatMap(s => {
    const apart = own && s.key === "other", st = STYLE[s.key] || {color: tint(s), width: 1.5, type: pal(s)[1], dot: 5}, all = s.runs.flat();
    const point = (x, i) => { const prev = i ? all[i - 1].v : null, moved = i === 0 || fmtP(x.v) !== fmtP(prev), end = i === all.length - 1;
      return {value: [x.t, x.v], symbolSize: moved || end ? st.dot : Math.max(4, st.dot - 3), label: {show: priced && moved && i > 0 && lead(s), position: x.v > prev ? "top" : "bottom", formatter: () => fmtP(x.v), color: st.color, fontFamily: font, fontSize: 11, fontWeight: 600, distance: 5, ...halo}}; };
    let n = 0; const data = s.runs.flatMap((r, ri) => [...r.map(x => point(x, n++)), ...(ri < s.runs.length - 1 ? [[r[r.length - 1].t + 1, null]] : [])]);
    const joins = s.runs.slice(1).flatMap((r, ri) => { const a = s.runs[ri][s.runs[ri].length - 1]; return [[a.t, a.v], [r[0].t, r[0].v], [r[0].t + 1, null]]; });
    const base = {type: "line", step: "end", yAxisIndex: apart ? 1 : 0, connectNulls: false, silent: true, itemStyle: {color: st.color}};
    return [{...base, id: s.id, name: s.name, data, symbol: lead(s) ? "circle" : "emptyCircle", showSymbol: true, z: s.key === "venue" ? 5 : (s.key === "ref" ? 4 : 3), lineStyle: {color: st.color, width: st.width, type: st.type}, labelLayout: {hideOverlap: true}},
      ...(joins.length ? [{...base, id: s.id + "-join", data: joins, symbol: "none", z: 2, lineStyle: {color: st.color, width: st.width, type: st.type}}] : [])];
  });
  // marks: each sits on the observation it describes (the reference's, or the venue's for a suspension); an entry sits at its own price and time
  const MARK = {first: ["circle", C.t2, "top"], move: ["triangle", C.t1, "bottom"], suspension: ["rect", C.warn, "top"], close: ["rect", C.t2, "top"]};
  const label = (show, position, text) => ({show: show && !!text, position, formatter: () => text, color: C.t2, fontFamily: font, fontSize: 11, distance: 6, ...halo});
  const marks = [];
  for (const k of mv?.marks || []) {
    if (k.kind === "entry") continue;
    const t = ms(k.ts), s = shown.find(x => x.key === (k.kind === "suspension" && shown.some(y => y.key === "venue") ? "venue" : "ref"));
    if (!s) continue;
    const near = s.runs.flat().reduce((b, x) => Math.abs(x.t - t) < Math.abs(b.t - t) ? x : b);
    const [symbol, color, position] = MARK[k.kind] || MARK.move, down = k.kind === "move" && /^[\u2212-]/.test(k.label || "");
    marks.push({value: [near.t, near.v], symbol, symbolRotate: down ? 180 : 0, symbolSize: 11, itemStyle: {color}, label: label(words, k.kind === "move" ? "left" : position, k.kind === "move" ? (k.label || "") : ({first: "first", close: "close", suspension: "off"}[k.kind] || ""))});
  }
  // ponytail: an entry made outside the charted span is held at the nearest end of the time axis; widen the axis if entries far from any capture matter
  for (const k of entries) marks.push({value: [Math.max(m.t0, Math.min(m.t1, ms(k.ts))), k.prob], symbol: "circle", symbolSize: 11, itemStyle: {color: C.volt}, label: label(words, "left", "entry")});      // inside every time window, and named
  const view = {min: m.t0 - padMs, max: m.t1 + padMs};                                   // the time range on screen: the window buttons change it
  const tick = v => new Date(v).toLocaleString([], view.max - view.min > 20 * 3600e3 ? {weekday: "short", hour: "numeric"} : {hour: "numeric", minute: "2-digit"});
  const chart = E.init(plot, null, {renderer: "canvas"});
  chart.setOption({animation: false, textStyle: {fontFamily: font}, axisPointer: {triggerOn: "mousemove|click"},
    grid: {left: 14, right: 52, top: words ? 24 : 10, bottom: 24, containLabel: false},      // set room for the price labels (right) and the time labels (bottom); the plot takes the rest
    xAxis: {type: "time", min: m.t0 - padMs, max: m.t1 + padMs, axisLine: {show: false}, axisTick: {show: false}, splitLine: {show: true, lineStyle: {color: C.line, opacity: 0.25}}, axisLabel: {color: C.t3, fontSize: 12, formatter: tick, hideOverlap: true},
      axisPointer: {show: true, type: "line", snap: false, triggerTooltip: false, lineStyle: {color: C.line2, type: "dashed"}, label: {show: !o.compact, formatter: p => stamp(new Date(p.value).toISOString()), backgroundColor: C.selected, color: C.t1, fontFamily: font, fontSize: 12}}},
    yAxis: [{type: "value", position: "right", ...range(eMain), splitNumber: (o.h || 200) >= 300 ? 8 : 4, axisLine: {show: false}, axisTick: {show: false}, axisLabel: {color: C.t3, fontSize: 12, formatter: v => fmtP(v), showMinLabel: false, showMaxLabel: false}, splitLine: {lineStyle: {color: C.line, opacity: 0.45}}, axisPointer: {show: false}},
      {type: "value", show: false, ...range(eOth), axisPointer: {show: false}}],
    series: [...lines, {id: "marks", type: "scatter", data: marks, z: 6, silent: true}]});
  // the crosshair: what each line shows at that moment (its last observation at or before it inside the same run), and the
  // venue's gap to the reference there, in a box inside the plot on the side away from the pointer. The legend above never
  // changes, so nothing moves under the pointer. The time is the observation's own; "none" is a line with no observation there.
  const obsAt = (s, t) => { for (const r of s.runs) if (t >= r[0].t && t <= r[r.length - 1].t) { let hit = null; for (const x of r) { if (x.t <= t) hit = x; else break; } return hit; } return null; };
  const tip = plot.appendChild(Object.assign(document.createElement("div"), {className: "lc-tip", hidden: true}));
  const readAt = t => { const at = Object.fromEntries(shown.map(s => [s.id, obsAt(s, t)])), v = Object.fromEntries(shown.map(s => [s.id, at[s.id]?.v ?? null]));
    const seen = Object.values(at).filter(Boolean).map(x => x.t), when = seen.length ? Math.max(...seen) : t;
    tip.innerHTML = `<span class="lc-t">${esc(seen.length ? stamp(new Date(when).toISOString()) : "no observation")}</span>` + (!seen.length ? "" : shown.map(s => `<span class="lc-k ${s.key === "book" ? "bk" : s.key}"><i${swatch(s)}></i>${esc(s.short)} <b>${esc(v[s.id] == null ? "none" : fmtP(v[s.id]))}</b></span>`).join("") + (v.venue != null && v.ref != null ? `<span class="lc-gap">gap <b>${esc(pp(v.ref - v.venue))}</b></span>` : ""));
    tip.hidden = false; tip.classList.toggle("r", (t - view.min) / (view.max - view.min) < 0.5); };
  const quiet = () => { tip.hidden = true; };
  const away = e => { if (!plot.contains(e.target)) quiet(); };      // a tap or click anywhere else puts the box away (touch has no pointer-leave)
  document.addEventListener("pointerdown", away, true);
  // the pointer snaps to an observation within six pixels, so the last dot of a line (and a line of one dot) can be read
  const stamps = [...new Set(shown.flatMap(s => s.runs.flat().map(x => x.t)))].sort((a, b) => a - b);
  const snap = t => { const tol = 6 * (view.max - view.min) / Math.max(1, chart.getWidth()), near = stamps.reduce((b, x) => Math.abs(x - t) < Math.abs(b - t) ? x : b, stamps[0]); return Math.abs(near - t) <= tol ? near : t; };
  chart.on("updateAxisPointer", e => { const a = (e.axesInfo || []).find(x => x.axisDim === "x"); if (a) readAt(snap(a.value)); else quiet(); });
  chart.getZr().on("globalout", quiet);
  const ro = new ResizeObserver(() => chart.resize()); ro.observe(plot);
  LIVE.set(el, () => { ro.disconnect(); document.removeEventListener("pointerdown", away, true); try { chart.dispose(); } catch (e) {} });
  function wire() {
    el.querySelectorAll("[data-lc-unit]").forEach(b => b.addEventListener("click", () => { setPref("oddsUnit", b.dataset.lcUnit); el.removeAttribute("data-lc-on"); const kill = LIVE.get(el); if (kill) { kill(); LIVE.delete(el); } el.dataset.lcOn = "1"; mount(el); }));
    const tb = el.querySelector("[data-lc-table]"); tb.addEventListener("click", () => { state.table = !state.table; tb.setAttribute("aria-expanded", String(state.table)); el.querySelector(".lc-tbl").hidden = !state.table; });
    el.querySelectorAll("[data-lc-win]").forEach(b => b.addEventListener("click", () => { const w = WINDOWS.find(x => x[0] === b.dataset.lcWin)[2];
      el.querySelectorAll("[data-lc-win]").forEach(x => x.setAttribute("aria-pressed", String(x === b)));
      const from = w === Infinity ? m.t0 : Math.max(m.t0, m.t1 - w), pad = (m.t1 - from) * 0.04;
      view.min = from - pad; view.max = m.t1 + pad;
      chart.setOption({xAxis: {min: view.min, max: view.max}}); }));
  }
  wire();
  el.lcTest = {model: m, readAt};                         // for the checks in docs/qa: what the crosshair reads at a time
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
