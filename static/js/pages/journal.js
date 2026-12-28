// ============================================================================
// Journal: what you actually bet, graded honestly. One cohort (environment + range + sport)
// feeds the tiles, the P&L chart, the calendar, the table and the export. Edits are audited.
// ============================================================================
import {localDay, S, SPORTS, SPORT_NAMES, sportName, MARKET_LABEL, ELIG_LABEL, REASON_TEXT, titleCase, esc, act, pct, signed, pts, money, amer, when, stamp, dshort, dlong, unitSize, units, T, api, post, patch, del, latest, isStale, toast, skeleton, skel, optimistic, undoable, errorBox, on, emit, bookName, modal, drawer, closeBtn, closeDialogs, fmtPt, demoBanner, copyBtn, hrefTo, ptsH, PP, C, abbr} from "../core.js";
import {slot} from "../slots.js";
import {pnlChart} from "../charts.js";
import {openLogForm, invalidateRecords} from "../logform.js";
import {popDays} from "../motion.js";

export const J = {period: "all", range: "month", basis: "placed", year: null, month: null, sport: "", env: null, data: null, loading: false, error: null, selDay: null, selPeriod: null};
/** The chart period a date belongs to (the same grouping the P&L chart uses). */
export function periodKey(date, period) { if (period === "daily" || period === "all") return date; if (period === "monthly") return date.slice(0, 7); const dt = new Date(date + "T12:00:00"); const day = (dt.getDay() + 6) % 7; const mon = new Date(dt); mon.setDate(dt.getDate() - day); return localDay(mon); }
const entryDate = r => r.basis_date || r.placed_on || "";
const selectedRows = rows => rows.filter(r => (!J.selDay || entryDate(r) === J.selDay) && (!J.selPeriod || periodKey(entryDate(r), J.period) === J.selPeriod));
const CAL_ICON = '<svg viewBox="0 0 24 24" width="11" height="11" fill="none" stroke="currentColor" stroke-width="2.2" aria-hidden="true"><rect x="3" y="5" width="18" height="16" rx="3"/><path d="M3 10h18M8 3v4M16 3v4"/></svg>';

function periodSeries(daily, period) {
  if (period === "all") { let t = 0; return daily.map(d => { t += d.profit; return {label: d.date, v: +t.toFixed(2)}; }); }
  const key = d => { const dt = new Date(d.date + "T12:00:00"); if (period === "daily") return d.date; if (period === "monthly") return d.date.slice(0, 7); const day = (dt.getDay() + 6) % 7; const mon = new Date(dt); mon.setDate(dt.getDate() - day); return localDay(mon); };
  const g = {}; daily.forEach(d => { const k = periodKey(d.date, period); g[k] = (g[k] || 0) + d.profit; });
  return Object.entries(g).sort().map(([k, v]) => ({label: k, v: +v.toFixed(2)}));
}

/** The cohort's date range on the chosen basis: one definition, sent to the server, used by every panel and the CSV. */
export function cohortQuery() {
  const env = J.env || S.status?.environment || "";
  const iso = localDay;
  let since = "", until = "";
  const now = new Date();
  if (J.range === "week") { const a = new Date(now); a.setDate(now.getDate() - 6); since = iso(a); }
  else if (J.range === "month") { since = `${J.year}-${String(J.month).padStart(2, "0")}-01`; until = iso(new Date(J.year, J.month, 0)); }
  else if (J.range === "year") { since = `${J.year}-01-01`; until = `${J.year}-12-31`; }
  const q = new URLSearchParams({year: J.year, month: J.month, basis: J.basis});
  if (J.sport) q.set("sport", J.sport); if (env) q.set("environment", env); if (since) q.set("since", since); if (until) q.set("until", until);
  return q.toString();
}
export async function loadJournal() {
  if (!J.year) { const now = new Date(); J.year = now.getFullYear(); J.month = now.getMonth() + 1; }   // a read made before the page has ever been drawn
  const url = `/api/journal?${cohortQuery()}`;
  J.loading = true; J.error = null;
  try { J.data = await latest("journal", () => api(url)); J.data._scanKey = S.status?.scan_id ?? null; J.data._url = url; S.journal = J.data; }
  catch (e) { if (!isStale(e)) { J.error = e.message; if (J.data?._url !== url) J.data = null; } }
  J.loading = false;
}

/** The page's own shape while its first read is on the way: cohort line, six tiles, chart beside calendar, then the bets. */
const journalSkeleton = () => skel.page(`<div class="skline">${skel.bar(22, 30)}</div><div class="skline">${skel.bar(48, 32)}</div>${skel.tiles(6, "six")}<div class="jgrid"><div class="stack">${skel.card(6, 300)}</div>${skel.card(8, 300)}</div>${skel.rows(6)}`);
export function renderJournal(root) {
  const now = new Date(); if (!J.year) { J.year = now.getFullYear(); J.month = now.getMonth() + 1; }
  if (J.data && J.data._scanKey !== (S.status?.scan_id ?? null)) { J.data = null; }     // a new scan (settlement) invalidates the cohort
  if (!J.data && !J.error && !J.loading) { root.innerHTML = journalSkeleton(); loadJournal().then(emit); return; }
  if (J.loading && !J.data) { root.innerHTML = journalSkeleton(); return; }
  if (J.error && !J.data) { root.innerHTML = errorBox(J.error, "jr.reload"); return; }
  const d = J.data; const u = d.settings; const rows = d.entries; const s = d.summary;   // ONE cohort from the server: tiles, chart, calendar, accuracy, table and CSV all use it
  const m = d.month; const goal = m.goal; const prog = goal ? Math.max(0, m.summary.profit) / goal : null;
  const rangeLabel = {week: "Last 7 days", month: new Date(J.year, J.month - 1, 1).toLocaleDateString([], {month: "long", year: "numeric"}), year: String(J.year), all: "All time"}[J.range];
  const env = d.filters?.environment || S.status?.environment;
  const basisLabel = J.basis === "settled" ? "By settlement date" : "By placement date";
  const cohort = `<div class="cohort" role="group" aria-label="Cohort"><label><select data-change="jr.env" aria-label="Environment">${["live", "demo", "replay"].map(x => `<option value="${x}" ${env === x ? "selected" : ""}>${titleCase(x)}</option>`).join("")}</select></label>
    <label><select data-change="jr.sport" aria-label="Sport"><option value="">All sports</option>${SPORTS.map(x => `<option value="${x}" ${J.sport === x ? "selected" : ""}>${SPORT_NAMES[x]}</option>`).join("")}</select></label>
    <div class="seg" role="group" aria-label="Range">${[["week", "Week"], ["month", "Month"], ["year", "Year"], ["all", "All time"]].map(([k, l]) => `<button type="button" aria-pressed="${J.range === k}" ${act("jr.range", k)}>${l}</button>`).join("")}</div>
    ${J.range === "year" ? `<div class="flex"><button class="btn ghost sm" ${act("jr.year", -1)} aria-label="Previous year">‹</button><b>${J.year}</b><button class="btn ghost sm" ${act("jr.year", 1)} aria-label="Next year">›</button></div>` : ""}
    <div class="seg" role="group" aria-label="Date basis"><button type="button" aria-pressed="${J.basis === "placed"}" ${act("jr.basis", "placed")}>Placed</button><button type="button" aria-pressed="${J.basis === "settled"}" ${act("jr.basis", "settled")}>Settled</button></div>
    <span class="grow"></span><a class="btn ghost sm" href="/api/journal/export.csv?${esc(cohortQuery())}" download>Export CSV</a></div>`;
  const plural = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;
  const top = `<div class="tiles six">
    <div class="tile hero"><div class="v ${s.profit > 0 ? "pos" : (s.profit < 0 ? "neg" : "")}">${money(s.profit, 2)}</div><div class="l">Total P&amp;L</div><div class="s">${s.wins}-${s.losses}${s.pushes ? "-" + s.pushes : ""} · ${s.settled} settled</div></div>
    <div class="tile"><div class="v">${s.roi != null ? signed(s.roi) : "Unavailable"}</div><div class="l">${T("roi", "ROI")}</div><div class="s">${money(s.staked)} staked</div></div>
    <div class="tile"><div class="v">${s.win_rate != null ? pct(s.win_rate, 0) : "Unavailable"}</div><div class="l">Win rate</div><div class="s">${s.win_interval ? `95% range ${pct(s.win_interval.lo, 0)} to ${pct(s.win_interval.hi, 0)}` : "Nothing settled"}</div></div>
    <div class="tile"><div class="v ${s.max_drawdown ? "neg" : ""}">${s.max_drawdown ? money(-s.max_drawdown) : "$0"}</div><div class="l">${T("drawdown", "Max drawdown")}</div></div>
    <div class="tile"><div class="v">${money(s.exposure)}</div><div class="l">${T("exposure", "Open exposure")}</div><div class="s" title="${esc(plural(s.pending, "Pending bet"))}">${s.pending} pending</div></div>
    <div class="tile"><div class="v ${s.units > 0 ? "pos" : (s.units < 0 ? "neg" : "")}">${s.units >= 0 ? "+" : ""}${Number(s.units || 0).toLocaleString(undefined, {minimumFractionDigits: 1, maximumFractionDigits: 1})}u</div><div class="l">${T("units", "Units")}</div><div class="s">1u = ${money(u.unit_size)}${s.streak ? ` · ${s.streak > 0 ? "W" : "L"}${Math.abs(s.streak)} streak` : ""}</div></div>
  </div>`;
  const ctx = `<div class="jctx" role="status" aria-label="Active cohort" title="${esc([rangeLabel, basisLabel, titleCase(env || ""), J.sport ? SPORT_NAMES[J.sport] || J.sport : "All sports", `${s.settled} settled`, `${s.pending} pending`].join(" · "))}"><b>${esc(rangeLabel)}</b>${J.selDay ? `<span class="selchip">${esc(dlong(J.selDay))}<button type="button" ${act("jr.clearSel")} aria-label="Clear the selected day">✕</button></span>` : ""}${J.selPeriod ? `<span class="selchip">${esc(periodLabel(J.selPeriod))}<button type="button" ${act("jr.clearSel")} aria-label="Clear the selected period">✕</button></span>` : ""}</div>`;
  const head = demoBanner() + slot("page.note", "journal") + `<div class="flex between" style="margin-bottom:12px"><div class="flex"><button class="btn sm${!J.env || J.env === S.status?.environment ? " hide-m" : ""}" ${act("log.open", {environment: J.env || S.status?.environment || ""})}>Record bet</button><button class="btn ghost sm" ${act("jr.settle")}>Settle from scores</button></div><span class="muted small">${S.status?.last_settlement ? "Last settled " + esc(when(S.status.last_settlement.ran_at)) : "not settled yet"}</span></div>`;
  const quiet = t => `<div class="card soft small" role="status">${t}</div>`;
  // a desk with nothing recorded yet gets one line of orientation, not a row of empty figures
  if (!rows.length && !(S.status?.journal?.n > 0)) { root.innerHTML = head + quiet("Nothing recorded yet. Record a bet you placed yourself. Iridium never places orders."); return; }
  root.innerHTML = head +
    bankrollLine() + cohort + ctx + top + `<div class="jgrid"><div class="stack">${curveCard(d)}${goalCard(m, goal, prog)}</div>${calendarCard(d)}</div>` + accuracyCard(d) + betsTable(d);
  popDays(root, `${J.range}|${J.year}|${J.month}`);
  // a link such as #/journal?open=12 (Research's "Saved · Open") reopens that entry once, with its saved quote
  const want = Number(S.route.params?.open || 0);
  if (want && J.openedFromLink !== want) {
    J.openedFromLink = want;
    const r = rows.find(x => x.id === want);
    if (r) openBet(r); else api(`/api/journal/${want}/context`).then(c => c && c.entry && openBet(c.entry)).catch(e => toast(e.message, true));
  }
}
const periodLabel = k => J.period === "monthly" ? new Date(k + "-01T12:00:00").toLocaleDateString([], {month: "long", year: "numeric"}) : (J.period === "weekly" ? "week of " + dshort(k) : dlong(k));
/** The bankroll, all time and in this environment: what you started with, where settled bets have left it, what is at risk
 *  now, and how your prices have done against the Pinnacle close. The close figure is read once (/api/execution). */
function bankrollLine() {
  const u = S.status?.user || {}, a = S.status?.journal || {}, env = J.env || S.status?.environment || "";
  if (J.clv?.env !== env) { J.clv = {env}; api(`/api/execution?environment=${encodeURIComponent(env)}`).then(x => { J.clv = {env, n: x.wager_clv_n || 0, avg: x.wager_clv_avg_points}; emit(); }).catch(() => { J.clv = {env, failed: true}; emit(); }); }
  const c = J.clv, clv = c.n ? `<b>${ptsH(c.avg)}</b> <span class="muted" title="Across ${c.n} qualified ${c.n === 1 ? "close" : "closes"}">· ${c.n} ${c.n === 1 ? "close" : "closes"}</span>` : (c.failed ? '<span class="muted">Could not be read</span>' : '<span class="muted">Unavailable: no qualified close yet</span>');
  // the bankroll figures come with the status read, for its environment: beside another environment's bets they would be someone else's numbers
  const statusEnv = S.status?.environment || "";
  if (env !== statusEnv) return `<div class="card soft small" role="group" aria-label="Bankroll" style="display:flex;flex-wrap:wrap;gap:6px 22px;margin-bottom:12px"><span class="muted" title="Bankroll figures are kept for your ${esc(titleCase(statusEnv))} record and are not shown beside ${esc(titleCase(env))} bets.">Bankroll shown for ${esc(titleCase(statusEnv))} only</span><span title="Your CLV">CLV ${clv}</span></div>`;
  return `<div class="card soft small" role="group" aria-label="Bankroll" style="display:flex;flex-wrap:wrap;gap:6px 22px;margin-bottom:12px"><span title="${S.status?.balance?.restated ? "Stated bankroll" : "Starting bankroll"}">Bankroll <b>${money(u.bankroll)}</b></span><span title="Current balance">Balance <b>${S.status?.balance?.amount == null ? "Not set" : money(S.status.balance.amount, 2)}</b></span><span>Open risk <b>${money(a.exposure || 0)}</b></span><span>ROI, All time <b>${a.roi != null ? signed(a.roi) : "Unavailable"}</b></span><span title="Your CLV">CLV ${clv}</span></div>`;
}
function curveCard(d) {
  const daily = d.daily;
  const pts = periodSeries(daily, J.period);
  const total = daily.reduce((a, x) => a + x.profit, 0);
  return `<div class="card"><div class="flex between" style="margin-bottom:6px"><h2 style="margin:0">P&amp;L Chart</h2><div class="seg" role="group" aria-label="Grouping">${[["daily", "Daily"], ["weekly", "Weekly"], ["monthly", "Monthly"], ["all", "All time"]].map(([k, l]) => `<button type="button" aria-pressed="${J.period === k}" ${act("jr.period", k)}>${l}</button>`).join("")}</div></div>
    <div class="muted small">${J.period === "all" ? "Cumulative" : "Per " + ({daily: "day", weekly: "week", monthly: "month"})[J.period]} · ${daily.reduce((a, x) => a + x.settled, 0)} settled</div>
    <div class="pnl" title="${money(total, 2)}">${pnlChart(pts, J.period, {action: "jr.period.sel", selected: J.selPeriod})}</div></div>`;
}
function calendarCard(d) {
  const m = d.month; const first = new Date(J.year, J.month - 1, 1); const pad = (first.getDay() + 6) % 7; const days = new Date(J.year, J.month, 0).getDate();
  const today = localDay(new Date());
  const cells = [];
  for (let i = 0; i < pad; i++) cells.push(`<div class="day pad"></div>`);
  for (let dd = 1; dd <= days; dd++) { const key = `${J.year}-${String(J.month).padStart(2, "0")}-${String(dd).padStart(2, "0")}`; const x = m.days[key]; const cls = x ? (x.settled ? (x.profit > 0 ? "w" : (x.profit < 0 ? "l" : "")) : "open") : "quiet";
    const inPeriod = J.selPeriod && periodKey(key, J.period) === J.selPeriod;
    cells.push(`<div class="day ${cls} ${key === today ? "today" : ""} ${J.selDay === key ? "selected" : ""} ${inPeriod ? "hl" : ""}" data-day="${key}" ${x ? `${act("jr.day", key)} tabindex="0" role="button" aria-pressed="${J.selDay === key}" aria-label="${esc(dlong(key))}: ${x.bets} bet${x.bets > 1 ? "s" : ""}${x.settled ? ", " + money(x.profit, 2) : ", pending"}" title="${x.bets} bet${x.bets > 1 ? "s" : ""}"` : `aria-label="${esc(dlong(key))}: no activity"`}><span class="d">${x ? CAL_ICON : ""} ${dd}</span>${x ? `<b>${x.settled ? (x.profit >= 0 ? "+" : "-") + Math.abs(x.profit).toFixed(2) : "open"}</b>` : `<span></span>`}</div>`); }
  return `<div class="card"><div class="flex between" style="margin-bottom:12px"><div class="flex"><button class="btn ghost sm" ${act("jr.month", -1)} aria-label="Previous month">‹</button><h2 style="margin:0">${first.toLocaleDateString([], {month: "long", year: "numeric"})}</h2><button class="btn ghost sm" ${act("jr.month", 1)} aria-label="Next month">›</button></div>${J.range === "month" ? "" : `<span class="small ${m.summary.profit >= 0 ? "pos" : "neg"}"><b>${money(m.summary.profit, 2)}</b> · ${m.summary.wins}-${m.summary.losses}${m.summary.pushes ? "-" + m.summary.pushes : ""}</span>`}</div>
    <div class="cal">${["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map(x => `<div class="dh">${x}</div>`).join("")}${cells.join("")}</div><div class="cal-legend"><span title="Settled"><i class="w"></i>won</span><span title="Settled"><i class="l"></i>lost</span><span><i class="open"></i>pending</span><span><i class="quiet"></i>no activity</span></div></div>`;
}
function goalCard(m, goal, prog) {
  return `<div class="goalcard"><div class="flex between" style="margin-bottom:6px"><span class="muted small">${new Date(J.year, J.month - 1, 1).toLocaleDateString([], {month: "long"})} goal</span><button class="btn link" ${act("settings.open")} aria-label="Change the goal">Edit</button></div>
    <div class="flex" style="gap:14px"><div class="pnlbig" style="font-size:var(--fs-20);margin:0">${money(m.summary.profit, 0)} <span class="muted" style="font-size:var(--fs-13);font-weight:600">of ${money(goal, 0)}</span></div><div class="bar grow ${m.summary.profit < 0 ? "bad" : ""}"><i style="width:${prog != null ? Math.round(100 * Math.min(1, prog)) : 0}%"></i></div><span class="muted small">${prog != null ? Math.round(100 * Math.min(1, prog)) + "%" : ""}</span></div></div>`;
}
function accuracyCard(d) {
  // Display only: every figure here is one the server sent (d.summary, d.breakdown). Nothing is worked out in the page.
  const b = d.breakdown, s = d.summary || {}, all = s.settled || 0;
  const NAME = {"no signal": "Not rated", "n/a": "No tier"};
  const RANGE = "The 95% range. With this few bets, the long-run win rate could be anywhere inside it.";
  const row = r => `<div class="brow"><span class="lbl"><b>${esc(NAME[r.key] || r.key)}</b><small title="${RANGE}">${r.n} bet${r.n === 1 ? "" : "s"}${r.win_interval ? ` · likely ${pct(r.win_interval.lo, 0)} to ${pct(r.win_interval.hi, 0)}` : ""}</small></span><span class="num">${r.win_rate != null ? pct(r.win_rate, 0) : "Unavailable"}</span><div class="bar ${r.win_rate != null && r.win_rate >= 0.55 ? "good" : (r.win_rate != null && r.win_rate < 0.45 ? "bad" : "")}"><i style="width:${r.win_rate != null ? Math.round(100 * r.win_rate) : 0}%"></i></div><span class="num ${r.profit > 0 ? "pos" : (r.profit < 0 ? "neg" : "")}">${money(r.profit)}</span></div>`;
  const HEAD = `<div class="brow bhead"><span>Group</span><span class="num">Win rate</span><span></span><span class="num">Profit</span></div>`;
  const block = (title, rows, none) => `<div><h3 style="margin-top:0">${title}</h3>${rows.length ? HEAD + rows.map(row).join("") : `<div class="sub">${none}</div>`}</div>`;
  if (!all) return `<details class="card sdet" id="jr-acc" ${J.accOpen ? "open" : ""}><summary><h2 style="margin:0" title="Settled bets · rating at placement">Accuracy</h2></summary><div class="breakdown" style="margin-top:14px"><div class="sub">Nothing settled yet</div></div></details>`;
  const order = ["86+", "84-85", "80-83", "70-79", "under 70", "no signal"];
  const cum = (b.by_rating || []).filter(r => r.n > 0).map(r => ({key: r.label, n: r.n, win_rate: r.win_rate, win_interval: r.win_interval, profit: r.profit}));
  const groups = [["By rating band", T("bands", "By rating band"), b.by_psr.slice().sort((x, y) => order.indexOf(x.key) - order.indexOf(y.key))],
    ["By tier", "By tier", b.by_tier.slice().sort((x, y) => String(x.key).localeCompare(String(y.key)))],
    ["By sport", "By sport", b.by_sport.map(r => ({...r, key: r.key ? sportName(r.key) : r.key}))],
    ["By market", "By market", b.by_market.map(r => ({...r, key: MARKET_LABEL[r.key] || r.key}))],
    ["By book", "By book", b.by_book.map(r => ({...r, key: bookName(r.key)}))]];
  const one = g => g[2].length === 1 && g[2][0].n === all;            // a group whose only row is every settled bet repeats the total
  const same = groups.filter(one).map(g => `${g[0][3].toUpperCase() + g[0].slice(4)}: ${esc(NAME[g[2][0].key] || g[2][0].key)}`);
  return `<details class="card sdet" id="jr-acc" ${J.accOpen ? "open" : ""}><summary><h2 style="margin:0" title="Settled bets · rating at placement">Accuracy</h2></summary>
    <div class="breakdown" style="margin-top:14px">${block("All settled bets", [{key: "All bets", n: all, win_rate: s.win_rate, win_interval: s.win_interval, profit: s.profit}])}${block(T("cumulative", "By rating, that score or higher"), cum, "No rated bets settled yet")}${groups.filter(g => !one(g)).map(g => block(g[1], g[2], "Nothing settled yet")).join("")}${same.length ? `<div class="sub bsame">Not split, same as all bets · ${same.join(" · ")}</div>` : ""}</div></details>`;
}
function betsTable(d) {
  const rows = selectedRows(d.entries);
  const sel = J.selDay ? dlong(J.selDay) : (J.selPeriod ? periodLabel(J.selPeriod) : null);
  return `<div class="card flush"><div class="flex between" style="padding:14px 18px 6px"><h2 style="margin:0">Bets · ${rows.length}${d.n > d.entries.length ? ` <span class="muted" style="font-weight:500;font-size:var(--fs-13)">· Newest ${d.entries.length.toLocaleString()} of ${d.n.toLocaleString()} Listed; Totals and the CSV cover all</span>` : ""}${sel ? ` <span class="muted" style="font-weight:500;font-size:var(--fs-13)">· ${esc(sel)}</span> <button class="btn link" ${act("jr.clearSel")}>Show all ${d.entries.length}</button>` : ""}</h2><span class="muted small">${(d.corrections || []).length} audited change${(d.corrections || []).length === 1 ? "" : "s"}</span></div>
    <div class="tblwrap" tabindex="0" role="group" aria-label="Table"><table class="tbl compact bets"><thead><tr><th>${J.basis === "settled" ? "Settled" : "Placed"}</th><th>Game</th><th>Bet</th><th class="num">Odds</th><th class="num">Stake</th><th>Signal</th><th>Result</th><th class="num">Profit</th><th><span class="sr-only">Actions</span></th></tr></thead><tbody>
    ${rows.map(r => `<tr class="jrow ${r.result === "PENDING" ? "pending" : ""}" data-day="${esc(entryDate(r))}" data-period="${esc(periodKey(entryDate(r), J.period))}" ${act("jr.open", r.id)} tabindex="0" aria-label="Open the context of this bet"><td class="muted" style="white-space:nowrap">${esc(r.basis_date || r.placed_on || "")}${r.basis_date && r.basis_date !== r.placed_on ? `<span class="sub">placed ${esc(r.placed_on)}</span>` : ""}</td><td style="white-space:nowrap" title="${esc([r.event_label, SPORT_NAMES[r.sport] || r.sport, r.environment].filter(Boolean).join(" · "))}">${esc(game(r.event_label))}</td><td style="white-space:nowrap"><b title="${esc(MARKET_LABEL[r.market] || r.market)}">${esc(r.market === "prop" ? `${r.prop_player || ""} ${r.side} ${r.point ?? ""} ${r.prop_stat || ""}`.trim() : r.side + fmtPt(r.market, r.point))}</b><span class="sub">${r.entry_kind === "saved_selection" ? "saved selection, no bet " : ""}${labelChip(r, "display:inline;padding:0 7px;border:0;font-size:inherit;vertical-align:baseline")}</span></td><td class="num" style="white-space:nowrap">${r.odds_american != null ? (r.odds_american > 0 ? "+" : "") + r.odds_american : "Unavailable"}<span class="sub">${r.venue ? esc(bookName(r.venue)) : ""}${r.price_source === "user" ? `${r.venue ? " · " : ""}typed by you` : ""}</span></td><td class="num" title="${esc((r.units ? r.units.toFixed(1).replace(/\.0$/, "") + " Units at " + money(r.unit_size_at_placement || 0) : "") + (r.suggested_stake != null ? " · suggested " + money(r.suggested_stake, 2) : ""))}">${money(r.stake, 2)}<span class="sub">${r.units ? r.units.toFixed(1).replace(/\.0$/, "") + "u" : ""}</span></td><td>${r.tier ? `<span class="tier ${esc(r.tier)}" style="width:22px;height:22px;font-size:var(--fs-11)">${esc(r.tier)}</span> ` : ""}${r.psr != null ? `<span class="muted small">${Math.round(r.psr)}</span>` : ""}</td><td>${resultChip(r)}</td><td class="num ${r.profit > 0 ? "pos" : (r.profit < 0 ? "neg" : "")}"><b>${r.profit != null ? money(r.profit, 2) : "Unavailable"}</b></td>
      <td style="white-space:nowrap">${r.result === "PENDING" ? `<button class="btn link" ${act("jr.settleOne", {id: r.id, result: "WIN"})} aria-label="Mark won">W</button><button class="btn link" style="color:${C.bad}" ${act("jr.settleOne", {id: r.id, result: "LOSS"})} aria-label="Mark lost">L</button><button class="btn link" style="color:var(--t3)" ${act("jr.settleOne", {id: r.id, result: "PUSH"})} aria-label="Mark push">P</button>` : `<button class="btn link" style="color:var(--t3)" ${act("jr.settleOne", {id: r.id, result: "PENDING"})}>Reopen</button>`}<button class="btn link" style="color:var(--t3)" ${act("jr.edit", r.id)} aria-label="Edit">✎</button><button class="btn link" style="color:var(--t3)" ${act("jr.del", r.id)} aria-label="Delete">✕</button></td></tr>`).join("") || `<tr><td colspan="9" class="empty"><b>No bets in this cohort</b><div style="margin-top:8px"><button class="btn ghost sm" ${act("log.open", {environment: J.env || S.status?.environment || ""})}>Record bet</button></div></td></tr>`}
    </tbody></table></div></div>`;
}
const reload = async () => { await invalidateRecords(); await loadJournal(); emit(); };
on("jr.reload", reload);
on("jr.range", k => { J.range = k; reload(); });
on("jr.basis", b => { J.basis = b; reload(); });
on("jr.period", k => { J.period = k; emit(); });
on("jr.year", d => { J.year += d; reload(); });
on("jr.month", d => { let y = J.year, mo = J.month + d; if (mo < 1) { mo = 12; y--; } if (mo > 12) { mo = 1; y++; } J.year = y; J.month = mo; reload(); });
on("jr.sport", (a, el) => { J.sport = el.value; reload(); });
on("jr.env", (a, el) => { J.env = el.value; reload(); });
on("jr.settle", async () => { const r = await post(`/api/settle?environment=${J.env || S.status?.environment || ""}`); toast(`Settled ${r.journal_settled} bet${r.journal_settled === 1 ? "" : "s"} from final scores; ${r.graded_results} signals graded.`); await reload(); });
// A result is shown the moment it is marked (the row's result and profit), then the server grades it and the totals follow.
// If the server refuses, the row goes back to what it was.
on("jr.settleOne", async a => {
  const r = (J.data?.entries || []).find(x => x.id === a.id); if (!r) { await post(`/api/journal/${a.id}/settle`, {result: a.result}); return reload(); }
  const was = {result: r.result, profit: r.profit};
  const profit = a.result === "WIN" ? +(r.stake * ((r.odds_decimal || 1) - 1)).toFixed(2) : (a.result === "LOSS" ? -r.stake : (a.result === "PENDING" ? null : 0));
  if (await optimistic(() => { r.result = a.result; r.profit = profit; emit(); }, () => post(`/api/journal/${a.id}/settle`, {result: a.result}), () => { Object.assign(r, was); emit(); }, "That result")) await reload();
});
// Delete has no "are you sure?": the row leaves at once and the message offers Undo for five seconds; the entry is deleted on the
// server (and noted in the audit log) only when that time is up.
on("jr.del", id => {
  const list = J.data?.entries || []; const i = list.findIndex(x => x.id === id); if (i < 0) return;
  const row = list[i];
  undoable("Entry deleted.", {
    apply: () => { list.splice(i, 1); closeDialogs("drawer"); emit(); },
    commit: async () => { await del(`/api/journal/${id}`); await reload(); },
    revert: () => { if (J.data?.entries === list) { list.splice(Math.min(i, list.length), 0, row); emit(); } else reload(); },
  });
});
on("jr.edit", id => {
  const r = (J.data?.entries || []).find(x => x.id === id) || (lastOpened && lastOpened.id === id ? lastOpened : null); if (!r) return;
  modal(`<div class="flex between"><h2 style="margin:0">Edit entry</h2>${closeBtn()}</div><p class="muted small">Logged in the audit trail with the old and new value.</p>
    <form class="form" data-submit="jr.editSubmit"><input type="hidden" name="id" value="${r.id}">
      <label class="f">Odds (American)<input name="odds_american" value="${r.odds_american ?? ""}" required></label>
      <label class="f">Stake $<input name="stake" type="number" step="0.01" value="${r.stake}"></label>
      <label class="f">Sportsbook<input name="venue" value="${esc(r.venue || "")}"></label>
      <label class="f">Date<input name="placed_on" type="date" value="${esc(r.placed_on || "")}"></label>
      <label class="f" style="grid-column:1/-1">Notes<input name="notes" value="${esc(r.notes || "")}"></label>
      <label class="f" style="grid-column:1/-1">Reason for the change<input name="note" placeholder="typo, wrong book, corrected price" required></label>
      <div style="grid-column:1/-1;display:flex;gap:10px;justify-content:flex-end"><button type="button" class="btn ghost" ${act("modal.close")}>Cancel</button><button class="btn">Save change</button></div></form>`, "narrow", "Edit entry");
});
on("jr.editSubmit", async d => {
  const body = {note: d.note, notes: d.notes, venue: d.venue, placed_on: d.placed_on, stake: Number(d.stake)};
  const a = Number(d.odds_american); if (a) body.odds_decimal = a > 0 ? 1 + a / 100 : 1 + 100 / Math.abs(a);
  await patch(`/api/journal/${d.id}`, body); closeDialogs("modal"); toast("Saved; the change is in the audit log."); await reload();
});

on("jr.day", key => { J.selDay = J.selDay === key ? null : key; J.selPeriod = null; emit(); });
on("jr.period.sel", k => { J.selPeriod = J.selPeriod === k ? null : k; J.selDay = null; emit(); });
on("jr.clearSel", () => { J.selDay = null; J.selPeriod = null; emit(); });
document.addEventListener("toggle", e => { if (e.target.id === "jr-acc") J.accOpen = e.target.open; }, true);   // Accuracy stays as the reader left it when the page redraws
// cross-highlighting between the calendar, the chart and the table (pointer or keyboard focus)
function hl(el, on_) { const day = el.dataset.day, per = el.dataset.period; const root = document.getElementById("page"); if (!root) return;
  if (day) root.querySelectorAll(`[data-day="${CSS.escape(day)}"]`).forEach(x => x.classList.toggle("hl", on_));
  if (per) root.querySelectorAll(`[data-period="${CSS.escape(per)}"]`).forEach(x => x.classList.toggle("hl", on_)); }
document.addEventListener("pointerover", e => { if (S.route.page !== "journal") return; const el = e.target.closest && e.target.closest("[data-day],[data-period]"); if (el) hl(el, true); });
document.addEventListener("pointerout", e => { if (S.route.page !== "journal") return; const el = e.target.closest && e.target.closest("[data-day],[data-period]"); if (el) hl(el, false); });
document.addEventListener("focusin", e => { if (S.route.page !== "journal") return; const el = e.target.closest && e.target.closest("[data-day],[data-period]"); if (el) hl(el, true); });
document.addEventListener("focusout", e => { if (S.route.page !== "journal") return; const el = e.target.closest && e.target.closest("[data-day],[data-period]"); if (el) hl(el, false); });
let lastOpened = null;   // the row whose context drawer is open (Home opens rows the Journal has not loaded yet)
on("jr.open", id => { const r = (J.data?.entries || []).find(x => x.id === id); if (r) openBet(r); });
/** Open the context drawer for a journal row (from the Journal table or from Home's recent bets). */
export async function openBet(r) {
  const id = r.id; lastOpened = r;
  drawer(`<div class="head"><div><div class="muted xs" style="font-weight:600;color:var(--acc)">${esc(SPORT_NAMES[r.sport] || r.sport || "")} · ${esc(r.environment || "")}</div><h2 style="font-size:var(--fs-20);margin:4px 0 2px">${esc(r.market === "prop" ? `${r.prop_player || ""} ${r.side} ${r.point ?? ""} ${r.prop_stat || ""}`.trim() : r.side + fmtPt(r.market, r.point))} <span class="muted" style="font-weight:500;font-size:var(--fs-13)">${esc(MARKET_LABEL[r.market] || r.market)}</span></h2><div class="muted small">${esc(r.event_label || "")}${r.commence ? " · " + esc(when(r.commence)) : ""}</div></div>${closeBtn("drawer")}</div><div id="jr-ctx">${skeleton(3)}</div>`, "", "Bet context");
  try { const c = await api(`/api/journal/${id}/context`); const el = document.getElementById("jr-ctx"); if (el) el.innerHTML = contextHtml(c); }
  catch (e) { const el = document.getElementById("jr-ctx"); if (el) el.innerHTML = errorBox(e.message); }
}
/** "Away at Home" as two team codes; any other label is shown whole. The full label is the cell's tooltip. */
const game = l => { const p = String(l || "").split(" at "); return p.length === 2 ? `${abbr(p[0])} @ ${abbr(p[1])}` : (l || "Unavailable"); };
const LABEL_TXT = {fixture: "Fixture", demo: "Demo", replay: "Replay", live: "Live"};
function labelChip(r, gap = "margin-top:4px") { const l = r.data_label || (r.environment === "live" ? "live" : (r.environment === "replay" ? "replay" : "demo")); return `<span class="dlabel ${esc(l)}" style="${gap}">${esc(LABEL_TXT[l] || l)}${r.sample_version ? " · Sample " + esc(r.sample_version) : ""}</span>`; }
function resultLabel(r) { return r.result === "PENDING" ? "Pending" : (r.result === "FAIR_PRICE" ? "Fair price" : String(r.result || "")); }
function resultChip(r) {
  const cls = r.result === "WIN" ? "good" : (r.result === "LOSS" ? "bad" : (r.result === "FAIR_PRICE" ? "warn" : "outline"));
  return `<span class="chip ${cls}">${esc(resultLabel(r))}</span>`;
}
const stampT = iso => iso ? new Date(iso).toLocaleString([], {month: "short", day: "numeric", hour: "numeric", minute: "2-digit"}) : "unknown";
/** The quote exactly as it was saved: book, side, line, price, the book's own time, our capture time and the label. */
function savedQuote(r) {
  const q = r.quote; if (!q && !r.quote_source_ts && !r.data_label) return "";
  const f = q?.freshness || null;
  return `<div class="wide savedq"><b>Saved quote</b>
    <div class="kv" style="margin-top:6px"><b>Book</b><span>${esc(q?.name || bookName(r.venue))}</span><b>Selection</b><span>${esc(r.prop_player || "")} ${esc(r.side)} ${esc(String(r.point ?? ""))} ${esc(r.prop_stat || "")}</span>
      <b>Price</b><span>${q ? esc(q.american > 0 ? "+" + q.american : String(q.american)) + " · decimal " + Number(q.decimal).toFixed(4) : "Unavailable"}</span>
      <b>Book time</b><span>${esc(stampT(r.quote_source_ts || q?.source_ts))}${(r.quote_source_ts || q?.source_ts) ? "" : " (the book gave no time)"}</span>
      <b>Captured</b><span>${esc(stampT(r.quote_captured_ts || q?.captured_ts))}</span>
      <b>Freshness at save</b><span>${f ? `<span class="age ${esc(f.status)}"><i></i>${esc(f.status)}</span>${f.clock_error ? " · clock error: " + esc(f.clock_error) + (f.rechecked_on_read ? " (found when this record was read)" : "") : ""}${f.price_age_min != null && !f.clock_error ?" · " + Math.round(f.price_age_min) + " min old" : ""}${q?.clock ? ` · measured at ${esc(q.clock.basis === "sample as_of" ? "the sample's own time" : "save time")} ${esc(stampT(q.clock.at))}` : ""}` : "unknown"}</span>
      <b>Data label</b><span>${labelChip(r)}${r.quote_id ? ` <span class="muted small">quote ${esc(r.quote_id)}</span>` : ""}</span></div></div>`;
}
function contextHtml(c) {
  const r = c.entry, d = c.decision, cl = c.close || {};
  const onBoard = (S.board?.picks || []).some(p => p.selection_key === r.selection_key);
  const taken = r.odds_decimal ? 1 / r.odds_decimal : null;
  const drift = d && d.decimal && r.odds_decimal ? (r.odds_decimal - d.decimal) / d.decimal : null;
  return `<div class="dsum" aria-label="Bet context">${savedQuote(r)}
    <div><b>Recorded price</b><span class="big">${r.odds_american != null ? (r.odds_american > 0 ? "+" : "") + r.odds_american : amer(r.odds_decimal)}</span><div class="sub">${r.venue ? esc(bookName(r.venue)) + " · " : ""}${r.price_source === "user" ? "typed by you" : (r.price_source === "fixture_quote" ? "fixture book quote" : (r.price_source === "book_quote" ? "book quote" : "from the board"))} · implied ${taken != null ? pct(taken) : "Unavailable"}</div></div>
    <div><b>Stake</b><span class="big">${money(r.stake, 2)}</span><div class="sub">${r.units ? r.units.toFixed(1).replace(/\.0$/, "") + " Units at " + money(r.unit_size_at_placement || 0) : ""}${r.suggested_stake != null ? " · suggested " + money(r.suggested_stake, 2) : ""}</div></div>
    <div><b>Outcome</b><span class="big ${r.profit > 0 ? "pos" : (r.profit < 0 ? "neg" : "")}">${esc(resultLabel(r))}</span><div class="sub">${r.result === "FAIR_PRICE" ? "Kalshi settled at the last pre-game fair price · profit left at 0 until that price is stored · " : ""}${r.profit != null ? money(r.profit, 2) + " profit" : "not settled"}${r.settled_at ? " · settled " + esc(when(r.settled_at)) : ""}${r.settled_by ? " · by " + esc(r.settled_by) : ""}</div></div>
    <div><b>Bet CLV (${PP})</b><span class="big ${cl.status === "qualified" ? (cl.wager_clv_points > 0 ? "pos" : (cl.wager_clv_points < 0 ? "neg" : "")) : "muted"}">${cl.status === "qualified" ? ptsH(cl.wager_clv_points) : "Ungraded"}</span><div class="sub">${cl.status === "qualified" ? `close no-vig ${pct(cl.close_fair)} vs taken ${pct(cl.taken_implied)} · ${cl.beat_close ? "beat the close" : "did not beat the close"} · close ${esc(stamp(cl.close_ts))}<br>Close: the last Pinnacle snapshot before the start, vig removed; a different price from the reference at the scan.` : `${esc(cl.note || "No qualified close for this bet.")}${cl.close_ts ? ` Last snapshot before the start: ${esc(stamp(cl.close_ts))}.` : ""}`}</div></div>
    <div class="wide"><b>Saved decision context</b>${d ? `${esc(ELIG_LABEL[d.eligibility] || d.eligibility)} at ${esc(when(d.created))} · board price ${amer(d.decimal)}${d.venue ? " at " + esc(bookName(d.venue)) : ""} · no-vig ${pct(d.fair_prob)} · net EV ${d.ev != null ? signed(d.ev) : "Unavailable"} · suggested stake ${money(d.stake, 2)}${drift != null ? ` · price drift ${signed(drift, 2)} vs the modelled price` : ""}${d.reason_codes && d.reason_codes !== "[]" ? `<div class="muted small" style="margin-top:4px">${esc(String(d.reason_codes).replace(/[\[\]"]/g, "").split(",").filter(Boolean).map(x => REASON_TEXT[x.trim()] || x.trim()).join(" "))}</div>` : ""}` : `<span class="muted">No saved decision is linked to this entry${r.price_source === "user" ? " (recorded by hand)" : ""}.</span>`}</div>
    ${r.notes ? `<div class="wide"><b>Notes</b>${esc(r.notes)} ${copyBtn(r.notes, "Copy note", "Note copied")}</div>` : ""}
  </div>
  ${(c.corrections || []).length ? `<div class="section"><h3>Audit trail</h3>${c.corrections.map(x => `<div class="small muted">${esc(when(x.at))} · ${esc(x.field)}: ${esc(String(x.old_value ?? ""))} → ${esc(String(x.new_value ?? ""))}${x.note ? " · " + esc(x.note) : ""}</div>`).join("")}</div>` : ""}
  <div class="actions">${onBoard ? `<button class="btn ghost" ${act("jr.lens", r.selection_key)}>Open on board</button>` : ""}${r.event_id ? `<a class="btn ghost" href="${hrefTo("research", ["game", r.event_id])}">Game research</a>` : ""}<button class="btn ghost" ${act("jr.edit", r.id)}>Edit</button></div>`;
}
on("jr.lens", async key => { closeDialogs(); const {go} = await import("../core.js"); go("opportunities", [], {open: key}); });   // Opportunities opens the pick as it draws (its ?open= path): no set wait
