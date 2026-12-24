// ============================================================================
// Opportunities: the decision workspace. One exact contract per row, ordered around the decision:
// selection, venue and available price, no-vig probability, net EV at the intended size, available size,
// suggested stake, verification age. Tier and Move are optional columns.
// Selecting a row opens the detail panel beside the list (Iridium Lens: list left, analysis right; a full-screen sheet on
// phones) with the same structure for every selection: summary, then Prices / Evidence / Risk / History.
// Filters, the selection, the open section and the list's scroll position survive every selection change and re-render.
// ============================================================================
import {ELIG_WHY, evPct, stakeTxt, isDemo, priced} from "../core.js";
import {S, esc, act, pct, signed, pts, money, amer, fmtPt, mktLabel, when, clock, stamp, ageText, units, titleCase, crest, abbr, SPORT_NAMES, ELIG_LABEL, FAM, sigType, T, drawer, modal, closeBtn, closeDialogs, inLeague, evOf, noScan, leagueEmpty, demoBanner, degradedBanner, rescanBanner, on, emit, bookName, bookShort, myBooks, hrefTo, go, stateOf, degraded, toast, announce, prefs, setPref, copyBtn, ago, kellyX, maxBetPct, REASON_SHORT, setFocus as setFocusCore, ptsH, scopeOf, lastObserved} from "../core.js";
import {minus, tzName} from "../core.js";
import {api, boardUrl} from "../core.js";
import {sentence} from "../core.js";
import {togglePin} from "../compare.js";
import {logPick} from "../logform.js";
import {slot, first} from "../slots.js";
import {mountLens, selText, playable, actionable, priceRow, copyPriceText} from "../lens.js";
import {sincePanel, flashChanged} from "../since.js";

const O = {filter: "eligible", sort: "ev", dir: -1, open: null, pendingRefresh: false, q: "", market: "", venue: "", cols: {tier: false, move: false}, views: [], lensW: Number(prefs().lensW) || 46, rendered: false, capRows: false};
try { const saved = JSON.parse(localStorage.getItem("iridium.opp") || "{}"); Object.assign(O, {cols: saved.cols || O.cols, views: saved.views || []}, saved.at || {}); } catch (e) {}
const persist = () => { try { localStorage.setItem("iridium.opp", JSON.stringify({cols: O.cols, views: O.views, at: {filter: O.filter, sort: O.sort, dir: O.dir, market: O.market, venue: O.venue}})); } catch (e) {} };   // "at": where the reader left the board, so a reload or a trip to Research returns to it. The search box is not kept: a forgotten search hides rows.
const isMobile = () => window.matchMedia("(max-width: 1023px)").matches;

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
  if (O.capRows) ps = ps.filter(p => actionable(p) && p.stake > 0);                       // only the rows the simulated plan is spent on
  if (O.market) ps = ps.filter(p => p.market === O.market);
  if (O.venue) ps = ps.filter(p => (p.best_venue && p.best_venue.venue === O.venue) || (p.all_venues || []).some(v => v.venue === O.venue));
  const q = O.q.trim().toLowerCase();
  if (q) ps = ps.filter(p => [p.event.home, p.event.away, p.side, SPORT_NAMES[p.event.sport], p.best_venue?.name].some(x => x && String(x).toLowerCase().includes(q)));
  const key = {ev: p => p.ev, score: p => p.psr, conf: p => p.confluence, time: p => new Date(p.event.commence).getTime(), stake: p => p.stake, fair: p => p.fair_prob, age: p => p.current?.offer?.verified_age_min ?? 1e9, size: p => p.best_venue?.size ?? -1}[O.sort] || (p => p.ev);
  return ps.sort((a, b) => (key(a) - key(b)) * O.dir || b.confluence - a.confluence || String(a.selection_key).localeCompare(String(b.selection_key)));   // a total order: the list never shuffles between renders
};
/** A quote's source and age in a few tokens: "DK · 2 min", and the word when it is not fresh ("DK · 45 min · stale"). */
const srcAge = p => { const v = p.best_venue, o = p.current?.offer; const st = o ? o.status : v.quote_status; return `${esc(bookShort(v.venue))} · ${esc(ageText(o?.verified_age_min ?? v.verified_age_min))}${st && st !== "fresh" ? " · " + esc(st) : ""}`; };
const venueCode = v => `<small aria-label="${esc(v.name || bookName(v.venue))}">${esc(bookShort(v.venue))}</small>`;
const priceCell = (p, compact = false) => {
  const v = p.best_venue, a = p.best_anywhere;
  if (!v && !a) return `<span class="muted">no price</span>`;
  const show = v || a;
  const chip = `<span class="price ${v && myBooks().length ? "mine" : ""}">${venueCode(show)}${show.raw_price != null ? "$" + Number(show.raw_price).toFixed(2) : minus(amer(show.decimal))}</span>`;
  return compact ? chip : chip + `<span class="sub">${esc(show.name || bookName(show.venue))}${show.raw_price != null ? " · " + amer(show.decimal) + " after fees" : ""}${!v && a ? " · not at your books" : ""}${lastObserved(p) ? " · last observed" : ""}</span>`;
};
// ---- the full table's cells: one matched contract per row; every figure names its unit, and a value that is not there says so
const scopeTxt = p => { const c = p.contract || {}; return (!c.period || c.period === "full_game" ? "Full game" : c.period) + (c.tie_rule === "push" && c.tie_probability > 0 ? ", Tie pushes" : ""); };
/** The row's disclosure: a real button named for the contract. It opens the detail beside the list, whose Prices section leads with the Price Details receipt. */
const rowBtn = p => { const open = O.open === p.selection_key && !isMobile(); return `<button type="button" class="rowbtn" aria-expanded="${open}"${open ? ' aria-controls="lens"' : ""} aria-label="Price details: ${esc(selText(p))}, ${esc(mktLabel(p.event.sport, p.market))}, ${esc(p.event.away)} at ${esc(p.event.home)}" ${act("opp.toggle", p.selection_key)}>${esc(selText(p))}</button>`; };
const contractCell = (p, pro) => `<th scope="row" class="contract" title="${esc(mktLabel(p.event.sport, p.market))} · ${esc(p.event.away)} @ ${esc(p.event.home)} · ${esc(when(p.event.commence))} · ${esc(SPORT_NAMES[p.event.sport])} · ${esc(scopeTxt(p))}">${rowBtn(p)}<span class="sub">${pro ? esc(mktLabel(p.event.sport, p.market)) + " · " : ""}${esc(abbr(p.event.away))} @ ${esc(abbr(p.event.home))}</span></th>`;
const venueCell = p => { const v = p.best_venue, x = v || p.best_anywhere; if (!x) return `<td class="muted">No venue quotes it</td>`;
  // "yours" is said only where it tells venues apart: in the reader's own scope every counted venue is theirs
  const note = [x.raw_price != null ? "prediction market" : "", v && myBooks().includes(x.venue) && S.board?.scope !== "my_books" ? "yours" : "", !v ? "not at your books" : ""].filter(Boolean).join(" · ");
  return `<td><b>${esc(x.name || bookName(x.venue))}</b>${note ? `<span class="sub">${note}</span>` : ""}</td>`; };
/** The quoted price in the odds format the rest of the app uses, with what it implies on the reference's scale (cost per $1 paid out), so the cell beside it compares like with like. */
const quoteCell = p => { const x = p.best_venue || p.best_anywhere; if (!x || !(x.decimal > 1)) return `<td class="num muted" data-cell>Unavailable</td>`;
  return `<td class="num" data-cell><b>${x.raw_price != null ? "$" + Number(x.raw_price).toFixed(2) + " a share" : minus(amer(x.decimal))}</b><span class="sub">${x.raw_price != null ? pct(1 / x.decimal) + " with fees" : "implies " + pct(1 / x.decimal)}${lastObserved(p) ? " · last observed" : ""}</span></td>`; };
const sizeCell = p => { const v = p.best_venue; if (!v) return `<td class="num muted">Unavailable</td>`;
  if (v.raw_price == null) return `<td class="num muted">Not published</td>`;
  if (v.verification !== "book_read" || v.size == null) return `<td class="num"><span class="warn">Not read</span><span class="sub">indicative price</span></td>`;
  return `<td class="num"><b>${Math.round(v.size)}</b><span class="sub">${v.partial ? "fills " + Math.round(v.fill_qty || 0) + " of " + Math.round(p.portfolio?.quantity || 0) : (p.portfolio?.quantity ? "wants " + Math.round(p.portfolio.quantity) : "on the book")}</span></td>`; };
// a stake that cannot be worked out (a stale, unverified or unpriced quote) is unavailable, which is not the same as a stake of $0
const NO_STAKE = ["quote_stale", "quote_expired", "quote_clock_unknown", "quote_clock_error", "quote_unverified", "reference_stale", "reference_expired", "reference_clock_unknown", "fee_unknown", "settlement_unknown", "settlement_basis", "settlement_suspect", "exposure_unknown", "no_pinnacle_reference", "source_failed", "no_price", "no_price_at_my_books"];
const noStake = p => !(actionable(p) && p.stake > 0);
// why a stake is missing, in two words, most telling reason first (the codes arrive in alphabetical order)
const WHY = [["event_started", "Game started"], ["market_suspended", "Suspended"], ["quote_expired", "Expired quote"], ["quote_stale", "Stale quote"], ["quote_unverified", "Indicative quote"],
  ["quote_clock_unknown", "No quote time"], ["quote_clock_error", "Clock error"], ["fee_unknown", "Fee unknown"], ["settlement_unknown", "Settlement unknown"], ["settlement_basis", "Different rule"], ["settlement_suspect", "Possible different rule"], ["exposure_unknown", "Exposure unknown"], ["no_pinnacle_reference", "No Pinnacle price"], ["reference_expired", "Reference expired"],
  ["reference_stale", "Reference stale"], ["reference_clock_unknown", "No reference time"], ["no_price_at_my_books", "Not in scope"], ["no_price", "No price"], ["exposure_limit", "Paused · Risk cap reached"],
  ["insufficient_depth", "Thin book"], ["below_minimum", "Under minimum"], ["nonpositive_net_ev", "No edge"]];
const whyNoStake = p => { const rs = p.current?.reasons || p.reason_codes || []; const hit = WHY.find(([code]) => rs.includes(code)); return hit ? hit[1] : titleCase(REASON_SHORT[rs[0]] || "no stake"); };
const stakeCellFull = p => { const pf = p.portfolio || {}; const r = (p.current?.reasons || p.reason_codes || [])[0];
  if (noStake(p)) return `<td class="num" data-cell>${NO_STAKE.includes(r) ? `<span class="muted">Unavailable</span>` : "<b>$0</b>"}<span class="sub">${esc(whyNoStake(p))}</span></td>`;
  return `<td class="num" data-cell><b>${stakeTxt(p.stake)}</b><span class="sub">${units(p.stake).toLowerCase()} · ${pf.binding ? `${esc(pf.binding)} cap` : pct(p.kelly_pct, 2)}</span></td>`; };
const clockTz = iso => new Date(iso).toLocaleTimeString([], {hour: "numeric", minute: "2-digit"}) + " " + tzName(iso);
/** Quote age: the state as a word, the elapsed time, and under it the stored time it was read with its zone. The limit the policy applied is named when the quote is past it (it is always in Price Details). */
const ageCellFull = p => { const o = p.current?.offer, v = p.best_venue; if (!v) return `<td class="muted">No quote</td>`; const st = o ? o.status : v.quote_status; const age = o?.verified_age_min ?? v.verified_age_min;
  return `<td class="qa"><b><span class="age ${esc(st)}"><i></i>${esc(titleCase(st || "unknown"))}</span> <span class="tnum">${esc(ago(age))}</span></b><span class="sub">${v.captured_ts ? esc(clockTz(v.captured_ts)) : "no capture time"}${o && st !== "fresh" ? ` · limit ${Math.round(o.stale_after_min)}m` : ""}</span></td>`; };
const ageCell = (p, compact = false) => { const o = p.current?.offer; const v = p.best_venue; if (!v) return `<span class="muted">Unavailable</span>`; const st = o ? o.status : v.quote_status;
  const chip = `<span class="age ${esc(st)}"><i></i>${compact ? esc(ageText(o?.verified_age_min ?? v.verified_age_min)) : (o && o.verified_age_min != null ? esc(ageText(o.verified_age_min)) : (v.verified_age_min != null ? esc(ageText(v.verified_age_min)) : "Unavailable"))}${compact ? " · " + esc(st) : ""}</span>`;
  return compact ? chip : chip + `<span class="sub">${esc(st)}${o ? " · limit " + Math.round(o.stale_after_min) + " min" : ""}</span>`; };
const eligChip = p => { if (degraded() && stateOf(p) !== "research_only") return `<span class="elig unverified">Status unknown</span><span class="sub">refresh failed</span>`; const now = stateOf(p); const was = p.current && p.current.changed ? `<span class="sub">was ${esc(ELIG_LABEL[p.eligibility] || p.eligibility)}</span>` : ""; return `<span class="elig ${esc(now)}" title="${esc(ELIG_WHY[now] || "")}">${esc(ELIG_LABEL[now] || now)}</span>${was}`; };
/** What the price would have to be, said only where the price itself is the reason there is no stake. */
const needsWhy = p => noStake(p) && p.best_venue && p.min_price_american != null && (p.current?.reasons || p.reason_codes || []).includes("nonpositive_net_ev") ? "needs " + esc(minus(p.min_price_american > 0 ? "+" + p.min_price_american : String(p.min_price_american))) + " or better" : "";
const srcName = p => p.fair_source === "pinnacle" ? "Pinnacle" : titleCase(String(p.fair_source || "").replace("_", " ")) + " Books";

// ---- status, portfolio, warnings: the full strip on desktop; a concise strip plus an expandable summary on phones
function dataState() {
  const age = scanAgeMin();
  if (degraded()) return ["bad", "Refresh failed"];
  if (!S.status?.last_scan) return ["warn", "No scan yet"];
  if (age != null && age > 120) return ["stale", `${ageText(age)} Ago`];
  return ["", titleCase(ago(age))];
}
function portfolioCards() {
  const pf = S.board?.portfolio || {}; const st = S.status || {}; const bank = pf.bankroll ?? st.bankroll;
  return `<div class="pstrip" role="group" aria-label="Portfolio and data status">
    <div class="pc lead ${pf.remaining != null && pf.remaining <= 0 ? "warn" : ""}" title="The total exposure limit, less what is really at risk and what this board would add"><div class="k">Risk headroom</div><div class="v">${pf.exposure_unknown ? "Unknown" : money(pf.remaining ?? 0)}</div><div class="s">of ${money(pf.caps?.total ?? 0)}</div></div>
    <div class="pc" title="Money really at risk: the pending bets in your journal${pf.scopes?.paper?.n ? `. Paper orders (${money(pf.scopes.paper.total)}) are kept apart and use none of it` : ""}"><div class="k">Logged risk</div><div class="v">${pf.exposure_unknown && pf.open == null ? "Unknown" : money(pf.open ?? 0)}</div><div class="s">${pf.exposure_unknown && pf.open == null ? "Could not be read" : `${pf.open_positions || 0} pending`}</div></div>
    <div class="pc"><div class="k">Bankroll</div><div class="v">${money(bank)}</div><div class="s">1u ${money(st.user?.unit_size)}</div></div>
  </div>`;
}
function mobileStrip() {
  const ds = dataState(); const mode = S.status?.last_mode || S.status?.mode || "";
  const pf = S.board?.portfolio || {}; const cur = S.board?.current_counts || {};
  return (ds[0] || S.scanErrors?.length ? `<div class="mstrip ${ds[0]}" role="group" aria-label="Environment and data status"><span>Scan ${esc(ds[1])}</span>${S.scanErrors?.length ? `<span class="warn">${S.scanErrors.length} Warning${S.scanErrors.length === 1 ? "" : "s"}</span>` : ""}${ds[0] === "stale" || ds[0] === "warn" ? `<button class="btn link" style="padding:0;margin-left:auto" ${act("scan.run")}>Scan now</button>` : ""}</div>` : "") + `
    <details class="psum"><summary><span>Bankroll <b>${money(pf.bankroll ?? S.status?.bankroll)}</b></span><span>Risk headroom <b>${pf.exposure_unknown ? "Unknown" : money(pf.remaining ?? 0)}</b></span><span class="o">Details</span></summary>${portfolioCards()}${rescanBanner()}</details>`;
}

// ---- the venue scope: which venues count toward the plan. Changing it re-reads the last scan's stored prices; no request leaves the machine.
const SCOPE_TIP = {us_markets: "Prediction markets and exchanges open to US customers", us_all: "US sportsbooks, prediction markets and exchanges", my_books: "The venues you chose in Settings", all: "Every venue the scan saw"};
function scopeBar() {
  const list = S.board?.available_scopes || []; if (!list.length) return "";
  return `<div class="toolbar scope" role="group" aria-label="Venue scope">
    <div class="seg" role="group" aria-label="Venues counted toward the plan">${list.map(s => `<button type="button" aria-pressed="${S.board.scope === s.key}" title="${esc(SCOPE_TIP[s.key] || s.label)}. Re-read from the last scan (0 API credits)." ${act("opp.scope", s.key)}>${esc(sentence(s.label))}</button>`).join("")}</div></div>`;
}
function capNotice(all) {
  const n = all.filter(p => (p.current?.reasons || p.reason_codes || []).includes("exposure_limit")).length;
  if (!n && !O.capRows) return "";
  const cap = S.board?.portfolio?.caps?.total;
  return `<div class="warnbox" role="status">${n ? `${n} contract${n === 1 ? " is" : "s are"} paused by the ${money(cap ?? 0)} simulated risk cap. Switch the venue scope, or ` : "Showing only the rows the simulated plan is spent on. "}<button type="button" class="btn link" style="padding:0" aria-pressed="${O.capRows}" ${act("opp.capRows")}>${O.capRows ? "show every row" : "show the rows using the cap"}</button>.</div>`;
}
function tourStrip() { return ""; }      // the one-line tour was taken out on 2 December 2026 (owner)

// Simple (the default) keeps four columns; Pro is the full table. The choice is the reader's and is remembered.
const simple = () => (prefs().deskMode || "simple") === "simple";
on("opp.mode", k => { setPref("deskMode", k); O.rendered = false; emit(); });
function toolbar(all) {
  const venues = [...new Set(all.flatMap(p => (p.all_venues || []).map(v => v.venue)))].sort();
  const nE = all.filter(playable).length, nX = all.filter(p => scopeOf(p) === "expired").length;
  const eligLabel = isDemo() ? `Research only · ${nE}` : `Eligible · ${nE}`;
  // Watch is what is still being watched; an expired pick is a record of the last scan and has its own list, shown when there is one
  const segs = [["eligible", eligLabel], ["watch", `Watch · ${all.length - nE - nX}`], ...(nX || O.filter === "expired" ? [["expired", `Expired · ${nX}`]] : []), ["all", "All"]];
  const nSec = [O.q.trim(), O.market, O.venue].filter(Boolean).length;
  return `<div class="toolbar" role="group" aria-label="Filters">
    <div class="seg" role="group" aria-label="Status filter">${segs.map(([k, l]) => `<button type="button" aria-pressed="${O.filter === k}" ${act("opp.filter", k)}>${l}</button>`).join("")}</div>
    <button type="button" class="btn ghost sm filters-m" ${act("opp.filters")} aria-haspopup="dialog">Filters${nSec ? ` <span class="chip acc" style="padding:1px 7px">${nSec}</span>` : ""}</button>
    <div class="secondary flex" style="gap:8px">${secondaryFilters(venues)}</div>
    <span class="grow"></span>
    ${simple() ? "" : `<label class="switch small hide-m"><input type="checkbox" data-change="opp.col" data-arg='"tier"' ${O.cols.tier ? "checked" : ""}>Tier</label>
    <label class="switch small hide-m"><input type="checkbox" data-change="opp.col" data-arg='"move"' ${O.cols.move ? "checked" : ""}>Move</label>`}
    <div class="seg hide-m" role="group" aria-label="Table detail">${[["simple", "Simple", "Four columns: contract, best price, fair value, edge and stake"], ["pro", "Pro", "Every column: venue, size, quote age, status"]].map(([k, l, t]) => `<button type="button" aria-pressed="${simple() === (k === "simple")}" title="${t}" ${act("opp.mode", k)}>${l}</button>`).join("")}</div>
    <button id="newrank" class="chip acc" hidden ${act("opp.refresh")}>New ranking available · Refresh</button></div>`;
}
// Simple shows the scope tabs and the search; the two dropdowns and saved views join in Pro, or while one of them is filtering.
const proOnly = () => simple() && !O.market && !O.venue ? "pro-only" : "";
const secondaryFilters = venues => `<input type="search" placeholder="Search team, Selection, Venue" value="${esc(O.q)}" aria-label="Search" data-input="opp.q" style="min-width:200px">
    <select class="${proOnly()}" aria-label="Market" data-change="opp.market"><option value="">All markets</option>${["h2h", "spreads", "totals"].map(m => `<option value="${m}" ${O.market === m ? "selected" : ""}>${esc(mktLabel(S.league === "all" ? "" : S.league, m))}</option>`).join("")}</select>
    <select class="${proOnly()}" aria-label="Venue" data-change="opp.venue"><option value="">All venues</option>${venues.map(v => `<option value="${esc(v)}" ${O.venue === v ? "selected" : ""}>${esc(bookName(v))}</option>`).join("")}</select>
    <div class="views ${proOnly()}" role="group" aria-label="Saved views">${O.views.map((v, i) => `<button class="chip outline" ${act("opp.view", i)}>${esc(v.name)}</button>`).join("")}<button class="btn link" ${act("opp.saveView")}>Save view</button></div>`;

// ---- the list (full table, or the compact one beside the Lens) and the phone cards
function table(ps, compact) {
  // a heading names its unit once, under the label, so no cell has to; aria-sort only where the column really sorts
  const th = (key, label, cls = "", unit = "", tip = "") => `<th scope="col" class="${cls}"${tip ? ` title="${tip}"` : ""} ${key ? `aria-sort="${O.sort === key ? (O.dir > 0 ? "ascending" : "descending") : "none"}"` : ""}>${key ? `<button type="button" ${act("opp.sort", key)}>${label}</button>` : label}${unit ? `<span class="unit">${unit}</span>` : ""}</th>`;
  const showSize = ps.some(p => p.best_venue && p.best_venue.raw_price != null);      // a sportsbook publishes no size: the column is there only when a listed venue does
  const easy = !compact && simple();
  const allPin = ps.length > 0 && ps.every(p => p.fair_source === "pinnacle");      // one source for every row: the heading names it once
  const head = compact
    ? `${th("", "Contract")}${th("", "Price")}${th("ev", "Net EV", "num")}${th("", "Status")}`
    : easy ? `${th("time", "Contract", "", "", "Sorts by kickoff")}${th("", "Best price", "num", "", "Best price in scope, with its venue and quote age")}${th("fair", allPin ? "Pinnacle no-vig" : "No-vig", "num", "", "Fair value: the no-vig probability")}${th("ev", "Net EV", "num", "", "After fees, with the suggested stake or why there is none")}`
    : `${O.cols.tier ? th("", "Tier") : ""}${th("time", "Contract", "", "", "Sorts by kickoff")}${th("", "Venue")}${th("", "Price", "num", "odds")}${showSize ? th("size", "Size", "num", "shares") : ""}${th("fair", "No-Vig", "num", "probability")}${th("ev", "Net EV", "num", "% Of stake")}${th("stake", "Stake", "num", "$ · % Of bankroll")}${th("age", "Quote age")}${O.cols.move ? th("score", "Move", "num", "0 to 100") : ""}${th("", "Status")}`;
  const row = p => {
    const sel = O.open === p.selection_key;
    const evCls = p.best_venue ? (p.ev > 0 ? "pos" : (p.ev < 0 ? "neg" : "")) : "";
    const needs = p.min_price_american != null ? "needs " + esc(minus(p.min_price_american > 0 ? "+" + p.min_price_american : String(p.min_price_american))) + " or better" : "";
    const evc = `<td class="num ${evCls}" data-cell><b>${priced(p) ? minus(evPct(p.ev)) : "Unavailable"}</b><span class="sub">${priced(p) ? "Edge " + minus(ptsH(p.edge)) : (p.best_venue ? "not priced" : needs)}</span></td>`;
    // Simple: the edge takes its colour only when a stake stands behind it; a blocked row says why in words
    const x = p.best_venue || p.best_anywhere, ok = actionable(p) && p.stake > 0;
    const cells = easy
      ? `${contractCell(p, false)}<td class="num" data-cell>${x && x.decimal > 1 ? `<b>${x.raw_price != null ? "$" + Number(x.raw_price).toFixed(2) : minus(amer(x.decimal))}</b>` : `<span class="muted">Unavailable</span>`}<span class="sub"${x ? ` title="${esc(x.name || bookName(x.venue))}"` : ""}>${x ? (p.best_venue ? srcAge(p) : esc(bookShort(x.venue)) + " · not in scope") : "no venue"}</span></td><td class="num" title="No-vig probability from ${esc(srcName(p))}"><b>${pct(p.fair_prob)}</b>${allPin ? "" : `<span class="sub">${esc(srcName(p))}</span>`}</td><td class="num" data-cell><b class="${ok ? evCls : ""}">${priced(p) ? minus(evPct(p.ev)) : "Unavailable"}</b><span class="sub">${ok ? "stake " + stakeTxt(p.stake) : esc(whyNoStake(p))}</span></td>`
      : compact
      ? `${contractCell(p, false)}<td data-cell>${priceCell(p, true)}</td><td class="num ${evCls}" data-cell><b>${priced(p) ? minus(evPct(p.ev)) : "Unavailable"}</b><span class="sub" style="color:var(--t2)">${noStake(p) ? "no stake" : "stake " + stakeTxt(p.stake)}</span></td><td>${eligChip(p)}</td>`
      : `${O.cols.tier ? `<td><span class="tier ${esc(p.tier)}">${esc(p.tier)}</span></td>` : ""}${contractCell(p, true)}${venueCell(p)}${quoteCell(p)}${showSize ? sizeCell(p) : ""}<td class="num"><b>${pct(p.fair_prob)}</b><span class="sub">${esc(srcName(p))}</span></td>${evc}${stakeCellFull(p)}${ageCellFull(p)}${O.cols.move ? `<td class="num"><span class="score sm ${p.psr >= 85 ? "EXCEPTIONAL" : (p.psr >= 80 ? "ELITE" : (p.psr >= 65 ? "STRONG" : ""))}">${p.psr.toFixed(0)}</span></td>` : ""}<td class="st">${slot("opp.row", p)}${eligChip(p)}${needsWhy(p) ? `<span class="sub why">${needsWhy(p)}</span>` : ""}</td>`;
    // the row stays a click target and keeps programmatic focus (tabindex -1); the keyboard's stop is the disclosure button in its first cell
    return `<tr class="clickable ${sel ? "sel" : ""}" tabindex="-1" data-key="${esc(p.selection_key)}" aria-selected="${sel}" ${act("opp.open", p.selection_key)}>${cells}</tr>`;
  };
  const nAll = (S.board?.picks || []).filter(p => inLeague(p.event.sport)).length;
  const planned = S.board?.portfolio?.planned ?? 0;
  const caption = `<caption class="${compact ? "sr-only" : ""}" title="One matched contract per row">${ps.length} of ${nAll} contract${nAll === 1 ? "" : "s"}${planned > 0 ? ` · suggested stakes total ${money(planned)}, none of it at risk` : ""}${isDemo() ? ` · <b>Sample data</b>` : ""}</caption>`;
  return `<div class="card flush lit hide-m"><div class="tblwrap" tabindex="0" role="region" aria-label="Contracts table, scrolls sideways when narrow"><table class="tbl desk ${compact ? "compact" : ""}" aria-label="Opportunities">${caption}<thead><tr>${head}</tr></thead><tbody>${ps.map(row).join("")}
      ${ps.length ? "" : `<tr><td colspan="12" class="empty">${emptyText()}</td></tr>`}
    </tbody></table></div></div>`;
}
const cards = (ps, evs) => `<div class="opp-cards show-m">${ps.map(p => `<div class="ocw"><button class="game lit ${O.open === p.selection_key ? "sel" : ""}" aria-haspopup="dialog" data-key="${esc(p.selection_key)}" ${act("opp.open", p.selection_key)}>
      <div class="gh"><span class="lg" title="${esc(mktLabel(p.event.sport, p.market))} · ${esc(SPORT_NAMES[p.event.sport])} · ${esc(when(p.event.commence))}">${esc(abbr(p.event.away))} @ ${esc(abbr(p.event.home))}</span>${O.filter === "eligible" && !degraded() ? "" : eligChip(p)}</div>
      <div class="flex between" style="flex-wrap:nowrap;gap:8px"><div class="grow"><div style="font-weight:600;font-size:var(--fs-16)">${esc(selText(p))}</div><div class="sub">${esc(mktLabel(p.event.sport, p.market))} · ${esc(when(p.event.commence))}</div></div><span data-cell>${priceCell(p, true)}</span></div>
      <div class="flex" style="margin-top:10px;gap:14px"><span class="small ${p.ev > 0 ? "pos" : "neg"}" data-cell>EV <b>${priced(p) ? evPct(p.ev) : "Unavailable"}</b></span>${actionable(p) && p.stake > 0 ? `<span class="small" data-cell>Stake <b>${stakeTxt(p.stake)}</b></span>` : ""}${ageCell(p, true)}${needsWhy(p) ? `<span class="small muted">${needsWhy(p)}</span>` : ""}</div>
    </button>${slot("opp.card", p)}</div>`).join("") || (evs.length ? `<div class="card empty">${emptyText()}</div>` : "")}</div>`;
/** Why the list is empty, in the words of the actual blocking reasons on the board (never "failed the price test" when the cap or the book is the constraint). */
function emptyText() {
  const all = (S.board?.picks || []).filter(p => inLeague(p.event.sport));
  if (!all.length) return "No contracts on the board.";
  // contracts exist and the filters hide them all: say that, with the way back (never "no data")
  if (O.filter !== "eligible" || O.q.trim() || O.market || O.venue) return `<b>No contracts match your active filters</b><div style="margin-top:8px"><button type="button" class="btn ghost sm" ${act("opp.reset")}>Reset filters</button></div>`;
  const counts = {}; all.filter(p => !playable(p)).forEach(p => { const r = (p.current?.reasons || p.reason_codes || [])[0]; if (r) counts[r] = (counts[r] || 0) + 1; });
  const top = Object.entries(counts).sort((a, b) => b[1] - a[1]).slice(0, 3).map(([k, n]) => `${esc(REASON_SHORT[k] || k.replace(/_/g, " "))} (${n})`).join(", ");
  const allGone = all.every(p => scopeOf(p) === "expired");      // nothing left to watch: the way on is the last scan's record
  return `<b>No eligible bets</b>${top ? `<span class="sub">${top}</span>` : ""}<div style="margin-top:8px"><button class="btn ghost sm" ${act("opp.filter", allGone ? "expired" : "watch")}>${allGone ? "Review last scan" : "View watch list"}</button></div>`;
}

/** The free tier's line: how many signals are waiting out their 15 minutes. Nothing when the desk is not delayed. */
const delayNote = () => { const d = S.board?.delayed; return d ? `<div class="card soft small" role="status"><b>Free tier:</b> signals appear ${Number(d.minutes)} minutes after they are made. ${d.held ? `${Number(d.held)} ${d.held === 1 ? "signal is" : "signals are"} waiting${d.next_release ? `, the next one until ${esc(when(d.next_release))}` : ""}.` : "None is waiting now."}</div>` : ""; };
export function renderOpportunities(root) {
  const wantFilter = S.route.params.filter;
  if (wantFilter && ["eligible", "watch", "expired", "all"].includes(wantFilter)) { O.filter = wantFilter; O.rendered = false; delete S.route.params.filter; const u = new URLSearchParams(location.hash.split("?")[1] || ""); u.delete("filter"); history.replaceState(null, "", "#/opportunities" + (u.toString() ? "?" + u : "")); }
  if (S.errors.board && !S.board) { root.innerHTML = `<div class="errbox" role="alert">${esc(S.errors.board)} <button class="btn ghost sm" ${act("reload")}>Retry</button></div>`; return; }
  if (!S.board) { root.innerHTML = noScan(); return; }
  const investigating = document.querySelector("#drawer-root [role=dialog]") || (O.open && document.getElementById("lens"));
  if (investigating && O.rendered) {   // never reorder under someone's eyes: only the summary and the "new ranking" control update
    O.pendingRefresh = true; const n = root.querySelector("#newrank"); if (n) n.hidden = false;
    const old = root.querySelector(".since"); const html = sincePanel(); if (old) old.outerHTML = html; else { const tb = root.querySelector(".opp-controls") || root.querySelector(".toolbar"); if (tb) tb.insertAdjacentHTML("beforebegin", html); }
    return; }
  O.pendingRefresh = false;
  const listScroll = root.querySelector(".lens-list")?.scrollTop || 0;
  const all = (S.board.picks || []).filter(p => inLeague(p.event.sport));
  const evs = (S.events || []).filter(e => inLeague(e.event.sport));
  const ps = rows();
  const lensMode = O.open && !isMobile() && all.some(p => p.selection_key === O.open);
  const list = lensMode ? `<div class="lens-layout" style="--lensw:${O.lensW}%"><div class="lens-list">${table(ps, innerWidth < 2200)}</div><div style="position:relative;min-width:0"><div class="lens-resize" role="separator" aria-orientation="vertical" aria-label="Resize the list" aria-valuenow="${Math.round(O.lensW)}" aria-valuemin="24" aria-valuemax="60" tabindex="0" title="Drag, or use the arrow keys"></div><div class="lens lit focus" id="lens" tabindex="-1" aria-label="Iridium lens"></div></div></div>`
    : table(ps, false) + cards(ps, evs);
  root.innerHTML = slot("opp.top") + (isMobile() ? mobileStrip() + degradedBanner() : demoBanner() + rescanBanner() + portfolioCards() + slot("opp.risk")) + delayNote() + sincePanel() + tourStrip() + capNotice(all) + `<div class="opp-controls">${scopeBar()}${toolbar(all)}</div>` + (evs.length ? list : leagueEmpty());
  O.rendered = true; persist();
  if (lensMode) { const ll = root.querySelector(".lens-list"); if (ll) ll.scrollTop = listScroll; mountLens(document.getElementById("lens"), O.open); }
  flashChanged(root);
  const want = S.route.params.open;
  if (want) { delete S.route.params.open; const u = new URLSearchParams(location.hash.split("?")[1] || ""); u.delete("open"); history.replaceState(null, "", "#/opportunities" + (u.toString() ? "?" + u : "")); setTimeout(() => openPick(want), 0); }
}

// ---- selection: the detail panel beside the list (a full-screen sheet on phones)
function markSelected(key) {
  document.querySelectorAll("#page [data-key]").forEach(el => { const on_ = el.dataset.key === key; el.classList.toggle("sel", on_); if (el.hasAttribute("aria-selected")) el.setAttribute("aria-selected", on_); const b = el.querySelector(".rowbtn"); if (b) b.setAttribute("aria-expanded", on_); });
}
/** Focus goes back to where the keyboard was: the row's disclosure button when that is what was pressed, the row itself otherwise. */
const viaBtn = () => !!(document.activeElement && document.activeElement.classList && document.activeElement.classList.contains("rowbtn"));
const focusRow = (row, btn) => ((btn && row.querySelector(".rowbtn")) || row).focus({preventScroll: true});
export function openPick(key) {
  const p = (S.board?.picks || []).find(x => x.selection_key === key);
  if (!p) return;
  O.open = key; setFocus(p);
  if (isMobile()) { drawer(`<div class="lens" id="lens" style="position:static;inset:auto;border:0;min-height:0;background:none;box-shadow:none"></div>`, "wide", "Opportunity detail"); mountLens(document.getElementById("lens"), key, {mobile: true}); return; }
  const el = document.getElementById("lens");
  if (el) { markSelected(key); mountLens(el, key); announce(`${selText(p)} selected`); return; }
  const hadFocus = !!(document.activeElement && document.activeElement.closest && document.activeElement.closest("#page [data-key]")); const btn = viaBtn();
  O.rendered = false; const y = window.scrollY; emit(); window.scrollTo({top: y});
  const panel = document.getElementById("lens"); if (panel) { panel.classList.add("open"); const row = document.querySelector(`#page [data-key="${CSS.escape(key)}"]`); if (row) { if (hadFocus) focusRow(row, btn); row.scrollIntoView({block: "nearest"}); } }
  announce("Detail panel opened");
}
/** The selection the rest of the workspace follows (Markets, Research and the Record Bet dialog pick it up). */
const setFocus = p => setFocusCore({key: p.selection_key, eventId: p.event.id, market: p.market, side: p.side, label: selText(p), sub: `${abbr(p.event.away)} @ ${abbr(p.event.home)}`, sport: p.event.sport});
function closePanel(returnFocus = true) {
  const key = O.open; const btn = viaBtn(); O.open = null; O.rendered = false;
  const y = window.scrollY; emit(); window.scrollTo({top: y});
  if (returnFocus && key) { const row = document.querySelector(`#page [data-key="${CSS.escape(key)}"]`); if (row) { row.classList.add("sel"); row.setAttribute("aria-selected", "true"); focusRow(row, btn); } }   // the row stays marked so the place in the list is kept
  announce("Detail panel closed");
}

on("opp.filter", k => { O.filter = k; O.rendered = false; emit(); });
on("opp.scope", async k => {
  const was = prefs().boardScope; setPref("boardScope", k);
  try { S.board = await api(boardUrl()); S.lastOk.board = Date.now(); delete S.errors.board; }
  catch (e) { setPref("boardScope", was); toast("The board could not be re-read for that scope: " + e.message, true); return; }
  O.capRows = false; O.rendered = false; emit();
  const label = (S.board.available_scopes || []).find(s => s.key === S.board.scope)?.label || k; 
  announce(`Venue scope ${label}. The board was re-read from the last scan; no credits used.`);
});
on("opp.capRows", () => { O.capRows = !O.capRows; if (O.capRows) O.filter = "all"; O.rendered = false; emit(); });
on("opp.tourOff", () => { setPref("oppTourDismissed", true); O.rendered = false; emit(); });
on("opp.sort", k => { if (O.sort === k) O.dir *= -1; else { O.sort = k; O.dir = k === "time" ? 1 : -1; } O.rendered = false; emit(); });   // kickoff starts with the next game; every figure with its largest
on("opp.q", (a, el) => { O.q = el.value; const root = document.getElementById("page"); if (S.route.page !== "opportunities") return; const inSheet = !!el.closest("#modal-root"); const pos = el.selectionStart; O.rendered = false; renderOpportunities(root); if (!inSheet) { const n = root.querySelector("input[type=search]"); if (n) { n.focus(); try { n.setSelectionRange(pos, pos); } catch (e) {} } } });
on("opp.market", (a, el) => { O.market = el.value; O.rendered = false; emit(); });
on("opp.venue", (a, el) => { O.venue = el.value; O.rendered = false; emit(); });
on("opp.col", (c, el) => { O.cols[c] = el.checked; persist(); O.rendered = false; emit(); });
on("opp.filters", () => { const all = (S.board?.picks || []).filter(p => inLeague(p.event.sport)); const venues = [...new Set(all.flatMap(p => (p.all_venues || []).map(v => v.venue)))].sort();
  modal(`<div class="grab" aria-hidden="true"></div><div class="flex between"><h2 style="margin:0">Filters</h2>${closeBtn()}</div><div class="stack" style="margin-top:12px">${scopeBar()}${secondaryFilters(venues)}<button class="btn" ${act("modal.close")}>Done</button></div>`, "sheet", "Filters"); });
on("opp.saveView", () => { modal(`<div class="flex between"><h2 style="margin:0">Save this view</h2>${closeBtn()}</div><form class="form" data-submit="opp.saveViewSubmit"><label class="f" style="grid-column:1/-1">Name<input name="name" required autofocus placeholder="e.g. NFL totals at my books"></label><div style="grid-column:1/-1;display:flex;justify-content:flex-end;gap:10px"><button type="button" class="btn ghost" ${act("modal.close")}>Cancel</button><button class="btn">Save</button></div></form>`, "narrow", "Save view"); });
on("opp.saveViewSubmit", d => { O.views = O.views.filter(v => v.name !== d.name).concat([{name: d.name, filter: O.filter, sort: O.sort, dir: O.dir, q: O.q, market: O.market, venue: O.venue, league: S.league}]).slice(-8); persist(); closeDialogs("modal"); toast(`View "${d.name}" saved.`); O.rendered = false; emit(); });
export function applyView(v) { if (!v) return; Object.assign(O, {filter: v.filter, sort: v.sort, dir: v.dir, q: v.q || "", market: v.market || "", venue: v.venue || ""}); O.rendered = false; if (v.league && v.league !== S.league) { go("opportunities", [], {league: v.league === "all" ? null : v.league}); } else if (S.route.page !== "opportunities") go("opportunities"); else emit(); }
on("opp.view", i => applyView(O.views[i]));
on("opp.refresh", () => { O.rendered = false; emit(); });
on("reload", () => { location.reload(); });
on("opp.open", key => openPick(key));
// the row's disclosure button: opens the detail, and closes it when pressed on the row that is already open
on("opp.toggle", key => { if (O.open === key && document.getElementById("lens") && !isMobile()) closePanel(true); else openPick(key); });
on("opp.reset", () => { Object.assign(O, {filter: "all", q: "", market: "", venue: "", rendered: false}); emit(); announce("Filters reset"); });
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
  e.preventDefault(); focusRow(next, viaBtn()); next.scrollIntoView({block: "nearest"});
}, true);   // capture: a dialog's own Escape (closed by the bubbling handlers) must not also close the panel
/** The contracts list's own keys, called from the app's key handler when no field or dialog has the keyboard: J and K (and the
 *  arrows, before any row has focus) move between rows, M pins or unpins the row in the comparison dock, R opens Record Bet
 *  filled in from it. Enter on a row already opens its detail. Returns true when the key was used. */
export function oppKeys(e) {
  const k = e.key.length === 1 ? e.key.toLowerCase() : e.key;
  if (!["j", "k", "m", "r", "ArrowDown", "ArrowUp"].includes(k)) return false;
  const list = [...document.querySelectorAll("#page [data-key]")].filter(r => r.offsetParent !== null); if (!list.length) return false;
  const cur = document.activeElement && document.activeElement.closest ? document.activeElement.closest("#page [data-key]") : null;
  const i = cur ? list.indexOf(cur) : -1;
  if (k === "ArrowDown" || k === "ArrowUp" || k === "j" || k === "k") {
    if (i >= 0 && k.startsWith("Arrow")) return false;                       // on a row the arrows are already handled above
    const down = k === "j" || k === "ArrowDown"; const next = i < 0 ? (down ? list[0] : null) : list[i + (down ? 1 : -1)];
    if (!next) return i >= 0;
    e.preventDefault(); focusRow(next, viaBtn()); next.scrollIntoView({block: "nearest"}); return true;
  }
  const p = (S.board?.picks || []).find(x => x.selection_key === (cur ? cur.dataset.key : O.open)); if (!p) return false;
  e.preventDefault();
  if (k === "m") togglePin({type: "opp", key: p.selection_key, label: selText(p), sub: `${p.event.away} @ ${p.event.home}`}); else logPick(p.event.id, p.market, p.side);
  return true;
}
on("opp.explain", async key => {
  toast("Pressure-testing it from the evidence packet…");
  const r = await (await import("../core.js")).post("/api/explain", {selection_key: key});
  const pt = r.pressure;      // thesis, strongest counterargument, what would change the call: always in that order (engine/analyst.py)
  modal(`<div class="flex between"><h2 style="margin:0">Pressure-test this bet</h2>${closeBtn()}</div><div class="muted small" style="margin:4px 0 10px">${esc(r.source)}</div>
    ${pt ? `<ol class="ptest"><li><b>Thesis</b><span>${esc(pt.thesis)}</span></li><li><b>Strongest counterargument</b><span>${esc(pt.counter)}</span></li><li><b>What would change the call</b><span>${pt.change.length ? `<ul>${pt.change.map(c => `<li>${esc(c)}</li>`).join("")}</ul>` : "Nothing in the inputs."}</span></li></ol><h3 style="margin:14px 0 6px">The rest of the evidence</h3>` : ""}
    <div class="explain">${esc(pt ? r.detail : r.text)}</div><div style="margin-top:8px">${copyBtn(r.text, "Copy analysis", "Analysis copied")}</div>
    <details style="margin-top:12px"><summary class="small muted" style="cursor:pointer">Inputs (${r.packet.items.length}) and unknowns</summary><div class="tblwrap" style="margin-top:8px"><table class="tbl compact"><thead><tr><th>Id</th><th>Kind</th><th>Value</th><th>Source</th><th>Time</th></tr></thead><tbody>${r.packet.items.map(i => `<tr><td><b>${esc(i.id)}</b></td><td>${esc(i.kind)}</td><td class="small">${esc(typeof i.value === "object" ? JSON.stringify(i.value) : String(i.value))}${i.note ? `<span class="sub">${esc(i.note)}</span>` : ""}</td><td class="small">${esc(i.source || "")}</td><td class="small">${esc(i.ts ? stamp(i.ts) : "")}</td></tr>`).join("")}</tbody></table></div><div class="warn small" style="margin-top:8px">Unknown: ${esc((r.packet.unknowns || []).join("; "))}</div></details>`, "", "Analyst explanation");
});
// Lens panel size: drag the separator or use the arrow keys; remembered
(function resize() {
  let drag = null;
  const setW = w => { O.lensW = Math.max(24, Math.min(60, Math.round(w))); const lay = document.querySelector(".lens-layout"); if (lay) { lay.style.setProperty("--lensw", O.lensW + "%"); lay.querySelector(".lens-resize")?.setAttribute("aria-valuenow", O.lensW); } };
  document.addEventListener("pointerdown", e => { const h = e.target.closest && e.target.closest(".lens-resize"); if (!h) return; const lay = h.closest(".lens-layout"); drag = {lay, rect: lay.getBoundingClientRect()}; h.setPointerCapture && h.setPointerCapture(e.pointerId); e.preventDefault(); });
  document.addEventListener("pointermove", e => { if (!drag) return; setW(100 * (e.clientX - drag.rect.left) / drag.rect.width); });
  document.addEventListener("pointerup", () => { if (drag) { setPref("lensW", O.lensW); drag = null; } });
  document.addEventListener("keydown", e => { const h = e.target.closest && e.target.closest(".lens-resize"); if (!h) return; if (e.key === "ArrowLeft") setW(O.lensW - 2); else if (e.key === "ArrowRight") setW(O.lensW + 2); else return; e.preventDefault(); setPref("lensW", O.lensW); });
})();
