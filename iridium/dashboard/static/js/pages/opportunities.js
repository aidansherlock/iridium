// ============================================================================
// Opportunities: the decision workspace. One exact contract per row, ordered around the decision:
// selection, venue and available price, no-vig probability, net EV at the intended size, available size,
// suggested stake, verification age. Tier and Move are optional columns.
// Selecting a row opens the detail panel beside the list (Iridium Lens: list left, analysis right; a full-screen sheet on
// phones) with the same structure for every selection: summary, then Prices / Evidence / Risk / History.
// Filters, the selection, the open section and the list's scroll position survive every selection change and re-render.
// ============================================================================
import {S, esc, act, pct, signed, pts, money, amer, fmtPt, mktLabel, when, clock, stamp, ageText, units, titleCase, crest, abbr, SPORT_NAMES, ELIG_LABEL, FAM, sigType, T, drawer, modal, closeBtn, closeDialogs, inLeague, evOf, noScan, leagueEmpty, demoBanner, degradedBanner, rescanBanner, on, emit, bookName, bookShort, myBooks, hrefTo, go, stateOf, degraded, toast, announce, prefs, setPref, copyBtn, ago, kellyX, maxBetPct, REASON_SHORT, setFocus as setFocusCore, ptsH, scopeOf, lastObserved} from "../core.js";
import {slot, first} from "../slots.js";
import {oddsChart} from "../charts.js";
import {mountLens, selText, playable, actionable, priceRow, copyPriceText} from "../lens.js";
import {sincePanel, flashChanged} from "../since.js";

const O = {filter: "eligible", sort: "ev", dir: -1, open: null, pendingRefresh: false, q: "", market: "", venue: "", cols: {tier: false, move: false}, views: [], lensW: Number(prefs().lensW) || 40, rendered: false};
try { const saved = JSON.parse(localStorage.getItem("iridium.opp") || "{}"); Object.assign(O, {cols: saved.cols || O.cols, views: saved.views || []}); } catch (e) {}
const persist = () => { try { localStorage.setItem("iridium.opp", JSON.stringify({cols: O.cols, views: O.views})); } catch (e) {} };
const isMobile = () => window.matchMedia("(max-width: 1023px)").matches;

const isDemo = () => (S.status?.last_mode || S.status?.mode) === "demo";
const evPct = x => x == null ? "N/A" : ((x >= 0 ? "+" : "") + (100 * x).toFixed(Math.abs(x) < 0.01 ? 2 : 1) + "%");
const stakeTxt = x => x == null ? "N/A" : money(x, x < 10 ? 2 : 0);
const freshLine = p => { const c = p.current; if (!c) return ""; const o = c.offer, r = c.reference; const parts = [];
  if (o) parts.push(`offer ${o.status}` + (o.verified_age_min != null ? ` (verified ${ago(o.verified_age_min)}, limit ${Math.round(o.stale_after_min)} min)` : ""));
  if (r) parts.push(`reference ${r.status}` + (r.age_min != null ? ` (${ageText(r.age_min)} old)` : ""));
  if (c.minutes_to_start != null && c.minutes_to_start <= 0) parts.push("game started");
  return parts.join(" · "); };
const scanAgeMin = () => S.status?.last_scan ? (Date.now() - new Date(S.status.last_scan).getTime()) / 60000 : null;

const rows = () => {
  let ps = (S.board?.picks || []).filter(p => inLeague(p.event.sport));
  const scope = {eligible: "playable", watch: "watching", expired: "expired"}[O.filter];      // the same three lists Home counts (core.scopeOf); "all" is every pick
  if (scope) ps = ps.filter(p => scopeOf(p) === scope);
  if (O.market) ps = ps.filter(p => p.market === O.market);
  if (O.venue) ps = ps.filter(p => (p.best_venue && p.best_venue.venue === O.venue) || (p.all_venues || []).some(v => v.venue === O.venue));
  const q = O.q.trim().toLowerCase();
  if (q) ps = ps.filter(p => [p.event.home, p.event.away, p.side, SPORT_NAMES[p.event.sport], p.best_venue?.name].some(x => x && String(x).toLowerCase().includes(q)));
  const key = {ev: p => p.ev, score: p => p.psr, conf: p => p.confluence, time: p => new Date(p.event.commence).getTime(), stake: p => p.stake, fair: p => p.fair_prob, age: p => p.current?.offer?.verified_age_min ?? 1e9, size: p => p.best_venue?.size ?? -1}[O.sort] || (p => p.ev);
  return ps.sort((a, b) => (key(a) - key(b)) * O.dir || b.confluence - a.confluence || String(a.selection_key).localeCompare(String(b.selection_key)));   // a total order: the list never shuffles between renders
};
const venueCode = v => `<small aria-label="${esc(v.name || bookName(v.venue))}">${esc(bookShort(v.venue))}</small>`;
const priceCell = (p, compact = false) => {
  const v = p.best_venue, a = p.best_anywhere;
  if (!v && !a) return `<span class="muted">no price</span>`;
  const show = v || a;
  const chip = `<span class="price ${v && myBooks().length ? "mine" : ""}">${venueCode(show)}${show.raw_price != null ? "$" + Number(show.raw_price).toFixed(2) : amer(show.decimal)}</span>`;
  return compact ? chip : chip + `<span class="sub">${esc(show.name || bookName(show.venue))}${show.raw_price != null ? " · " + amer(show.decimal) + " after fees" : ""}${!v && a ? " · not at your books" : ""}${lastObserved(p) ? " · last observed" : ""}</span>`;
};
const sizeCell = p => { const v = p.best_venue; if (!v) return `<span class="muted">N/A</span>`;
  if (v.raw_price == null) return `<span class="muted">limit not published</span>`;
  if (v.verification !== "book_read") return `<span class="warn">indicative</span><span class="sub">no book read</span>`;
  return `<b>${v.size != null ? Math.round(v.size) + " shares" : "N/A"}</b><span class="sub">${v.partial ? "fills " + Math.round(v.fill_qty || 0) + " of " + Math.round(p.portfolio?.quantity || 0) : (p.portfolio?.quantity ? "wants " + Math.round(p.portfolio.quantity) : "")}</span>`; };
const ageCell = (p, compact = false) => { const o = p.current?.offer; const v = p.best_venue; if (!v) return `<span class="muted">N/A</span>`; const st = o ? o.status : v.quote_status;
  const chip = `<span class="age ${esc(st)}"><i></i>${o && o.verified_age_min != null ? esc(ageText(o.verified_age_min)) : (v.verified_age_min != null ? esc(ageText(v.verified_age_min)) : "N/A")}${compact ? " · " + esc(st) : ""}</span>`;
  return compact ? chip : chip + `<span class="sub">${esc(st)}${o ? " · limit " + Math.round(o.stale_after_min) + " min" : ""}</span>`; };
const eligChip = p => { if (degraded() && stateOf(p) !== "research_only") return `<span class="elig unverified">Status Unknown</span><span class="sub">refresh failed</span>`; const now = stateOf(p); const was = p.current && p.current.changed ? `<span class="sub">was ${esc(ELIG_LABEL[p.eligibility] || p.eligibility)}</span>` : ""; return `<span class="elig ${esc(now)}">${esc(ELIG_LABEL[now] || now)}</span>${was}`; };
const stakeCell = p => { const ok = actionable(p) && p.stake > 0; const pf = p.portfolio || {};
  if (!ok) return `<b>0</b><span class="sub">${esc(first("stake.why", p) || REASON_SHORT[(p.current?.reasons || p.reason_codes)[0]] || "no stake")}</span>`;
  return `<b>${stakeTxt(p.stake)}</b><span class="sub">${units(p.stake)} · ${pct(p.kelly_pct, 2)}${pf.binding ? ` · ${esc(pf.binding)} cap` : ""}${pf.unconstrained_stake != null && pf.unconstrained_stake > p.stake + 0.005 ? ` (Kelly ${stakeTxt(pf.unconstrained_stake)})` : ""}</span>`; };
const srcName = p => p.fair_source === "pinnacle" ? "Pinnacle" : titleCase(String(p.fair_source || "").replace("_", " ")) + " Books";

// ---- status, portfolio, warnings: the full strip on desktop; a concise strip plus an expandable summary on phones
function dataState() {
  const age = scanAgeMin();
  if (degraded()) return ["bad", "Refresh Failed"];
  if (!S.status?.last_scan) return ["warn", "No Scan Yet"];
  if (age != null && age > 120) return ["stale", `${ageText(age)} Ago`];
  return ["", titleCase(ago(age))];
}
function portfolioCards() {
  const pf = S.board?.portfolio || {}; const st = S.status || {}; const bank = pf.bankroll ?? st.bankroll;
  const cur = S.board?.current_counts || {}; const nAct = cur.eligible || 0;
  const ds = dataState();
  return `<div class="pstrip" role="group" aria-label="Portfolio and data status">
    <div class="pc"><div class="k">Bankroll</div><div class="v">${money(bank)}</div><div class="s">1u ${money(st.user?.unit_size)}</div></div>
    <div class="pc"><div class="k">Actual Exposure</div><div class="v">${money(pf.open ?? 0)}</div><div class="s">${pf.open_positions || 0} Pending Bet${pf.open_positions === 1 ? "" : "s"}${pf.scopes?.paper?.n ? ` · Paper ${money(pf.scopes.paper.total)} Apart` : ""}</div></div>
    <div class="pc ${pf.remaining != null && pf.remaining <= 0 ? "warn" : ""}"><div class="k">Risk Budget Left</div><div class="v">${money(pf.remaining ?? 0)}</div><div class="s">Of ${money(pf.caps?.total ?? 0)} · ${money(pf.planned ?? 0)} Planned</div></div>
    <div class="pc"><div class="k">${isDemo() ? "Research Only" : "Eligible"}</div><div class="v">${isDemo() ? (cur.research_only || 0) : nAct}</div><div class="s">${cur.watch_price || 0} Watching Price</div></div>
    <div class="pc ${ds[0]}"><div class="k">Last Scan</div><div class="v" style="font-size:.875rem">${esc(ds[1])}</div><div class="s">${S.scanErrors?.length ? `${S.scanErrors.length} Warning${S.scanErrors.length === 1 ? "" : "s"}` : (S.status?.last_scan ? esc(stamp(S.status.last_scan)) : "")}${ds[0] === "stale" || ds[0] === "warn" ? ` · <button class="btn link" style="padding:0" ${act("scan.run")}>Scan Now</button>` : ""}</div></div>
  </div>`;
}
function mobileStrip() {
  const ds = dataState(); const mode = S.status?.last_mode || S.status?.mode || "";
  const pf = S.board?.portfolio || {}; const cur = S.board?.current_counts || {};
  return `<div class="mstrip ${ds[0]}" role="group" aria-label="Environment and data status"><span>Scan ${esc(ds[1])}</span>${S.scanErrors?.length ? `<span class="warn">${S.scanErrors.length} Warning${S.scanErrors.length === 1 ? "" : "s"}</span>` : ""}${ds[0] === "stale" || ds[0] === "warn" ? `<button class="btn link" style="padding:0;margin-left:auto" ${act("scan.run")}>Scan Now</button>` : ""}</div>
    <details class="psum"><summary><span>Bankroll <b>${money(pf.bankroll ?? S.status?.bankroll)}</b></span><span class="sep muted">·</span><span>Risk Left <b>${money(pf.remaining ?? 0)}</b></span><span class="sep muted">·</span><span>${isDemo() ? (cur.research_only || 0) + " Research Only" : (cur.eligible || 0) + " Eligible"}</span><span class="o">Details</span></summary>${portfolioCards()}${rescanBanner()}</details>`;
}

function toolbar(all) {
  const venues = [...new Set(all.flatMap(p => (p.all_venues || []).map(v => v.venue)))].sort();
  const nE = all.filter(playable).length, nX = all.filter(p => scopeOf(p) === "expired").length;
  const eligLabel = isDemo() ? `Research Only · ${nE}` : `Eligible · ${nE}`;
  // Watch is what is still being watched; an expired pick is a record of the last scan and has its own list, shown when there is one
  const segs = [["eligible", eligLabel], ["watch", `Watch · ${all.length - nE - nX}`], ...(nX || O.filter === "expired" ? [["expired", `Expired · ${nX}`]] : []), ["all", "All"]];
  const nSec = [O.q.trim(), O.market, O.venue].filter(Boolean).length;
  return `<div class="toolbar" role="group" aria-label="Filters">
    <div class="seg" role="group" aria-label="Status filter">${segs.map(([k, l]) => `<button type="button" aria-pressed="${O.filter === k}" ${act("opp.filter", k)}>${l}</button>`).join("")}</div>
    <button type="button" class="btn ghost sm filters-m" ${act("opp.filters")} aria-haspopup="dialog">Filters${nSec ? ` <span class="chip acc" style="padding:1px 7px">${nSec}</span>` : ""}</button>
    <div class="secondary flex" style="gap:8px">${secondaryFilters(venues)}</div>
    <span class="grow"></span>
    <label class="switch small hide-m"><input type="checkbox" data-change="opp.col" data-arg='"tier"' ${O.cols.tier ? "checked" : ""}>Tier</label>
    <label class="switch small hide-m"><input type="checkbox" data-change="opp.col" data-arg='"move"' ${O.cols.move ? "checked" : ""}>Move</label>
    <button id="newrank" class="chip acc" hidden ${act("opp.refresh")}>New Ranking Available · Refresh</button></div>`;
}
const secondaryFilters = venues => `<input type="search" placeholder="Search team, selection, venue" value="${esc(O.q)}" aria-label="Search" data-input="opp.q" style="min-width:200px">
    <select aria-label="Market" data-change="opp.market"><option value="">All Markets</option>${["h2h", "spreads", "totals"].map(m => `<option value="${m}" ${O.market === m ? "selected" : ""}>${esc(mktLabel(S.league === "all" ? "" : S.league, m))}</option>`).join("")}</select>
    <select aria-label="Venue" data-change="opp.venue"><option value="">All Venues</option>${venues.map(v => `<option value="${esc(v)}" ${O.venue === v ? "selected" : ""}>${esc(bookName(v))}</option>`).join("")}</select>
    <div class="views" role="group" aria-label="Saved views">${O.views.map((v, i) => `<button class="chip outline" ${act("opp.view", i)}>${esc(v.name)}</button>`).join("")}<button class="btn link" ${act("opp.saveView")}>Save View</button></div>`;

// ---- the list (full table, or the compact one beside the Lens) and the phone cards
function table(ps, compact) {
  const th = (key, label, cls = "") => `<th class="${cls}" ${key ? `aria-sort="${O.sort === key ? (O.dir > 0 ? "ascending" : "descending") : "none"}"` : ""}>${key ? `<button type="button" ${act("opp.sort", key)}>${label}</button>` : label}</th>`;
  const head = compact
    ? `<th>Selection</th><th>Price</th>${th("ev", "Net EV", "num")}<th>Status</th>`
    : `${O.cols.tier ? "<th>Tier</th>" : ""}<th>Game</th><th>Selection</th><th>Venue · Price</th>${th("fair", "No-Vig Probability", "num")}${th("ev", "Net EV", "num")}${th("size", "Available", "num")}${th("stake", "Suggested Stake", "num")}${th("age", "Verified")}${O.cols.move ? th("score", "Move", "num") : ""}<th>Status</th>`;
  const row = p => {
    const sel = O.open === p.selection_key;
    const game = `<td><div class="flex" style="gap:8px;flex-wrap:nowrap">${crest(p.event.sport, p.event.away, "sm")}<span class="tnum">${esc(abbr(p.event.away))}</span><span class="muted">@</span>${crest(p.event.sport, p.event.home, "sm")}<span>${esc(abbr(p.event.home))}</span></div><span class="sub">${esc(SPORT_NAMES[p.event.sport])} · ${esc(when(p.event.commence))}</span></td>`;
    const selc = `<td class="sel"><b>${esc(selText(p))}</b><span class="sub">${esc(mktLabel(p.event.sport, p.market))}${compact ? "" : ` · ${esc(p.contract?.period === "full_game" ? "full game" : (p.contract?.period || ""))}${p.contract?.tie_rule === "push" && p.contract?.tie_probability > 0 ? " · tie pushes" : ""}`}</span></td>`;
    const evc = `<td class="num ${p.best_venue ? (p.ev > 0 ? "pos" : (p.ev < 0 ? "neg" : "")) : ""}" data-cell><b>${p.best_venue ? evPct(p.ev) : "N/A"}</b><span class="sub">${p.best_venue ? "Edge " + ptsH(p.edge) : (p.min_price_american != null ? "needs " + esc(p.min_price_american > 0 ? "+" + p.min_price_american : String(p.min_price_american)) + " or better" : "")}</span></td>`;
    const cells = compact
      ? `<td class="sel"><b>${esc(selText(p))}</b><span class="sub">${esc(abbr(p.event.away))} @ ${esc(abbr(p.event.home))} · ${esc(mktLabel(p.event.sport, p.market))} · ${esc(when(p.event.commence))}</span></td><td data-cell>${priceCell(p, true)}</td><td class="num ${p.best_venue ? (p.ev > 0 ? "pos" : (p.ev < 0 ? "neg" : "")) : ""}" data-cell><b>${p.best_venue ? evPct(p.ev) : "N/A"}</b><span class="sub" style="color:var(--t2)">${actionable(p) && p.stake > 0 ? "stake " + stakeTxt(p.stake) : esc(first("stake.why", p) || REASON_SHORT[(p.current?.reasons || p.reason_codes)[0]] || "no stake")}</span></td><td>${eligChip(p)}${slot("opp.row", p)}</td>`
      : `${O.cols.tier ? `<td><span class="tier ${p.tier}">${p.tier}</span></td>` : ""}${game}${selc}<td data-cell>${priceCell(p)}</td><td class="num"><b>${pct(p.fair_prob)}</b><span class="sub">${esc(srcName(p))}</span></td>${evc}<td class="num">${sizeCell(p)}</td><td class="num" data-cell>${stakeCell(p)}</td><td>${ageCell(p)}</td>${O.cols.move ? `<td class="num"><span class="score sm ${p.psr >= 85 ? "EXCEPTIONAL" : (p.psr >= 80 ? "ELITE" : (p.psr >= 65 ? "STRONG" : ""))}">${p.psr.toFixed(0)}</span></td>` : ""}<td>${eligChip(p)}${slot("opp.row", p)}</td>`;
    return `<tr class="clickable ${sel ? "sel" : ""}" tabindex="0" data-key="${esc(p.selection_key)}" aria-selected="${sel}" ${act("opp.open", p.selection_key)} aria-label="${esc(selText(p) + " " + p.event.away + " at " + p.event.home)}">${cells}</tr>`;
  };
  return `<div class="card flush lit hide-m"><div class="tblwrap"><table class="tbl ${compact ? "compact" : ""}" aria-label="Opportunities"><thead><tr>${head}</tr></thead><tbody>${ps.map(row).join("")}
      ${ps.length ? "" : `<tr><td colspan="12" class="empty">${emptyText()}</td></tr>`}
    </tbody></table></div></div>`;
}
const cards = (ps, evs) => `<div class="opp-cards show-m">${ps.map(p => `<div class="ocw"><button class="game lit ${O.open === p.selection_key ? "sel" : ""}" data-key="${esc(p.selection_key)}" ${act("opp.open", p.selection_key)}>
      <div class="gh"><span class="lg">${esc(SPORT_NAMES[p.event.sport])} · ${esc(when(p.event.commence))}</span>${eligChip(p)}</div>
      <div class="flex between" style="flex-wrap:nowrap;gap:8px"><div class="grow"><div style="font-weight:700;font-size:.9375rem">${esc(selText(p))}</div><div class="muted small">${esc(abbr(p.event.away))} @ ${esc(abbr(p.event.home))} · ${esc(mktLabel(p.event.sport, p.market))}</div></div><span data-cell>${priceCell(p, true)}</span></div>
      <div class="flex" style="margin-top:10px;gap:14px"><span class="small">No-Vig <b>${pct(p.fair_prob)}</b></span><span class="small ${p.ev > 0 ? "pos" : "neg"}" data-cell>EV <b>${p.best_venue ? evPct(p.ev) : "N/A"}</b></span><span class="small" data-cell>Stake <b>${actionable(p) && p.stake > 0 ? stakeTxt(p.stake) : "0"}</b>${actionable(p) && p.stake > 0 ? ` <span class="muted">${esc(units(p.stake))}</span>` : ""}</span>${ageCell(p, true)}</div>${slot("opp.cardWhy", p)}
    </button>${slot("opp.card", p)}</div>`).join("") || (evs.length ? `<div class="card empty">${emptyText()}</div>` : "")}</div>`;
/** Why the list is empty, in the words of the actual blocking reasons on the board (never "failed the price test" when the cap or the book is the constraint). */
function emptyText() {
  const all = (S.board?.picks || []).filter(p => inLeague(p.event.sport));
  if (O.filter !== "eligible") return "Nothing matches this filter.";
  if (!all.length) return "No contracts on the board.";
  const counts = {}; all.filter(p => !playable(p)).forEach(p => { const r = (p.current?.reasons || p.reason_codes || [])[0]; if (r) counts[r] = (counts[r] || 0) + 1; });
  const top = Object.entries(counts).sort((a, b) => b[1] - a[1]).slice(0, 3).map(([k, n]) => `${esc(REASON_SHORT[k] || k.replace(/_/g, " "))} (${n})`).join(", ");
  const allGone = all.every(p => scopeOf(p) === "expired");      // nothing left to watch: the way on is the last scan's record
  return `<b>No Eligible Bets</b>${top ? `<span class="sub">${top}</span>` : ""}<div style="margin-top:8px"><button class="btn ghost sm" ${act("opp.filter", allGone ? "expired" : "watch")}>${allGone ? "Review Last Scan" : "View Watch List"}</button></div>`;
}

export function renderOpportunities(root) {
  const wantFilter = S.route.params.filter;
  if (wantFilter && ["eligible", "watch", "expired", "all"].includes(wantFilter)) { O.filter = wantFilter; O.rendered = false; delete S.route.params.filter; const u = new URLSearchParams(location.hash.split("?")[1] || ""); u.delete("filter"); history.replaceState(null, "", "#/opportunities" + (u.toString() ? "?" + u : "")); }
  if (S.errors.board && !S.board) { root.innerHTML = `<div class="errbox" role="alert">${esc(S.errors.board)} <button class="btn ghost sm" ${act("reload")}>Retry</button></div>`; return; }
  if (!S.board) { root.innerHTML = noScan(); return; }
  const investigating = document.querySelector("#drawer-root [role=dialog]") || (O.open && document.getElementById("lens"));
  if (investigating && O.rendered) {   // never reorder under someone's eyes: only the summary and the "new ranking" control update
    O.pendingRefresh = true; const n = root.querySelector("#newrank"); if (n) n.hidden = false;
    const old = root.querySelector(".since"); const html = sincePanel(); if (old) old.outerHTML = html; else { const tb = root.querySelector(".toolbar"); if (tb) tb.insertAdjacentHTML("beforebegin", html); }
    return; }
  O.pendingRefresh = false;
  const listScroll = root.querySelector(".lens-list")?.scrollTop || 0;
  const all = (S.board.picks || []).filter(p => inLeague(p.event.sport));
  const evs = (S.events || []).filter(e => inLeague(e.event.sport));
  const ps = rows();
  const lensMode = O.open && !isMobile() && all.some(p => p.selection_key === O.open);
  const list = lensMode ? `<div class="lens-layout" style="--lensw:${O.lensW}%"><div class="lens-list">${table(ps, true)}</div><div style="position:relative;min-width:0"><div class="lens-resize" role="separator" aria-orientation="vertical" aria-label="Resize the list" tabindex="0" title="Drag, or use the arrow keys"></div><div class="lens lit focus" id="lens" tabindex="-1" aria-label="Iridium Lens"></div></div></div>`
    : table(ps, false) + cards(ps, evs);
  root.innerHTML = (isMobile() ? mobileStrip() + degradedBanner() : demoBanner() + rescanBanner() + portfolioCards()) + sincePanel() + toolbar(all) + (evs.length ? list : leagueEmpty());
  O.rendered = true;
  if (lensMode) { const ll = root.querySelector(".lens-list"); if (ll) ll.scrollTop = listScroll; mountLens(document.getElementById("lens"), O.open); }
  flashChanged(root);
  const want = S.route.params.open;
  if (want) { delete S.route.params.open; const u = new URLSearchParams(location.hash.split("?")[1] || ""); u.delete("open"); history.replaceState(null, "", "#/opportunities" + (u.toString() ? "?" + u : "")); setTimeout(() => openPick(want), 0); }
}

// ---- selection: the detail panel beside the list (a full-screen sheet on phones)
function markSelected(key) {
  document.querySelectorAll("#page [data-key]").forEach(el => { const on_ = el.dataset.key === key; el.classList.toggle("sel", on_); if (el.hasAttribute("aria-selected")) el.setAttribute("aria-selected", on_); });
}
export function openPick(key) {
  const p = (S.board?.picks || []).find(x => x.selection_key === key);
  if (!p) return;
  O.open = key; setFocus(p);
  if (isMobile()) { drawer(`<div class="lens" id="lens" style="position:static;inset:auto;border:0;min-height:0;background:none;box-shadow:none"></div>`, "wide", "Opportunity detail"); mountLens(document.getElementById("lens"), key, {mobile: true}); return; }
  const el = document.getElementById("lens");
  if (el) { markSelected(key); mountLens(el, key); announce(`${selText(p)} selected`); return; }
  const hadFocus = !!(document.activeElement && document.activeElement.closest && document.activeElement.closest("#page [data-key]"));
  O.rendered = false; const y = window.scrollY; emit(); window.scrollTo({top: y});
  const panel = document.getElementById("lens"); if (panel) { panel.classList.add("open"); const row = document.querySelector(`#page [data-key="${CSS.escape(key)}"]`); if (row) { if (hadFocus) row.focus({preventScroll: true}); row.scrollIntoView({block: "nearest"}); } }
  announce("Detail panel opened");
}
/** The selection the rest of the workspace follows (Markets, Research and the Record Bet dialog pick it up). */
const setFocus = p => setFocusCore({key: p.selection_key, eventId: p.event.id, market: p.market, side: p.side, label: selText(p), sub: `${abbr(p.event.away)} @ ${abbr(p.event.home)}`, sport: p.event.sport});
function closePanel(returnFocus = true) {
  const key = O.open; O.open = null; O.rendered = false;
  const y = window.scrollY; emit(); window.scrollTo({top: y});
  if (returnFocus && key) { const row = document.querySelector(`#page [data-key="${CSS.escape(key)}"]`); if (row) { row.classList.add("sel"); row.setAttribute("aria-selected", "true"); row.focus({preventScroll: true}); } }   // the row stays marked so the place in the list is kept
  announce("Detail panel closed");
}

on("opp.filter", k => { O.filter = k; O.rendered = false; emit(); });
on("opp.sort", k => { if (O.sort === k) O.dir *= -1; else { O.sort = k; O.dir = -1; } O.rendered = false; emit(); });
on("opp.q", (a, el) => { O.q = el.value; const root = document.getElementById("page"); if (S.route.page !== "opportunities") return; const inSheet = !!el.closest("#modal-root"); const pos = el.selectionStart; O.rendered = false; renderOpportunities(root); if (!inSheet) { const n = root.querySelector("input[type=search]"); if (n) { n.focus(); try { n.setSelectionRange(pos, pos); } catch (e) {} } } });
on("opp.market", (a, el) => { O.market = el.value; O.rendered = false; emit(); });
on("opp.venue", (a, el) => { O.venue = el.value; O.rendered = false; emit(); });
on("opp.col", (c, el) => { O.cols[c] = el.checked; persist(); O.rendered = false; emit(); });
on("opp.filters", () => { const all = (S.board?.picks || []).filter(p => inLeague(p.event.sport)); const venues = [...new Set(all.flatMap(p => (p.all_venues || []).map(v => v.venue)))].sort();
  modal(`<div class="grab" aria-hidden="true"></div><div class="flex between"><h2 style="margin:0">Filters</h2>${closeBtn()}</div><div class="stack" style="margin-top:12px">${secondaryFilters(venues)}<button class="btn" ${act("modal.close")}>Done</button></div>`, "sheet", "Filters"); });
on("opp.saveView", () => { modal(`<div class="flex between"><h2 style="margin:0">Save This View</h2>${closeBtn()}</div><form class="form" data-submit="opp.saveViewSubmit"><label class="f" style="grid-column:1/-1">Name<input name="name" required autofocus placeholder="e.g. NFL totals at my books"></label><div style="grid-column:1/-1;display:flex;justify-content:flex-end;gap:10px"><button type="button" class="btn ghost" ${act("modal.close")}>Cancel</button><button class="btn">Save</button></div></form>`, "narrow", "Save view"); });
on("opp.saveViewSubmit", d => { O.views = O.views.filter(v => v.name !== d.name).concat([{name: d.name, filter: O.filter, sort: O.sort, dir: O.dir, q: O.q, market: O.market, venue: O.venue, league: S.league}]).slice(-8); persist(); closeDialogs("modal"); toast(`View "${d.name}" saved.`); O.rendered = false; emit(); });
export function applyView(v) { if (!v) return; Object.assign(O, {filter: v.filter, sort: v.sort, dir: v.dir, q: v.q || "", market: v.market || "", venue: v.venue || ""}); O.rendered = false; if (v.league && v.league !== S.league) { go("opportunities", [], {league: v.league === "all" ? null : v.league}); } else if (S.route.page !== "opportunities") go("opportunities"); else emit(); }
export const savedViews = () => O.views;
on("opp.view", i => applyView(O.views[i]));
on("opp.refresh", () => { O.rendered = false; emit(); });
on("reload", () => { location.reload(); });
on("opp.open", key => openPick(key));
on("opp.lens", key => { closeDialogs("drawer"); openPick(key || O.open); });
on("opp.lensOff", () => closePanel(true));
// keyboard: Escape closes the panel (dialogs first, handled in core); arrow keys move between rows; Enter opens (core)
document.addEventListener("keydown", e => {
  if (S.route.page !== "opportunities") return;
  if (e.key === "Escape" && O.open && document.getElementById("lens") && !document.querySelector("#modal-root [role=dialog], #drawer-root [role=dialog], #cmdk-root .cmdk")) { closePanel(true); return; }
  if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
  const cur = e.target.closest && e.target.closest("#page [data-key]"); if (!cur) return;
  const rows = [...document.querySelectorAll("#page [data-key]")].filter(r => r.offsetParent !== null); const i = rows.indexOf(cur); if (i < 0) return;
  const next = rows[i + (e.key === "ArrowDown" ? 1 : -1)]; if (!next) return;
  e.preventDefault(); next.focus({preventScroll: true}); next.scrollIntoView({block: "nearest"});
}, true);   // capture: a dialog's own Escape (closed by the bubbling handlers) must not also close the panel
on("opp.explain", async key => {
  toast("Pressure-testing it from the evidence packet…");
  const r = await (await import("../core.js")).post("/api/explain", {selection_key: key});
  const pt = r.pressure;      // thesis, strongest counterargument, what would change the call: always in that order (engine/analyst.py)
  modal(`<div class="flex between"><h2 style="margin:0">Pressure-Test This Bet</h2>${closeBtn()}</div><div class="muted small" style="margin:4px 0 10px">${esc(r.source)}</div>
    ${pt ? `<ol class="ptest"><li><b>Thesis</b><span>${esc(pt.thesis)}</span></li><li><b>Strongest Counterargument</b><span>${esc(pt.counter)}</span></li><li><b>What Would Change The Call</b><span>${pt.change.length ? `<ul>${pt.change.map(c => `<li>${esc(c)}</li>`).join("")}</ul>` : "Nothing in the inputs."}</span></li></ol><h3 style="margin:14px 0 6px">The Rest Of The Evidence</h3>` : ""}
    <div class="explain">${esc(pt ? r.detail : r.text)}</div><div style="margin-top:8px">${copyBtn(r.text, "Copy analysis", "Analysis copied")}</div>
    <details style="margin-top:12px"><summary class="small muted" style="cursor:pointer">Inputs (${r.packet.items.length}) and unknowns</summary><div class="tblwrap" style="margin-top:8px"><table class="tbl compact"><thead><tr><th>Id</th><th>Kind</th><th>Value</th><th>Source</th><th>Time</th></tr></thead><tbody>${r.packet.items.map(i => `<tr><td><b>${esc(i.id)}</b></td><td>${esc(i.kind)}</td><td class="small">${esc(typeof i.value === "object" ? JSON.stringify(i.value) : String(i.value))}${i.note ? `<span class="sub">${esc(i.note)}</span>` : ""}</td><td class="small">${esc(i.source || "")}</td><td class="small">${esc(i.ts ? stamp(i.ts) : "")}</td></tr>`).join("")}</tbody></table></div><div class="warn small" style="margin-top:8px">Unknown: ${esc((r.packet.unknowns || []).join("; "))}</div></details>`, "", "Analyst explanation");
});
// Lens panel size: drag the separator or use the arrow keys; remembered
(function resize() {
  let drag = null;
  const setW = w => { O.lensW = Math.max(24, Math.min(60, Math.round(w))); const lay = document.querySelector(".lens-layout"); if (lay) lay.style.setProperty("--lensw", O.lensW + "%"); };
  document.addEventListener("pointerdown", e => { const h = e.target.closest && e.target.closest(".lens-resize"); if (!h) return; const lay = h.closest(".lens-layout"); drag = {lay, rect: lay.getBoundingClientRect()}; h.setPointerCapture && h.setPointerCapture(e.pointerId); e.preventDefault(); });
  document.addEventListener("pointermove", e => { if (!drag) return; setW(100 * (e.clientX - drag.rect.left) / drag.rect.width); });
  document.addEventListener("pointerup", () => { if (drag) { setPref("lensW", O.lensW); drag = null; } });
  document.addEventListener("keydown", e => { const h = e.target.closest && e.target.closest(".lens-resize"); if (!h) return; if (e.key === "ArrowLeft") setW(O.lensW - 2); else if (e.key === "ArrowRight") setW(O.lensW + 2); else return; e.preventDefault(); setPref("lensW", O.lensW); });
})();
