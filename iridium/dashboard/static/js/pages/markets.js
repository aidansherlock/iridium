// ============================================================================
// Markets: Pinnacle movement, compact by default. One row per exact selection; the evidence
// (narrative, chart, components) expands on request. Then the hit-rate tracker by rating.
// ============================================================================
import {S, esc, act, pct, pts, PP, money, amer, fmtAm, fmtPt, mktLabel, when, clock, ageText, crest, abbr, SPORT_NAMES, T, modal, closeBtn, inLeague, evOf, noScan, leagueEmpty, demoBanner, on, emit, bookName, loadLedger, api, hrefTo, setFocus, ptsH, C} from "../core.js";
import {lineSlot, mountLines} from "../linechart.js";

const M = {tier: "all", flag: "", open: null, trackMin: 85, bandView: "cum"};
const FLAG_LABEL = {line_move: "Line move", steam: "Fast move", reference_divergence: "Reference divergence", consensus_divergence: "Consensus lean", soft_book_lag: "Soft book lag", key_number_cross: "Key number", late_move: "Late move", cross_market_confirm: "Cross market"};
const mktShort = (sport, m, side) => m === "h2h" ? "ML" : (m === "totals" ? (String(side).toLowerCase() === "over" ? "O" : "U") : ({mlb: "RL", nhl: "PL"}[sport] || "SP"));
const sideCode = s => s.market === "totals" ? (String(s.side).toLowerCase() === "over" ? "OVER " : "UNDER ") + (s.point ?? "") : abbr(s.side) + (s.market === "spreads" && s.point != null ? " " + (s.point > 0 ? "+" + s.point : s.point) : "");
const tierCls = s => s.tier === "EXCEPTIONAL" ? "x" : (s.tier === "ELITE" ? "e" : (s.tier === "STRONG" ? "s" : ""));
const rec = r => r ? `${r.wins}-${r.losses}${r.pushes ? "-" + r.pushes : ""}` : "Unavailable";

/** A no-vig move in points without its unit: the column head carries "pp". */
const ppn = x => pts(x).replace(/ pp$/, "");
const fullSel = s => `${s.side}${fmtPt(s.market, s.point)}`;

function boardStrip(rows) {
  const top = rows.slice().sort((a, b) => b.score - a.score).slice(0, 12);
  if (!top.length) return "";
  return `<div class="strip" role="group" aria-label="Today's ranked moves">${top.map((s, i) => `<button class="bs ${tierCls(s)}" ${act("mk.jump", s.selection_key)} title="${esc(`${i + 1} · ${fullSel(s)} · ${mktLabel(s.sport, s.market)}`)}">${crest(s.sport, s.market === "totals" ? (evOf(s.event_id)?.event.home || "") : s.side, "sm")}<span class="cd" style="grid-row:1/3">${esc(sideCode(s))}</span><span class="sc">${Math.round(s.score)}</span></button>`).join("")}</div>`;
}

function valueCell(ev) {
  if (ev.edge_at_best_soft != null && ev.edge_at_best_soft > 0 && ev.best_soft_book) return `<b class="pos">${ppn(ev.edge_at_best_soft)}</b><span class="sub">${esc(bookName(ev.best_soft_book))} ${amer(ev.best_soft_decimal)}</span>`;
  return `<span class="muted">None left</span>`;
}
/** The Pinnacle quote's age; a quote that is not fresh says so in a word, never by the dot's colour alone. */
const quoteAge = (st, src = false) => `<span class="age ${esc(st.quote_status || "")}" title="${esc("Pinnacle quote" + (st.quote_status ? " · " + st.quote_status : ""))}"><i></i>${src ? "Pinnacle · " : ""}${st.quote_age_min != null ? esc(ageText(st.quote_age_min)) : "Unavailable"}${st.quote_status && st.quote_status !== "fresh" ? " · " + esc(st.quote_status) : ""}</span>`;
const lineMove = ev => ev.open_point != null && ev.open_point !== ev.now_point ? `Line ${ev.open_point} to ${ev.now_point}` : "";
const moveTip = (ev, st) => `Pinnacle ${st.open_american || amer(ev.open_decimal)} → ${st.now_american || amer(ev.now_decimal)}` + (lineMove(ev) ? " · " + lineMove(ev) : "");
/** The row's open or closed mark: a drawn chevron, so it is not read as a word. */
const chev = open => `<svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true"><path d="${open ? "M1 3l4 4 4-4" : "M3 1l4 4-4 4"}" fill="none" stroke="currentColor" stroke-width="1.5"/></svg>`;

function evidence(s, e) {
  const ev = s.evidence || {}; const st = ev.story || {};
  const fact = (lab, val, cls = "") => `<div><span>${esc(lab)}</span><b class="${esc(cls)}">${esc(val)}</b></div>`;
  return `${e ? lineSlot(`${s.event_id}|${s.market}|${s.side}`, {venue: ev.best_soft_book || null, panelVenue: ev.best_soft_book || null, line: s.point ?? null, panelKey: s.selection_key, h: 240}) : ""}
    <div class="flex between wrap" style="gap:8px;margin-top:8px"><div class="flex">${(S.board?.picks || []).some(p => p.selection_key === s.selection_key) ? `<a class="btn ghost sm" href="${hrefTo("opportunities", [], {open: s.selection_key})}">Open on board</a>` : ""}<a class="btn ghost sm" href="${hrefTo("research", ["game", s.event_id])}">Game research</a><button class="btn good sm" ${act("log.pick", {id: s.event_id, market: s.market, side: s.side})} title="Record a bet you placed yourself; Iridium never places orders">Record bet</button></div>
      <div class="flex" style="gap:6px"><span class="small">${esc(st.verdict || "")}</span>${(ev.flags || []).map(f => `<span class="chip ${f === "steam" || f === "reference_divergence" ? "violet" : ""}">${esc(FLAG_LABEL[f] || f)}</span>`).join("")}</div></div>
    <details class="sdet"><summary>Path</summary><div class="mkfacts" style="border:0;margin:0">${fact("Score", Math.round(s.score) + " / 100")}${fact("Path", st.path_text || "Unavailable")}${lineMove(ev) ? fact("Line", lineMove(ev).slice(5)) : ""}${fact("Held", st.held === true ? "Yes" : (st.held === false ? "Gave back" : "Too soon"), st.held === true ? "pos" : (st.held === false ? "neg" : ""))}${fact("Reversals", String(st.reversals ?? "Unavailable"), st.reversals >= 2 ? "neg" : "")}${fact("Chart quality", st.chart_quality || "Unavailable")}${fact("Pinnacle quote", st.quote_age_min != null ? ageText(st.quote_age_min) + " · " + (st.quote_status || "") : "Age not reported", st.quote_status || "")}</div></details>`;
}

const COLS = `<colgroup>${[15, 14, 8, 12, 16, 18, 12, 5].map(w => `<col style="width:${w}%">`).join("")}</colgroup>`;
const HEADS = ["Game", "Selection", "Score", "Move", "Divergence", "Value left", "Quote", "Open"];

export function renderMarkets(root) {
  if (!S.pinnacle) { root.innerHTML = noScan(); return; }
  if (!S.ledger) { loadLedger(S.status?.environment).then(emit); }
  const sel = S.route.params.sel;
  if (sel && M.open !== sel) M.open = sel;
  let rows = S.pinnacle.filter(s => inLeague(s.sport));
  const all = rows.slice();
  if (M.tier !== "all") rows = rows.filter(s => s.score >= Number(M.tier));
  if (M.flag) rows = rows.filter(s => (s.evidence?.flags || []).includes(M.flag));
  const flagsSeen = {}; all.forEach(s => (s.evidence?.flags || []).forEach(f => flagsSeen[f] = (flagsSeen[f] || 0) + 1));
  const filters = `<div class="toolbar mkbar"><div class="chips">${Object.entries(flagsSeen).sort((a, b) => b[1] - a[1]).map(([f, n]) => `<button class="chip ${M.flag === f ? "acc" : "outline"}" aria-pressed="${M.flag === f}" ${act("mk.flag", f)}>${esc(FLAG_LABEL[f] || f)}<span class="n">${n}</span></button>`).join("")}</div>
    <div class="seg" role="group" aria-label="Score filter">${[["all", "All"], ["85", "85+ Bucket"], ["80", "80+"], ["65", "65+"]].map(([k, l]) => `<button type="button" aria-pressed="${M.tier === k}" ${act("mk.tier", k)}>${l}</button>`).join("")}</div></div>`;
  const none = all.length ? "No moves match that filter." : "No Pinnacle moves in this league yet.";
  const noneTip = all.length ? "" : ` title="Moves appear once two or more scans have captured a price."`;
  const game = e => e ? `${abbr(e.event.away)} @ ${abbr(e.event.home)}` : "";
  const gameTip = (s, e) => esc(`${e ? e.event.away + " @ " + e.event.home + " · " : ""}${SPORT_NAMES[s.sport]}`);
  const quality = st => `Chart quality: ${st.chart_quality || "Unavailable"}`;
  const mixed = st => st.chart_quality === "Mixed" ? `<span class="chip warn" title="Chart quality">Mixed</span> ` : "";      // the one quality that is a warning is said in a word beside the score
  const cards = `<div class="opp-cards show-m" role="list" aria-label="Pinnacle moves">${rows.map(s => { const e = evOf(s.event_id); const ev = s.evidence || {}; const st = ev.story || {}; const open = M.open === s.selection_key;
      return `<div class="ocard ${open ? "sel" : ""}" role="listitem" id="mrow-${esc(s.selection_key)}"><div class="clickable" role="button" tabindex="0" ${act("mk.open", s.selection_key)} aria-expanded="${open}">
        <div class="flex between" style="gap:8px"><span class="ocard-h" title="${esc(SPORT_NAMES[s.sport])}">${e ? esc(when(e.event.commence)) : ""}</span><span>${mixed(st)}<span class="score sm ${esc(s.tier)}" title="${esc(quality(st))}">${s.score.toFixed(0)}</span></span></div>
        <div class="flex between" style="gap:8px;margin-top:6px"><div class="grow" style="min-width:0"><b class="ocard-t" title="${esc(fullSel(s))}">${esc(sideCode(s))}</b><div class="sub">${esc(game(e))} · ${esc(mktLabel(s.sport, s.market))}</div></div><div style="text-align:right" title="${esc(moveTip(ev, st))}"><b class="tnum">${ev.net_prob_move != null ? ptsH(ev.net_prob_move) : "one observation"}</b><div class="sub">Move</div></div></div>
        <div class="flex" style="gap:8px;margin-top:8px;font-size:var(--fs-12)"><span class="muted">Divergence</span><b class="${ev.consensus_lean > 0 ? "pos" : ""}">${ev.consensus_lean != null ? ptsH(ev.consensus_lean) : "Unavailable"}</b><span class="muted">Value</span>${ev.edge_at_best_soft != null && ev.edge_at_best_soft > 0 && ev.best_soft_book ? `<b class="pos">${ptsH(ev.edge_at_best_soft)}</b>` : `<span class="muted">none</span>`}${quoteAge(st, true)}</div></div>
        ${open ? `<div style="margin-top:10px;padding-top:10px;border-top:1px solid var(--line)">${evidence(s, e)}</div>` : ""}</div>`; }).join("")}
    ${rows.length ? "" : `<div class="card"><div class="empty"${noneTip}>${none}</div></div>`}</div>`;
  // The open move's chart sits between two halves of one table (the same columns, by the same widths), so no table cell holds a chart.
  const row = s => { const e = evOf(s.event_id); const ev = s.evidence || {}; const st = ev.story || {}; const open = M.open === s.selection_key;
    return `<tr class="clickable ${open ? "sel" : ""}" id="row-${esc(s.selection_key)}" tabindex="0" aria-expanded="${open}" ${act("mk.open", s.selection_key)}>
        <td title="${gameTip(s, e)}"><b>${esc(e ? game(e) : s.event_id)}</b><span class="sub">${e ? esc(when(e.event.commence)) : ""}</span></td>
        <td title="${esc(fullSel(s))}"><b>${esc(sideCode(s))}</b><span class="sub">${esc(mktLabel(s.sport, s.market))}</span></td>
        <td class="num" style="white-space:nowrap">${mixed(st)}<span class="score sm ${esc(s.tier)}" title="${esc(quality(st))}">${s.score.toFixed(0)}</span></td>
        <td class="num" title="${esc(moveTip(ev, st))}">${ev.net_prob_move != null ? `<b>${ppn(ev.net_prob_move)}</b>` : '<span class="muted">one observation</span>'}</td>
        <td class="num">${ev.consensus_lean != null ? `<b class="${ev.consensus_lean > 0 ? "pos" : ""}">${ppn(ev.consensus_lean)}</b>` : '<span class="muted">Unavailable</span>'}</td>
        <td>${valueCell(ev)}</td>
        <td>${quoteAge(st)}</td>
        <td class="num"><span class="muted">${chev(open)}</span></td></tr>`; };
  const tbl = (list, head) => `<table class="tbl" aria-label="Pinnacle moves${head ? "" : ", continued"}">${COLS}<thead><tr>${head ? `<th>Game</th><th>Selection</th><th class="num">Score</th><th class="num" title="Pinnacle no-vig probability change, open to now">Move (${PP})</th><th class="num" style="white-space:nowrap">${T("divergence_col", "Divergence (pp)")}</th><th>Value left (${PP})</th><th title="Age of the Pinnacle quote">Quote</th><th aria-label="Open"></th>` : HEADS.map(h => `<th aria-label="${h}" style="padding:0;height:0;border:0"></th>`).join("")}</tr></thead><tbody>${list.map(row).join("")}</tbody></table>`;
  const at = rows.findIndex(s => s.selection_key === M.open);
  const table = `<div class="card flush hide-m"><div class="tblwrap" tabindex="0" role="group" aria-label="Table">${at < 0 ? tbl(rows, true) : tbl(rows.slice(0, at + 1), true) + `<div style="background:var(--bg0);padding:12px 14px;border-bottom:1px solid var(--line)">${evidence(rows[at], evOf(rows[at].event_id))}</div>` + (at + 1 < rows.length ? tbl(rows.slice(at + 1), false) : "")}
    ${rows.length ? "" : `<div class="empty"${noneTip}>${none}</div>`}</div></div>`;
  root.innerHTML = demoBanner() + boardStrip(all) + filters + cards + table + trackerCard();
  mountLines(root);
  if (sel) { const r = document.getElementById("row-" + sel); if (r && r.offsetParent) r.scrollIntoView({block: "center"}); else { const m = document.getElementById("mrow-" + sel); if (m) m.scrollIntoView({block: "center"}); } }
}

function trackerCard() {
  const led = S.ledger || {}; const rows = led.by_rating || []; const jr = (S.journal?.breakdown?.by_rating) || [];
  const jmap = {}; jr.forEach(x => jmap[x.threshold] = x);
  const picks = (led.rated_picks || []).filter(p => p.score >= M.trackMin);
  const done = picks.filter(p => p.result === "WIN" || p.result === "LOSS"); const pend = picks.filter(p => !p.result);
  const w = done.filter(p => p.result === "WIN").length;
  const iv = r => r?.win_interval ? `<span class="sub">${pct(r.win_interval.lo, 0)} to ${pct(r.win_interval.hi, 0)}</span>` : "";
  const disjoint = M.bandView === "bands"; const brows = disjoint ? (led.bands || []) : rows;
  const cell = r => { const dec = r.wins + r.losses; return `<td class="num">${dec}</td><td class="num"><b>${dec ? r.wins + "-" + r.losses : "Unavailable"}</b></td><td class="num" style="white-space:nowrap"><b class="${r.win_rate != null && r.win_rate >= 0.55 ? "pos" : (r.win_rate != null && r.win_rate < 0.5 ? "neg" : "")}">${r.win_rate != null ? pct(r.win_rate, 0) : "Unavailable"}</b>${r.small_sample && dec ? ' <span class="chip warn">Small sample</span>' : ""}${iv(r)}</td><td class="num">${r.beat_rate != null ? pct(r.beat_rate, 0) + ` <span class="sub">Of ${r.graded_close} qualified</span>` : "Unavailable"}</td><td class="num muted">${r.pending}</td>`; };
  return `<details class="card sdet" id="mk-trk" ${document.getElementById("mk-trk")?.open ? "open" : ""}><summary><h2 style="margin:0">Hit rate by rating <span class="muted" style="font-weight:500">· ${esc(led.environment || S.status?.environment || "")}</span></h2></summary><div class="flex between wrap" style="margin:10px 0;gap:10px"><span></span><div class="flex" style="gap:8px"><div class="seg" role="group" aria-label="Band view"><button type="button" aria-pressed="${!disjoint}" ${act("mk.bands", "cum")}>Cumulative</button><button type="button" aria-pressed="${disjoint}" ${act("mk.bands", "bands")}>Disjoint</button></div>${disjoint ? "" : `<div class="seg" role="group" aria-label="Minimum rating">${[86, 85, 84, 80, 75].map(t => `<button type="button" aria-pressed="${M.trackMin === t}" ${act("mk.track", t)}>${t}+</button>`).join("")}</div>`}</div></div>
    <div class="tblwrap" tabindex="0" role="group" aria-label="Table"><table class="tbl compact"><thead><tr><th>${disjoint ? T("bands", "Band") : T("cumulative", "Rating")}</th><th class="num">Graded</th><th class="num">Record</th><th class="num">Hit rate</th><th class="num">${T("clv", "Beat the close")}</th><th class="num">Pending</th>${disjoint ? "" : `<th class="num">Your bets</th><th class="num">Your P&amp;L</th>`}</tr></thead><tbody>
      ${brows.map(r => { const j = disjoint ? null : jmap[r.threshold]; return `<tr class="${!disjoint && r.threshold === M.trackMin ? "sel" : ""}"><td><b>${esc(r.label)}</b></td>${cell(r)}${disjoint ? "" : `<td class="num">${j && (j.wins + j.losses) ? `${j.wins}-${j.losses} <span class="sub">${pct(j.win_rate, 0)}</span>` : "Unavailable"}</td><td class="num ${j && j.profit > 0 ? "pos" : (j && j.profit < 0 ? "neg" : "")}">${j && j.n ? money(j.profit) : "Unavailable"}</td>`}</tr>`; }).join("")}
      ${brows.length ? "" : `<tr><td colspan="8" class="empty">Nothing graded yet in this environment.</td></tr>`}</tbody></table></div>
    <div class="flex between" style="margin-top:14px"><b>Rated ${M.trackMin}+ Selections</b><span class="muted small">${done.length ? `${w}-${done.length - w} · ${pct(w / done.length, 0)}` : (picks.length ? "Nothing graded yet" : "None yet")}${pend.length ? ` · ${pend.length} pending` : ""}</span></div>
    <div class="stack" style="gap:6px;margin-top:8px">${picks.slice(0, 14).map(p => `<div class="flex" style="gap:10px;padding:7px 10px;border-radius:10px;background:var(--bg2);border:1px solid var(--line);font-size:var(--fs-12)"><span class="score sm ${p.score >= 85 ? "EXCEPTIONAL" : (p.score >= 80 ? "ELITE" : "STRONG")}">${Math.round(p.score)}</span><span class="grow"><b>${esc(p.market === "totals" ? (String(p.side).toLowerCase() === "over" ? "OVER " : "UNDER ") + (p.point ?? "") : abbr(p.side) + (p.market === "spreads" && p.point != null ? " " + (p.point > 0 ? "+" + p.point : p.point) : ""))}</b> ${mktShort(p.sport, p.market, p.side)} <span class="muted small">${esc(SPORT_NAMES[p.sport] || p.sport)} · ${p.away && p.home ? esc(abbr(p.away)) + " @ " + esc(abbr(p.home)) : ""} · ${p.commence ? esc(when(p.commence)) : ""}${p.clv_available ? "" : " · close unqualified"}</span></span><span class="${p.result === "WIN" ? "pos" : (p.result === "LOSS" ? "neg" : "muted")}" style="font-weight:600">${p.result === "WIN" ? "Won" : (p.result === "LOSS" ? "Lost" : (p.result === "PUSH" ? "Push" : "Pending"))}</span></div>`).join("")}</div></details>`;
}

on("mk.tier", k => { M.tier = k; emit(); });
on("mk.flag", f => { M.flag = M.flag === f ? "" : f; emit(); });
on("mk.track", t => { M.trackMin = t; emit(); });
on("mk.bands", v => { M.bandView = v; emit(); });
const focusOn = key => { const s = (S.pinnacle || []).find(x => x.selection_key === key); const e = s && evOf(s.event_id); if (s && e) setFocus({key, eventId: s.event_id, market: s.market, side: s.side, label: `${s.side}${fmtPt(s.market, s.point)}`, sub: `${abbr(e.event.away)} @ ${abbr(e.event.home)}`, sport: s.sport}); };
on("mk.open", key => { M.open = M.open === key ? null : key; if (M.open) focusOn(key); emit(); });
on("mk.jump", key => { M.open = key; focusOn(key); emit(); const r = document.getElementById("row-" + key); const t = r && r.offsetParent ? r : document.getElementById("mrow-" + key); if (t) t.scrollIntoView({behavior: "smooth", block: "center"}); });
