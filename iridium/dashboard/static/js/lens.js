// ============================================================================
// Iridium Lens: the decision workspace for ONE exact contract, organised around three questions:
//   What is available?      selection, line, venue, price, size, verification time + the price ruler and venue ladder
//   Why investigate it?     no-vig probability, evidence for, evidence against, still unknown
//   What changes it?        price thresholds, eligibility constraints, exposure limits
// The most important numbers are visible at once; calculations and source records sit behind expanders.
// Every number comes from the board payload or from the pricing engine (/api/whatif); nothing is estimated here.
// ============================================================================
import {C, S, esc, act, fmtAm, pct, pts, money, amer, fmtPt, mktLabel, when, stamp, stampFull, lastObserved, ageText, units, titleCase, SPORT_NAMES, ELIG_LABEL, REASON_TEXT, FAM, sigType, T, api, latest, isStale, evOf, hrefTo, stateOf, scopeOf, degraded, bookName, myBooks, copyBtn, closeBtn, on, ago, kellyX, maxBetPct, prefs, setPref, dlong, ptsH, post, del, toast, undoable, copyText, roveTabs} from "./core.js";
import {minus, tzName, evPct, stakeTxt, priced, announce} from "./core.js";
import {slot} from "./slots.js";
import {initTimelines} from "./charts.js";
import {lineSlot, mountLines, fetchOnce, panelUrl} from "./linechart.js";

export const L = {key: null, venue: null, data: {}, openVenue: null, opts: {}, tab: ["prices", "evidence", "risk", "history"].includes(prefs().lensTab) ? prefs().lensTab : "prices"};
export const TABS = [["prices", "Prices"], ["evidence", "Evidence"], ["risk", "Risk"], ["history", "History"]];
on("lens.venue", v => { L.openVenue = L.openVenue === v ? null : v; refreshLens(L.opts, "body"); });
on("lens.tab", t => { const box = document.querySelector("#lens .lcalc"); if (box && !box.open) box.open = true; else if (L.tab === t) return; L.tab = t; setPref("lensTab", t); refreshLens(L.opts, "body"); const b = document.querySelector(`#lens .ltabs [data-arg='${JSON.stringify(t).replace(/'/g, "&#39;")}']`); if (b) b.focus({preventScroll: true}); });
const cents = c => c == null ? "Unavailable" : (100 * c).toFixed(1) + "¢";
export const selText = p => `${p.side}${fmtPt(p.market, p.point)}`;
export const playable = p => scopeOf(p) === "playable";
export const actionable = p => p.current ? (p.current.actionable || stateOf(p) === "research_only") : playable(p);
const amerTxt = a => a == null ? "Unavailable" : (a > 0 ? "+" + a : String(a));
const pickOf = key => (S.board?.picks || []).find(x => x.selection_key === key);
/** The venue the panel prices: the row the reader chose in the ladder, else the venue the Desk row shows for this scope. */
const venueFor = key => L.venue || pickOf(key)?.best_venue?.venue || null;

/** The engine numbers (what-if ladder), the stored history and the watches for a selection, loaded INDEPENDENTLY and cached
 *  per scan: one failing request leaves the other parts usable, and each part can be retried on its own. */
const PARTS = {
  panel: key => fetchOnce(panelUrl(key, venueFor(key))),
  whatif: key => api(`/api/whatif?selection_key=${encodeURIComponent(key)}`),
  history: key => api(`/api/history?selection_key=${encodeURIComponent(key)}&environment=${encodeURIComponent(S.status?.environment || "")}`),
  watches: key => api(`/api/watches?selection_key=${encodeURIComponent(key)}&environment=${encodeURIComponent(S.status?.environment || "")}`).then(r => r.watches || []),
};
export async function loadLensData(key, only = null) {
  const scan = S.status?.scan_id ?? 0;
  const cur = L.data[key] && L.data[key].scan === scan ? L.data[key] : (L.data[key] = {scan, panel: null, whatif: null, history: null, watches: null, errors: {}, loading: {}});
  const names = only ? [only] : Object.keys(PARTS).filter(n => cur[n] == null && !cur.errors[n]);
  if (!names.length) return cur;
  names.forEach(n => { cur.loading[n] = true; delete cur.errors[n]; });
  const rs = await latest("lens:" + key + ":" + names.join(","), () => Promise.allSettled(names.map(n => PARTS[n](key))));
  rs.forEach((r, i) => { const n = names[i]; cur.loading[n] = false; if (r.status === "fulfilled") cur[n] = r.value; else { if (isStale(r.reason)) return; cur[n] = null; cur.errors[n] = r.reason?.message || "request failed"; } });
  return cur;
}
/** A failed part: the error, and a retry that re-requests ONLY that part. */
const partError = (d, name, what) => d && d.errors && d.errors[name] ? `<div class="errbox" role="alert">${esc(what)} could not be loaded: ${esc(d.errors[name])} <button type="button" class="btn ghost sm" ${act("lens.retry", name)}>Retry</button></div>` : "";
on("lens.retry", async name => { if (!L.key) return; await loadLensData(L.key, name); refreshLens(L.opts, "parts"); });

// ------------------------------------------------------------------ the model: five blocks, drawn from /api/panel
/** A price age in a few characters: "12s", "2m", "1.5h", "2d". Unknown says so. */
export const ageS = a => a == null ? "age unknown" : (a < 0 ? "clock error" : (a < 1 ? Math.max(1, Math.round(a * 60)) + "s" : (a < 60 ? Math.round(a) + "m" : (a < 1440 ? (a / 60).toFixed(1) + "h" : Math.round(a / 1440) + "d"))));
const stepPx = (s, unit) => unit === "cents" ? Math.round(100 * s.prob) + "\u00a2" : minus(fmtAm(s.american));
/** A quote that is not fresh keeps its figure and its sign and loses the green or red: a stale price is dimmed and named, never scored. */
const live = s => !s || s === "fresh";
const basis = s => live(s) ? "after fees" : `at ${/^[aeiou]/.test(s) ? "an" : "a"} ${s} price`;
const evSpan = (x, status, short) => x == null ? `<span class="miss">${short ? "unknown" : "EV unknown"}</span>` : `<span class="${live(status) ? (x > 0 ? "pos" : (x < 0 ? "neg" : "")) : "muted"}">${esc(minus(evPct(x)))}</span>`;
const rowPx = r => r.raw_price != null ? "$" + Number(r.raw_price).toFixed(2) : (r.american != null ? minus(fmtAm(r.american)) : "no price");
/** The age of a ladder row. Its status word is printed only where it differs from the one the verdict line already says. */
const rowAge = (r, said) => `${esc(ageS(r.age_min))}${!live(r.quote_status) && r.quote_status !== said ? ` · <span class="${esc(r.quote_status)}">${esc(r.quote_status)}</span>` : ""}`;
/** The probability spectrum: what the offered price implies, the reference's no-vig probability, and the range that probability takes
 *  across the four devig methods. That range is a spread across methods; it is labelled as that and is nobody's estimate.
 *  The band between the two marks is green where the offer costs less than the reference and red where it costs more. When the
 *  venue's fee is unknown the mark is the ask before the fee: it is drawn hollow, named as that, and no band is drawn. */
function spectrum(sp, v) {
  if (!sp || sp.fair == null) return `<p class="muted small">No reference price for this line.</p>`;
  const b = sp.band, vals = [sp.offered, sp.fair, b?.lo, b?.hi].filter(x => x != null);
  let lo = Math.min(...vals), hi = Math.max(...vals); const span = Math.max(0.03, (hi - lo) * 1.6), mid = (lo + hi) / 2; lo = mid - span / 2; hi = mid + span / 2;
  const W = 400, X = x => (8 + (W - 16) * (x - lo) / (hi - lo)).toFixed(1), p1 = x => (100 * x).toFixed(1);
  const range = b ? `${p1(b.lo)} to ${p1(b.hi)}%` : "";
  const unk = sp.fee_known === false || (sp.fee_known == null && !!v && v.exchange && v.ev == null);      // an older payload has no flag: a share with no EV is one whose fee is unknown
  const ref = `${sp.fair_source === "pinnacle" ? "Pinnacle" : (titleCase(String(sp.fair_source || "").replace("_", " ")) || "Reference")} no-vig`;
  const gap = sp.offered != null && !unk ? `<rect x="${Math.min(X(sp.offered), X(sp.fair))}" y="9" width="${Math.abs(X(sp.offered) - X(sp.fair)).toFixed(1)}" height="8" fill="${sp.offered < sp.fair ? C.good : C.bad}" opacity=".28"/>` : "";
  const say = `${unk ? "The ask before the fee, which is unknown," : "Offered price"} implies ${sp.offered != null ? p1(sp.offered) + "%" : "nothing: no price"}. ${ref} ${p1(sp.fair)}%.${sp.crosses && !unk ? " The offer sits inside the devig range, so the sign of the edge depends on the method." : ""}${b ? ` Across the four devig methods ${range}: ${Object.entries(b.methods).map(([k, x]) => `${k} ${p1(x)}%`).join(", ")}.` : ""}`;
  return `<svg class="lm-spec" viewBox="0 0 ${W} 26" role="img" aria-label="${esc(say)}"><title>${esc(say)}</title><line x1="8" y1="13" x2="${W - 8}" y2="13" stroke="${C.line2}" stroke-width="2"/>
      ${b ? `<rect x="${X(b.lo)}" y="6" width="${Math.max(3, X(b.hi) - X(b.lo)).toFixed(1)}" height="14" rx="3" fill="${C.t3}" opacity=".45"/>` : ""}
      ${gap}<line x1="${X(sp.fair)}" y1="2" x2="${X(sp.fair)}" y2="24" stroke="${C.t1}" stroke-width="2"/>${sp.offered != null ? `<circle cx="${X(sp.offered)}" cy="13" r="${unk ? 4.5 : 5.5}" fill="${unk ? C.canvas : C.cyan}" stroke="${unk ? C.cyan : C.canvas}" stroke-width="2"/>` : ""}</svg>
    <div class="lm-lg"><span class="k off${unk ? " unk" : ""}"><i></i>${unk ? "Before fee" : "Offered"} <b>${sp.offered != null ? p1(sp.offered) + "%" : "no price"}</b></span><span class="k fair"><i></i>${esc(ref)} <b>${p1(sp.fair)}%</b></span>${b ? `<span class="k band"><i></i>${sp.crosses && !unk ? "Inside devig range" : "Devig methods"} <b>${range}</b></span>` : ""}</div>`;
}
/** Execution, only for a Kalshi or Polymarket quote whose order book was read: the average all-in cost of filling through each
 *  level, joined point to point (an average climbs inside a level, it does not jump). The dashed line stands where the first
 *  level with a negative net value begins: at the left edge when the top of the book is already negative. */
function executionBlock(ex, be) {
  const ls = ex.levels, W = 518, H = 40, maxQ = ls[ls.length - 1].cum_size, cs = ls.map(l => l.avg_cost), lo = Math.min(...cs) - 0.005, hi = Math.max(...cs) + 0.005;
  const X = q => (8 + (W - 16) * q / maxQ).toFixed(1), Y = c => (H - 6 - (H - 12) * (c - lo) / (hi - lo)).toFixed(1);
  const path = `M8 ${Y(ls[0].avg_cost)}` + ls.map(l => ` L${X(l.cum_size)} ${Y(l.avg_cost)}`).join("");
  const neg = ex.negative_at, nx = neg ? X(neg.level ? ls[neg.level - 1].cum_size : 0) : null, cents = c => (100 * c).toFixed(1) + "\u00a2";
  const say = `Order book, asks, cumulative: ${ls.map(l => `${Math.round(l.cum_size)} shares at ${cents(l.avg_cost)} all-in, net ${minus(evPct(l.ev))}`).join("; ")}.`;
  const first = ex.avg_cost_at_size != null ? `Average <b>${cents(ex.avg_cost_at_size)}</b> for ${Math.round(ex.size_wanted)} shares, after fees` : (ex.size_wanted ? `Book cannot fill <b>${Math.round(ex.size_wanted)}</b> shares` : `<b>${Math.round(ls[0].cum_size)}</b> shares at <b>${cents(ls[0].avg_cost)}</b>, ${esc(minus(evPct(ls[0].ev)))}`);
  return `<section class="lm-b" data-block="execution" aria-label="Execution"><svg class="lm-depth" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(say)}"><title>${esc(say)}</title><path d="${path}" fill="none" stroke="${C.cyan}" stroke-width="2"/>${neg ? `<line x1="${nx}" y1="3" x2="${nx}" y2="${H - 3}" stroke="${C.warn}" stroke-dasharray="3 3"/>` : ""}</svg>
    <div class="lm-lg"><span>${first}</span><span>${neg ? `Net value negative from <b>$${Number(neg.price).toFixed(2)}</b>` : `Net positive, ${ls.length} levels`}</span>${be ? `<span>Break-even <b>${esc(be)}</b></span>` : ""}</div></section>`;
}
/** The five blocks the panel opens on: verdict, spectrum, line movement, venues, price steps. Where an order book was read,
 *  execution takes the place of the price steps and carries the break-even (Aidan, 24 December 2026): on an exchange the depth
 *  of the book is what limits the edge. Every figure is a field of /api/panel; one that is not there says so.
 *  Venue rows: four (three beside an execution block), always the chosen venue and any venue whose order book was read, then the
 *  best net EV. The break-even of a share price is cut down to a tenth of a cent, never rounded up past the price that breaks even. */
export function lensModel(p, d) {
  const m = d?.panel;
  if (!m) return d?.errors?.panel ? partError(d, "panel", "The price model") : `<div class="skeleton" style="min-height:420px"></div>`;
  const v = m.verdict, sens = m.sensitivity, mp = sens?.min_positive;
  const st = v?.quote_status;
  const verdict = v && v.venue ? `<b class="lm-ev">${evSpan(v.ev, st)}</b><span class="lm-u">${v.ev == null && live(st) ? "" : esc(basis(st))}</span><span class="grow"></span><span class="lm-at"><b>${esc(rowPx(v))}</b> ${esc(v.venue_name)} · ${esc(ageS(v.age_min))}</span>` : `<span class="miss">No venue quotes this contract.</span>`;
  const all = m.ladder || [], must = all.filter(r => r.selected || r.verification === "book_read"), free = all.filter(r => !must.includes(r)).slice(0, Math.max(0, (m.execution ? 3 : 4) - must.length)), rows = all.filter(r => must.includes(r) || free.includes(r));
  const ladder = rows.map(r => `<button type="button" class="lm-row" aria-pressed="${!!r.selected}" ${act("lens.pick", r.venue)}><span class="nm">${esc(r.name)}</span><b class="n">${esc(rowPx(r))}</b><span class="n">${evSpan(r.ev, r.quote_status, true)}</span><span class="n age">${rowAge(r, st)}</span></button>`).join("");
  const be = mp && (mp.american != null || mp.prob != null) ? (sens.unit === "cents" ? (Math.floor(1000 * mp.prob + 1e-6) / 10).toFixed(1) + "\u00a2" : minus(fmtAm(mp.american))) : "";
  const strip = sens ? `<div class="lm-strip" role="list">${sens.steps.map(s => `<span role="listitem" class="${s.offered ? "now" : ""}"><b>${esc(stepPx(s, sens.unit))}</b>${evSpan(s.ev, st)}</span>`).join("")}${be ? `<span role="listitem" class="be">Break-even<b>${esc(be)}</b></span>` : ""}</div>` : `<p class="muted small">Fee unknown, so no price steps.</p>`;
  return `<section class="lm-b lm-verdict" data-block="verdict" aria-label="Verdict">${verdict}</section>
    <section class="lm-b" data-block="spectrum" aria-label="Probability spectrum">${spectrum(m.spectrum, v)}</section>
    <section class="lm-b" data-block="movement" aria-label="Line movement">${m.movement ? lineSlot(`${p.event.id}|${p.market}|${p.side}`, {venue: v?.venue || null, panelVenue: venueFor(p.selection_key), line: p.point ?? null, panelKey: p.selection_key, h: matchMedia("(max-width:719px)").matches ? 280 : 272, compact: true}) : `<p class="muted small">No Pinnacle observation on this line yet.</p>`}</section>
    <section class="lm-b" data-block="ladder" aria-label="Venues on this contract"><div class="lm-ladder" role="group" aria-label="Choose a venue">${ladder || `<p class="muted small">No venue quotes this exact contract.</p>`}</div></section>
    ${m.execution ? executionBlock(m.execution, be) : `<section class="lm-b" data-block="sensitivity" aria-label="Price sensitivity">${strip}</section>`}`;
}
on("lens.pick", async v => { if (!L.key || L.venue === v) return; L.venue = v; await loadLensData(L.key, "panel"); refreshLens(L.opts, "parts");
  // the redraw replaced the pressed row: put the keyboard back on it and say what the verdict now reads
  const row = document.querySelector('#lens .lm-row[aria-pressed="true"]'), vd = L.data[L.key]?.panel?.verdict;
  if (row) row.focus({preventScroll: true});
  if (vd && vd.venue === v) announce(`${vd.venue_name}: ${vd.ev == null ? "EV unknown" : minus(evPct(vd.ev))}${vd.ev == null && live(vd.quote_status) ? "" : " " + basis(vd.quote_status)}`); });

// ------------------------------------------------------------------ pieces
export function copyPriceText(p) {
  const v = p.best_venue; return `${selText(p)} ${mktLabel(p.event.sport, p.market)} · ${p.event.away} @ ${p.event.home} · ${v ? (v.raw_price != null ? "$" + Number(v.raw_price).toFixed(2) + " (" + amer(v.decimal) + " after fees)" : amer(v.decimal)) + " at " + (v.name || bookName(v.venue)) : "no usable price"} · no-vig ${pct(p.fair_prob)} · EV ${v ? evPct(p.ev) : "Unavailable"} · edge ${v ? pts(p.edge) : "Unavailable"} · suggested stake ${actionable(p) && p.stake > 0 ? stakeTxt(p.stake) : "$0"} · ${ELIG_LABEL[stateOf(p)] || stateOf(p)} · as of ${p.current ? stamp(p.current.as_of) : stamp(p.scan_at)}`;
}
export function summaryText(p) {
  const v = p.best_venue; const c = p.contract || {}; const pf = p.portfolio || {};
  return [`1. Proposition: ${selText(p)} · ${mktLabel(p.event.sport, p.market)} · ${c.period === "full_game" ? "full game" : (c.period || "")} · settles on the official score`,
    `2. ${lastObserved(p) ? "Last observed price" : "Available price"}: ${v ? (v.raw_price != null ? "$" + Number(v.raw_price).toFixed(2) : amer(v.decimal)) + " at " + (v.name || bookName(v.venue)) : "none"}`,
    `3. No-vig probability: ${pct(p.fair_prob)} (${p.fair_source === "pinnacle" ? "Pinnacle" : p.fair_source})`,
    `4. Net EV: ${v ? evPct(p.ev) : "Unavailable"} of the money risked after fees · edge ${v ? pts(p.edge) : "Unavailable"}`,
    `5. Approved stake: ${actionable(p) && p.stake > 0 ? stakeTxt(p.stake) + " (" + units(p.stake) + ")" : "$0"}${pf.binding ? " · limited by the " + pf.binding + " cap" : ""}`,
    `6. Status: ${ELIG_LABEL[stateOf(p)] || stateOf(p)}${(p.current?.reasons || p.reason_codes || []).length ? " · " + (p.current?.reasons || p.reason_codes).map(r => REASON_TEXT[r] || r).join(" ") : ""}`,
    `${p.event.away} @ ${p.event.home} · ${when(p.event.commence)}`].join("\n");
}

/** Price ruler: the quote, the no-vig price and the break-even threshold on ONE scale (cost per $1 of payout = implied chance). */
export function priceRuler(p, w) {
  const v = p.best_venue; const fair = p.fair_prob;
  const row = w && w.venues ? w.venues.find(r => v && r.venue === v.venue && r.same_contract) : null;
  const quote = v && v.decimal > 1 ? 1 / v.decimal : null;
  const be = row ? row.breakeven_cost : fair;
  const vals = [quote, fair, be].filter(x => x != null);
  if (!vals.length) return `<div class="muted small">No price to place on the ruler.</div>`;
  let lo = Math.min(...vals), hi = Math.max(...vals); const span = Math.max(0.04, (hi - lo) * 2.2); const mid = (lo + hi) / 2; lo = Math.max(0.01, mid - span / 2); hi = Math.min(0.99, mid + span / 2);
  const qLabel = v ? (v.raw_price != null ? `Quote ${cents(quote)} all-in (ask $${Number(v.raw_price).toFixed(2)})` : `Quote ${cents(quote)} (${amer(v.decimal)})`) : "";
  const beLabel = row && row.breakeven_american != null ? `Break-even ${cents(be)} (${amerTxt(row.breakeven_american)})` : `Break-even ${cents(be)}`;
  const same = Math.abs(be - fair) < 0.0005;
  // Each mark's label sits in a lane of its own above the bar, so two labels cannot meet however close the prices are. The marks keep their true x.
  const marks = [quote != null ? [quote, C.cyan, qLabel, ""] : null, [fair, C.t1, `No-vig ${pct(fair)}`, ""], same ? null : [be, C.violet, beLabel, 'stroke-dasharray="3 3"']].filter(Boolean);
  const W = 620, Lm = 14, Rm = 14, y = 22 + 16 * marks.length, H = y + 28;
  const X = c => Lm + (W - Lm - Rm) * (c - lo) / (hi - lo);
  const step = (hi - lo) > 0.12 ? 0.05 : ((hi - lo) > 0.06 ? 0.02 : 0.01);
  let ticks = "";
  for (let c = Math.ceil(lo / step) * step; c <= hi + 1e-9; c += step) ticks += `<line x1="${X(c).toFixed(1)}" y1="${y - 4}" x2="${X(c).toFixed(1)}" y2="${y + 4}" stroke="${C.line2}"/><text class="ax" x="${X(c).toFixed(1)}" y="${y + 18}" text-anchor="middle">${(100 * c).toFixed(0)}%</text>`;
  const band = quote != null ? `<rect x="${Math.min(X(quote), X(fair)).toFixed(1)}" y="${y - 7}" width="${Math.abs(X(quote) - X(fair)).toFixed(1)}" height="14" rx="3" fill="${quote < fair ? "rgba(52,211,153,.28)" : "rgba(251,113,133,.28)"}"/>` : "";
  const mark = ([c, color, label, dash], i) => { const x = X(c), ly = 12 + 16 * i, left = x < W / 2;
    return `<line x1="${x.toFixed(1)}" y1="${y - 14}" x2="${x.toFixed(1)}" y2="${y + 8}" stroke="${color}" stroke-width="2" ${dash}/><circle cx="${x.toFixed(1)}" cy="${y}" r="4.5" fill="${color}" stroke="${C.canvas}" stroke-width="1.5"/><circle class="kd" cx="${x.toFixed(1)}" cy="${ly - 4}" r="3" fill="${color}"/><text class="k" x="${(left ? x + 8 : x - 8).toFixed(1)}" y="${ly}" text-anchor="${left ? "start" : "end"}">${esc(label)}</text>`; };
  const svg = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Price ruler: quote ${qLabel}, no-vig ${pct(fair)}, break-even ${cents(be)}"><line x1="${Lm}" y1="${y}" x2="${W - Rm}" y2="${y}" stroke="${C.line2}" stroke-width="2"/>${ticks}${band}${marks.map(mark).join("")}</svg>`;
  const lg = (color, name, val) => `<span><i style="background:${color}"></i>${name} <b>${esc(val)}</b></span>`;
  return `<div class="ruler">${svg}<div class="lg">${quote != null ? lg(C.cyan, "Available quote", qLabel.replace(/^Quote /, "")) : `<span class="miss">Price unavailable</span>`}${lg(C.t1, "No-vig price (Pinnacle)", pct(fair))}${lg(C.violet, "Break-even after fees", same ? "same as no-vig, no fee at this venue" : beLabel.replace(/^Break-even /, ""))}</div><p class="muted small">Scale: cost per $1 of payout${quote != null ? `. ${quote < fair ? "Green band: price below no-vig" : "Red band: price above no-vig"}` : ""}.</p></div>`;
}

/** Venue ladder: every quote for the SAME exact contract, best all-in price first; other lines / settlement rules apart. */
export function venueLadder(p, w, d = null) {
  if (!w && d && d.errors && d.errors.whatif) return `<div class="ladder">${partError(d, "whatif", "The venue ladder")}</div>`;
  if (!w) return `<div class="ladder"><div class="skeleton" style="min-height:40px"></div><div class="muted small">Pricing venues…</div></div>`;
  const rows = w.venues || [];
  const same = rows.filter(r => r.same_contract), other = rows.filter(r => !r.same_contract);
  const mine = myBooks();
  const age = r => r.verified_age_min != null ? ageText(r.verified_age_min) : (r.price_age_min != null ? ageText(r.price_age_min) : null);
  const row = (r, i, cls = "") => {
    const open = L.openVenue === r.venue;
    const price = r.raw_price != null ? `$${Number(r.raw_price).toFixed(2)}<small>${amer(r.decimal)} After fees</small>` : `${amerTxt(r.american)}<small>${r.cost != null ? cents(r.cost) : ""}</small>`;
    const feeTxt = r.raw_price == null ? `<span class="muted">none</span>` : (r.fee_known ? money(r.fee, 2) : `<span class="miss">unknown</span>`);
    const sizeTxt = r.raw_price == null ? `<span class="muted">Not published</span>` : (r.verification !== "book_read" ? `<span class="miss">Not read</span>` : (r.size != null ? Math.round(r.size) + " sh" : `<span class="miss">Not read</span>`));
    const ageTxt = age(r) ? `${esc(age(r))}<small class="${esc(r.quote_status)}">${esc(r.quote_status)}${r.verification && r.verification !== "feed" ? " · " + esc(r.verification) : ""}</small>` : `<span class="miss">no update time</span>`;
    return `<button type="button" class="lrow ${cls} ${i === 0 && !cls ? "best" : ""}" aria-expanded="${open}" ${act("lens.venue", r.venue)}>
      <span class="nm c1">${esc(r.name || bookName(r.venue))}${mine.length && mine.includes(r.venue) ? `<span class="cls yours">yours</span>` : ""}${r.raw_price != null ? `<span class="cls">prediction</span>` : ""}${cls ? `<span class="cls">${r.point != null && r.point !== p.point ? "line " + esc(String(r.point)) : "tie " + esc(r.tie_rule || "")}</span>` : ""}<small class="mob ${esc(r.quote_status)}">${esc(r.quote_status)}${age(r) ? " · " + esc(age(r)) : ""}</small></span>
      <span class="n c2">${price}</span><span class="n c3 ${r.ev > 0 ? "pos" : (r.ev < 0 ? "neg" : "")}">${evPct(r.ev)}<small>Net EV</small></span><span class="n c4">${ptsH(r.edge)}<small>Edge</small></span><span class="n c5">${feeTxt}<small>Fee</small></span><span class="n c6">${ageTxt}</span><span class="n c7">${sizeTxt}</span></button>
      ${open ? venueExplain(p, w, r) : ""}`;
  };
  const head = `<div class="lhead"><span class="c1">Venue</span><span class="c2">Price</span><span class="c3">Net EV</span><span class="c4">Edge</span><span class="c5">Fee</span><span class="c6">Verified</span><span class="c7">Size</span></div>`;
  const cut = same.findIndex(r => !(r.ev > 0)), at = cut < 0 ? same.length : cut;
  const ref = same.length ? `<div class="lref" role="note">${esc(p.fair_source === "pinnacle" ? "Pinnacle" : "Reference")} no-vig ${pct(p.fair_prob)}${p.min_price_american != null ? " · break-even " + esc(minus(amerTxt(p.min_price_american))) : ""} · ${at ? "above this line the price beats it after fees" : "no venue beats it after fees"}</div>` : "";
  return `<div class="ladder">${head}${same.slice(0, at).map((r, i) => row(r, i)).join("")}${ref}${same.slice(at).map((r, i) => row(r, i + at)).join("") || (same.length ? "" : `<div class="muted small">No venue quotes this exact contract.</div>`)}
    ${other.length ? `<div class="gh">Different line or settlement rule · Not comparable</div>${other.map((r, i) => row(r, i, "other")).join("")}` : ""}
  </div>`;
}
function venueExplain(p, w, r) {
  const fair = w.fair_prob; const costTxt = r.cost != null ? cents(r.cost) : "Unavailable";
  const fee = r.raw_price != null ? (r.fee_known ? ` including ${money(r.fee, 2)} of fees for the order` : " (fee unknown, so the all-in cost cannot be verified)") : " (sportsbook price, no separate fee)";
  return `<div class="lx"><b>${esc(r.name || bookName(r.venue))}</b>: ${r.raw_price != null ? `ask $${Number(r.raw_price).toFixed(2)} a share, all-in cost ${costTxt}${fee}` : `${amerTxt(r.american)} = ${costTxt} per $1 of payout`}.
    The no-vig price is ${pct(fair)}, so the edge is <b>${ptsH(r.edge)}</b> and the net EV is <b class="${r.ev > 0 ? "pos" : "neg"}">${evPct(r.ev)}</b> of the money risked${w.push_probability ? ` (pushes refund ${pct(w.push_probability, 1)} of the time and are their own cash flow)` : ""}${w.tie_probability ? ` (ties ${pct(w.tie_probability, 1)}: ${esc(r.tie_rule || "refund")})` : ""}.
    ${r.ev > 0 ? `${esc(kellyX())} at this price: <b>${money(r.stake, 2)}</b> (${pct(r.kelly_pct, 2)} of bankroll, full Kelly ${pct(r.full_kelly, 1)}) before exposure limits and freshness rules.` : `At or below the break-even cost there is no stake.`}
    Break-even for this venue: <b>${cents(r.breakeven_cost)}</b>${r.breakeven_american != null ? ` (${amerTxt(r.breakeven_american)})` : ""}${r.breakeven_raw != null ? `, which is an ask of about $${r.breakeven_raw.toFixed(2)} before the fee` : ""}. ${r.quote_status !== "fresh" ? `<span class="warn">This quote is ${esc(r.quote_status)}: it would carry no stake until re-verified.</span>` : ""}${r.status_reason ? ` <span class="warn">${esc(r.status_reason)}</span>` : ""}
    <div class="muted small" style="margin-top:6px" title="${esc("Fetched: " + stampFull(r.captured_ts) + " · book's time: " + stampFull(r.source_ts))}">Verified ${r.captured_ts ? esc(stamp(r.captured_ts)) : "Unavailable"} (${esc(r.verification || "feed")}, ${esc(r.quote_status)})${r.source_ts ? ` · price changed ${esc(stamp(r.source_ts))}` : " · no update time from the feed"} · size ${r.raw_price == null ? "not published by sportsbooks" : (r.size != null ? Math.round(r.size) + " shares" : "not read")}</div></div>`;
}

/** Evidence: supports / challenges / still unknown. Overlapping statistical windows are grouped, never counted twice. */
const FAM_GROUP = {pinnacle: ["Price movement and book prices", "One line of evidence"], market: ["Price movement and book prices", "One line of evidence"],
  trend: ["Statistical trends", "overlapping windows · one line of evidence"], matchup: ["Matchup and game logs", "overlaps the trend windows"],
  model: ["Experimental model", "never sizes a stake"], situational: ["Situation", "rest, travel, schedule"]};
const SOURCE = {pinnacle: "Pinnacle price feed", market: "Books' Prices (The Odds API)", trend: "team game logs", matchup: "game logs (head-to-head, starters)", model: "Iridium baseline model", situational: "schedule"};
function sigPeriod(s) {
  const e = s.evidence || {};
  if (s.family === "pinnacle") return (e.first_ts ? `since first observation ${stamp(e.first_ts)}` : "Price history") + (s.fired_at ? ` · Fired ${stamp(s.fired_at)}` : "");
  if (s.freshness != null) return `recent games weighted · freshness ${Number(s.freshness).toFixed(2)} (${s.freshness >= 0.6 ? "mostly this season" : (s.freshness >= 0.3 ? "mixed seasons" : "mostly last season")})`;
  return s.fired_at ? `at ${stamp(s.fired_at)}` : "";
}
function sigSample(s) {
  const e = s.evidence || {};
  if (e.effective_n != null) return `effective n ${Number(e.effective_n).toFixed(1)}${e.n != null ? " of " + e.n : ""}`;
  if (e.n != null) return `n ${e.n}`;
  if (e.observations != null) return `${e.observations} observations`;
  if (s.family === "pinnacle" && e.n_obs != null) return `${e.n_obs} observations`;
  if (Array.isArray(e.lines)) return `${e.lines.length} stat line${e.lines.length === 1 ? "" : "s"}`;
  return "Sample size not reported";
}
export function evidence(p) {
  const e = evOf(p.event.id); const cov = e?.coverage || {};
  const fams = (p.signals || []).filter(s => s.side === p.side && s.market === p.market).sort((a, b) => b.score - a.score);
  const groups = {};
  fams.forEach(s => { const g = FAM_GROUP[s.family] || [FAM[s.family] || s.family, ""]; (groups[g[0]] = groups[g[0]] || {note: g[1], items: []}).items.push(s); });
  const target = s => s.family === "pinnacle" || s.family === "market" ? hrefTo("markets", [], {sel: p.selection_key}) : (s.family === "model" ? hrefTo("research", ["game", p.event.id], {tab: "overview"}) : hrefTo("research", ["game", p.event.id], {tab: "stats"}));
  const row = s => `<a class="erow" href="${target(s)}"><span class="sc">${Math.round(s.score)}</span><span><span class="t">${esc(FAM[s.family] || s.family)} · ${esc(sigType(s.type))}</span><span class="m">${esc((s.explanation || [])[0] || "")}</span><span class="m"><b>Source</b> ${esc(SOURCE[s.family] || s.family)} · <b>Period</b> ${esc(sigPeriod(s))} · <b>Sample</b> ${esc(sigSample(s))}</span></span></a>`;
  const forCol = Object.entries(groups).map(([name, g]) => `<div class="grp"><div class="gt">${esc(name)}${g.note ? ` · ${esc(g.note)}` : ""}</div>${g.items.map(row).join("")}</div>`).join("") || `<div class="none">No signal on this side. The price alone is not evidence.</div>`;
  // against: signals favouring the other side (the board's conflicts) and the price itself when it is not +EV
  const against = (p.conflicts || []).map(c => { const m = /^(.*?) favours (.*?) \((\d+)\)$/.exec(c); return m ? {t: `${m[1]} favours ${m[2]}`, sc: m[3], m: "evidence on the other side of this market"} : {t: c, sc: "", m: ""}; });
  if (p.best_venue && p.ev <= 0) against.push({t: "The price is at or below the no-vig price", sc: "", m: `net EV ${evPct(p.ev)}: the market does not pay for this view at this venue`});
  if (p.model_prob != null && p.model_prob < p.fair_prob - 0.02) against.push({t: `Model estimate ${pct(p.model_prob)} is below the no-vig ${pct(p.fair_prob)}`, sc: "", m: "experimental model"});
  const againstCol = against.length ? `<div class="grp">${against.map(a => `<a class="erow" href="${hrefTo("research", ["game", p.event.id], {tab: "stats"})}"><span class="sc">${esc(a.sc || "–")}</span><span><span class="t">${esc(a.t)}</span><span class="m">${esc(a.m)}</span></span></a>`).join("")}</div>` : `<div class="none">No counter-signal recorded.</div>`;
  // unknown: what the inputs do not contain (the same tests as the analyst packet)
  const unk = [];
  const v = p.best_venue;
  if (!v) unk.push(["No usable price", "nothing to size until a venue quotes this contract"]);
  else if (v.raw_price != null && v.verification !== "book_read") unk.push(["Venue order book not read", "size and executable price unknown; the shown price is indicative"]);
  if (v && v.fee_known === false) unk.push(["Venue fee unknown", "the all-in cost cannot be verified; never assumed zero"]);
  if (!cov.player_logs || !cov.player_logs.home || !cov.player_logs.away) unk.push(["No player game logs for at least one team", "lineups and injuries are not observed"]);
  if (p.model_prob == null) unk.push(["No model estimate for this market", "the experimental model has no reading here"]);
  if ((cov.model_inputs_missing || []).length) unk.push(["Model inputs missing", cov.model_inputs_missing.slice(0, 3).join(", ")]);
  unk.push(["Injuries, Weather, Lineups", "Not in the inputs unless A Signal names them"]);
  const unkCol = `<div class="grp">${unk.map(([t, m]) => `<div class="erow"><span class="sc">?</span><span><span class="t">${esc(t)}</span><span class="m">${esc(m)}</span></span></div>`).join("")}</div>`;
  return `<div class="evid"><div class="col for"><h4><i></i>${T("evidence_groups", "Supports the thesis")} · ${fams.length}</h4>${forCol}</div><div class="col against"><h4><i></i>Challenges the thesis · ${against.length}</h4>${againstCol}</div><div class="col unknown"><h4><i></i>Still unknown · ${unk.length}</h4>${unkCol}</div></div>`;
}

/** What changes the decision: price thresholds, eligibility constraints, exposure limits. */
export function constraints(p, w, d = null) {
  const v = p.best_venue; const cur = p.current; const pf = p.portfolio || {}; const port = S.board?.portfolio || {};
  const pricing = d && d.errors && d.errors.whatif ? `<span class="miss">not priced (feed failed)</span>` : (w ? "Unavailable" : "pricing…");
  const row = w && w.venues ? w.venues.find(r => v && r.venue === v.venue && r.same_contract) : null;
  const reasons = (cur?.reasons || p.reason_codes || []);
  const minP = p.min_price_american != null ? amerTxt(p.min_price_american) : (p.min_price_decimal ? amer(p.min_price_decimal) : "Unavailable");
  const o = cur?.offer, r = cur?.reference || (p.freshness || {}).reference;
  const facts = `<div class="facts">
    <div><b>Minimum price for +EV</b><span>${esc(minP)}</span></div>
    <div><b>Break-even at ${esc(v ? (v.name || bookName(v.venue)) : "the venue")}</b><span>${row ? cents(row.breakeven_cost) + (row.breakeven_american != null ? " (" + amerTxt(row.breakeven_american) + ")" : "") + (row.breakeven_raw != null ? ", ask ≈ $" + row.breakeven_raw.toFixed(2) : "") : (v ? pricing : "Unavailable")}</span></div>
    <div><b>${lastObserved(p) ? "Last observed" : "Now"}</b><span>${v ? `${amer(v.decimal)} → Net EV ${evPct(p.ev)}, Edge ${ptsH(p.edge)}` : "no usable price"}</span></div>
    <div><b>Offer freshness</b><span>${o ? `${esc(o.status)}${o.verified_age_min != null ? ", verified " + esc(ago(o.verified_age_min)) : ""}, limit ${Math.round(o.stale_after_min)} min` : "Unavailable"}</span></div>
    <div><b>Reference freshness</b><span>${r ? `${esc(r.status)}${r.age_min != null ? ", " + esc(ageText(r.age_min)) + " old" : ""}${r.stale_after_min ? ", limit " + Math.round(r.stale_after_min) + " min" : ""}` : "Unavailable"}</span></div>
    <div><b>Kickoff</b><span>${cur && cur.minutes_to_start != null ? (cur.minutes_to_start <= 0 ? "started" : "in " + esc(ageText(cur.minutes_to_start))) : esc(when(p.event.commence))}</span></div>
    <div><b>Suggested stake</b><span>${actionable(p) && p.stake > 0 ? `${stakeTxt(p.stake)} · ${units(p.stake)} · ${pct(p.kelly_pct, 2)}` : "$0"}${pf.unconstrained_stake != null && pf.unconstrained_stake > (p.stake || 0) + 0.005 ? ` (Kelly ${stakeTxt(pf.unconstrained_stake)})` : ""}</span></div>
    <div><b>Exposure limit</b><span>${pf.binding ? `limited by the ${esc(pf.binding)} cap` : "No cap binding"}${pf.room_left?.total != null ? ` · ${money(pf.room_left.total)} Budget left after it` : (port.remaining != null ? ` · ${money(port.remaining)} of ${money(port.caps?.total ?? 0)} left` : "")}</span></div>
    <div><b>${T("exposure", "Actual exposure before / After")}</b><span>${pf.exposure_before != null ? `${money(pf.exposure_before)} / ${money(pf.exposure_after)}` : (port.exposure_unknown ? "Unknown" : money(port.open ?? 0))}</span></div>
  </div>` + partError(d, "whatif", "Break-even pricing");
  const cons = reasons.length ? `<div class="grp" style="margin-top:12px;border:1px solid var(--line);border-radius:10px;overflow:hidden">${reasons.map(c => `<div class="erow" style="cursor:default"><span class="sc" style="background:var(--warn-bg);color:${C.warn}">!</span><span><span class="t">${esc(titleCase(String(c).replace(/_/g, " ")))}</span><span class="m">${esc(REASON_TEXT[c] || c)}</span>${slot("lens.reason", c, p)}</span></div>`).join("")}</div>` : `<div class="none" style="margin-top:12px;padding:8px 10px;border:1px dashed var(--line);border-radius:10px">No constraint binding · Fresh price</div>`;
  return facts + cons;
}

// ------------------------------------------------------------------ the panel
// One structure for every selection: a sticky header (selection, game, status, the section tabs), a decision summary
// (price, no-vig, net EV, suggested stake, exposure, verification), then ONE section at a time:
//   Prices    what is available: the exact contract, size, fee, the price basis, the ruler, the venue ladder, source records
//   Evidence  why investigate it: no-vig and model, supports / challenges / still unknown
//   Risk      what changes the decision: thresholds, freshness limits, the stake and its caps, eligibility constraints, how it was built
//   History   the stored price path, saved decisions and journal entries for this exact selection
const evPctC = x => x == null ? "Unavailable" : ((x >= 0 ? "+" : "") + (100 * x).toFixed(2) + "%");
const priceTxt = v => v ? (v.raw_price != null ? "$" + Number(v.raw_price).toFixed(2) : amer(v.decimal)) : "none";
/** Where the figures come from, in one line: the quote feed, the reference and devig, the time they describe. */
export function basisLine(p) {
  const v = p.best_venue; const cur = p.current; const st = S.status || {};
  const feed = v ? (v.raw_price != null ? `${v.name || bookName(v.venue)} order book (${v.verification === "book_read" ? "book read" : "displayed price"})` : `${v.name || bookName(v.venue)} via ${st.provider || "the odds feed"} (displayed price, no size)`) : "no venue quote";
  return `${feed} · ${p.fair_source === "pinnacle" ? "Pinnacle" : titleCase(String(p.fair_source || "").replace("_", " "))} reference, margin removed by the ${st.devig_method || "power"} method · as of ${cur ? stamp(cur.as_of) : stamp(p.scan_at)} · ${(st.last_mode || st.mode) === "demo" ? "demo data" : (st.environment || "")}`;
}
export function lensHead(p, opts = {}) {
  const c = p.contract || {};
  return `<div class="lhead"><div class="lrow1"><div class="grow" style="min-width:0"><div class="eyebrow">${esc(SPORT_NAMES[p.event.sport])} · ${esc(when(p.event.commence))}${opts.historical ? ` · <span class="histbadge">Historical view</span>` : ""}</div>
      <h2>${esc(selText(p))} <span class="muted" style="font-weight:500;font-size:var(--fs-13)">${esc(mktLabel(p.event.sport, p.market))}</span></h2>
      <div class="muted small" title="${esc(c.period === "full_game" ? "Full game, overtime counts" : (c.period || "Full game"))}">${esc(p.event.away)} @ ${esc(p.event.home)}${p.event.sport === "soccer" && p.market === "h2h" ? " · 1X2 (a draw loses)" : ""}</div></div>
      <div class="flex" style="gap:6px;flex:none;align-items:flex-start">${eligChip(p)}<span class="tier ${esc(p.tier)}" aria-label="Tier ${esc(p.tier)}">${esc(p.tier)}</span>${opts.mobile ? closeBtn("drawer") : `<button class="btn ghost sm" ${act("opp.lensOff")} aria-label="Close the detail panel">Close</button>`}</div></div></div>`;
}
/** The tabs belong to the calculation they page through, so they sit inside it, under its heading. */
const lensTabs = () => `<div class="ltabs lcalc-tabs"><div role="tablist" aria-label="Calculation sections" style="display:contents">${TABS.map(([k, l]) => `<button type="button" role="tab" aria-selected="${L.tab === k}" tabindex="${L.tab === k ? 0 : -1}" ${act("lens.tab", k)}>${l}</button>`).join("")}</div></div>`;
/** Price Details: the receipt for one contract, as plain label and value rows. Every row is a field of the board payload or a
 *  calculation the engine already made (docs/HOW_IT_WORKS.md); nothing is estimated here, and a value that is not there says so.
 *    Contract            side, line, market, event, period, tie rule and resolution source (p.contract)
 *    Quote Venue         best_venue.name, its kind (a venue with raw_price is a prediction market), how it was read (verification)
 *    Quoted Price        raw_price (dollars a share) or the American price; implied = 1 / decimal, the all-in cost of $1 paid out
 *    Side And Size       the side bought; best_venue.size (shares on the book), which a sportsbook does not publish
 *    Fee                 best_venue.fee for the order when fee_known; unknown is never shown as zero
 *    Net EV              p.ev, of the money risked, after fees; p.edge = no-vig probability minus the implied cost
 *    Price Changed       best_venue.source_ts (the venue's own time); Availability Verified: captured_ts, with the policy's limit
 *    Reference           fair_source, fair_prob, the devig method, and its age when the ages were measured (current.as_of)
 *    Status              the eligibility and the reasons that block a stake */
export function receipt(p) {
  const v = p.best_venue; const c = p.contract || {}; const cur = p.current; const o = cur?.offer; const st = S.status || {};
  const r = cur?.reference || (p.freshness || {}).reference;
  const miss = t => `<span class="miss">${t}</span>`;
  const tz = iso => iso ? " " + esc(tzName(iso)) : "";
  const reasons = (cur?.reasons || p.reason_codes || []);
  const qty = p.portfolio?.quote?.quantity;
  const kind = v ? (v.raw_price != null ? "prediction market" : "sportsbook") : "";
  const read = v ? ({book_read: "order book read", feed: `Displayed price from ${st.provider || "The odds feed"}`, indicative: "indicative price, not an executable offer", cached: "cached price"}[v.verification] || v.verification || "") : "";
  const sizeTxt = v ? (v.raw_price == null ? "Size not published by sportsbooks" : (v.verification !== "book_read" || v.size == null ? miss("size not read (indicative)") : `${Math.round(v.size)} shares on the book${v.partial ? ` · fills ${Math.round(v.fill_qty || 0)} of ${Math.round(qty || 0)}` : ""}`)) : miss("no price");
  const feeTxt = v ? (v.raw_price == null ? "None charged apart from the price (Sportsbook)" : (v.fee_known ? `${money(v.fee, 2)} for ${qty ? "an order of " + Math.round(qty) + " shares" : "the order"} · the venue's published schedule` : miss("unknown · not assumed to be zero"))) : miss("unavailable");
  const row = (k, val) => `<div><dt>${k}</dt><dd>${val}</dd></div>`;
  return `<section class="rcpt" aria-labelledby="rcpt-h"><h3 id="rcpt-h">Price details</h3><dl class="facts receipt">
    ${row("Contract", `${esc(selText(p))} · ${esc(mktLabel(p.event.sport, p.market))} · ${esc(p.event.away)} @ ${esc(p.event.home)}<small>${esc(c.period === "full_game" || !c.period ? "Full game" : c.period)}${c.overtime ? ", Overtime counts" : ""}${c.tie_rule === "push" && c.tie_probability > 0 ? " · A Tie pushes" : (c.venue_contract ? ` · tie: ${esc(c.venue_contract.tie_rule)}` : "")}${c.resolution_source ? ` · settles on the ${esc(c.resolution_source)}` : ""}</small>`)}
    ${row("Quote venue", v ? `${esc(v.name || bookName(v.venue))} <small>${esc(kind)} · ${esc(read)}${myBooks().includes(v.venue) ? " · yours" : ""}</small>` : miss("no venue quotes this contract"))}
    ${row(lastObserved(p) ? "Last observed price" : "Quoted price", v && v.decimal > 1 ? `<span class="numeric">${v.raw_price != null ? "$" + Number(v.raw_price).toFixed(2) + " a share" : minus(amer(v.decimal))}</span> <small>${v.raw_price != null ? `${minus(amer(v.decimal))} After fees · ` : "American odds · "}${cents(1 / v.decimal)} For each $1 Paid out</small>` : miss("unavailable"))}
    ${v && v.raw_price != null ? row("Side and size", `Buy ${esc(selText(p))} <small>${sizeTxt}</small>`) + row("Fee", feeTxt) : ""}
    ${row("Net EV", priced(p) ? `<span class="numeric ${p.ev > 0 ? "pos" : (p.ev < 0 ? "neg" : "")}">${minus(evPctC(p.ev))}</span> <small>of the money risked, after fees · edge ${minus(pts(p.edge))} (no-vig probability less the implied cost)</small>` : miss("unavailable: no price to value"))}
    ${row("Price changed", `<span title="${esc("Book's time: " + stampFull(v?.source_ts))}">${v && v.source_ts ? esc(stamp(v.source_ts)) + " (" + esc(ago(o ? o.price_age_min : v.price_age_min)) + ")" + tz(v.source_ts) : miss("not reported by the feed")}</span>`)}
    ${row("Availability verified", `<span title="${esc("Fetched: " + stampFull(v?.captured_ts))}">${v && v.captured_ts ? esc(stamp(v.captured_ts)) + " (" + esc(ago(o ? o.verified_age_min : v.verified_age_min)) + ")" + tz(v.captured_ts) + " · " + esc(v.verification) + " · " : ""}${o ? `<span class="${esc(o.status)}">${esc(o.status)}</span>` : (v ? `<span class="${esc(v.quote_status)}">${esc(v.quote_status)}</span>` : miss("unavailable"))}</span>${o && o.stale_after_min != null ? ` <small>Stale after ${Math.round(o.stale_after_min)} min for this feed and time to start</small>` : ""}`)}
    ${row("Reference", `${esc(p.fair_source === "pinnacle" ? "Pinnacle" : titleCase(String(p.fair_source || "").replace("_", " ")) + " books")} no-vig <span class="numeric">${pct(p.fair_prob)}</span> <small>${esc(st.devig_method || "power")} devig${r ? ` · ${esc(r.status)}${r.age_min != null ? ", " + esc(ageText(r.age_min)) + " old" : ""}` : ""}${cur?.as_of ? ` when measured ${esc(stamp(cur.as_of))}${tz(cur.as_of)}` : ""} · the reference at this scan, not a closing price</small>`)}
    ${row("Event status", `<span title="${esc("Start: " + stampFull(p.event.commence) + " · ages measured at " + stampFull(cur?.as_of))}">${cur && cur.minutes_to_start != null ? (cur.minutes_to_start <= 0 ? `<span class="expired">Started ${esc(ageText(-cur.minutes_to_start))} ago</span>` : "Scheduled · Starts in " + esc(ageText(cur.minutes_to_start))) : esc(when(p.event.commence))}</span>`)}
    ${row("Minimum price for +EV", p.min_price_american != null ? esc(minus(amerTxt(p.min_price_american))) : (p.min_price_decimal ? minus(amer(p.min_price_decimal)) : miss("unavailable")))}
    ${row("Status", `${degraded() && stateOf(p) !== "research_only" ? "Status unknown: the refresh failed" : esc(ELIG_LABEL[stateOf(p)] || stateOf(p))}${reasons.length ? `<small>${reasons.map(x => esc(REASON_TEXT[x] || x)).join(" ")}</small>` : (stateOf(p) === "research_only" ? `<small>${esc(REASON_TEXT.synthetic_data)}</small>` : "")}`)}
  </dl>${slot("lens.receipt", p)}</section>`;
}
function pricesTab(p, w, d = null) {
  const v = p.best_venue;
  return `<section class="lq" aria-label="Prices">
    ${receipt(p)}
    <h3>Price ruler</h3>${priceRuler(p, w)}
    <h3>Every venue, Same contract</h3><div data-part="ladder">${venueLadder(p, w, d)}</div>${slot("lens.depth", p)}
    <details class="deep"><summary>Source records</summary><div class="dbody">${priceRow(p, v, myBooks().length ? "Best at your books" : "Best usable price")}${p.best_anywhere && (!v || p.best_anywhere.venue !== v.venue) ? priceRow(p, p.best_anywhere, "Best anywhere") : ""}${p.price_note ? `<div class="warn small">${esc(p.price_note)}</div>` : ""}${!v && !p.best_anywhere ? `<div class="muted small">No price on this side right now.</div>` : ""}</div></details></section>`;
}
function evidenceTab(p) {
  return `<section class="lq" aria-label="Evidence">
    <div class="facts" style="margin-bottom:14px"><div><b>${T("fair", "No-vig probability")}</b><span style="font-size:var(--fs-20);font-weight:600">${pct(p.fair_prob)}</span> <span class="muted small">${esc(p.fair_source === "pinnacle" ? "Pinnacle" : p.fair_source)}</span></div>
      <div><b>Model</b><span>${p.model_prob != null ? pct(p.model_prob) + " · Experimental" : "None"}</span></div>
      <div><b>${T("confluence", "Confluence")}</b><span>${Math.round(p.confluence)} / 100</span></div><div><b>${T("psr", "Movement score")}</b><span>${p.psr ? Math.round(p.psr) + " / 100" : "no Pinnacle move"}</span></div></div>
    ${evidence(p)}</section>`;
}
/** Watches pinned to this exact contract (target price / eligibility change). They notify once and never place a bet. */
export function watchBox(p, d) {
  const ws = d?.watches; const v = p.best_venue;
  const list = ws == null ? (d && d.errors && d.errors.watches ? partError(d, "watches", "Watches") : `<div class="skeleton" style="min-height:24px"></div>`)
    : (ws.length ? `<div class="hist">${ws.map(w => `<div class="hrec"><span class="w ${esc(w.status)}">${esc(titleCase(w.status))}</span><span class="grow">${w.kind === "target_price" ? `Target price ${amer(w.threshold)}${w.venue ? " at " + esc(bookName(w.venue)) : " at any venue"}` : `Eligibility change from ${esc(ELIG_LABEL[w.baseline] || w.baseline || "?")}`}${w.status === "triggered" && w.triggered_payload ? ` · Fired ${esc(stamp(w.triggered_at))}${w.triggered_payload.decimal ? " at " + amer(w.triggered_payload.decimal) : (w.triggered_payload.to ? " → " + esc(ELIG_LABEL[w.triggered_payload.to] || w.triggered_payload.to) : "")}` : (w.expires ? ` · until ${esc(when(w.expires))}` : "")}</span>${w.status === "active" ? `<button type="button" class="btn ghost sm" ${act("lens.watch.cancel", w.id)}>Cancel</button>` : ""}</div>`).join("")}</div>` : `<div class="none">No watch on this selection.</div>`);
  const dflt = v && v.decimal > 1 ? (v.american ?? amer(v.decimal).replace("+", "")) : "";
  const alertsOff = S.status?.user?.notify_watches === false;
  return `<h3>${T("watch", "Watch this contract")}</h3>${list}
    <form class="watchform" ${act("lens.watch.add", p.selection_key)} aria-label="Add a watch">
      <label><span>Target price (American)</span><input name="price" type="text" inputmode="numeric" placeholder="${esc(String(dflt))}" aria-describedby="wf-help"></label>
      <label><span>Venue</span><select name="venue"><option value="">Any venue</option>${(p.all_venues || []).filter(x => x.decimal).map(x => `<option value="${esc(x.venue)}">${esc(x.name || bookName(x.venue))}</option>`).join("")}</select></label>
      <button type="submit" class="btn ghost sm">Watch price</button><button type="button" class="btn ghost sm" ${act("lens.watch.elig", p.selection_key)}>Watch eligibility</button>
      <small id="wf-help" class="muted small">Fires once · Expires at kickoff · ${alertsOff ? `<span class="warn">Alerts off in settings</span>` : "Alerts on"}</small></form>`;
}
/** A frozen decision snapshot for sharing. Bankroll, name and stake stay out unless ticked. */
export function snapshotBox(p) {
  return `<h3>${T("snapshot", "Share snapshot")} <span class="muted" style="letter-spacing:0;text-transform:none;font-weight:500">· As of this scan · Labelled ${S.status?.environment === "demo" || S.status?.last_mode === "demo" ? "Demo" : esc(titleCase(S.status?.environment || "live"))}</span></h3><div class="snapbox">
    <div class="flex wrap" style="gap:10px;align-items:center"><span class="muted small">Include:</span><label class="chk"><input type="checkbox" data-snap="stake"> Stake</label><label class="chk"><input type="checkbox" data-snap="bankroll"> Bankroll</label><label class="chk"><input type="checkbox" data-snap="name"> Name</label>
    <span class="grow"></span><button type="button" class="btn ghost sm" ${act("lens.snapshot", {key: p.selection_key, how: "copy"})}>Copy text</button><button type="button" class="btn ghost sm" ${act("lens.snapshot", {key: p.selection_key, how: "download"})}>Download JSON</button></div></div>`;
}
const includes = root => [...(root || document).querySelectorAll("[data-snap]:checked")].map(x => x.dataset.snap).join(",");
on("lens.snapshot", async (a, el) => {
  const inc = includes(el.closest(".snapbox"));
  const snap = await api(`/api/snapshot?selection_key=${encodeURIComponent(a.key)}${inc ? "&include=" + encodeURIComponent(inc) : ""}`);
  if (a.how === "copy") return copyText(snap.text, "Snapshot copied");
  const blob = new Blob([JSON.stringify(snap, null, 2)], {type: "application/json"}); const u = URL.createObjectURL(blob);
  const link = Object.assign(document.createElement("a"), {href: u, download: `iridium-snapshot-${a.key.replace(/[^a-z0-9]+/gi, "-").slice(0, 60)}.json`}); document.body.appendChild(link); link.click(); link.remove(); setTimeout(() => URL.revokeObjectURL(u), 1000);
  toast("Snapshot downloaded" + (snap.omitted?.length ? ` (${snap.omitted.join(", ")} left out)` : ""));
});
async function addWatch(key, body) {
  const r = await post(`/api/watches?environment=${encodeURIComponent(S.status?.environment || "")}`, {selection_key: key, ...body});
  toast(r.duplicate ? "That watch already exists" : (r.updated ? "Watch target updated; one target per contract and venue" : "Watch added; nothing will be placed"));
  await loadLensData(key, "watches"); refreshLens(L.opts, "parts");
}
on("lens.watch.add", async (key, el) => {                                        // the form itself carries the action: a click on Watch price or Enter in the field lands here
  const form = el && el.tagName === "FORM" ? el : document.querySelector("#lens .watchform");
  const raw = (form?.querySelector("[name=price]")?.value || "").trim(); const venue = form?.querySelector("[name=venue]")?.value || null;
  const a = Number(raw.replace("+", ""));
  if (!raw || !Number.isFinite(a) || Math.abs(a) < 100) return toast("Enter an American price such as -105 or +120", true);
  const dec = a > 0 ? 1 + a / 100 : 1 + 100 / Math.abs(a);
  await addWatch(key, {kind: "target_price", threshold: Math.round(dec * 1000) / 1000, venue});
});
on("lens.watch.elig", key => addWatch(key, {kind: "eligibility"}));
on("lens.watch.cancel", id => {
  const key = L.key, d = key && L.data[key]; const ws = d && d.watches; const i = ws ? ws.findIndex(w => w.id === id) : -1;
  const again = async () => { if (L.key === key) { await loadLensData(key, "watches"); refreshLens(L.opts, "parts"); } };
  if (i < 0) return del(`/api/watches/${id}`).then(again);
  const w = ws[i];
  undoable("Watch cancelled.", {
    apply: () => { ws.splice(i, 1); if (L.key === key) refreshLens(L.opts, "parts"); },
    commit: async () => { await del(`/api/watches/${id}`); await again(); },
    revert: () => { ws.splice(Math.min(i, ws.length), 0, w); if (L.key === key) refreshLens(L.opts, "parts"); },
  });
});
function riskTab(p, w, d = null) {
  const stakeOk = actionable(p) && p.stake > 0;
  return `<section class="lq" aria-label="Risk"><div data-part="constraints">${constraints(p, w, d)}</div>
    <div data-part="watches">${watchBox(p, d)}</div>${snapshotBox(p)}${slot("lens.risk", p)}
    <details class="deep"><summary>Sizing inputs</summary><div class="dbody"><div class="kv"><b>${T("fair", "No-vig probability")}</b><span>${pct(p.fair_prob)} · ${esc(p.fair_source === "pinnacle" ? "Pinnacle" : p.fair_source)}, ${esc(S.status?.devig_method || "power")} devig</span><b>${T("edge", "Edge (pp)")}</b><span>${p.best_venue ? ptsH(p.edge) : "Unavailable"}</span><b>${T("ev", "EV (%)")}</b><span>${p.best_venue ? evPctC(p.ev) + " after fees" : "Unavailable"}</span><b>Model</b><span>${p.model_prob != null ? pct(p.model_prob) + " · Experimental, Never sizes A Stake" : "none"}</span><b>${T("kelly", "Suggested stake")}</b><span>${pct(p.kelly_pct, 2)} of bankroll${stakeOk ? " (" + units(p.stake) + ")" : ""} · ${esc(kellyX())}, ${esc(maxBetPct())} max bet, then the exposure limits</span></div></div></details>
    <details class="deep"><summary>How this was built</summary><div class="dbody"><div class="explain">${esc((p.explanation || []).join("\n"))}</div></div></details></section>`;
}
function historyTab(p, data) {
  const hist = data?.history;
  const recs = hist ? [...(hist.decisions || []).map(d => ({t: d.created, kind: "Decision", text: `${ELIG_LABEL[d.eligibility] || d.eligibility} · ${amer(d.decimal)}${d.venue ? " at " + bookName(d.venue) : ""} · No-Vig ${pct(d.fair_prob)} · Stake ${money(d.stake, 2)}`})), ...(hist.journal || []).map(j => ({t: j.placed_at || j.created, kind: "Journal", text: `${money(j.stake, 2)} at ${amer(j.odds_decimal)}${j.venue ? " · " + bookName(j.venue) : ""} · ${j.result || "PENDING"}`}))].sort((a, b) => new Date(b.t) - new Date(a.t)) : null;
  return `<section class="lq" aria-label="History"><div data-part="history">${partError(data, "history", "Your record on this selection")}
    <h3 style="margin-top:0">Your record on this selection</h3>${recs ? (recs.length ? `<div class="hist">${recs.map(r => `<div class="hrec"><span class="w">${esc(r.kind)}</span><span class="grow">${esc(r.text)}</span><span class="d">${esc(when(r.t))}</span></div>`).join("")}</div><div class="muted small" style="margin-top:6px">${hist.decisions?.length || 0} Saved decision${(hist.decisions?.length || 0) === 1 ? "" : "s"} · ${hist.journal?.length || 0} Journal entr${(hist.journal?.length || 0) === 1 ? "y" : "ies"} · ${esc(hist.environment || "")}</div>` : `<div class="none">No saved decision or journal entry for this exact selection yet.</div>`) : (data && data.errors && data.errors.history ? `<div class="none">Not loaded.</div>` : `<div class="skeleton" style="min-height:40px"></div>`)}
    <div class="flex lhist-go" style="margin-top:12px;gap:8px"><a class="btn ghost sm" href="${hrefTo("markets", [], {sel: p.selection_key})}">Open in markets</a><a class="btn ghost sm" href="${hrefTo("research", ["game", p.event.id], {tab: "markets"})}">Game markets</a></div></div></section>`;
}
export function lensBody(p, data) {
  const w = data?.whatif;
  return L.tab === "evidence" ? evidenceTab(p) : (L.tab === "risk" ? riskTab(p, w, data) : (L.tab === "history" ? historyTab(p, data) : pricesTab(p, w, data)));
}
/** The whole panel for one pick. `data` is the loaded engine data (or null while loading). */
export function lensHtml(p, data, opts = {}) {
  const stakeOk = actionable(p) && p.stake > 0;
  const actions = slot("lens.note", p) + `<div class="lactions"><button class="btn ${stakeOk ? "good" : "ghost"}" ${act("log.pick", {id: p.event.id, market: p.market, side: p.side})} title="Record a bet you placed yourself; Iridium never places orders">Record bet</button><button class="btn ghost" ${act("opp.explain", p.selection_key)} title="The thesis, the strongest counterargument and what would change the call">Pressure-Test</button><a class="btn ghost" href="${hrefTo("research", ["game", p.event.id])}">Game research</a><span class="lm-own muted small">${stateOf(p) === "research_only" ? "Research only, not a recommendation. " : ""}You place the order yourself. Iridium never places orders.${degraded() ? ' <span class="warn">Status refresh failed.</span>' : ""}</span></div>`;
  const tools = `<div class="ltabs lm-tools"><span class="ltools">${copyBtn(copyPriceText(p), "Copy order details", "Order details copied")}${copyBtn(summaryText(p), "Copy summary", "Summary copied")}<button type="button" class="copybtn" ${act("dock.pin", {type: "opp", key: p.selection_key, label: selText(p), sub: `${p.event.away} @ ${p.event.home}`})}>＋ Compare</button></span></div>`;
  return lensHead(p, opts) + `<div class="lm" data-part="model">${lensModel(p, data)}</div><details class="lcalc"><summary>Details</summary>${tools}${lensTabs()}${slot("lens.top", p)}<div class="lbody in" role="tabpanel">${lensBody(p, data)}</div></details>` + actions;
}
export const eligChip = p => { if (degraded() && stateOf(p) !== "research_only") return `<span class="elig unverified">Status unknown</span>`; const now = stateOf(p); return `<span class="elig ${esc(now)}">${esc(ELIG_LABEL[now] || now)}</span>${p.current && p.current.changed ? `<span class="muted small">was ${esc(ELIG_LABEL[p.eligibility] || p.eligibility)}</span>` : ""}`; };
export const priceRow = (p, x, lab) => x ? `<div class="kv" style="margin-bottom:8px"><b>${esc(lab)}</b><span><b>${x.raw_price != null ? "$" + Number(x.raw_price).toFixed(2) + " (" + amer(x.decimal) + " after fees)" : amer(x.decimal)}</b> at ${esc(x.name || bookName(x.venue))}${x.point != null && p.market !== "h2h" ? `, line ${esc(fmtPt(p.market, x.point).trim())}` : ""}</span><b>Price changed</b><span title="${esc("Book's time: " + stampFull(x.source_ts))}">${x.source_ts ? stamp(x.source_ts) + " (" + ago(x.price_age_min) + ")" : "not reported by the feed"}</span><b>Availability verified</b><span title="${esc("Fetched: " + stampFull(x.captured_ts))}">${x.captured_ts ? stamp(x.captured_ts) + " (" + ago(x.verified_age_min) + ") · " + esc(x.verification) : "Unavailable"} · <span class="${esc(x.quote_status)}">${esc(x.quote_status)}</span>${x.status_reason ? " · " + esc(x.status_reason) : ""}</span>${x.raw_price != null ? `<b>Size</b><span>${x.size != null ? Math.round(x.size) + " shares on the book" : "not read"}${x.fee ? ` · fee ${money(x.fee, 2)} for the order` : (x.fee_known ? "" : " · fee unknown")}${x.partial ? " · partial fill" : ""}</span>` : ""}</div>` : "";

const dataFor = key => (L.data[key] && L.data[key].scan === (S.status?.scan_id ?? 0)) ? L.data[key] : null;
/** Render (or re-render) the panel for `key` into `el`, then load the engine data and fill the parts that need it in place
 *  (the venue ladder, the constraints, the stored history); the header, summary and scroll position never move. */
export async function mountLens(el, key, opts = {}) {
  const p = pickOf(key); if (!el || !p) return;
  const same = L.key === key && el.querySelector(".lhead");
  if (L.key !== key) L.venue = null;
  L.key = key; L.opts = opts; L.openVenue = null;
  if (same) refreshLens(opts, "all"); else { el.innerHTML = lensHtml(p, dataFor(key), opts); initTimelines(el); roveTabs(el); mountLines(el); }
  try {
    await loadLensData(key);
    if (L.key !== key || !el.isConnected) return;
    fillParts(el, p);
  } catch (e) { if (!isStale(e)) console.error(e); }
}
/** Fill the data-dependent parts in place (the venue ladder, the constraints, the watches, the stored history); the header,
 *  summary and scroll position never move. */
function fillParts(el, p) {
  const d = dataFor(p.selection_key); const w = d?.whatif;
  const parts = {model: () => lensModel(p, d), ladder: () => venueLadder(p, w, d), constraints: () => constraints(p, w, d), watches: () => watchBox(p, d),
    history: () => { const tmp = document.createElement("div"); tmp.innerHTML = historyTab(p, d); return tmp.querySelector("[data-part=history]").innerHTML; }};
  el.querySelectorAll("[data-part]").forEach(part => { const f = parts[part.dataset.part]; if (!f) return; const html = f(); if (part.dataset.part === "model" && part._html === html) return;   // the model is redrawn only when its figures changed, so the chart is not rebuilt
    part._html = html; part.innerHTML = html; initTimelines(part); mountLines(part); });
}
/** Re-render the panel for the current key: "all" (the whole panel), "body" (the section only, with the short transition), "parts" (the loaded parts in place). */
export function refreshLens(opts = {}, what = "all") {
  const el = document.getElementById("lens"); if (!el || !L.key) return;
  const p = pickOf(L.key); if (!p) return;
  const d = dataFor(L.key);
  if (what === "parts") return fillParts(el, p);
  if (what === "body") {
    el.querySelectorAll(".ltabs [role=tab]").forEach(b => { const on_ = JSON.parse(b.dataset.arg) === L.tab; b.setAttribute("aria-selected", on_); b.tabIndex = on_ ? 0 : -1; });
    const body = el.querySelector(".lbody"); if (!body) return;
    body.classList.remove("in"); void body.offsetWidth; body.innerHTML = lensBody(p, d); body.classList.add("in"); initTimelines(body);
    return;
  }
  el.innerHTML = lensHtml(p, d, opts); initTimelines(el); roveTabs(el); mountLines(el);
}

