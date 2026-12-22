// ============================================================================
// pricepath: the Research price-and-value chart (Apache ECharts, bundled in /static/vendor/echarts).
// Two aligned plots share one time cursor. Upper: the selected book's break-even (cyan steps), Iridium's model win
// probability (violet steps) and Pinnacle no-vig (dashed). Lower: estimated EV per $100 staked.
// Every number on screen comes from ONE function, valueAt(model, time), over the records of /api/pricepath: the plotted
// points, the tooltip and the observation table cannot disagree. Values exist only from the time Iridium had them;
// nothing is interpolated or projected backward. Rounding happens only in the fmt* helpers.
// ============================================================================
import {C, S, esc, act, on, api, fmtAm, fmtLine, mktLabel, ageText, errorBox, skeleton} from "./core.js";

const ST = {};        // slot key (event|market|side) -> {example: null | case}
const VS = {};        // view key (slot key, or example:<case>) -> {book, line, zoom: [start, end], open}
const REC = {};       // fetch cache, emptied when a new scan lands
const EVENTS = {};    // slot key -> saved decisions / journal entries to mark on the time axis
const INST = new Set();
let recScan = null, lib = null;

const ms = iso => iso ? new Date(iso).getTime() : null;
const eq = (a, b) => (a == null && b == null) || (a != null && b != null && Math.abs(a - b) < 1e-9);
const stamp = t => new Date(t).toLocaleString([], {month: "short", day: "numeric", hour: "numeric", minute: "2-digit"});
const tzName = () => { try { const z = Intl.DateTimeFormat().resolvedOptions().timeZone; const s = new Date().toLocaleTimeString([], {timeZoneName: "short"}).split(" ").pop(); return `${z} (${s})`; } catch (e) { return "local time"; } };
// display formats: the only place a value is rounded
export const fmtPct = x => x == null ? "Unavailable" : (100 * x).toFixed(2) + "%";
export const fmtEdge = x => x == null ? "Unavailable" : (x >= 0 ? "+" : "-") + Math.abs(100 * x).toFixed(2) + " pp";
export const fmtEv = x => x == null ? "Unavailable" : (x >= 0 ? "+$" : "-$") + Math.abs(x).toFixed(2);
const nice = x => { const p = Math.pow(10, Math.floor(Math.log10(x))); const f = x / p; return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10) * p; };
const INDICATIVE = q => q.verification === "indicative" || q.verification === "cached";

function loadLib() {
  return lib || (lib = new Promise((res, rej) => {
    const l = document.createElement("link"); l.rel = "stylesheet"; l.href = "/static/css/pricepath.css"; document.head.append(l);
    const s = document.createElement("script"); s.src = "/static/vendor/echarts/echarts.min.js";
    s.onload = () => res(window.echarts); s.onerror = () => { lib = null; rej(new Error("The chart library did not load.")); };
    document.head.append(s);
  }));
}
async function fetchRec(key, st) {
  const scan = S.status?.scan_id ?? null;
  if (recScan !== scan) { for (const k of Object.keys(REC)) delete REC[k]; recScan = scan; }
  const [id, market, side] = key.split("|");
  const url = st.example ? `/api/pricepath/example?case=${encodeURIComponent(st.example)}` : `/api/pricepath/${encodeURIComponent(id)}?market=${encodeURIComponent(market)}&side=${encodeURIComponent(side)}`;
  return REC[url] || (REC[url] = await api(url));
}

// ------------------------------------------------------------------ the model: one book at one exact line
/** Everything the chart, tooltip and table need for (book, line), straight from the records. */
export function modelFor(rec, book, line) {
  const sel = rec.selection;
  const caps = rec.captures.map(ms);
  const mine = new Map();
  for (const q of rec.quotes) if (q.book === book) { const t = ms(q.ts); if (!mine.has(t)) mine.set(t, []); mine.get(t).push(q); }
  // the book's state at every capture: a quote at this exact line, or the reason there is none
  const steps = [];
  caps.forEach((t, i) => {
    const qs = mine.get(t) || [];
    const q = qs.find(x => eq(x.point, line));
    if (q) steps.push({t, kind: q.status === "open" ? "obs" : "suspended", q, late: !!(q.source_ts && i > 0 && q.first_seen === q.ts && ms(q.source_ts) < caps[i - 1])});
    else if (qs.length) steps.push({t, kind: "otherline", points: qs.map(x => x.point)});
    else if (steps.length) steps.push({t, kind: "absent"});
  });
  const fcAll = rec.forecasts.filter(f => sel.market === "h2h" || eq(f.point, line));
  const fc = fcAll.filter(f => f.available_ts).map(f => ({...f, t: ms(f.available_ts)})).sort((a, b) => a.t - b.t);
  const undated = fcAll.filter(f => !f.available_ts);
  const bench = rec.benchmark.points.filter(b => eq(b.point, line)).map(b => ({...b, t: ms(b.ts)}));
  const benchAt = new Map(bench.map(b => [b.t, b]));
  const times = [...caps, ...rec.forecasts.filter(f => f.available_ts).map(f => ms(f.available_ts))];
  const lo = Math.min(...times), hi = Math.max(...times);
  const pad = Math.max(60000, (hi - lo) * 0.03) || 30 * 60000;
  const M = {rec, sel, book, line, caps, steps, fc, undated, bench, benchAt, tEnd: hi, x0: lo - (hi > lo ? pad : 30 * 60000), x1: hi + (hi > lo ? pad : 30 * 60000)};
  // rows: every moment an input of this book's value changed (a capture, or a forecast becoming available)
  const rowTimes = [...new Set([...steps.map(s => s.t), ...fc.map(f => f.t)])].sort((a, b) => a - b);
  M.rows = rowTimes.map(t => valueAt(M, t));
  // scales shared by every book of this selection, so switching books never rescales
  const atLine = rec.quotes.filter(q => eq(q.point, line) && q.status === "open" && q.break_even != null);
  const ys = [...atLine.map(q => q.break_even), ...fcAll.map(f => f.prob), ...bench.map(b => b.fair)];
  if (ys.length) {
    const a = 100 * Math.min(...ys), b = 100 * Math.max(...ys); const step = nice(Math.max(b - a, 2) / 4);
    M.y0 = Math.floor((a - step * 0.25) / step) * step / 100; M.y1 = Math.ceil((b + step * 0.25) / step) * step / 100; M.yStep = step / 100; M.yDec = step < 1 ? 1 : 0;
  } else { M.y0 = 0.4; M.y1 = 0.6; M.yStep = 0.05; M.yDec = 0; }
  const evs = atLine.filter(q => q.ev_slope != null && !INDICATIVE(q)).flatMap(q => fcAll.map(f => Math.abs(100 * (q.ev_slope * f.prob + q.ev_icpt))));
  M.evMax = evs.length ? nice(Math.max(1, Math.max(...evs) * 1.15)) : 5;
  return M;
}
const lastAt = (arr, t) => { let r = null; for (const x of arr) { if (x.t <= t) r = x; else break; } return r; };

/** The value of the bet at time t: the latest quote and the latest forecast Iridium had AT OR BEFORE t, never a later one. */
export function valueAt(M, t) {
  const step = lastAt(M.steps, t), f = lastAt(M.fc, t), b = lastAt(M.bench, t);
  const q = step && step.kind === "obs" ? step.q : null;
  const v = {t, step, q, f, bench: b && M.benchAt.has(M.caps.filter(c => c <= t).pop()) ? b : null, book: M.book,
    american: q ? q.american : null, breakEven: q ? q.break_even : null, prob: f ? f.prob : null, edge: null, ev: null, evWhy: "", notes: []};
  v.changed = [step && step.t === t ? "quote" : "", f && f.t === t ? "forecast" : ""].filter(Boolean);
  if (q) {
    v.seenAge = (t - step.t) / 60000;                                        // since Iridium last confirmed it
    v.priceAge = q.source_ts ? (t - ms(q.source_ts)) / 60000 : null;         // since the book last changed it
    const age = Math.max(v.seenAge, v.priceAge ?? 0);
    v.quoteState = INDICATIVE(q) ? "indicative" : (q.clock_error ? "clock error" : (q.quote_status !== "fresh" ? q.quote_status : (q.stale_after_min != null && age > q.stale_after_min ? "stale" : "fresh")));
    if (v.quoteState !== "fresh") v.notes.push(v.quoteState === "indicative" ? "indicative price, not an executable offer" : `${v.quoteState} quote`);
    if (step.late) v.notes.push(`late quote: book time ${stamp(ms(q.source_ts))}, first seen ${stamp(step.t)}`);
  } else if (step) v.notes.push(step.kind === "suspended" ? "market suspended" : (step.kind === "otherline" ? `this book quoted ${step.points.map(p => fmtLine(M.sel.market, p)).join(", ")} here, a different bet` : "this book was not in the feed at this capture"));
  if (f) v.fcAge = (t - f.t) / 60000;
  if (v.prob != null && v.breakEven != null) v.edge = v.prob - v.breakEven;
  if (!q) v.evWhy = step ? v.notes[v.notes.length - 1] : "no quote from this book yet";
  else if (INDICATIVE(q)) v.evWhy = "indicative price, not an executable offer";
  else if (q.ev_slope == null) v.evWhy = q.fee_known === false ? "venue fee unknown" : "price cannot be evaluated";
  else if (!f) v.evWhy = M.fc.length ? "no forecast had been issued yet" : "no model forecast recorded for this selection";
  else v.ev = 100 * (q.ev_slope * f.prob + q.ev_icpt);
  return v;
}

/** Step-series data from the rows: a value is held until the next record, and the line breaks where the input stops. */
function seriesData(M) {
  const hold = (t, y) => ({value: [t, y], symbol: "none"});
  const cyan = [], ev = [], areas = [];
  let gapFrom = null, gapWhy = "";
  M.steps.forEach((s, i) => {
    const prev = M.steps[i - 1];
    if (s.kind === "obs") {
      if (gapFrom != null) { areas.push([{xAxis: gapFrom, name: gapWhy}, {xAxis: s.t}]); gapFrom = null; }
      const v = valueAt(M, s.t); const off = v.quoteState !== "fresh";
      cyan.push({value: [s.t, s.q.break_even], symbol: INDICATIVE(s.q) ? "diamond" : "circle", itemStyle: off ? {color: C.panel, borderColor: INDICATIVE(s.q) ? C.cyan : C.warn, borderWidth: 2} : undefined});
    } else {
      if (prev && prev.kind === "obs") cyan.push(hold(s.t, prev.q.break_even));
      cyan.push({value: [s.t, null]});
      if (gapFrom == null) { gapFrom = s.t; gapWhy = s.kind === "suspended" ? "Suspended" : (s.kind === "otherline" ? `Line ${s.points.map(p => fmtLine(M.sel.market, p)).join(", ")}` : "Not quoted"); }
    }
  });
  const lastStep = M.steps[M.steps.length - 1];
  if (gapFrom != null) areas.push([{xAxis: gapFrom, name: gapWhy}, {xAxis: M.tEnd}]);
  else if (lastStep && lastStep.t < M.tEnd) cyan.push(hold(M.tEnd, lastStep.q.break_even));
  for (let i = 1; i < M.caps.length; i++) { const gap = (M.caps[i] - M.caps[i - 1]) / 60000; if (gap >= 120) areas.push([{xAxis: M.caps[i - 1], name: `No captures · ${ageText(gap)}`}, {xAxis: M.caps[i]}]); }
  const violet = M.fc.map(f => ({value: [f.t, f.prob]}));
  if (M.fc.length && M.fc[M.fc.length - 1].t < M.tEnd) violet.push(hold(M.tEnd, M.fc[M.fc.length - 1].prob));
  const bench = [];
  M.caps.forEach((t, i) => { const b = M.benchAt.get(t); const p = M.benchAt.get(M.caps[i - 1]); if (b) bench.push({value: [t, b.fair]}); else if (p) bench.push(hold(t, p.fair), {value: [t, null]}); });
  let prevEv = null;
  M.rows.forEach(r => { if (r.ev != null) ev.push({value: [r.t, r.ev]}); else if (prevEv != null) ev.push(hold(r.t, prevEv), {value: [r.t, null]}); prevEv = r.ev; });
  if (prevEv != null && M.rows[M.rows.length - 1].t < M.tEnd) ev.push(hold(M.tEnd, prevEv));
  return {cyan, violet, bench, ev, areas};
}

// ------------------------------------------------------------------ view
const bookOf = (rec, k) => rec.books.find(b => b.book === k) || {book: k, name: k, class: ""};
function pickView(rec, vs) {
  const lines = [...new Set(rec.quotes.map(q => q.point))].sort((a, b) => (a ?? 0) - (b ?? 0));
  if (!lines.some(l => eq(l, vs.line))) vs.line = lines.some(l => eq(l, rec.default_line)) ? rec.default_line : (lines.length ? lines[lines.length - 1] : null);
  const latest = {};            // book -> its newest open quote at this line
  for (const q of rec.quotes) if (eq(q.point, vs.line) && q.status === "open") latest[q.book] = q;
  if (!rec.books.some(b => b.book === vs.book)) {
    const books = Object.values(latest).filter(q => !INDICATIVE(q)).sort((a, b) => b.decimal - a.decimal);
    const mine = S.status?.user?.my_books || [];          // your own books first, then the best sportsbook price, then any venue
    const best = books.find(q => mine.includes(q.book)) || books.find(q => !["prediction", "exchange"].includes(bookOf(rec, q.book).class)) || books[0];
    vs.book = rec.example?.book || (best ? best.book : (rec.books[0] ? rec.books[0].book : null));
  }
  return {lines, latest};
}
const lineText = (sel, line) => { const l = fmtLine(sel.market, line); return sel.market === "h2h" ? "Moneyline" : (sel.market === "totals" ? `${sel.side} ${l}` : `${l}`); };
const selText = (sel, line) => sel.market === "totals" ? `${sel.side} ${fmtLine(sel.market, line)}` : `${sel.side}${sel.market === "spreads" ? " " + fmtLine(sel.market, line) : ""}`;

function tipHtml(M, v) {
  const b = bookOf(M.rec, M.book); const sel = M.sel;
  const row = (k, val, cls = "") => `<span class="k">${k}</span><b class="${cls}">${val}</b>`;
  const q = v.q, f = v.f;
  return `<div class="pp-tt">${esc(stamp(v.t))}</div>
    <div class="muted">${esc(b.name)} · ${esc(selText(sel, M.line))} · ${esc(mktLabel(sel.sport, sel.market))} · ${esc(sel.period)}</div>
    <div class="pp-kv">${row("Odds", q ? esc(fmtAm(q.american)) : "Unavailable")}${row("Break-Even", fmtPct(v.breakEven))}${row("Forecast", fmtPct(v.prob))}${row("Edge", fmtEdge(v.edge), v.edge == null ? "" : (v.edge > 0 ? "pos" : "neg"))}${row("EV Per $100", v.ev == null ? "Unavailable" : fmtEv(v.ev), v.ev == null ? "" : (v.ev > 0 ? "pos" : "neg"))}${v.bench ? row("Pinnacle no-vig", fmtPct(v.bench.fair)) : ""}</div>
    ${v.ev == null ? `<div class="muted">EV unavailable: ${esc(v.evWhy)}</div>` : ""}
    ${q ? `<div class="muted">Quote ${v.seenAge < 1 ? "seen at this moment" : "last seen " + esc(ageText(v.seenAge)) + " before the cursor"} · price first seen ${esc(stamp(ms(q.first_seen)))}${q.source_ts ? " · book time " + esc(stamp(ms(q.source_ts))) : " · no book time"}</div>` : ""}
    <div class="muted">${f ? `Forecast ${v.fcAge < 1 ? "issued at this moment" : esc(ageText(v.fcAge)) + " old at the cursor"} · issued ${esc(stamp(ms(f.issued_ts || f.available_ts)))} · ${esc(f.version || f.source || "")} · ${esc(f.basis || "")}` : (M.fc.length ? "No forecast had been issued yet" : "No forecast recorded")}</div>
    ${v.notes.filter(n => n !== v.evWhy || v.ev != null).map(n => `<div class="warn">${esc(n)}</div>`).join("")}${decisionLine(M, v.t)}`;
}
function decisionLine(M, t) {
  const d = (M.events || []).filter(e => e.kind === "dec" && e.t <= t + 1000).sort((a, b) => b.t - a.t)[0];
  return d ? `<div class="muted">${esc(d.label)}</div>` : "";
}
function tableHtml(M) {
  const b = bookOf(M.rec, M.book);
  const head = ["First seen", "Changed", "Book", "Odds", "Break-Even", "Forecast", "Edge", "EV Per $100", "Quote age", "Forecast age", "Notes"];
  return `<div class="tblwrap" tabindex="0" role="group" aria-label="Table"><table class="tbl compact"><thead><tr>${head.map((h, i) => `<th${i >= 3 && i <= 9 ? ' class="num"' : ""}>${h}</th>`).join("")}</tr></thead><tbody>
    ${M.rows.map(v => `<tr class="clickable" tabindex="0" ${act("pp.row", v.t)}><td>${esc(stamp(v.t))}</td><td>${esc(v.changed.join(" + ") || "none")}</td><td>${esc(b.name)}</td><td class="num">${v.q ? esc(fmtAm(v.q.american)) : "Unavailable"}</td><td class="num">${fmtPct(v.breakEven)}</td><td class="num">${fmtPct(v.prob)}</td><td class="num ${v.edge == null ? "" : (v.edge > 0 ? "pos" : "neg")}">${fmtEdge(v.edge)}</td><td class="num ${v.ev == null ? "" : (v.ev > 0 ? "pos" : "neg")}">${v.ev == null ? "Unavailable" : fmtEv(v.ev)}</td><td class="num">${v.q ? esc(ageText(v.priceAge ?? v.seenAge)) : "Unavailable"}</td><td class="num">${v.f ? esc(ageText(v.fcAge)) : "Unavailable"}</td><td class="small">${esc([...(v.ev == null ? ["EV unavailable: " + v.evWhy] : []), ...v.notes.filter(n => n !== v.evWhy)].join(" · "))}</td></tr>`).join("") || `<tr><td colspan="11" class="empty">No recorded observations from this book at this line.</td></tr>`}
    </tbody></table></div><div class="muted small" style="margin-top:6px">One row per moment an input changed: a capture of this book, or a forecast becoming available. Quote age is measured on the book's clock when it reported one, otherwise from Iridium's capture.</div>`;
}
function notesHtml(M) {
  const rec = M.rec; const lastQ = [...M.steps].reverse().find(s => s.kind === "obs")?.q;
  const out = [];
  if (lastQ) {
    const fee = lastQ.raw_price != null ? `all-in price for one contract after the venue fee (${lastQ.fee_known ? "$" + Number(lastQ.fee).toFixed(2) : "unknown"})` : "sportsbook price with no fee, so before and after fees are the same";
    const push = lastQ.push_probability > 0 ? `a push refunds the stake (estimated push chance ${(100 * lastQ.push_probability).toFixed(1)}%)` : "no push is possible on this line";
    out.push(`<b>EV basis.</b> $100 × (forecast × payout − 1) at the ${esc(fee)}; ${esc(push)}. Forecasts are ${esc(M.fc[0]?.basis || M.undated[0]?.basis || "P(win | decided)")}.`);
  }
  if (M.fc.length) out.push(`<b>Model history.</b> ${M.fc.length} forecast${M.fc.length === 1 ? "" : "s"} recorded, the first available ${esc(stamp(M.fc[0].t))}. Before that no forecast was recorded, so none is drawn and EV is unavailable there.`);
  else if (!M.undated.length) out.push(`<b>Model history.</b> No Iridium forecast is recorded for this exact selection, so EV is unavailable. Each new scan stores its forecast; earlier dates are never filled in.`);
  M.undated.forEach(f => out.push(`<b>Current forecast ${fmtPct(f.prob)}.</b> Its issue time is unknown, so it is shown here and not on the timeline, and no EV history is drawn from it. ${esc(f.version || "")} · ${esc(f.basis || "")}`));
  out.push(M.bench.length ? `<b>${esc(rec.benchmark.label)}.</b> ${esc(rec.benchmark.note)} Method: ${esc(rec.benchmark.method)} de-vig of Pinnacle's own two-sided price at this line.` : `<b>No Pinnacle no-vig benchmark.</b> Pinnacle did not quote both sides of this market at this line in the stored captures.`);
  return out.map(x => `<div>${x}</div>`).join("");
}

function option(el, M) {
  const box = el.querySelector(".pp-canvas"); const W = box.clientWidth, H = box.clientHeight; const narrow = W < 560;
  const font = getComputedStyle(document.body).fontFamily, mono = getComputedStyle(document.documentElement).getPropertyValue("--mono").trim() || font;   // words in the interface face, figures (axes, end labels) in the figure face
  const txt = {color: C.t3, fontFamily: mono, fontSize: 11};
  const L = narrow ? 44 : 54, R = narrow ? 46 : 60, top = 12, gap = 40, bottom = 54;
  const plotH = Math.max(160, H - top - gap - bottom); const upH = Math.round(plotH * 0.6), loH = plotH - upH, loTop = top + upH + gap;
  const vs = VS[el._pp.vkey]; const d = seriesData(M); const b = bookOf(M.rec, M.book);
  const span = M.x1 - M.x0; const atEnd = vs.zoom[1] > 99;
  const fits = a => (a[1].xAxis - a[0].xAxis) / span * (W - L - R) >= a[0].name.length * 6.4 + 10;
  const areas = d.areas.map(a => fits(a) ? a : [{...a[0], label: {show: false}}, a[1]]);
  const axisTime = v => span > 36 * 3600e3 ? new Date(v).toLocaleDateString([], {month: "short", day: "numeric"}) + " " + new Date(v).toLocaleTimeString([], {hour: "numeric"}) : new Date(v).toLocaleTimeString([], {hour: "numeric", minute: "2-digit"});
  const xa = i => ({type: "time", gridIndex: i, min: M.x0, max: M.x1, axisLine: {lineStyle: {color: C.line}}, axisTick: {show: i === 1, lineStyle: {color: C.line}},
    axisLabel: i === 1 ? {...txt, hideOverlap: true, formatter: axisTime} : {show: false}, splitLine: {show: true, lineStyle: {color: C.line, opacity: .3}},
    axisPointer: {snap: false, lineStyle: {color: C.t1, opacity: .6, type: "solid"}, label: {show: i === 1, formatter: p => stamp(p.value), backgroundColor: C.selected, color: C.t1, borderColor: C.line2, borderWidth: 1, fontFamily: mono, fontSize: 11}}});
  const ya = (o) => ({type: "value", axisLine: {show: false}, axisTick: {show: false}, splitLine: {lineStyle: {color: C.line, type: [3, 4], opacity: .7}}, axisPointer: {show: false}, ...o});
  const lastObs = [...M.steps].reverse().find(s => s.kind === "obs");
  const line = (o) => ({type: "line", step: "end", connectNulls: false, showSymbol: true, symbolSize: 8, emphasis: {disabled: true}, cursor: "default", ...o});
  const marks = (M.events || []).filter(e => e.t >= M.x0 && e.t <= M.x1);
  const texts = [];
  const note = (y, text) => texts.push({type: "text", left: "center", top: y, silent: true, style: {text, fill: C.t3, font: `500 12px ${font}`}});
  if (!d.cyan.some(p => p.value[1] != null)) note(top + upH / 2 - 8, `No recorded quotes from ${b.name} at this line`);
  if (!d.ev.length) note(loTop + loH / 2 - 8, "EV unavailable: " + (M.rows.length ? M.rows[M.rows.length - 1].evWhy : "no observations"));
  return {
    animation: false, backgroundColor: "transparent", textStyle: {fontFamily: font},
    grid: [{left: L, right: R, top, height: upH}, {left: L, right: R, top: loTop, height: loH}],
    title: [{text: "Estimated EV per $100 Staked", left: L, top: loTop - 24, textStyle: {color: C.t2, fontFamily: font, fontSize: 12, fontWeight: 600}}],
    tooltip: {trigger: "axis", showContent: false, axisPointer: {type: "line"}},
    axisPointer: {link: [{xAxisIndex: "all"}]},
    xAxis: [xa(0), xa(1)],
    yAxis: [ya({gridIndex: 0, min: M.y0, max: M.y1, interval: M.yStep, axisLabel: {...txt, formatter: v => (100 * v).toFixed(M.yDec) + "%"}}),
      ya({gridIndex: 1, min: -M.evMax, max: M.evMax, interval: M.evMax / 2, axisLabel: {...txt, formatter: v => Math.abs(v) < 1e-9 ? "$0" : (v > 0 ? "+$" : "-$") + Math.abs(v)}}),
      {type: "value", gridIndex: 0, min: 0, max: 1, show: false, axisPointer: {show: false}}],
    dataZoom: [{type: "inside", xAxisIndex: [0, 1], filterMode: "none", zoomOnMouseWheel: "ctrl", moveOnMouseWheel: false, moveOnMouseMove: true, preventDefaultMouseMove: false, start: vs.zoom[0], end: vs.zoom[1]},
      {type: "slider", xAxisIndex: [0, 1], filterMode: "none", height: 16, bottom: 6, start: vs.zoom[0], end: vs.zoom[1], showDetail: false, showDataShadow: false, brushSelect: false, borderColor: C.line, backgroundColor: "rgba(0,0,0,0)", fillerColor: "rgba(56,221,248,.14)", handleStyle: {color: C.t2, borderColor: C.line2}, moveHandleSize: 0, dataBackground: {lineStyle: {opacity: 0}, areaStyle: {opacity: 0}}}],
    series: [
      line({id: "book", name: "break-even", xAxisIndex: 0, yAxisIndex: 0, data: d.cyan, z: 5, lineStyle: {color: C.cyan, width: 2}, itemStyle: {color: C.cyan, borderColor: C.panel, borderWidth: 1.5},
        endLabel: {show: atEnd && !!lastObs && d.cyan[d.cyan.length - 1]?.value[1] != null, formatter: () => fmtAm(lastObs.q.american), color: C.t1, fontFamily: mono, fontWeight: 600, fontSize: 12, distance: 6},
        labelLayout: {moveOverlap: "shiftY"},
        markArea: {silent: true, itemStyle: {color: "rgba(146,158,178,.09)"}, label: {color: C.context, fontFamily: font, fontSize: 11, position: "insideTop", distance: 4}, data: areas}}),
      line({id: "model", name: "model", xAxisIndex: 0, yAxisIndex: 0, data: d.violet, z: 4, lineStyle: {color: C.violet, width: 2}, itemStyle: {color: C.violet, borderColor: C.panel, borderWidth: 1.5},
        endLabel: {show: atEnd && d.violet.length > 0, formatter: () => (100 * M.fc[M.fc.length - 1].prob).toFixed(1) + "%", color: C.t2, fontFamily: mono, fontSize: 11, distance: 6}, labelLayout: {moveOverlap: "shiftY"}}),
      line({id: "bench", name: "benchmark", xAxisIndex: 0, yAxisIndex: 0, data: d.bench, z: 3, symbol: "none", lineStyle: {color: C.t1, width: 1.5, type: [5, 4], opacity: .8}, itemStyle: {color: C.t1}}),
      // sign is carried by position against the zero line and by the green / red half of the plot, never by the line colour alone
      line({id: "ev", name: "ev", xAxisIndex: 1, yAxisIndex: 1, data: d.ev, z: 4, lineStyle: {color: C.t1, width: 2}, itemStyle: {color: C.t1, borderColor: C.panel, borderWidth: 1.5},
        markLine: {silent: true, symbol: "none", label: {show: false}, lineStyle: {color: C.t3, type: [4, 4], width: 1}, data: [{yAxis: 0}]},
        markArea: {silent: true, label: {show: false}, data: [[{yAxis: 0, itemStyle: {color: "rgba(60,225,175,.07)"}}, {yAxis: M.evMax}], [{yAxis: -M.evMax, itemStyle: {color: "rgba(255,126,151,.07)"}}, {yAxis: 0}]]}}),
      {id: "marks", type: "scatter", xAxisIndex: 0, yAxisIndex: 2, z: 6, silent: true, emphasis: {disabled: true}, data: marks.map(e => ({value: [e.t, 0.96], symbol: e.kind === "jr" ? "circle" : "diamond", symbolSize: e.kind === "jr" ? 8 : 9, itemStyle: {color: e.kind === "jr" ? C.warn : C.violet, borderColor: C.panel, borderWidth: 1.5}}))},
    ],
    graphic: texts,
  };
}

function shell(el, rec) {
  const st = ST[el.dataset.pp]; const ex = rec.example;
  el.innerHTML = `<div class="pp-head"></div>
    ${ex ? `<div class="pp-ex"><div class="muted small">${esc(ex.note)}</div><div class="chips pp-scroll" role="group" aria-label="Example case">${ex.cases.map(c => `<button type="button" class="chip ${c.case === ex.case ? "acc" : "outline"}" aria-pressed="${c.case === ex.case}" ${act("pp.case", c.case)}>${esc(c.title)}</button>`).join("")}</div></div>` : ""}
    <div class="pp-books chips pp-scroll" role="group" aria-label="Sportsbook"></div><div class="pp-lines"></div>
    <div class="pp-legend legend"></div>
    <div class="pp-plot" tabindex="0" role="group"><div class="pp-tip" role="status"></div><div class="pp-canvas"></div></div>
    <div class="pp-tools"><button type="button" class="btn ghost sm" ${act("pp.zoom", "in")} aria-label="Zoom in on the time axis">Zoom in</button><button type="button" class="btn ghost sm" ${act("pp.zoom", "out")} aria-label="Zoom out on the time axis">Zoom out</button><button type="button" class="btn ghost sm" ${act("pp.zoom", "reset")}>Reset zoom</button><span class="muted small pp-hint">Drag to pan · Ctrl + scroll or pinch to zoom · arrow keys step through observations</span></div>
    <details class="pp-obs"${VS[el._pp.vkey].open ? " open" : ""}><summary class="small" style="cursor:pointer"></summary><div class="pp-table"></div></details>
    <div class="pp-notes small dim"></div>
    <div class="pp-foot">${st.example ? `<button type="button" class="btn link" ${act("pp.example", null)}>← Back to this game</button>` : `<button type="button" class="btn link" ${act("pp.example", "fixed51")}>Worked example</button><span class="muted small">A labelled fixture with a constant 51% forecast, for checking the arithmetic.</span>`}</div>
    <div class="sr-only pp-live" aria-live="polite"></div>`;
  el.querySelector(".pp-obs").addEventListener("toggle", e => { VS[el._pp.vkey].open = e.target.open; });
}

/** Fill every part from the current (book, line): header, selector, legend, chart, table, notes. */
function paint(el) {
  const p = el._pp; const rec = p.rec; const vs = VS[p.vkey]; const sel = rec.selection;
  const {lines, latest} = pickView(rec, vs);
  const M = p.M = modelFor(rec, vs.book, vs.line); M.events = EVENTS[el.dataset.pp] || [];
  const b = bookOf(rec, vs.book);
  const focusId = document.activeElement && el.contains(document.activeElement) ? document.activeElement.dataset.ppf : null;
  const label = {fixture: "Fixture", demo: "Demo", replay: "Replay", live: "Live"}[rec.data_label] || "";
  el.querySelector(".pp-head").innerHTML = `<div class="pp-title"><b>${esc(b.name)}</b> <span class="muted">·</span> ${esc(selText(sel, vs.line))} <span class="muted">·</span> ${esc(mktLabel(sel.sport, sel.market))}${sel.market === "h2h" ? "" : " " + esc(fmtLine(sel.market, vs.line))} <span class="muted">·</span> ${esc(sel.period)} ${label ? `<span class="dlabel ${esc(rec.data_label)}">${label}</span>` : ""}</div>
    <div class="muted small">${esc(sel.away)} @ ${esc(sel.home)} · times in ${esc(tzName())} · ${rec.captures.length} capture${rec.captures.length === 1 ? "" : "s"}${b.class && b.class !== "soft" ? " · " + esc(b.class.replace("_", " ")) + (b.class === "prediction" || b.class === "exchange" ? " venue, not a sportsbook" : " book") : ""}</div>`;
  el.querySelector(".pp-books").innerHTML = rec.books.map(x => { const q = latest[x.book]; return `<button type="button" class="chipbtn" data-ppf="b:${esc(x.book)}" aria-pressed="${x.book === vs.book}" ${act("pp.book", x.book)}><span>${esc(x.name)}</span><span class="q">${q ? esc(fmtAm(q.american)) + (INDICATIVE(q) ? " · indicative" : "") : "no price"}</span></button>`; }).join("") || `<span class="muted small">No book has quoted this selection in the stored captures.</span>`;
  el.querySelector(".pp-lines").innerHTML = lines.length > 1 ? `<div class="seg" role="group" aria-label="Exact line">${lines.map(l => `<button type="button" data-ppf="l:${l}" aria-pressed="${eq(l, vs.line)}" ${act("pp.line", l)}>${esc(lineText(sel, l))}</button>`).join("")}</div><span class="muted small">Each line is a different bet with its own history.</span>` : "";
  const anyStale = M.rows.some(r => r.q && r.quoteState !== "fresh" && r.quoteState !== "indicative");
  el.querySelector(".pp-legend").innerHTML = `<span><i style="background:${C.cyan}"></i>${esc(b.name)} · Break-Even</span><span><i style="background:${C.violet}"></i>Iridium model · Win probability${M.fc.length ? "" : " (none recorded)"}</span>${M.bench.length ? `<span><i style="background:none;border-top:2px dashed ${C.t1};height:0"></i>${esc(rec.benchmark.label)}</span>` : ""}${anyStale ? `<span><i class="dot" style="background:none;box-shadow:inset 0 0 0 2px ${C.warn}"></i>stale quote</span>` : ""}${M.events.length ? `<span><i class="dot" style="background:${C.violet};border-radius:0;transform:rotate(45deg)"></i>Saved decision</span><span><i class="dot" style="background:${C.warn}"></i>Journal entry</span>` : ""}`;
  const plot = el.querySelector(".pp-plot");
  plot.setAttribute("aria-label", `Price and value history for ${selText(sel, vs.line)} at ${b.name}: ${M.rows.length} recorded changes. Arrow keys move through them, plus and minus zoom, zero resets.`);
  p.chart.setOption(option(el, M), true);
  el.querySelector(".pp-obs summary").textContent = `View observations (${M.rows.length})`;
  el.querySelector(".pp-table").innerHTML = tableHtml(M);
  el.querySelector(".pp-notes").innerHTML = notesHtml(M);
  p.cursor = null; showAt(el, null);
  if (focusId) { const f = el.querySelector(`[data-ppf="${CSS.escape(focusId)}"]`); if (f) f.focus(); }
}

/** Put the cursor at time t (null = no cursor). The phone layout keeps a reading on screen: the latest row when there is no cursor. */
function showAt(el, t, viaChart) {
  const p = el._pp; const M = p.M; const tip = el.querySelector(".pp-tip");
  const inFlow = getComputedStyle(tip).position === "static";
  if (t == null && inFlow && M.rows.length) { tip.innerHTML = `<div class="muted">Latest reading · tap the chart to inspect another time</div>` + tipHtml(M, M.rows[M.rows.length - 1]); tip.style.display = "block"; return; }
  if (t == null) { tip.style.display = "none"; return; }
  const v = valueAt(M, t); p.cursor = t;
  tip.innerHTML = tipHtml(M, v); tip.style.display = "block";
  if (!inFlow) { const x = p.chart.convertToPixel({xAxisIndex: 0}, t); const w = el.querySelector(".pp-plot").clientWidth; const tw = tip.offsetWidth; tip.style.left = Math.max(4, Math.min(w - tw - 4, x > w / 2 ? x - tw - 16 : x + 16)) + "px"; }
  if (!viaChart) { const x = p.chart.convertToPixel({xAxisIndex: 0}, t); p.chart.dispatchAction({type: "showTip", x, y: 40}); el.querySelector(".pp-live").textContent = `${stamp(t)}: odds ${v.q ? fmtAm(v.q.american) : "not available"}, break-even ${fmtPct(v.breakEven)}, forecast ${fmtPct(v.prob)}, edge ${fmtEdge(v.edge)}, EV per $100 ${v.ev == null ? "unavailable, " + v.evWhy : fmtEv(v.ev)}.`; }
}
function zoom(el, how) {
  const vs = VS[el._pp.vkey]; let [a, b] = vs.zoom; const mid = el._pp.cursor != null ? 100 * (el._pp.cursor - el._pp.M.x0) / (el._pp.M.x1 - el._pp.M.x0) : (a + b) / 2;
  const w = how === "in" ? (b - a) / 2 : (b - a) * 2;
  if (how === "reset" || w >= 100) { a = 0; b = 100; } else { a = Math.max(0, mid - w / 2); b = Math.min(100, a + w); a = Math.max(0, b - w); }
  if (b - a < 0.5) return;
  el._pp.chart.dispatchAction({type: "dataZoom", start: a, end: b});
}
function stepCursor(el, dir) {
  const p = el._pp; const ts = p.M.rows.map(r => r.t); if (!ts.length) return;
  let i = ts.length - 1;                       // the first key press lands on the latest record
  if (dir === "home") i = 0;
  else if (dir !== "end" && p.cursor != null) { const after = ts.findIndex(t => t > p.cursor + 1); const before = ts.filter(t => t < p.cursor - 1).length - 1; i = dir > 0 ? (after < 0 ? ts.length - 1 : after) : Math.max(0, before); }
  const vs = VS[p.vkey]; const pos = 100 * (ts[i] - p.M.x0) / (p.M.x1 - p.M.x0);
  if (pos < vs.zoom[0] || pos > vs.zoom[1]) p.chart.dispatchAction({type: "dataZoom", start: 0, end: 100});
  showAt(el, ts[i]);
}

async function draw(el) {
  const key = el.dataset.pp; const st = ST[key] || (ST[key] = {example: null});
  if (el._pp) { el._pp.ro.disconnect(); el._pp.chart.dispose(); el._pp = null; }      // a redraw (example on / off) starts clean
  el.innerHTML = skeleton(3);
  let ec, rec;
  try { [ec, rec] = await Promise.all([loadLib(), fetchRec(key, st)]); }
  catch (err) { if (el.isConnected) el.innerHTML = errorBox(err.message || String(err)) + `<button type="button" class="btn ghost sm" ${act("pp.retry")}>Retry</button>`; return; }
  if (!el.isConnected || ST[key] !== st) return;
  if (!rec.quotes.length) { el.innerHTML = `<div class="muted small">No recorded quotes for this selection yet. The chart fills in as scans capture prices.</div>`; return; }
  const vkey = st.example ? "example:" + st.example : key;
  VS[vkey] = VS[vkey] || {book: null, line: undefined, zoom: [0, 100], open: false};
  el._pp = {rec, vkey, cursor: null};
  shell(el, rec);
  const chart = el._pp.chart = ec.init(el.querySelector(".pp-canvas"), null, {renderer: "canvas"});
  el._pp.ro = new ResizeObserver(() => { if (!el.isConnected || !el._pp || el._pp.chart !== chart) return; chart.resize(); if (el._pp.M) chart.setOption(option(el, el._pp.M), true); });
  chart.on("updateAxisPointer", e => { const a = (e.axesInfo || []).find(x => x.axisDim === "x"); if (a) showAt(el, a.value, true); });
  chart.on("globalout", () => { if (document.activeElement !== el.querySelector(".pp-plot")) { el._pp.cursor = null; showAt(el, null); } });
  chart.on("datazoom", () => { const vs = VS[el._pp.vkey]; const was = vs.zoom[1] > 99; const z = chart.getOption().dataZoom[0]; vs.zoom = [z.start, z.end]; if (was !== z.end > 99) chart.setOption(option(el, el._pp.M), true); });
  const plot = el.querySelector(".pp-plot");
  plot.addEventListener("keydown", e => {
    const k = e.key; let used = true;
    if (k === "ArrowLeft") stepCursor(el, -1); else if (k === "ArrowRight") stepCursor(el, 1); else if (k === "Home") stepCursor(el, "home"); else if (k === "End") stepCursor(el, "end");
    else if (k === "+" || k === "=") zoom(el, "in"); else if (k === "-") zoom(el, "out"); else if (k === "0") zoom(el, "reset");
    else if (k === "Escape" && el._pp.cursor != null) { el._pp.cursor = null; chart.dispatchAction({type: "hideTip"}); showAt(el, null); e.stopPropagation(); }
    else used = false;
    if (used) e.preventDefault();
  });
  plot.addEventListener("blur", () => { el._pp.cursor = null; chart.dispatchAction({type: "hideTip"}); showAt(el, null); });
  INST.add(el);
  paint(el);
  el._pp.ro.observe(el.querySelector(".pp-canvas"));
}

/** HTML for a chart slot; call mountPaths(root) after it is in the document. */
export const pathSlot = (eventId, market, side, opts = {}) => `<div class="pp${opts.big ? " big" : ""}" data-pp="${esc(`${eventId}|${market}|${side}`)}"></div>`;
export function mountPaths(root = document) {
  for (const el of INST) if (!el.isConnected) { if (el._pp) { el._pp.ro.disconnect(); el._pp.chart.dispose(); } INST.delete(el); }
  root.querySelectorAll("[data-pp]:not([data-ready])").forEach(el => { el.dataset.ready = "1"; draw(el); });
}
/** Saved decisions and journal entries for a selection ([{t, kind: "dec" | "jr", label}]), marked on the time axis. */
export function setPathEvents(key, events) { EVENTS[key] = events || []; for (const el of INST) if (el.isConnected && el.dataset.pp === key && el._pp && el._pp.M) paint(el); }

const slotOf = node => node.closest("[data-pp]");
on("pp.book", (book, node) => { const el = slotOf(node); VS[el._pp.vkey].book = book; paint(el); });
on("pp.line", (line, node) => { const el = slotOf(node); VS[el._pp.vkey].line = line; paint(el); });
on("pp.zoom", (how, node) => zoom(slotOf(node), how));
on("pp.row", (t, node) => { const el = slotOf(node); const plot = el.querySelector(".pp-plot"); plot.scrollIntoView({block: "nearest"}); plot.focus({preventScroll: true}); showAt(el, t); });
on("pp.example", (c, node) => { const el = slotOf(node); ST[el.dataset.pp] = {example: c}; draw(el); });
on("pp.case", (c, node) => { const el = slotOf(node); ST[el.dataset.pp] = {example: c}; draw(el); });
on("pp.retry", (a, node) => { const el = slotOf(node); if (el) draw(el); });
