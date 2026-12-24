// ============================================================================
// Home: your desk at a glance, the first screen when Iridium opens. A profile header, a strip of cards (streak,
// monthly goal, risk budget, data status), this month's record with its P&L curve, today's board, the games starting
// soonest and your most recent bets. Everything is read from the journal, the last scan and your settings; nothing here
// is a recommendation and nothing here changes a stake.
// ============================================================================
import {priced} from "../core.js";
import {S, SPORT_NAMES, esc, act, pct, signed, money, when, stamp, dshort, ageText, titleCase, crest, abbr, fmtPt, mktLabel, shortTeam, ELIG_LABEL, REASON_SHORT, api, latest, isStale, skel, errorBox, on, emit, hrefTo, stateOf, scopeOf, lastObserved, inLeague, degraded, degradedBanner, bookName, LOGO_MARK, C} from "../core.js";
import {slot} from "../slots.js";

export const H = {data: null, loading: false, error: null, slide: 0};
/** The board split into the three lists Opportunities shows (core.scopeOf), for the league in view: Home counts what its button opens. */
const scopes = () => { const out = {playable: [], watching: [], expired: []}; (S.board?.picks || []).filter(p => inLeague(p.event.sport)).forEach(p => out[scopeOf(p)].push(p)); return out; };
import {evPct, isDemo} from "../core.js";
const initials = name => { const w = String(name || "").trim().split(/\s+/).filter(Boolean); return w.length ? (w[0][0] + (w[1] ? w[1][0] : "")).toUpperCase() : ""; };

export async function loadHome() {
  H.loading = true; H.error = null;
  const url = `/api/home?environment=${encodeURIComponent(S.status?.environment || "")}`;
  try { H.data = await latest("home", () => api(url)); H.data._scanKey = S.status?.scan_id ?? null; H.data._url = url; }
  catch (e) { if (!isStale(e)) { H.error = e.message; if (H.data?._url !== url) H.data = null; } }
  H.loading = false;
}

/** A tiny cumulative P&L line for the month (the "map" of the activity card). */
function spark(days) {
  const keys = Object.keys(days || {}).sort(); if (!keys.length) return "";
  let t = 0; const pts = keys.map(k => { t += Number(days[k].profit || 0); return {k, v: t}; });
  const W = 320, Hh = 64, L = 6, R = 6, T = 8, B = 10;
  const vals = pts.map(p => p.v); let lo = Math.min(0, ...vals), hi = Math.max(0, ...vals); if (hi === lo) { hi += 1; lo -= 1; }
  const X = i => L + (W - L - R) * (pts.length > 1 ? i / (pts.length - 1) : 0.5), Y = v => T + (Hh - T - B) * (1 - (v - lo) / (hi - lo));
  const d = pts.map((p, i) => (i ? "L" : "M") + X(i).toFixed(1) + "," + Y(p.v).toFixed(1)).join(" ");
  const last = pts[pts.length - 1];
  return `<svg class="spark" viewBox="0 0 ${W} ${Hh}" preserveAspectRatio="none" aria-label="Cumulative profit this month: ${money(last.v, 2)}"><line x1="${L}" y1="${Y(0).toFixed(1)}" x2="${W - R}" y2="${Y(0).toFixed(1)}" stroke="${C.line2}" stroke-dasharray="3 4"/><path d="${d}" fill="none" stroke="${last.v >= 0 ? C.good : C.bad}" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round"/><circle cx="${X(pts.length - 1).toFixed(1)}" cy="${Y(last.v).toFixed(1)}" r="4" fill="#fff" stroke="${C.canvas}" stroke-width="1.5"/></svg>`;
}

function header(d) {
  const u = d.user || {}; const name = u.display_name || "Your desk"; const mono = initials(u.display_name) || "";
  const books = (u.my_books || []);
  return `<div class="hprofile compact"><div class="avatar" aria-hidden="true">${mono ? `<span>${esc(mono)}</span>` : LOGO_MARK}</div>
    <div class="grow" style="min-width:0"><div class="hname">${esc(name)}</div><div class="hsub" title="${esc(books.length ? books.slice(0, 3).map(bookName).join(", ") + (books.length > 3 ? " +" + (books.length - 3) : "") : "All books")} · ${d.n_events || 0} games in view · 1u ${money(u.unit_size)}">Bankroll ${money(u.bankroll)}</div></div>
    <button class="btn ghost sm pill" ${act("settings.open")} aria-label="Edit your desk">Edit</button></div>`;
}
/** The strip leads with what is usable now, then P&L, exposure and freshness. The first card names the list its button opens:
 *  the board when something is playable, the watch list (with its real count) when prices are being watched, and the last
 *  scan's recorded observations when every one of them has expired. It never starts a scan. */
function strip(d) {
  const a = d.all || {}; const m = d.month || {}; const ms = m.summary || {}; const pf = S.board?.portfolio || {}; const sc = scopes();
  const age = S.status?.last_scan ? (Date.now() - new Date(S.status.last_scan).getTime()) / 60000 : null;
  const dataCls = degraded() ? "bad" : (!S.status?.last_scan ? "warn" : (age > 120 ? "warn" : "good"));
  const nUse = sc.playable.length, nWatch = sc.watching.length, nGone = sc.expired.length;
  const counts = {}; sc.watching.forEach(p => { const r = (p.current?.reasons || p.reason_codes || [])[0]; if (r) counts[r] = (counts[r] || 0) + 1; });
  const topReason = Object.entries(counts).sort((x, y) => y[1] - x[1])[0];
  const allGone = !nUse && !nWatch && nGone > 0;
  const watchText = `${nWatch} ${sc.watching.every(p => stateOf(p) === "watch_price") ? "Watching price" : "On the watch list"}`;
  const firstTip = allGone ? `No actionable prices · ${nGone} from the last scan, all expired` : `${watchText}${!nUse && topReason ? ` · mostly ${esc(REASON_SHORT[topReason[0]] || topReason[0].replace(/_/g, " "))}` : ""}`;
  const firstCopy = allGone ? `${nGone} expired` : `${nWatch} watching`;
  const firstBtn = nUse ? [hrefTo("opportunities"), "Board"] : (allGone ? [hrefTo("opportunities", [], {filter: "expired"}), "Last scan"] : [hrefTo("opportunities", [], {filter: "watch"}), "Watch list"]);
  const cards = [
    `<div class="hcard"><div class="hbig"><div><div class="v ${nUse ? "pos" : ""}">${S.board ? nUse : "–"}</div><div class="l">${isDemo() ? "Research only" : "Eligible now"}</div></div></div><div class="grow hcopy"${S.board ? ` title="${firstTip}"` : ""}>${S.board ? firstCopy : "No scan yet"}</div><a class="btn ${nUse ? "" : "ghost "}pill sm" href="${firstBtn[0]}">${firstBtn[1]}</a></div>`,
    `<div class="hcard"><div class="hbig"><div><div class="v ${ms.profit > 0 ? "pos" : (ms.profit < 0 ? "neg" : "")}">${money(ms.profit || 0, 0)}</div><div class="l">P&amp;L This month</div></div></div><div class="grow hcopy" title="From the journal · ${ms.settled ? `ROI ${ms.roi != null ? signed(ms.roi) : "Unavailable"} · ` : ""}${ms.pending || 0} pending">${ms.settled ? `${ms.wins}-${ms.losses}${ms.pushes ? "-" + ms.pushes : ""} settled · ${ms.pending || 0} pending` : "None settled"}</div><a class="btn ghost pill sm" href="${hrefTo("journal")}">Journal</a></div>`,
    `<div class="hcard"><div class="hbig"><div><div class="v">${pf.exposure_unknown && pf.open == null ? "Unknown" : money(pf.open ?? a.exposure ?? 0)}</div><div class="l">At risk</div></div></div><div class="grow hcopy" title="Actual exposure: ${pf.exposure_unknown && pf.open_positions == null ? "open bets could not be read" : `${pf.open_positions ?? a.pending ?? 0} pending bet${(pf.open_positions ?? a.pending) === 1 ? "" : "s"}`}${pf.scopes?.paper?.n ? ` · Paper ${money(pf.scopes.paper.total)} kept apart` : ""}">${pf.exposure_unknown && pf.open_positions == null ? "Open bets unknown · " : ""}<span class="${pf.remaining != null && pf.remaining <= 0 ? "warn" : ""}">${pf.exposure_unknown ? "Unknown" : money(pf.remaining ?? 0)} of ${money(pf.caps?.total ?? 0)} cap left</span></div><a class="btn ghost pill sm" href="${hrefTo("performance", [], {scope: "portfolio"})}">Exposure</a></div>`,
    `<div class="hcard"><div class="hbig"><div><div class="v"><span class="dot ${dataCls}"></span>${S.status?.last_scan ? esc(ageText(age)) : "–"}</div><div class="l">${degraded() ? "Refresh failed" : (S.status?.last_scan ? "Since scan" : "No scan yet")}</div></div></div><div class="grow hcopy"${S.status?.last_scan ? ` title="Last scan ${esc(stamp(S.status.last_scan))}"` : ""}>${S.scanErrors?.length ? `${S.scanErrors.length} warning${S.scanErrors.length === 1 ? "" : "s"}` : ""}</div><button class="btn ${dataCls === "good" ? "ghost " : ""}pill sm" ${act("scan.run")}>Scan now</button></div>`,
  ];
  return `<div class="hstrip" data-strip><div class="htrack" tabindex="0" aria-label="Your desk cards, scroll sideways">${cards.join("")}</div><div class="hdots" aria-hidden="true">${cards.map((_, i) => `<i class="${i === H.slide ? "on" : ""}"></i>`).join("")}</div></div>`;
}
function monthCard(d) {
  const m = d.month || {}; const s = m.summary || {}; const a = d.all || {}; const label = new Date(m.year, m.month - 1, 1).toLocaleDateString([], {month: "long", year: "numeric"});
  const goalPct = m.goal ? Math.max(0, Math.min(1, (s.profit || 0) / m.goal)) : null;
  return `<section class="hact hmonth"><div class="hact-h"><div><div class="htitle" title="${esc(label)} · By placement date">This month</div></div><a class="btn link" href="${hrefTo("journal")}" aria-label="Open journal">Open</a></div>
    <div class="hstats"><div title="${(s.units > 0 ? "+" : "") + Number(s.units || 0).toFixed(1)}u"><b>P&amp;L</b><span class="${s.profit > 0 ? "pos" : (s.profit < 0 ? "neg" : "")}">${money(s.profit || 0, 2)}</span></div><div title="${money(s.staked || 0)} staked"><b>ROI</b><span class="${s.roi > 0 ? "pos" : (s.roi < 0 ? "neg" : "")}">${s.roi != null ? signed(s.roi) : "Unavailable"}</span></div><div><b>Win rate</b><span>${s.win_rate != null ? pct(s.win_rate, 0) : "Unavailable"}</span><small>${s.settled || 0} settled</small></div></div>
    <div title="Cumulative P&amp;L${s.settled ? ` · Best day ${money(s.best_day, 2)} · worst ${money(s.worst_day, 2)}` : ""}${s.max_drawdown ? ` · Drawdown ${money(-s.max_drawdown, 2)}` : ""}${a.streak ? ` · ${a.streak > 0 ? "W" : "L"}${Math.abs(a.streak)} streak` : ""} · At risk in the journal ${money(s.exposure || 0)}, ${s.pending || 0} pending">${spark(m.days)}</div>${s.max_drawdown ? `<div class="muted small">Drawdown ${money(-s.max_drawdown, 2)}</div>` : ""}
    ${m.goal ? `<div class="hgoal"><span>Goal ${money(m.goal, 0)}</span><div class="bar"><i style="width:${Math.round(100 * goalPct)}%"></i></div><span>${Math.round(100 * goalPct)}%</span></div>` : ""}</section>`;
}
function board() {
  if (!S.board) return `<section class="hlist hboard"><div class="hact-h"><div class="htitle">Today's board</div></div><div class="hempty"><b>No scan yet</b><div style="margin-top:8px"><button class="btn ghost sm" ${act("scan.run")}>Scan now</button></div></div></section>`;
  // one list at a time, the same three Opportunities shows: what is playable, else what is being watched, else the last scan's
  // expired observations (labelled as such, never mixed into a watch list)
  const sc = scopes(); const scope = sc.playable.length ? "playable" : (sc.watching.length ? "watching" : "expired"); const ps = sc[scope].slice(0, 4);
  const sub = {playable: isDemo() ? "Research only" : "Eligible", watching: "Watch list", expired: "Expired"}[scope];
  return `<section class="hlist hboard"><div class="hact-h"><div><div class="htitle">Today's board</div><div class="hsub">${ps.length ? sub : "Nothing eligible"}</div></div><a class="btn link" href="${hrefTo("opportunities", [], {filter: {watching: "watch", expired: "expired"}[scope]})}" aria-label="Open opportunities">Open</a></div>
    ${ps.map(p => `<a class="hrow" title="${esc(mktLabel(p.event.sport, p.market))} · ${esc(p.event.away)} @ ${esc(p.event.home)} · ${esc(when(p.event.commence))}${p.best_venue ? " · " + esc(bookName(p.best_venue.venue)) : ""}" href="${hrefTo("opportunities", [], {open: p.selection_key})}"><span class="hcrest">${crest(p.event.sport, p.side === p.event.home || p.side === p.event.away ? p.side : p.event.home, "sm")}</span><span class="grow" style="min-width:0"><b>${esc(p.side)}${esc(fmtPt(p.market, p.point))}</b><small>${esc(abbr(p.event.away))} @ ${esc(abbr(p.event.home))}</small></span><span class="hnum"><b class="${lastObserved(p) ? "muted" : (p.ev > 0 ? "pos" : "neg")}">${priced(p) ? evPct(p.ev) : "Unavailable"}</b><small>${p.best_venue ? (lastObserved(p) ? "last observed" : esc(bookName(p.best_venue.venue))) + " " + (p.best_venue.american != null ? (p.best_venue.american > 0 ? "+" : "") + p.best_venue.american : "") : "no price"}</small></span><span class="elig ${esc(stateOf(p))}">${esc(ELIG_LABEL[stateOf(p)] || stateOf(p))}</span></a>`).join("") || `<div class="hempty"><b>Nothing on the board</b><div style="margin-top:8px"><a class="btn ghost sm" href="${hrefTo("settings")}">Leagues to scan</a></div></div>`}</section>`;
}
function upNext(d) {
  const list = (d.up_next || []).filter(e => new Date(e.commence).getTime() > Date.now() - 3 * 3600000).slice(0, 4);
  if (!list.length) return "";
  return `<section class="hlist hnext"><div class="hact-h"><div class="htitle">Up next</div><a class="btn link" href="${hrefTo("research")}">Research</a></div>
    ${list.map(e => `<a class="hrow" title="${esc(e.away)} @ ${esc(e.home)} · ${esc(SPORT_NAMES[e.sport] || e.sport)}${e.best_psr ? " · move " + Math.round(e.best_psr) : ""}" href="${hrefTo("research", ["game", e.id])}"><span class="grow" style="min-width:0"><b>${esc(shortTeam(e.away))} @ ${esc(shortTeam(e.home))}</b><small>${esc(when(e.commence))}</small></span><span class="hnum"><b>${e.n_signals}</b><small>Signal${e.n_signals === 1 ? "" : "s"}</small></span></a>`).join("")}</section>`;
}
function recent(d) {
  const rows = (d.recent || []).slice(0, 6);
  return `<section class="hlist hrecent"><div class="hact-h"><div class="htitle">Recent bets</div><div class="flex" style="gap:12px"><button class="btn link" aria-label="Record bet" ${act("log.open", {environment: S.status?.environment || ""})}>Record</button><a class="btn link" aria-label="All bets" href="${hrefTo("journal")}">All</a></div></div>
    ${rows.map(r => `<button type="button" class="hrow" title="${esc(dshort(r.placed_on))} · ${esc(r.event_label || "")}${r.venue ? " · " + esc(bookName(r.venue)) : ""}${r.odds_american != null ? " · " + (r.odds_american > 0 ? "+" : "") + r.odds_american : ""}${r.profit != null ? " · profit " + money(r.profit, 2) : ""}" ${act("home.bet", r.id)}><span class="hcrest"><span class="chip ${r.result === "WIN" ? "good" : (r.result === "LOSS" ? "bad" : (r.result === "FAIR_PRICE" ? "warn" : "outline"))}">${esc(r.result === "PENDING" ? "Open" : (r.result === "FAIR_PRICE" ? "Fair price" : titleCase(String(r.result || "").toLowerCase())))}</span></span><span class="grow" style="min-width:0"><b>${esc(r.market === "prop" ? `${r.prop_player || ""} ${r.side} ${r.point ?? ""} ${r.prop_stat || ""}`.trim() : r.side + fmtPt(r.market, r.point))}</b></span><span class="hnum"><b class="${r.profit > 0 ? "pos" : (r.profit < 0 ? "neg" : "")}">${r.profit != null ? (r.profit > 0 ? "+" : "") + money(r.profit, 2) : money(r.stake, 2)}</b>${r.profit != null ? "" : "<small>at risk</small>"}</span></button>`).join("") || `<div class="hempty"><b>No bets recorded</b><div style="margin-top:8px"><button class="btn ghost sm" ${act("log.open", {environment: S.status?.environment || ""})}>Record bet</button></div></div>`}</section>`;
}

/** The page's own shape while its first read is on the way: the profile line, then the four panels in their places. */
const homeSkeleton = () => skel.page(`<div class="home"><div class="hprofile compact">${skel.bar(18, 16)}</div><div class="hgrid"><section class="hact hmonth sk">${skel.bar(30, 15)}${skel.bar(52, 30)}${skel.bar(86)}${skel.bar(70)}</section><section class="hlist hnext sk">${skel.bar(26, 15)}${skel.bar(90)}${skel.bar(82)}${skel.bar(88)}${skel.bar(76)}</section><section class="hlist hboard sk">${skel.bar(34, 15)}${skel.bar(88)}${skel.bar(80)}${skel.bar(90)}${skel.bar(72)}</section><section class="hlist hrecent sk">${skel.bar(28, 15)}${skel.bar(84)}${skel.bar(90)}${skel.bar(78)}${skel.bar(86)}</section></div></div>`);
export function renderHome(root) {
  if (H.data && H.data._scanKey !== (S.status?.scan_id ?? null)) H.data = null;
  if (!H.data && !H.error && !H.loading) { root.innerHTML = homeSkeleton(); loadHome().then(emit); return; }
  if (H.loading && !H.data) { root.innerHTML = homeSkeleton(); return; }
  if (H.error && !H.data) { root.innerHTML = errorBox(H.error, "home.reload"); return; }
  const d = H.data;
  const next = upNext(d);
  root.innerHTML = degradedBanner() + `<div class="home">${slot("home.top", d)}${strip(d)}${header(d)}<div class="hgrid ${next ? "" : "nonext"}">${monthCard(d)}${board()}${next}${recent(d)}</div>${slot("home.foot", d)}</div>`;
  const track = root.querySelector(".htrack");
  if (track) { track.scrollLeft = H.slide * track.clientWidth; track.addEventListener("scroll", () => { const i = Math.round(track.scrollLeft / Math.max(1, track.clientWidth)); if (i !== H.slide) { H.slide = i; root.querySelectorAll(".hdots i").forEach((el, k) => el.classList.toggle("on", k === i)); } }, {passive: true}); }
}
on("home.reload", () => { H.data = null; H.error = null; emit(); });
on("home.bet", async id => { const r = (H.data?.recent || []).find(x => x.id === id); if (!r) return; const m = await import("./journal.js"); m.openBet(r); });
