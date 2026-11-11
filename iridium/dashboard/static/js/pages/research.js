// ============================================================================
// Research: every game today -> game page (Overview / Markets / Stats / Lineups / History)
// -> team stats -> player page. One entity header, one filter toolbar, samples that reconcile.
// ============================================================================
import {S, esc, act, attr, pct, signed, pts, PP, titleCase, money, amer, fmtPt, mktLabel, when, clock, dshort, ageText, crest, abbr, shortTeam, teamBlock, SPORT_NAMES, FAM, T, api, post, latest, isStale, toast, skeleton, errorBox, inLeague, evOf, noScan, leagueEmpty, demoBanner, on, emit, go, hrefTo, bookName, myBooks, sigOf, modal, closeBtn, sigType, prefs, setPref, ELIG_LABEL, stateOf, setFocus, ptsH} from "../core.js";
import {oddsChart, barChart, seqStrip, zoneSvg} from "../charts.js";
import {openLogForm} from "../logform.js";

const R = {q: "", tab: "overview", team: null, player: null, stat: null, line: null, window: "L10", side: "over", teamStat: "for", teamWindow: "L25", teamLine: null, sub: "stats",
  mkt: "h2h", mside: null, cache: {}, busy: false, zoneSplit: {}};

const pcCls = p => p == null ? "" : (p >= 0.6 ? "hi" : (p <= 0.4 ? "lo" : "mid"));
/** "Nov 11, 1:39 PM": a price time always carries its date. */
const stamp = iso => iso ? new Date(iso).toLocaleString([], {month: "short", day: "numeric", hour: "numeric", minute: "2-digit"}) : "N/A";
/** One prop quote's age from the BOOK's clock (server freshness): "stale · price 6.0 h old · Nov 11, 1:39 PM".
 *  No book clock reads "unknown", never fresh. */
export function quoteAge(q) {
  const f = q?.freshness;
  if (!f) return `<span class="age unknown"><i></i>unknown · no price time</span>`;
  const t = f.source_ts ? ` · price ${ageText(f.price_age_min)} old · ${stamp(f.source_ts)}` : " · book gave no price time";
  return `<span class="age ${esc(f.status)}" title="${esc("Fetched " + stamp(f.captured_ts))}"><i></i>${esc(f.status)}${esc(t)}</span>`;
}
const median = xs => { const s = xs.slice().sort((a, b) => a - b); const n = s.length; return n ? (n % 2 ? s[(n - 1) / 2] : (s[n / 2 - 1] + s[n / 2]) / 2) : 0; };
const sameTeam = (a, b) => { if (!a || !b) return false; const n = s => String(s).toLowerCase().replace(/[^a-z0-9 ]/g, "").split(" ").filter(Boolean); const A = new Set(n(a)), B = new Set(n(b)); return [...A].every(x => B.has(x)) || [...B].every(x => A.has(x)); };

function priceCell(sv, m, side, sport) {
  if (!sv || !sv.best) return `<div class="cell"><b class="muted">N/A</b><small>no price</small></div>`;
  const b = sv.best; const hot = sv.fair && (sv.fair * b.decimal - 1) > 0;
  const pt = sv.point != null && m !== "h2h" ? (m === "totals" ? "" : (sv.point > 0 ? "+" + sv.point : sv.point) + " ") : "";
  return `<div class="cell ${hot ? "hot" : ""}"><b>${esc(pt)}${amer(b.decimal)}</b><small>${esc(b.name || b.book)}</small></div>`;
}

// ------------------------------------------------------------------ list
export function renderResearch(root) {
  // every cached game, team and player payload belongs to ONE scan; a new scan empties the cache so a fresh header can
  // never sit above an older body
  const scanKey = S.status?.scan_id ?? null;
  if (R.cacheScan !== scanKey) { R.cache = {}; R.cacheScan = scanKey; }
  const parts = S.route.parts;
  if (parts[0] === "game" && parts[1]) return renderGame(root, parts[1]);
  if (!S.events) { root.innerHTML = noScan(); return; }
  const q = R.q.trim().toLowerCase();
  let evs = S.events.filter(e => inLeague(e.event.sport));
  if (q) evs = evs.filter(e => [e.event.home, e.event.away, e.windows?.home?.starter, e.windows?.away?.starter].some(x => x && String(x).toLowerCase().includes(q)));
  evs.sort((a, b) => new Date(a.event.commence) - new Date(b.event.commence));
  const search = `<div class="toolbar"><input type="search" placeholder="Search team or starter" value="${esc(R.q)}" aria-label="Search" data-change="rs.q" style="min-width:240px"><span class="muted small">${evs.length} game${evs.length === 1 ? "" : "s"}</span></div>`;
  const cards = evs.map(e => {
    const m = e.markets || {}; const W = e.windows || {}; const sp = e.event.sport;
    const tot = m.totals?.main_point;
    return `<a class="game lit" href="${hrefTo("research", ["game", e.event.id])}" aria-label="${esc(e.event.away + " at " + e.event.home)}">
      <div class="gh"><span class="lg">${esc(SPORT_NAMES[sp])}</span><span>${esc(when(e.event.commence))}${e.freshness?.pinnacle_status && e.freshness.pinnacle_status !== "fresh" ? ` · <span class="${esc(e.freshness.pinnacle_status)}">${esc(e.freshness.pinnacle_status)} quote</span>` : ""}</span></div>
      <div class="lines"><span></span><span class="h">${esc(mktLabel(sp, "h2h"))}</span><span class="h">${esc(mktLabel(sp, "spreads"))}</span><span class="h tot">${esc(mktLabel(sp, "totals"))}${tot != null ? " " + tot : ""}</span>
        ${[["away", e.event.away], ["home", e.event.home]].map(([k, team]) => `${teamBlock(sp, team, W[k]?.record)}${priceCell(m.h2h?.sides?.[team], "h2h", team, sp)}${priceCell(m.spreads?.sides?.[team], "spreads", team, sp)}<div class="tot">${priceCell(m.totals?.sides?.[k === "away" ? "Over" : "Under"], "totals", k === "away" ? "Over" : "Under", sp)}</div>`).join("")}
      </div>${m.h2h?.sides?.Draw ? `<div class="muted small" style="margin-top:6px">Draw ${amer(m.h2h.sides.Draw.best?.decimal)} ${esc(m.h2h.sides.Draw.best?.name || "")}</div>` : ""}</a>`;
  }).join("");
  root.innerHTML = demoBanner() + search + (cards ? `<div class="grid">${cards}</div>` : (q ? `<div class="card empty">Nothing matches "${esc(R.q)}".</div>` : leagueEmpty()));
}
on("rs.q", (a, el) => { R.q = el.value; emit(); });

// ------------------------------------------------------------------ game page
async function fullEvent(id) {
  if (R.cache["ev:" + id]) return R.cache["ev:" + id];
  const e = await api("/api/event/" + encodeURIComponent(id));
  e._scanKey = S.status?.scan_id ?? null;
  R.cache["ev:" + id] = e; return e;
}
function renderGame(root, id) {
  const p = S.route.params;
  R.tab = p.tab || "overview"; R.team = p.team || null; R.player = p.player || null; R.stat = p.stat || null; R.line = p.line != null && p.line !== "" ? Number(p.line) : null; R.window = p.window || "L10"; R.side = p.side || "over"; R.sub = p.sub || "stats";
  const brief = evOf(id);
  if (brief && S.focus?.eventId !== id) { const p = (S.board?.picks || []).filter(x => x.event.id === id).sort((a, b) => b.ev - a.ev)[0]; if (p) setFocus({key: p.selection_key, eventId: id, market: p.market, side: p.side, label: `${p.side}${fmtPt(p.market, p.point)}`, sub: `${abbr(brief.event.away)} @ ${abbr(brief.event.home)}`, sport: brief.event.sport}); }   // the game's best board selection comes into focus
  const head = brief ? gameHeader(brief) : "";
  root.innerHTML = head + `<div id="game-body">${skeleton(4)}</div>`;
  latest("game", () => fullEvent(id)).then(e => { const body = document.getElementById("game-body"); if (!body) return; renderGameBody(body, e); }).catch(err => { if (isStale(err)) return; const body = document.getElementById("game-body"); if (body) body.innerHTML = errorBox(err.message, "rs.retry"); });
}
on("rs.retry", () => { R.cache = {}; emit(); });
/** The board's selections for this game: the bridge back to the decision (the same row, the same panel). */
function onBoard(e) {
  const evPct = x => x == null ? "N/A" : ((x >= 0 ? "+" : "") + (100 * x).toFixed(Math.abs(x) < 0.01 ? 2 : 1) + "%");
  const ps = (S.board?.picks || []).filter(p => p.event.id === e.event.id).sort((a, b) => b.ev - a.ev);
  if (!ps.length) return "";
  return `<div class="onboard" role="group" aria-label="On the board"><span class="k">On The Board</span>${ps.map(p => `<a class="ob ${S.focus?.key === p.selection_key ? "sel" : ""}" href="${hrefTo("opportunities", [], {open: p.selection_key})}"><b>${esc(p.side)}${esc(fmtPt(p.market, p.point))}</b><span class="muted">${esc(mktLabel(e.event.sport, p.market))}</span><span class="${p.best_venue ? (p.ev > 0 ? "pos" : "neg") : "muted"}">${p.best_venue ? evPct(p.ev) : "no price"}</span><span class="elig ${esc(stateOf(p))}">${esc(ELIG_LABEL[stateOf(p)] || stateOf(p))}</span></a>`).join("")}</div>`;
}
function gameHeader(e) {
  const sp = e.event.sport; const W = e.windows || {}; const f = e.freshness || {};
  const tabs = [["overview", "Overview"], ["markets", "Markets"], ["stats", "Stats"], ["lineups", "Lineups"], ["history", "History"]];
  return `<div class="flex between" style="margin-bottom:12px"><a class="btn ghost sm" href="${hrefTo("research")}">← All Games</a><span class="muted small">${esc(SPORT_NAMES[sp])} · ${esc(when(e.event.commence))}${f.pinnacle_age_min != null ? ` · Pinnacle quote ${esc(ageText(f.pinnacle_age_min))} old (<span class="${esc(f.pinnacle_status)}">${esc(f.pinnacle_status)}</span>)` : ""} · ${e.snapshot_count} observations</span></div>
    <div class="card" style="padding:16px 20px"><div class="vs">${teamBlock(sp, e.event.away, W.away?.record, "lg")}<span class="muted" style="font-weight:700">@</span>${teamBlock(sp, e.event.home, W.home?.record, "lg", "rev")}</div>
      ${W.home?.starter || W.away?.starter ? `<div class="muted small" style="margin-top:10px">Starters: ${esc(W.away?.starter || "N/A")} vs ${esc(W.home?.starter || "N/A")}</div>` : ""}${onBoard(e)}</div>
    <div class="subtabs" role="tablist">${tabs.map(([k, l]) => `<button role="tab" aria-selected="${R.tab === k}" ${act("rs.tab", k)}>${l}</button>`).join("")}</div>`;
}
on("rs.tab", k => { const id = S.route.parts[1]; go("research", ["game", id], {tab: k, team: k === "stats" ? R.team : null}); });

function renderGameBody(body, e) {
  const sp = e.event.sport;
  const stamp = e._scanKey != null && e._scanKey !== (S.status?.scan_id ?? null) ? `<div class="warnbox">From an earlier scan. <button class="btn link" style="padding:0" ${act("scan.run")}>Scan Now</button></div>` : "";
  if (R.tab === "overview") body.innerHTML = stamp + overview(e);
  else if (R.tab === "markets") body.innerHTML = marketsTab(e);
  else if (R.tab === "stats") { body.innerHTML = statsTab(e); }
  else if (R.tab === "lineups") { body.innerHTML = lineupsTab(e); fillLineups(e); }
  else body.innerHTML = historyTab(e);
}

function overview(e) {
  const sp = e.event.sport; const model = e.model; const mi = e.matchup_info || {}; const cov = e.coverage || {};
  const sideRows = Object.entries(e.markets).flatMap(([m, mv]) => Object.entries(mv.sides).map(([name, s]) => { const mp = model ? modelProb(model, m, name, e.event) : null; return `<tr><td><b>${esc(name)}${esc(fmtPt(m, s.point))}</b><span class="sub">${esc(mktLabel(sp, m))}</span></td><td class="num">${pct(s.fair)}<span class="sub">${esc(titleCase(s.fair_source || ""))}</span></td><td class="num">${mp != null ? pct(mp) : "N/A"}</td><td class="num ${mp != null && s.fair != null ? (mp - s.fair > 0.02 ? "pos" : (mp - s.fair < -0.02 ? "neg" : "")) : ""}">${mp != null && s.fair != null ? ptsH(mp - s.fair) : "N/A"}</td><td>${s.best ? `${amer(s.best.decimal)} <span class="muted small">${esc(s.best.name)}</span>` : "N/A"}</td></tr>`; })).join("");
  const sigs = (e.signals || []).filter(s => s.side !== "*").sort((a, b) => b.score - a.score).slice(0, 6);
  return `<div class="grid two">
    <div class="card"><h2>No-Vig vs Model</h2><div class="tblwrap"><table class="tbl compact"><thead><tr><th>Selection</th><th class="num">${T("fair", "No-Vig Probability")}</th><th class="num">Model</th><th class="num">Gap (${PP})</th><th>Best Price</th></tr></thead><tbody>${sideRows}</tbody></table></div>
      <div class="muted small" style="margin-top:8px">${model ? `Model: ${esc(model.status)}, inputs ${pct(model.confidence, 0)} complete${model.missing_inputs?.length ? ` <span class="warn">(missing ${esc(model.missing_inputs.join(", "))})</span>` : ""}` : "No model estimate"}${cov.player_logs && (!cov.player_logs.home || !cov.player_logs.away) ? ' · <span class="warn">player logs missing for one team</span>' : ""}</div></div>
    <div class="card"><h2>Key Differences</h2>
      <div class="kv">${mi.h2h ? `<b>Head-To-Head</b><span>${esc(mi.h2h.summary)}</span>` : ""}${mi.starter_home ? `<b>Home Starter</b><span>${esc(mi.starter_home.summary)}</span>` : ""}${mi.starter_away ? `<b>Away Starter</b><span>${esc(mi.starter_away.summary)}</span>` : ""}
      <b>Data Coverage</b><span>${esc(cov.profiles?.home || "N/A")} / ${esc(cov.profiles?.away || "N/A")} · player logs ${cov.player_logs?.away ?? 0} + ${cov.player_logs?.home ?? 0}</span>${[...new Set(cov.notes || [])].slice(0, 2).map(n => `<b>Note</b><span>${esc(n)}</span>`).join("")}</div>
      <h3>Top Signals</h3>${sigs.map(s => `<div class="flex" style="gap:8px;padding:6px 0;border-bottom:1px solid var(--line)"><span class="score sm ${s.family === "pinnacle" ? s.tier : ""}">${s.score.toFixed(0)}</span><div class="grow"><b>${esc(s.side)}${esc(fmtPt(s.market, s.point))}</b> <span class="muted small">${esc(FAM[s.family] || s.family)} · ${esc(sigType(s.type))}</span><div class="muted small">${esc((s.explanation || [])[0] || "")}</div></div></div>`).join("") || '<div class="muted small">No signals on this game.</div>'}</div>
  </div>`;
}
function modelProb(model, m, side, ev) {
  if (m === "h2h") return side === ev.home ? model.home_prob : (side === ev.away ? model.away_prob : (side === "Draw" ? model.draw_prob : null));
  if (m === "spreads") return side === ev.home ? model.home_cover_prob : (side === ev.away ? model.away_cover_prob : null);
  if (m === "totals") return side.toLowerCase() === "over" ? model.over_prob : model.under_prob;
  return null;
}

function marketsTab(e) {
  const sp = e.event.sport;
  const mk = e.markets[R.mkt] ? R.mkt : Object.keys(e.markets)[0];
  const sides = Object.keys(e.markets[mk]?.sides || {});
  const side = sides.includes(R.mside) ? R.mside : sides[0];
  const tables = Object.entries(e.markets).map(([m, mv]) => `<h3>${esc(mktLabel(sp, m))} ${mv.main_point != null ? "· line " + esc(String(mv.main_point)) : ""} ${mv.pinnacle_hold != null ? "· Pinnacle hold " + pct(mv.pinnacle_hold, 2) : ""}</h3>
    <div class="tblwrap"><table class="tbl compact stack-m"><thead><tr><th>Selection</th><th>Best Price</th><th class="num">EV (Before Fees)</th><th class="num">${T("fair", "No-Vig Probability")}</th><th class="num">Pinnacle</th><th class="num">Soft Avg</th><th class="num">Books</th></tr></thead><tbody>
    ${Object.entries(mv.sides).map(([name, s]) => { const ev = s.fair && s.best ? s.fair * s.best.decimal - 1 : null; return `<tr><td data-label=""><b>${esc(name)}${s.point != null ? " " + esc(fmtPt(m, s.point).trim()) : ""}</b><span class="sub">${esc(mktLabel(sp, m))} · full game</span></td><td data-label="Best price">${s.best ? `<b>${amer(s.best.decimal)}</b> <span class="muted small">${esc(s.best.name)}</span><span class="sub"><span class="age ${esc(s.best.status)}"><i></i>${esc(s.best.status)}${s.best.age_min != null ? " · " + esc(ageText(s.best.age_min)) : ""}</span></span>` : "N/A"}</td><td class="num ${ev != null ? (ev > 0 ? "pos" : "neg") : ""}" data-label="EV (Before Fees)">${ev != null ? signed(ev) : "N/A"}</td><td class="num" data-label="No-Vig Probability"><b>${pct(s.fair)}</b> <span class="sub">${esc(titleCase(s.fair_source || ""))}</span></td><td class="num" data-label="Pinnacle">${s.pinnacle ? amer(s.pinnacle.decimal) + `<span class="sub ${esc(s.pinnacle.status)}">${esc(ageText(s.pinnacle.age_min))}</span>` : "N/A"}</td><td class="num" data-label="Soft average">${pct(s.consensus_soft)}</td><td class="num" data-label="Books"><button class="btn link" ${act("rs.books", {m, name})}>${(s.quotes || []).length}</button></td></tr>
      <tr id="books-${esc(m)}-${esc(name)}" hidden><td colspan="7" data-label=""><div class="books">${(s.quotes || []).map((q, k) => `<div class="book ${k === 0 ? "best" : ""}"><span class="nm">${esc(q.name)}<span class="cls">${esc(q.class.replace("_", " "))}</span>${myBooks().includes(q.book) ? '<span class="cls">yours</span>' : ""}${q.verification && q.verification !== "feed" ? `<span class="cls">${esc(q.verification.replace("_", " "))}</span>` : ""}</span><span class="odds">${q.point != null && m !== "h2h" ? esc(fmtPt(m, q.point)) + " " : ""}${amer(q.decimal)}</span><span class="muted small num">${s.fair ? signed(s.fair * q.decimal - 1) + " EV" : ""} · <span class="${esc(q.status)}">${esc(q.status)}</span> ${q.source_ts ? clock(q.source_ts) : ""}</span></div>`).join("")}</div></td></tr>`; }).join("")}</tbody></table></div>`).join("");
  return `<div class="card"><div class="flex between" style="margin-bottom:8px"><h2 style="margin:0">Price History</h2><div class="flex"><div class="seg">${Object.keys(e.markets).map(m => `<button type="button" aria-pressed="${m === mk}" ${act("rs.mkt", m)}>${esc(mktLabel(sp, m))}</button>`).join("")}</div><div class="seg">${sides.map(s => `<button type="button" aria-pressed="${s === side}" ${act("rs.mside", s)}>${esc(shortTeam(s))}</button>`).join("")}</div></div></div>
    ${oddsChart(e, mk, side, {W: 900, H: 240})}<div style="margin-top:8px"><button class="btn ghost sm" ${act("mk.enhance", `${e.event.id}|${mk}|${side}`)}>Enhance Chart</button> <button class="btn good sm" ${act("log.pick", {id: e.event.id, market: mk, side})}>Record Bet</button></div></div>
    <div class="card">${tables}</div>`;
}
on("rs.mkt", m => { R.mkt = m; R.mside = null; emit(); });
on("rs.mside", s => { R.mside = s; emit(); });
on("rs.books", a => { const el = document.getElementById(`books-${a.m}-${a.name}`); if (el) el.hidden = !el.hidden; });

function lineupsTab(e) {
  const sp = e.event.sport; const W = e.windows || {};
  return `<div class="grid two">${[["away", e.event.away], ["home", e.event.home]].map(([k, team]) => `<div class="card"><div class="flex between"><h2 style="margin:0">${esc(team)}</h2><span class="muted small">${W[k]?.players ?? 0} players with logs</span></div>
      <div class="muted small" style="margin:6px 0 12px">${W[k]?.starter ? `Starter: <b>${esc(W[k].starter)}</b>` : "No Starter Listed"} · From Game Logs · Not A Confirmed Lineup</div>
      <div id="lineup-${k}">${skeleton(3)}</div></div>`).join("")}</div>
    <div class="card"><div class="flex between"><h2 style="margin:0">Player Props</h2>${propsButton(e)}</div><div class="muted small" style="margin-top:6px">${propsStatus(e)}</div></div>`;
}
/** "34 Lines · Fetched Nov 11, 9:30 PM · Oldest Price Nov 11, 3:30 PM · live", or the not-loaded state; real values only.
 *  The fetch time is ours; the price times are the books'. Neither is presented as the other. */
export function propsStatus(e) {
  const p = e.props || {};
  if (!p.rows) return "Props Not Loaded";
  const prices = p.source_oldest ? ` · Oldest Price ${esc(stamp(p.source_oldest))}` : " · No Book Price Times";
  const missing = p.source_oldest && p.quotes_without_source ? ` · ${p.quotes_without_source} Without Price Time` : "";
  return `${p.rows} Line${p.rows === 1 ? "" : "s"}${p.fetched ? ` · Fetched ${esc(stamp(p.fetched))}` : ""}${prices}${missing}${p.source ? ` · ${esc(p.source)}` : ""}`;
}
function propsButton(e) {
  const live = (S.status?.last_mode || S.status?.mode) === "live";
  return e.props?.rows ? `<button class="btn ghost sm" ${act("rs.props", e.event.id)}>Refresh Props</button>` : `<button class="btn ghost sm" ${act("rs.props", e.event.id)}>Load Player Props${live ? " (uses API credits)" : ""}</button>`;
}
on("rs.props", async id => { if (R.busy) return; R.busy = true; toast("Loading player props…"); try { const r = await post(`/api/props/${encodeURIComponent(id)}`); toast(`Props loaded: ${r.rows} lines across ${r.market_keys.length} markets${r.credits_remaining != null ? " · " + r.credits_remaining + " credits left" : ""}`); R.cache = {}; const e = evOf(id); if (e) e.props = {rows: r.rows, source: r.source, fetched: r.fetched, source_oldest: r.source_oldest, source_newest: r.source_newest, quotes_without_source: r.quotes_without_source}; } catch (err) { toast("Props: " + err.message, true); } R.busy = false; emit(); });

async function fillLineups(e) {
  for (const [k, team] of [["away", e.event.away], ["home", e.event.home]]) {
    const el = document.getElementById("lineup-" + k); if (!el) continue;
    try { const r = await latest("lineup:" + k, () => teamReport(e.event.sport, team, e.event.id)); if (!document.getElementById("lineup-" + k)) return; el.innerHTML = playersList(r, e) || '<div class="muted small">No player game logs for this team in this data source.</div>'; }
    catch (err) { if (!isStale(err)) el.innerHTML = errorBox(err.message); }
  }
}
function playersList(r, e) {
  if (!r.players?.length) return "";
  return `<div class="plist">${r.players.map(p => `<button class="pl" ${act("rs.player", {team: r.team, player: p.name})}><b>${esc(p.name)}</b><small>${esc(p.position || "")} · ${esc(p.role)} · ${p.games} games</small><div class="avg">${Object.entries(p.l10).slice(0, 4).map(([k, v]) => `<span>${esc(k)} <b>${v}</b></span>`).join("")}</div></button>`).join("")}</div>`;
}
on("rs.player", a => { const id = S.route.parts[1]; go("research", ["game", id], {tab: "stats", team: a.team, player: a.player}); });

function historyTab(e) {
  const mi = e.matchup_info || {}; const W = e.windows || {};
  const h = mi.h2h;
  return `<div class="card"><h2>${T("h2h", "Head-To-Head")}</h2>${h ? `<div class="small dim">${esc(h.summary)}</div>${h.note ? `<div class="warn small" style="margin:6px 0">${esc(h.note)}</div>` : ""}<div class="tblwrap" style="margin-top:10px"><table class="tbl compact"><thead><tr><th>Date</th><th>Game</th><th class="num">Score</th><th class="num">Weight</th></tr></thead><tbody>${(h.games || []).slice().reverse().map(g => `<tr><td>${esc(g.when)}</td><td>${esc(g.away)} @ ${esc(g.home)}</td><td class="num">${esc(g.score)}</td><td class="num">${g.weight}</td></tr>`).join("") || '<tr><td colspan="4" class="empty">No head-to-head games on record.</td></tr>'}</tbody></table></div><div class="muted small" style="margin-top:8px">Effective Sample ${h.effective_n != null ? h.effective_n.toFixed(1) : "N/A"} Of ${h.n ?? "N/A"} · Freshness ${esc(titleCase(String(h.label || h.freshness || "N/A")))}</div>` : '<div class="muted small">No head-to-head history.</div>'}</div>
    <div class="grid two">${[["away", e.event.away], ["home", e.event.home]].map(([k, team]) => { const w = W[k] || {}; return `<div class="card"><h2>${esc(team)} · Last 10</h2><div class="kv"><b>Record</b><span>${esc(w.l10 || "N/A")}${w.l10_ats ? " · ATS " + esc(w.l10_ats) : ""}${w.l10_ou ? " · O/U " + esc(w.l10_ou) : ""}</span><b>Straight up</b><span>${seqStrip(w.seq_ml, "W")}</span>${w.seq_ats?.length ? `<b>Against spread</b><span>${seqStrip(w.seq_ats, "W")}</span>` : ""}${w.seq_ou?.length ? `<b>Over/under</b><span>${seqStrip(w.seq_ou, "O")}</span>` : ""}<b>Season</b><span>${esc(w.record || "N/A")} · ${w.games_logged} games logged</span></div></div>`; }).join("")}</div>`;
}

// ------------------------------------------------------------------ stats tab
async function teamReport(sport, team, eventId, window) {
  const key = `team:${sport}:${team}:${eventId}:${window || ""}`;
  if (R.cache[key]) return R.cache[key];
  const r = await api(`/api/team/${sport}/${encodeURIComponent(team)}?event=${encodeURIComponent(eventId)}${window ? "&window=" + window : ""}`);
  R.cache[key] = r;
  try { const pl = prefs().players || {}; (r.players || []).forEach(x => { pl[x.name] = {team, sport, eventId, role: x.role}; }); const names = Object.keys(pl); if (names.length > 400) names.slice(0, names.length - 400).forEach(n => delete pl[n]); setPref("players", pl); } catch (e) {}   // the command menu finds players once their team was opened
  return r;
}
function statsTab(e) {
  const sp = e.event.sport;
  const team = R.team || e.event.away;
  const sel = `<div class="flex" style="margin-bottom:12px"><div class="seg" role="group" aria-label="Team">${[e.event.away, e.event.home].map(t => `<button type="button" aria-pressed="${t === team}" ${act("rs.team", t)}>${esc(t)}</button>`).join("")}</div>${R.player ? `<button class="btn ghost sm" ${act("rs.team", team)}>← ${esc(shortTeam(team))} Team Stats</button>` : ""}</div>`;
  setTimeout(() => fillStats(e, team), 0);
  return sel + `<div id="stats-body">${skeleton(4)}</div>`;
}
on("rs.team", t => { const id = S.route.parts[1]; go("research", ["game", id], {tab: "stats", team: t}); });
async function fillStats(e, team) {
  const body = document.getElementById("stats-body"); if (!body) return;
  try {
    const r = await latest("stats", () => teamReport(e.event.sport, team, e.event.id));
    if (!document.getElementById("stats-body")) return;
    if (R.player) { body.innerHTML = skeleton(4); await fillPlayer(e, r); return; }
    body.innerHTML = teamPage(r, e);
  } catch (err) { if (!isStale(err)) body.innerHTML = errorBox(err.message, "rs.retry"); }
}
function teamPage(r, e) {
  const recs = r.windows.records; const bars = r.windows.bars;
  const stat = R.teamStat; const keyMap = {for: "for", against: "against", margin: "margin", total: "total"};
  let defLine = null;
  if (stat === "total") defLine = e.markets?.totals?.main_point ?? null;
  if (stat === "margin") { const spv = e.markets?.spreads?.sides?.[r.team]?.point; defLine = spv != null ? -spv : null; }
  const line = R.teamLine != null ? R.teamLine : (defLine != null ? defLine : (bars.length ? Math.floor(median(bars.map(b => b[keyMap[stat]]))) + 0.5 : 0.5));
  const tb = bars.map(b => ({date: b.date, opponent: b.opponent, home: b.home, value: b[keyMap[stat]], hit: b[keyMap[stat]] > line ? true : (b[keyMap[stat]] < line ? false : null), push: b[keyMap[stat]] === line, meta: {result: (b.won ? "W" : "L") + " " + b.for + "-" + b.against}}));
  const hits = tb.filter(b => b.hit === true).length, dec = tb.filter(b => b.hit !== null).length;
  const recCard = `<div class="card"><div class="flex between"><h2 style="margin:0">Records</h2><span class="muted small">Straight Up · ${T("ats", "ATS")} · ${T("ou", "O/U")}${r.windows.has_spreads ? "" : " · no closing spreads in this source"}</span></div>
    <div class="muted small" style="margin-top:6px">${r.windows.n || 0} games logged · source ${esc(r.source || "N/A")} · data as of ${r.asof ? esc(when(r.asof)) : "unknown"}${r.season ? " · " + esc(r.season) : ""}${r.windows.n != null && r.windows.n < 10 ? ' · <span class="warn">small sample</span>' : ""}</div>
    <div class="recs" style="margin-top:12px">${recs.map(w => `<div class="rec"><div class="k">${esc(w.label)}${w.freshness ? ` · ${esc(w.freshness.toLowerCase())}` : ""}</div><div class="w">${w.n ? `${w.w}-${w.l}${w.t ? "-" + w.t : ""}` : "N/A"}</div><div class="s">${w.n ? `${r.windows.has_spreads ? "ATS " + w.ats_w + "-" + w.ats_l + " · " : ""}${r.windows.has_totals ? "O/U " + w.ou_o + "-" + w.ou_u : ""}` : "no games"}</div></div>`).join("")}</div></div>`;
  const chart = `<div class="card"><div class="flex between" style="margin-bottom:12px"><div><h2 style="margin:0">Game By Game</h2><div class="muted small">Showing ${r.windows.bars_shown} of ${r.windows.bars_total} · ${hits}/${dec} over ${line}</div></div>
      <div class="flex"><div class="seg">${[["for", "Scored"], ["against", "Allowed"], ["margin", "Margin"], ["total", "Total"]].map(([k, l]) => `<button type="button" aria-pressed="${stat === k}" ${act("rs.tstat", k)}>${l}</button>`).join("")}</div>${lineCtl(line, "rs.tline")}${defLine != null && defLine !== line ? `<button class="btn ghost sm" ${act("rs.tline", defLine)}>market ${defLine}</button>` : ""}</div></div>
    ${barChart(tb, line, {H: 240})}</div>`;
  const h2h = r.h2h ? `<div class="card"><h2>${T("h2h", "Head-To-Head")}</h2><div class="small">${esc(r.h2h.summary)}</div>${(r.h2h.notes || []).map(n => `<div class="warn small" style="margin-top:4px">${esc(n)}</div>`).join("")}</div>` : "";
  const starter = r.starter && r.starter.starts ? starterCard(r.starter, r) : (r.starter ? `<div class="card"><h2>Starter</h2><div>${esc(r.starter.name)}</div></div>` : "");
  const players = `<div class="card"><div class="flex between" style="margin-bottom:12px"><h2 style="margin:0">Players · ${r.players.length}${r.players.length ? ` <span class="muted" style="font-weight:500">· L10 Averages</span>` : ""}</h2>${propsButton(e)}</div>${playersList(r, e) || `<div class="muted">${esc((r.notes || []).join(" ") || "No player game logs for this team in this data source.")}</div>`}</div>`;
  return recCard + chart + `<div class="grid two">${h2h}${starter}</div>` + players + ((r.notes || []).length ? `<p class="muted small">${r.notes.map(esc).join(" ")}</p>` : "");
}
const lineCtl = (val, actName) => `<div class="linectl" role="group" aria-label="Line"><button type="button" ${act(actName, Math.round((val - 0.5) * 2) / 2)} aria-label="Lower the line">−</button><input value="${val}" aria-label="Line" inputmode="decimal" data-change="${esc(actName)}.input"><button type="button" ${act(actName, Math.round((val + 0.5) * 2) / 2)} aria-label="Raise the line">+</button></div>`;
on("rs.tstat", k => { R.teamStat = k; R.teamLine = null; emit(); });
on("rs.tline", v => { R.teamLine = Number(v); emit(); });
on("rs.tline.input", (a, el) => { const v = parseFloat(el.value); if (!isNaN(v)) { R.teamLine = v; emit(); } });

function starterCard(st, r) {
  const sp = st.splits || {}; const spl = k => sp[k] ? `<div class="rec"><div class="k">${esc(sp[k].label)}</div><div class="w">${sp[k].era != null ? sp[k].era.toFixed(2) : "N/A"}</div><div class="s">ERA · ${sp[k].starts} starts</div></div>` : "";
  const kw = st.k_windows || [];
  const fipKind = r.stats?.sp_fip_kind;
  return `<div class="card"><h2>Starting Pitcher · ${esc(st.name)}</h2>
    <div class="recs" style="margin:10px 0 14px"><div class="rec"><div class="k">Rest Pattern</div><div class="w">${st.typical_rest_days ? "every " + st.typical_rest_days + "d" : "N/A"}</div><div class="s">now on ${st.rest_now} days · next ${st.next_expected ? esc(dshort(st.next_expected)) : "?"}</div></div>
      <div class="rec"><div class="k">ERA Season</div><div class="w">${st.era_season != null ? st.era_season.toFixed(2) : "N/A"}</div><div class="s">${st.starts_this_season} starts</div></div>
      <div class="rec"><div class="k">ERA Last 5</div><div class="w ${st.era_l5 != null && st.era_season != null ? (st.era_l5 < st.era_season - 0.5 ? "pos" : (st.era_l5 > st.era_season + 0.75 ? "neg" : "")) : ""}">${st.era_l5 != null ? st.era_l5.toFixed(2) : "N/A"}</div><div class="s">${st.avg_pitches ? Math.round(st.avg_pitches) + " pitches/start" : "pitch counts N/A"}</div></div>
      <div class="rec"><div class="k">${T("fip", fipKind === 1 ? "FIP" : "K/BB Proxy")}</div><div class="w">${r.stats?.sp_fip != null ? r.stats.sp_fip.toFixed(2) : (r.stats?.sp_kbb_proxy != null ? r.stats.sp_kbb_proxy.toFixed(2) : "N/A")}</div>${fipKind === 1 ? "" : `<div class="s">Not FIP · HR/HBP Missing</div>`}</div>
      ${spl("home")}${spl("away")}${spl("day")}${spl("night")}${spl("rest_4")}${spl("rest_5")}${spl("rest_6+")}</div>
    <div class="flex between" style="margin-bottom:8px"><div><b>Strikeouts Per Start</b> <span class="muted small">vs line ${st.k_line}</span></div><div class="chips">${kw.map(w => `<span class="chipbtn" style="cursor:default"><span>${esc(w.label)}</span><span class="p ${pcCls(w.pct)}">${w.pct != null ? Math.round(100 * w.pct) + "%" : "N/A"}</span><span class="q">${w.hits}/${w.n - w.pushes}</span></span>`).join("")}</div></div>
    ${barChart(st.bars.map(b => ({date: b.date, opponent: b.opponent, home: b.home, value: b.k, hit: b.hit, push: b.hit == null && st.k_line != null, meta: {result: (b.decision || "") + " " + b.ip + " IP, " + b.er + " ER" + (b.day_night ? ", " + (b.day_night === "D" ? "day" : "night") : "") + (b.pitches == null ? ", pitch count N/A" : "")}})), st.k_line, {H: 200})}
    <div class="small" style="margin-top:10px">${(st.notes || []).map(n => `<div>· ${esc(n)}</div>`).join("")}</div>
    <div class="flex" style="margin-top:8px;gap:8px"><button class="btn ghost sm" ${act("rs.player", {team: r.team, player: st.name})}>Open Pitcher Page</button><button class="btn ghost sm" ${act("dock.pin", {type: "pitcher", sport: r.sport, team: r.team, name: st.name, eventId: S.route.parts[1], opponent: r.opponent || null, label: st.name})}>＋ Compare Pitcher</button></div></div>`;
}

// ------------------------------------------------------------------ player page
async function playerReport(r, e) {
  const q = new URLSearchParams(); if (R.stat) q.set("stat", R.stat); if (R.line != null) q.set("line", R.line); q.set("window", R.window); q.set("event", e.event.id);
  const key = `player:${r.team}:${R.player}:${q}`;
  if (R.cache[key]) return R.cache[key];
  const p = await api(`/api/player/${r.sport}/${encodeURIComponent(r.team)}/${encodeURIComponent(R.player)}?${q}`);
  R.cache[key] = p; return p;
}
async function fillPlayer(e, r) {
  const body = document.getElementById("stats-body"); if (!body) return;
  try {
    const p = await latest("player", () => playerReport(r, e));
    if (!document.getElementById("stats-body")) return;
    body.innerHTML = await playerPage(r, p, e);
  } catch (err) { if (!isStale(err)) body.innerHTML = errorBox(err.message, "rs.retry"); }
}
function setPlayerParams(patch) { const id = S.route.parts[1]; go("research", ["game", id], {tab: "stats", team: R.team, player: R.player, stat: R.stat, line: R.line, window: R.window, side: R.side, sub: R.sub, ...patch}); }
on("rs.stat", k => setPlayerParams({stat: k, line: null}));
on("rs.window", k => setPlayerParams({window: k}));
on("rs.line", v => setPlayerParams({line: v}));
on("rs.line.input", (a, el) => { const v = parseFloat(el.value); if (!isNaN(v)) setPlayerParams({line: v}); });
on("rs.side", s => setPlayerParams({side: s}));
on("rs.sub", s => setPlayerParams({sub: s}));
on("rs.export", a => { window.open(a, "_blank"); });

async function playerPage(r, p, e) {
  const wl = p.windows; const active = p.window || R.window;
  const byKey = {}; wl.forEach(w => byKey[w.key] = w); byKey.home = p.splits.home; byKey.away = p.splits.away;
  const w = byKey[active] || byKey.L10;
  const statLabel = p.stats.find(s => s.key === p.stat)?.label || p.stat;
  const hand = p.hand ? (p.role === "pitcher" ? p.hand + "HP" : p.hand + "HB") : "";
  const over = R.side !== "under";
  const succRate = w => w.pct == null ? null : (over ? w.pct : (w.n - w.pushes ? (w.n - w.pushes - w.hits) / (w.n - w.pushes) : null));
  const chips = `<div class="chips" style="margin-bottom:12px" role="group" aria-label="Stat">${p.stats.map(s => `<button class="chipbtn" aria-pressed="${s.key === p.stat}" ${s.available ? act("rs.stat", s.key) : "disabled"}><span>${esc(s.key)}</span><span class="q">${esc(s.label)}</span></button>`).join("")}</div>`;
  const winChips = `<div class="chips" role="group" aria-label="Window">${wl.concat([p.splits.home, p.splits.away]).map(x => { const sr = succRate(x); return `<button class="chipbtn" aria-pressed="${active === x.key}" ${x.n ? act("rs.window", x.key) : "disabled"}><span>${esc(x.label)}${x.freshness ? ` <span class="q">${esc(x.freshness.toLowerCase())}</span>` : ""}</span><span class="p ${pcCls(sr)}">${sr != null ? Math.round(100 * sr) + "%" : (x.n ? "N/A" : "0")}</span><span class="q">${x.n ? `${over ? x.hits : x.n - x.pushes - x.hits}/${x.n - x.pushes}` : "no games"}</span></button>`; }).join("")}</div>`;
  const subtabs = `<div class="subtabs" role="tablist">${[["stats", "Statistics"], ["supporting", "Supporting Stats"], ["insights", "Insights"], ["matchup", "Key Matchup"]].map(([k, l]) => `<button role="tab" aria-selected="${R.sub === k}" ${act("rs.sub", k)}>${l}</button>`).join("")}</div>`;
  let body = "";
  if (R.sub === "stats") {
    const sr = succRate(w); const iv = w.interval;
    const streak = p.streak || 0;
    body = `${winChips}
    <div class="tiles" style="margin:16px 0 8px;grid-template-columns:repeat(auto-fill,minmax(140px,1fr))">
      <div class="tile"><div class="v ${pcCls(sr) === "hi" ? "pos" : (pcCls(sr) === "lo" ? "neg" : "")}">${sr != null ? Math.round(100 * sr) + "%" : "N/A"}</div><div class="l">${T("hitrate", (over ? "Over" : "Under") + " Rate")} · ${esc(w.label)}</div><div class="s">${over ? w.hits : w.n - w.pushes - w.hits} of ${w.n - w.pushes} ${over ? "over" : "under"} ${p.line}${w.pushes ? " · " + w.pushes + " push" : ""}${iv ? `<br>range ${Math.round(100 * (over ? iv.lo : 1 - iv.hi))}% to ${Math.round(100 * (over ? iv.hi : 1 - iv.lo))}%` : ""}</div></div>
      <div class="tile"><div class="v">${w.avg != null ? w.avg.toFixed(1) : "N/A"}</div><div class="l">Average</div><div class="s">${w.date_from ? esc(dshort(w.date_from)) + " to " + esc(dshort(w.date_to)) : ""}</div></div>
      <div class="tile"><div class="v">${w.median != null ? w.median.toFixed(1) : "N/A"}</div><div class="l">${T("median", "Median")}</div></div>
      <div class="tile"><div class="v ${streak > 0 ? "pos" : (streak < 0 ? "neg" : "")}">${streak ? (streak > 0 ? "+" : "") + streak : "N/A"}</div><div class="l">Streak</div><div class="s">${streak > 0 ? "overs in a row" : (streak < 0 ? "unders in a row" : "")}</div></div>
      <div class="tile"><div class="v" style="font-size:20px">${p.splits.home.pct != null ? Math.round(100 * p.splits.home.pct) + "%" : "N/A"} <span class="muted" style="font-size:13px">/</span> ${p.splits.away.pct != null ? Math.round(100 * p.splits.away.pct) + "%" : "N/A"}</div><div class="l">Home / Away Over</div><div class="s">${p.splits.home.hits}/${p.splits.home.n} · ${p.splits.away.hits}/${p.splits.away.n}</div></div>
    </div>
    ${barChart(p.bars, p.line, {H: 250, success: over ? "over" : "under"})}
    <div class="flex between"><div class="legend"><span><i class="dot" style="background:var(--good)"></i>${over ? "over" : "under"} the line (success)</span><span><i class="dot" style="background:var(--bad)"></i>${over ? "under" : "over"}</span><span><i class="dot" style="background:var(--t3)"></i>push</span><span class="muted">Showing ${p.bars_shown} of ${p.bars_total} · ${esc(statLabel)} per game · @ = away</span></div><button class="btn ghost sm" ${act("rs.export", `/api/player/${r.sport}/${encodeURIComponent(r.team)}/${encodeURIComponent(p.player)}/export.csv?stat=${encodeURIComponent(p.stat)}&line=${p.line}&window=${encodeURIComponent(active)}&event=${encodeURIComponent(e.event.id)}`)}>Export CSV</button></div>
    <details style="margin-top:10px"><summary class="small muted" style="cursor:pointer">Sample Table (${p.bars_total} games)</summary><div class="tblwrap"><table class="tbl compact"><thead><tr><th>Date</th><th>Opponent</th><th>Venue</th><th class="num">${esc(p.stat)}</th><th class="num">Line</th><th>Result</th></tr></thead><tbody>${p.bars.slice().reverse().map(b => `<tr><td>${esc(b.date)}</td><td>${esc(b.opponent || "")}</td><td>${b.home === false ? "away" : "home"}</td><td class="num">${b.value}</td><td class="num">${b.line}</td><td>${b.push ? "push" : (b.hit ? "over" : "under")}${b.meta?.result ? ` <span class="muted small">${esc(b.meta.result)}</span>` : ""}</td></tr>`).join("")}</tbody></table></div></details>`;
  } else if (R.sub === "supporting") {
    const rows = p.supporting || [];
    body = `<div class="tblwrap"><table class="tbl compact"><thead><tr><th>Stat</th><th class="num">L5 Avg</th><th class="num">L10 Avg</th><th class="num">Season</th><th class="num">Median</th><th class="num">High</th><th class="num">${T("line_source", "Line")}</th><th>L10 Over</th><th class="num">Best Over</th></tr></thead><tbody>
      ${rows.map(x => `<tr class="clickable" tabindex="0" ${act("rs.stat", x.key)}><td><b>${esc(x.key)}</b> <span class="muted small">${esc(x.label)}</span></td><td class="num">${x.l5 != null ? x.l5.toFixed(1) : "N/A"}</td><td class="num">${x.l10 != null ? x.l10.toFixed(1) : "N/A"}</td><td class="num">${x.season != null ? x.season.toFixed(1) : "N/A"}</td><td class="num">${x.median != null ? x.median.toFixed(1) : "N/A"}</td><td class="num">${x.high != null ? x.high : "N/A"}</td><td class="num">${x.line != null ? x.line : "N/A"} <span class="muted small">${x.line_source === "market" ? "mkt" : "med"}</span></td><td><div class="flex" style="gap:8px;flex-wrap:nowrap"><div class="bar ${x.l10_pct != null && x.l10_pct >= 0.6 ? "good" : (x.l10_pct != null && x.l10_pct <= 0.4 ? "bad" : "")}" style="width:70px"><i style="width:${x.l10_pct != null ? Math.round(100 * x.l10_pct) : 0}%"></i></div><span class="small">${x.l10_pct != null ? Math.round(100 * x.l10_pct) + "%" : "N/A"} <span class="muted">${x.l10_hits}/${x.l10_n}</span></span></div></td><td class="num">${x.best_over ? `<b>${amer(x.best_over.decimal)}</b> <span class="muted small">${esc(x.best_over.name)}</span>` : `<span class="muted small">${x.price_status === "no_market" ? "no market" : "no quote"}</span>`}</td></tr>`).join("") || '<tr><td colspan="9" class="empty">No stats.</td></tr>'}</tbody></table></div>`;
  } else if (R.sub === "insights") {
    const st = r.starter && r.starter.starts && p.role === "pitcher" ? r.starter : null;
    body = `<div class="grid two"><div class="card soft" style="margin:0"><h2>What The Numbers Say</h2>${(p.notes || []).map(n => `<div class="small" style="padding:6px 0;border-bottom:1px solid var(--line)">· ${esc(n)}</div>`).join("")}
        <div class="small" style="padding:6px 0">· This season ${byKey.season ? byKey.season.hits + "/" + (byKey.season.n - byKey.season.pushes) : "N/A"} over · last season ${byKey.last_season && byKey.last_season.n ? byKey.last_season.hits + "/" + (byKey.last_season.n - byKey.last_season.pushes) : "no games"}.</div></div>
      <div class="card soft" style="margin:0">${st ? `<h2>Pitcher Pattern</h2><div class="small" style="line-height:1.8">${(st.notes || []).map(esc).join("<br>")}</div>` : ""}<details${st ? "" : " open"}><summary class="small muted" style="cursor:pointer">How To Read It</summary><div class="small" style="line-height:1.8;margin-top:6px">L5, L10 and L20 overlap, so agreement between them is one piece of evidence. A past hit rate at today's line is not tonight's probability; read the range beside it. If the price already implies more than the rate, the market knows.</div></details></div></div>`;
  } else {
    body = await matchupPanel(r, p, e);
  }
  const price = p.price || {};
  const alts = p.prop?.alts || [];
  const pill = price.status === "quoted" || price.status === "quoted_alt"
    ? `${price.best_over ? `<div class="pricepill ${over ? "" : "dark"}"><span>Over ${p.line} <small>${esc(statLabel)}</small></span><span>${amer(price.best_over.decimal)} <small>${esc(price.best_over.name)}</small></span></div>` : ""}${price.best_under ? `<div class="pricepill ${over ? "dark" : ""}"><span>Under ${p.line}</span><span>${amer(price.best_under.decimal)} <small>${esc(price.best_under.name)}</small></span></div>` : ""}`
    : `<div class="pricepill dark"><span>${price.status === "no_quote_at_line" ? `No book quotes ${p.line}` : "No prop line loaded"}</span>${price.status === "no_quote_at_line" ? `<button class="btn ghost sm" ${act("rs.line", price.market_line)}>Market line ${price.market_line}</button>` : (e.event.id ? propsButton(e) : "")}</div>`;
  const quoted = price.status === "quoted" || price.status === "quoted_alt";
  const ages = quoted ? `<div class="flex small" style="margin-top:8px;gap:14px">${price.best_over ? `<span class="muted">Over ${esc(price.best_over.name)}</span> ${quoteAge(price.best_over)}` : ""}${price.best_under ? `<span class="muted">Under ${esc(price.best_under.name)}</span> ${quoteAge(price.best_under)}` : ""}</div>` : "";
  const pricebar = `<div class="flex" style="margin-top:14px;padding-top:14px;border-top:1px solid var(--line)">${pill}${alts.length ? `<details><summary class="btn ghost sm" style="display:inline-block">Alt Lines · ${alts.length}</summary><div style="margin-top:8px">${alts.map(a => `<div class="altrow"><b>${a.line}</b><span>Over ${a.best_over ? `<b>${amer(a.best_over.decimal)}</b> <span class="muted small">${esc(a.best_over.name)}</span><span class="sub">${quoteAge(a.best_over)}</span>` : "N/A"}</span><span>Under ${a.best_under ? `<b>${amer(a.best_under.decimal)}</b> <span class="muted small">${esc(a.best_under.name)}</span><span class="sub">${quoteAge(a.best_under)}</span>` : "N/A"}</span></div>`).join("")}</div></details>` : ""}<button class="btn good sm" ${act("rs.logprop", {team: r.team, event: e.event.id})}>Record ${over ? "Over" : "Under"} Bet</button></div>${ages}`;
  return `<div class="card"><div class="flex between" style="margin-bottom:6px"><div><h2 style="margin:0;font-size:19px">${esc(p.player)} <span class="muted" style="font-size:13px;font-weight:500">${esc(hand || p.position || "")} · ${esc(shortTeam(p.team))}${p.opponent ? " vs " + esc(shortTeam(p.opponent)) : ""}</span></h2><div class="muted small">${esc(statLabel)} · ${esc(active)} · line ${p.line} (${esc(p.line_source === "market" ? "market line" : (p.line_source === "user" ? "your line" : "median line"))})</div></div>
      <div class="flex"><div class="seg" role="group" aria-label="Side"><button type="button" aria-pressed="${over}" ${act("rs.side", "over")}>Over</button><button type="button" aria-pressed="${!over}" ${act("rs.side", "under")}>Under</button></div>${lineCtl(p.line, "rs.line")}${p.prop && p.prop.line !== p.line ? `<button class="btn ghost sm" ${act("rs.line", p.prop.line)}>market ${p.prop.line}</button>` : ""}<button class="btn ghost sm" ${act("dock.pin", {type: p.role === "pitcher" ? "pitcher" : "player", sport: p.sport, team: p.team, name: p.player, eventId: e.event.id, opponent: p.opponent || null, stat: p.stat, label: p.player})}>＋ Compare</button></div></div>
    ${chips}${subtabs}${body}${pricebar}</div>`;
}
on("rs.logprop", async a => {
  const p = Object.values(R.cache).find(x => x && x.player === R.player && x.stat === R.stat) || null;
  const e = evOf(a.event);
  if (!p) return;
  const over = R.side !== "under";
  const q = over ? p.price?.best_over : p.price?.best_under;
  openLogForm({sport: e?.event.sport, event_id: a.event, event_label: e ? `${e.event.away} @ ${e.event.home}` : "", commence: e?.event.commence, market: "prop", side: over ? "Over" : "Under", point: p.line, prop_player: p.player, prop_stat: p.stat,
    odds_american: q ? amer(q.decimal) : "", venue: q?.book || "", units: 1, price_source: q ? "book_quote" : "user"});
});

async function matchupPanel(r, p, e) {
  if (r.sport !== "mlb") return `<div class="card soft" style="margin:0"><h2>Key Matchup</h2><div class="small">Strike-zone maps are MLB only. For ${esc(SPORT_NAMES[r.sport])}, see the game Overview: head-to-head, no-vig vs model and the top signals.</div></div>`;
  const key = r.team + "|" + p.player;
  if (!R.cache["zones:" + key]) {
    try { R.cache["zones:" + key] = await api(`/api/zones/mlb/${encodeURIComponent(r.team)}/${encodeURIComponent(p.player)}?event=${encodeURIComponent(e.event.id)}`); } catch (err) { return `<div class="card soft" style="margin:0">${esc(err.message)}</div>`; }
  }
  const z = R.cache["zones:" + key];
  if (!R.zoneSplit[key]) R.zoneSplit[key] = {batter: z.default_split?.batter || "all", pitcher: z.default_split?.pitcher || "all"};
  const sel = R.zoneSplit[key];
  const card = (kind, map, name) => {
    if (!map) return "";
    const isB = kind === "batter"; const opts = isB ? [["L", "LHP"], ["R", "RHP"], ["all", "ALL"]] : [["L", "LHB"], ["R", "RHB"], ["all", "ALL"]];
    const split = sel[kind]; const cells = map.splits[split] || map.splits.all;
    const handTxt = map.hand ? (isB ? map.hand + "HB" : map.hand + "HP") : "";
    const stand = isB ? (map.hand === "L" ? "L" : "R") : (split === "L" ? "L" : "R");
    return `<div class="zonecard"><div class="zh"><span><b>${esc(name)}</b> <span class="muted small">${esc(handTxt)}</span> ${T("zones", isB ? "Zones" : "Pitches")}</span><div class="seg"><span class="muted small" style="padding:6px 8px">vs</span>${opts.map(([k, l]) => `<button type="button" aria-pressed="${split === k}" ${act("rs.zsplit", {key, kind, k})}>${l}</button>`).join("")}</div></div>
      <div class="zone">${zoneSvg(cells, isB, stand)}</div>
      <div class="zlegend"><span>${isB ? "cold" : "few pitches"}</span><i></i><span>${isB ? "hot" : "many"}</span></div>
      <div class="muted small" style="margin-top:6px">${isB ? "Batting Average By Zone" : "Share Of Pitches By Zone"} · ${map.source === "demo" ? "Demo Data" : `Statcast · ${map.rows || "N/A"} Pitches`} · Catcher's View</div></div>`;
  };
  return `<div class="zonewrap">${card("batter", z.batter, z.batter_name || p.player)}${card("pitcher", z.pitcher, z.pitcher_name || "")}</div>${(z.notes || []).length ? `<div style="margin-top:12px">${z.notes.map(n => `<div class="small">· ${esc(n)}</div>`).join("")}</div>` : ""}
`;
}
on("rs.zsplit", a => { R.zoneSplit[a.key][a.kind] = a.k; emit(); });

export function afterRenderResearch() {
  // the game body renders asynchronously (see renderGame); lineups are filled from renderGameBody once the event is loaded
}
