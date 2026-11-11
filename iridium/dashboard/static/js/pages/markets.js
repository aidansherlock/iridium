// ============================================================================
// Markets: Pinnacle movement, compact by default. One row per exact selection; the evidence
// (narrative, chart, components) expands on request. Then the hit-rate tracker by rating.
// ============================================================================
import {S, esc, act, pct, pts, money, amer, fmtAm, fmtPt, mktLabel, when, clock, ageText, crest, abbr, SPORT_NAMES, T, modal, closeBtn, inLeague, evOf, noScan, leagueEmpty, demoBanner, on, emit, bookName, loadLedger, api, hrefTo, setFocus, ptsH, C} from "../core.js";
import {oddsChart, initTimelines} from "../charts.js";
import {historyEvents} from "../lens.js";

const M = {tier: "all", flag: "", open: null, trackMin: 85, view: "odds", bandView: "cum"};
const FLAG_LABEL = {line_move: "Line Move", steam: "Fast Move", reference_divergence: "Reference Divergence", consensus_divergence: "Consensus Lean", soft_book_lag: "Soft Book Lag", key_number_cross: "Key Number", late_move: "Late Move", cross_market_confirm: "Cross Market"};
const mktShort = (sport, m, side) => m === "h2h" ? "ML" : (m === "totals" ? (String(side).toLowerCase() === "over" ? "O" : "U") : ({mlb: "RL", nhl: "PL"}[sport] || "SP"));
const sideCode = s => s.market === "totals" ? (String(s.side).toLowerCase() === "over" ? "OVER " : "UNDER ") + (s.point ?? "") : abbr(s.side) + (s.market === "spreads" && s.point != null ? " " + (s.point > 0 ? "+" + s.point : s.point) : "");
const tierCls = s => s.tier === "EXCEPTIONAL" ? "x" : (s.tier === "ELITE" ? "e" : (s.tier === "STRONG" ? "s" : ""));
const rec = r => r ? `${r.wins}-${r.losses}${r.pushes ? "-" + r.pushes : ""}` : "N/A";

function boardStrip(rows) {
  const top = rows.slice().sort((a, b) => b.score - a.score).slice(0, 12);
  if (!top.length) return "";
  return `<div class="strip" role="list" aria-label="Today's ranked moves">${top.map((s, i) => `<button class="bs ${tierCls(s)}" role="listitem" ${act("mk.jump", s.selection_key)}><span class="rk">${i + 1}</span>${crest(s.sport, s.market === "totals" ? (evOf(s.event_id)?.event.home || "") : s.side, "sm")}<span>${esc(sideCode(s))}</span><span class="mk">${mktShort(s.sport, s.market, s.side)}</span><span class="sc">${Math.round(s.score)}</span></button>`).join("")}</div>`;
}

function valueCell(ev) {
  if (ev.edge_at_best_soft != null && ev.edge_at_best_soft > 0 && ev.best_soft_book) return `<b class="pos">${ptsH(ev.edge_at_best_soft)}</b><span class="sub">${esc(bookName(ev.best_soft_book))} ${amer(ev.best_soft_decimal)}</span>`;
  return `<span class="muted">None Left</span>`;
}

function evidence(s, e) {
  const ev = s.evidence || {}; const st = ev.story || {};
  const chip = (lab, val, cls = "") => `<span class="chip outline"><span class="muted">${esc(lab)}</span> <b class="${cls}">${esc(val)}</b></span>`;
  const comp = ev.components || {}; const max = {magnitude: 25, velocity: 15, consistency: 10, consensus_lean: 15, value_available: 15, key_number: 10, timing: 10, cross_market: 10, reference_divergence: 8};
  return `<div class="grid two" style="gap:16px">
    <div>${e ? oddsChart(e, s.market, s.side, {W: 560, H: 180}) : ""}<div class="flex" style="margin-top:8px">${(S.board?.picks || []).some(p => p.selection_key === s.selection_key) ? `<a class="btn ghost sm" href="${hrefTo("opportunities", [], {open: s.selection_key})}">Open On Board</a>` : ""}<button class="btn ghost sm" ${act("mk.enhance", s.selection_key)}>Enhance Chart</button><a class="btn ghost sm" href="${hrefTo("research", ["game", s.event_id])}">Game Research</a><button class="btn good sm" ${act("log.pick", {id: s.event_id, market: s.market, side: s.side})} title="Record a bet you placed yourself; Iridium never places orders">Record Bet</button></div></div>
    <div><div class="flex" style="gap:6px;margin-bottom:10px">${chip("Path", st.path_text || "N/A")}${chip("Held", st.held === true ? "yes" : (st.held === false ? "gave back" : "too soon"), st.held === true ? "pos" : (st.held === false ? "neg" : ""))}${chip("Reversals", String(st.reversals ?? "N/A"), st.reversals >= 2 ? "neg" : "")}${chip("Quality", st.chart_quality || "N/A")}${st.late_move ? chip("Late Move", "yes", "pos") : ""}</div>
      <div class="small dim" style="line-height:1.7">${esc(st.narrative || (s.explanation || [])[0] || "")}</div>
      <div class="kv" style="margin-top:10px"><b>Verdict</b><span>${esc(st.verdict || "")}</span><b>Score</b><span>${Math.round(s.score)}/100 · raw ${esc(String(ev.raw ?? "N/A"))} × reliability ${esc(String(ev.reliability_multiplier ?? "1.00"))}</span><b>Observed</b><span>${st.observation_interval_min != null ? Math.round(st.observation_interval_min) + " min, " + (st.distinct_updates ?? 0) + " distinct updates" : "N/A"}${st.max_gap_min ? ", widest gap " + Math.round(st.max_gap_min) + " min" : ""}</span><b>Quote</b><span class="${esc(st.quote_status || "")}">${st.quote_age_min != null ? ageText(st.quote_age_min) + " old on Pinnacle's clock (" + esc(st.quote_status) + ")" : "age not reported"}</span><b>85+ Bucket</b><span class="${st.bucket_ok ? "pos" : ""}">${esc(st.bucket_text || "")}</span></div>
      <div class="flex" style="gap:6px;margin-top:10px">${(ev.flags || []).map(f => `<span class="chip ${f === "steam" || f === "reference_divergence" ? "violet" : ""}">${esc(FLAG_LABEL[f] || f)}</span>`).join("")}</div>
      <details style="margin-top:10px"><summary class="small muted" style="cursor:pointer">Score Components</summary><div class="kv" style="margin-top:8px">${Object.keys(max).map(k => `<b>${esc(k.replace(/_/g, " "))}</b><div class="flex" style="gap:8px;flex-wrap:nowrap"><div class="bar grow"><i style="width:${100 * (comp[k] || 0) / max[k]}%"></i></div><span class="xs muted" style="width:44px;text-align:right">${(comp[k] || 0).toFixed(0)} / ${max[k]}</span></div>`).join("")}</div><div class="small muted" style="margin-top:6px">Components overlap: magnitude, velocity, value available and reference divergence can all come from one move.</div></details>
    </div></div>`;
}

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
  const filters = `<div class="toolbar"><div class="seg" role="group" aria-label="Score filter">${[["all", "All"], ["85", "85+ Bucket"], ["80", "80+"], ["65", "65+"]].map(([k, l]) => `<button type="button" aria-pressed="${M.tier === k}" ${act("mk.tier", k)}>${l}</button>`).join("")}</div>
    <div class="chips">${Object.entries(flagsSeen).sort((a, b) => b[1] - a[1]).map(([f, n]) => `<button class="chip ${M.flag === f ? "acc" : "outline"}" ${act("mk.flag", f)}>${esc(FLAG_LABEL[f] || f)} · ${n}</button>`).join("")}</div></div>`;
  const cards = `<div class="opp-cards show-m" role="list" aria-label="Pinnacle moves">${rows.map(s => { const e = evOf(s.event_id); const ev = s.evidence || {}; const st = ev.story || {}; const open = M.open === s.selection_key;
      return `<div class="ocard ${open ? "sel" : ""}" role="listitem" id="mrow-${esc(s.selection_key)}"><div class="clickable" tabindex="0" ${act("mk.open", s.selection_key)} aria-expanded="${open}">
        <div class="flex between" style="gap:8px"><span class="ocard-h">${esc(SPORT_NAMES[s.sport])} · ${e ? esc(when(e.event.commence)) : ""}</span><span class="score sm ${s.tier}">${s.score.toFixed(0)}</span></div>
        <div class="flex between" style="gap:8px;margin-top:6px"><div class="grow" style="min-width:0"><b class="ocard-t">${esc(s.side)}${esc(fmtPt(s.market, s.point))}</b><div class="sub">${esc(e ? abbr(e.event.away) + " @ " + abbr(e.event.home) : "")} · ${esc(mktLabel(s.sport, s.market))}</div></div><div style="text-align:right"><b class="tnum">${esc(st.open_american || amer(ev.open_decimal))} → ${esc(st.now_american || amer(ev.now_decimal))}</b><div class="sub">${ev.net_prob_move != null ? ptsH(ev.net_prob_move) + " no-vig" : "one observation"}</div></div></div>
        <div class="flex" style="gap:8px;margin-top:8px;font-size:12px"><span class="muted">Divergence</span><b class="${ev.consensus_lean > 0 ? "pos" : ""}">${ev.consensus_lean != null ? ptsH(ev.consensus_lean) : "N/A"}</b><span class="muted">Value</span>${ev.edge_at_best_soft != null && ev.edge_at_best_soft > 0 && ev.best_soft_book ? `<b class="pos">${ptsH(ev.edge_at_best_soft)}</b>` : `<span class="muted">none</span>`}<span class="chip ${["Excellent", "Very good"].includes(st.chart_quality) ? "good" : (st.chart_quality === "Mixed" ? "warn" : "outline")}">${esc(st.chart_quality || "N/A")}</span><span class="age ${esc(st.quote_status || "")}"><i></i>${st.quote_age_min != null ? esc(ageText(st.quote_age_min)) : "N/A"}</span></div></div>
        ${open ? `<div style="margin-top:10px;padding-top:10px;border-top:1px solid var(--line)">${evidence(s, e)}</div>` : ""}</div>`; }).join("")}
    ${rows.length ? "" : `<div class="card"><div class="empty">${all.length ? "No moves match that filter." : "No Pinnacle moves in this league yet. Moves appear once two or more scans have captured a price."}</div></div>`}</div>`;
  const table = `<div class="card flush hide-m"><div class="tblwrap"><table class="tbl" aria-label="Pinnacle moves"><thead><tr><th>Game</th><th>Selection</th><th class="num">Score</th><th>Move</th><th class="num">${T("divergence_col", "Divergence")}</th><th>Value Left</th><th>Quality</th><th>Quote</th><th></th></tr></thead><tbody>
    ${rows.map(s => { const e = evOf(s.event_id); const ev = s.evidence || {}; const st = ev.story || {}; const open = M.open === s.selection_key;
      return `<tr class="clickable ${open ? "sel" : ""}" id="row-${esc(s.selection_key)}" tabindex="0" ${act("mk.open", s.selection_key)} aria-expanded="${open}">
        <td><div class="flex" style="gap:8px;flex-wrap:nowrap">${e ? crest(s.sport, e.event.away, "sm") : ""}<span>${esc(e ? abbr(e.event.away) : "")}</span><span class="muted">@</span>${e ? crest(s.sport, e.event.home, "sm") : ""}<span>${esc(e ? abbr(e.event.home) : s.event_id)}</span></div><span class="sub">${esc(SPORT_NAMES[s.sport])} · ${e ? esc(when(e.event.commence)) : ""}</span></td>
        <td><b>${esc(s.side)}${esc(fmtPt(s.market, s.point))}</b><span class="sub">${esc(mktLabel(s.sport, s.market))}</span></td>
        <td class="num"><span class="score sm ${s.tier}">${s.score.toFixed(0)}</span></td>
        <td><b class="tnum">${esc(st.open_american || amer(ev.open_decimal))} → ${esc(st.now_american || amer(ev.now_decimal))}</b><span class="sub">${ev.net_prob_move != null ? ptsH(ev.net_prob_move) + " no-vig" : "one observation"}${ev.open_point != null && ev.open_point !== ev.now_point ? ` · line ${esc(String(ev.open_point))} to ${esc(String(ev.now_point))}` : ""}</span></td>
        <td class="num">${ev.consensus_lean != null ? `<b class="${ev.consensus_lean > 0 ? "pos" : ""}">${ptsH(ev.consensus_lean)}</b>` : '<span class="muted">N/A</span>'}</td>
        <td>${valueCell(ev)}</td>
        <td><span class="chip ${["Excellent", "Very good"].includes(st.chart_quality) ? "good" : (st.chart_quality === "Mixed" ? "warn" : "outline")}">${esc(st.chart_quality || "N/A")}</span></td>
        <td><span class="age ${esc(st.quote_status || "")}"><i></i>${st.quote_age_min != null ? esc(ageText(st.quote_age_min)) : "N/A"}</span></td>
        <td class="num"><span class="muted">${open ? "▾" : "▸"}</span></td></tr>${open ? `<tr><td colspan="9" style="background:var(--bg0)">${evidence(s, e)}</td></tr>` : ""}`; }).join("")}
    ${rows.length ? "" : `<tr><td colspan="9" class="empty">${all.length ? "No moves match that filter." : "No Pinnacle moves in this league yet. Moves appear once two or more scans have captured a price."}</td></tr>`}
    </tbody></table></div></div>`;
  root.innerHTML = demoBanner() + boardStrip(all) + filters + cards + table + trackerCard();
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
  const cell = r => { const dec = r.wins + r.losses; return `<td class="num">${dec}</td><td class="num"><b>${dec ? r.wins + "-" + r.losses : "N/A"}</b></td><td class="num"><b class="${r.win_rate != null && r.win_rate >= 0.55 ? "pos" : (r.win_rate != null && r.win_rate < 0.5 ? "neg" : "")}">${r.win_rate != null ? pct(r.win_rate, 0) : "N/A"}</b>${iv(r)}${r.small_sample && dec ? ' <span class="chip warn">Small Sample</span>' : ""}</td><td class="num">${r.beat_rate != null ? pct(r.beat_rate, 0) + ` <span class="sub">of ${r.graded_close} qualified</span>` : "N/A"}</td><td class="num muted">${r.pending}</td>`; };
  return `<div class="card"><div class="flex between wrap" style="margin-bottom:10px;gap:10px"><h2 style="margin:0">Hit Rate By Rating <span class="muted" style="font-weight:500">· ${esc(led.environment || S.status?.environment || "")}</span></h2><div class="flex" style="gap:8px"><div class="seg" role="group" aria-label="Band view"><button type="button" aria-pressed="${!disjoint}" ${act("mk.bands", "cum")}>Cumulative</button><button type="button" aria-pressed="${disjoint}" ${act("mk.bands", "bands")}>Disjoint</button></div>${disjoint ? "" : `<div class="seg" role="group" aria-label="Minimum rating">${[86, 85, 84, 80, 75].map(t => `<button type="button" aria-pressed="${M.trackMin === t}" ${act("mk.track", t)}>${t}+</button>`).join("")}</div>`}</div></div>
    <div class="tblwrap"><table class="tbl compact"><thead><tr><th>${disjoint ? T("bands", "Band") : T("cumulative", "Rating")}</th><th class="num">Graded</th><th class="num">Record</th><th class="num">Hit Rate</th><th class="num">${T("clv", "Beat The Close")}</th><th class="num">Pending</th>${disjoint ? "" : `<th class="num">Your Bets</th><th class="num">Your P&amp;L</th>`}</tr></thead><tbody>
      ${brows.map(r => { const j = disjoint ? null : jmap[r.threshold]; return `<tr class="${!disjoint && r.threshold === M.trackMin ? "sel" : ""}"><td><b>${esc(r.label)}</b></td>${cell(r)}${disjoint ? "" : `<td class="num">${j && (j.wins + j.losses) ? `${j.wins}-${j.losses} <span class="sub">${pct(j.win_rate, 0)}</span>` : "N/A"}</td><td class="num ${j && j.profit > 0 ? "pos" : (j && j.profit < 0 ? "neg" : "")}">${j && j.n ? money(j.profit) : "N/A"}</td>`}</tr>`; }).join("")}
      ${brows.length ? "" : `<tr><td colspan="8" class="empty">Nothing graded yet in this environment.</td></tr>`}</tbody></table></div>
    <div class="flex between" style="margin-top:14px"><b>Rated ${M.trackMin}+ Selections</b><span class="muted small">${done.length ? `${w}-${done.length - w} · ${pct(w / done.length, 0)}` : (picks.length ? "Nothing Graded Yet" : "None Yet")}${pend.length ? ` · ${pend.length} pending` : ""}</span></div>
    <div class="stack" style="gap:6px;margin-top:8px">${picks.slice(0, 14).map(p => `<div class="flex" style="gap:10px;padding:7px 10px;border-radius:10px;background:var(--bg2);border:1px solid var(--line);font-size:12.5px"><span class="score sm ${p.score >= 85 ? "EXCEPTIONAL" : (p.score >= 80 ? "ELITE" : "STRONG")}">${Math.round(p.score)}</span><span class="grow"><b>${esc(p.market === "totals" ? (String(p.side).toLowerCase() === "over" ? "OVER " : "UNDER ") + (p.point ?? "") : abbr(p.side) + (p.market === "spreads" && p.point != null ? " " + (p.point > 0 ? "+" + p.point : p.point) : ""))}</b> ${mktShort(p.sport, p.market, p.side)} <span class="muted small">${esc(SPORT_NAMES[p.sport] || p.sport)} · ${p.away && p.home ? esc(abbr(p.away)) + " @ " + esc(abbr(p.home)) : ""} · ${p.commence ? esc(when(p.commence)) : ""}${p.clv_available ? "" : " · close unqualified"}</span></span><span class="${p.result === "WIN" ? "pos" : (p.result === "LOSS" ? "neg" : "muted")}" style="font-weight:700">${p.result === "WIN" ? "Won" : (p.result === "LOSS" ? "Lost" : (p.result === "PUSH" ? "Push" : "Pending"))}</span></div>`).join("")}</div></div>`;
}

on("mk.tier", k => { M.tier = k; emit(); });
on("mk.flag", f => { M.flag = M.flag === f ? "" : f; emit(); });
on("mk.track", t => { M.trackMin = t; emit(); });
on("mk.bands", v => { M.bandView = v; emit(); });
const focusOn = key => { const s = (S.pinnacle || []).find(x => x.selection_key === key); const e = s && evOf(s.event_id); if (s && e) setFocus({key, eventId: s.event_id, market: s.market, side: s.side, label: `${s.side}${fmtPt(s.market, s.point)}`, sub: `${abbr(e.event.away)} @ ${abbr(e.event.home)}`, sport: s.sport}); };
on("mk.open", key => { M.open = M.open === key ? null : key; if (M.open) focusOn(key); emit(); });
on("mk.jump", key => { M.open = key; focusOn(key); emit(); const r = document.getElementById("row-" + key); const t = r && r.offsetParent ? r : document.getElementById("mrow-" + key); if (t) t.scrollIntoView({behavior: "smooth", block: "center"}); });
on("mk.view", v => { M.view = v; if (M.enh) enhance(M.enh); });
on("mk.enhance", key => enhance(key));

export async function enhance(key) {
  M.enh = key; M.hist = M.hist || {};
  const s = (S.pinnacle || []).find(x => x.selection_key === key) || null;
  const [id, market, side] = key.split("|");
  const e = evOf(id); if (!e) return;
  const st = s?.evidence?.story || {};
  modal(`<div class="flex between" style="margin-bottom:8px"><div><div class="muted xs" style="text-transform:uppercase;letter-spacing:.8px;color:var(--acc);font-weight:700">${esc(SPORT_NAMES[e.event.sport])} · ${esc(mktLabel(e.event.sport, market))} · ${esc(when(e.event.commence))}</div><h2 style="margin:4px 0 0">${esc(e.event.away)} <span class="muted">@</span> ${esc(e.event.home)} <span style="color:${C.cyan}">${esc(side)}${esc(fmtPt(market, s?.point))}</span></h2></div>${closeBtn()}</div>
    <div class="flex between" style="margin:8px 0 10px"><div class="seg" role="group" aria-label="Chart view">${[["odds", "Offered Odds"], ["fair", "No-Vig %"], ["line", "Line"]].map(([k, l]) => `<button type="button" aria-pressed="${M.view === k}" ${act("mk.view", k)}>${l}</button>`).join("")}</div><span class="muted small">${M.view === "odds" ? "Pinnacle, this side · up = shorter price · dotted = other side" : (M.view === "fair" ? "Pinnacle no-vig · dotted = soft-book consensus" : "Line over time · steps at each observation")}</span></div>
    ${oddsChart(e, market, side, {W: 940, H: 400, big: true, view: M.view, timeline: true, events: M.hist[key] || []})}
    ${st.narrative ? `<p class="small dim" style="margin-top:12px;line-height:1.7">${esc(st.narrative)}</p>` : ""}`, "", "Odds movement chart");
  initTimelines(document.getElementById("modal-root"));
  if (!M.hist[key]) {
    try { const h = await api(`/api/history?selection_key=${encodeURIComponent(key)}&environment=${encodeURIComponent(S.status?.environment || "")}`); M.hist[key] = historyEvents(h); if (M.enh === key && document.querySelector("#modal-root [data-tl]")) enhance(key); }
    catch (err) { M.hist[key] = []; }
  }
}
