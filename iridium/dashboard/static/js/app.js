// ============================================================================
// app: shell (left nav, top bar, league bar, mobile bottom nav), routing, scan, boot
// ============================================================================
import {S, SPORTS, SPORT_NAMES, esc, act, when, clock, ageText, api, post, toast, on, onChange, emit, onRoute, route, go, hrefTo, loadAll, loadStatus, loadScan, loadLedger, closeDialogs, LOGO_MARK, announce, applyAppearance, noteRecent, IS_MAC, MOD} from "./core.js";
applyAppearance();                       // before anything renders: glow, motion and density come from the remembered appearance
import {introDone, introLeaving} from "./intro.js";

// The focus ring is for the keyboard. A press of the mouse or a finger marks the page, and the stylesheet then draws no ring;
// a key clears the mark, except a key typed into a field that was clicked.
addEventListener("pointerdown", () => { document.documentElement.dataset.ptr = ""; }, true);
addEventListener("keydown", e => { if (e.key === "Tab" || !e.target.closest?.("input,textarea,select,[contenteditable]")) delete document.documentElement.dataset.ptr; }, true);

/** "N/A" is the absence of a figure. Wherever it stands alone as a value (a tile, a table cell, a detail-panel fact) it is marked .na
 *  and the stylesheet draws it quietly; one pass per frame in which the page, a sheet or a dialog changed. */
function quietUnavailable() {
  const roots = ["page", "drawer-root", "modal-root"].map(id => document.getElementById(id)).filter(Boolean);
  let queued = false;
  const mark = () => { queued = false;
    for (const root of roots) {
      root.querySelectorAll(".na").forEach(el => { if (el.textContent.trim() !== "Unavailable") el.classList.remove("na"); });
      const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT); let n;
      while ((n = w.nextNode())) if (n.nodeValue.length < 16 && n.nodeValue.trim() === "Unavailable" && n.parentElement.childNodes.length === 1) n.parentElement.classList.add("na");
    } };
  const queue = () => { if (!queued) { queued = true; requestAnimationFrame(mark); } };
  roots.forEach(r => new MutationObserver(queue).observe(r, {childList: true, subtree: true, characterData: true}));
  queue();
}
import {initMotion, handoff, isDetail, arrive, returnFocus, returning, swap, swapClick, popDays, countRows} from "./motion.js";
import {diffBoards} from "./since.js";
import {renderDock} from "./compare.js";
import "./cmdk.js";
import {renderHome, H, loadHome} from "./pages/home.js";
import {renderOpportunities, oppKeys} from "./pages/opportunities.js";
import {boardUrl, setShift} from "./core.js";
import {renderMarkets} from "./pages/markets.js";
import {renderResearch, afterRenderResearch, warmGame} from "./pages/research.js";
import {renderPerformance, P, loadPerformance} from "./pages/performance.js";
import {renderJournal, J, loadJournal} from "./pages/journal.js";
import {renderAutopsy} from "./pages/autopsy.js";
import {renderGuard} from "./pages/guard.js";
import {renderRecord, R, loadRecord} from "./pages/record.js";
import {renderSettings, openSetup, scanPrefs} from "./pages/settings.js";
import "./logform.js";
import {slot, run, each} from "./slots.js";
import "./newuser/index.js";
import "./features/index.js";

const ICON = {
  home: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M3 11l9-7 9 7"/><path d="M5 10v10h5v-6h4v6h5V10"/></svg>',
  record: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" aria-hidden="true"><path d="M12 5v14M5 12h14"/></svg>',
  opportunities: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M4 6h16M4 12h16M4 18h10"/></svg>',
  markets: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M3 17l5-6 4 4 5-8 4 5"/></svg>',
  research: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/></svg>',
  performance: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/></svg>',
  journal: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><rect x="4" y="3" width="16" height="18" rx="2"/><path d="M8 8h8M8 12h8M8 16h5"/></svg>',
  settings: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/></svg>',
  guard: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M12 3l8 3v6c0 4.5-3.2 7.8-8 9-4.8-1.2-8-4.5-8-9V6z"/><path d="M12 8v4l2.5 2"/></svg>',
  autopsy: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M3 12h4l3-8 4 16 3-8h4"/></svg>',
  ledger: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M8 12.5l3 3 5-6"/></svg>',   // Track record: a checked record, so the plus sign means only "record a bet"
  more: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="5" cy="12" r="1.5"/><circle cx="12" cy="12" r="1.5"/><circle cx="19" cy="12" r="1.5"/></svg>',
};
const SPORT_ICON = {mlb: "baseball", nfl: "football", ncaaf: "football", soccer: "soccer", wnba: "basketball", nba: "basketball", nhl: "hockey", ncaamb: "basketball", tennis: "tennis"};
const GENERIC = {
  football: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><ellipse cx="12" cy="12" rx="10" ry="6.5" transform="rotate(-35 12 12)"/><path d="M8.5 15.5l7-7"/></svg>',
  baseball: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M6 5.5c2.5 3 2.5 10 0 13M18 5.5c-2.5 3-2.5 10 0 13"/></svg>',
  basketball: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3v18"/></svg>',
  hockey: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M4 4l7 12c.6 1 1.6 1.5 2.7 1.5H19"/><ellipse cx="9" cy="18.5" rx="5" ry="2"/></svg>',
  soccer: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 7l4 3-1.5 4.5h-5L8 10z"/></svg>',
  tennis: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M5.5 6.5c4 1 7 5 6.5 11M18.5 17.5c-4-1-7-5-6.5-11"/></svg>',
  all: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/></svg>',
};
const GO_KEY = {home: "h", opportunities: "o", markets: "m", research: "r", performance: "p", journal: "j", settings: "s", autopsy: "a", guard: "g"};   // G, then the page's letter
const PAGES = {home: "Overview", opportunities: "Opportunities", markets: "All Markets", research: "Research", performance: "Performance", journal: "Bets", settings: "Settings", autopsy: "Execution Review", record: "Closing Line Value", guard: "Session Guard"};
const LEAGUE_PAGES = new Set(["opportunities", "markets", "research"]);
// Four places to go: the market desk, your bets, performance and settings. A name means one thing: the header reads the page's own name.
// (Before: the desk, the record and settings.) Every page lives in one of the first two, one click away on the
// strip under the top bar; each page keeps its own address, so an old bookmark still opens it. A page marked true is in
// its hub but off the lists: Overview still opens from its address, the command menu and G then H.
const GROUPS = [{key: "opportunities", label: "Market desk", short: "Desk", pages: [["opportunities", "Opportunities"], ["markets", "All Markets"], ["research", "Research"], ["home", "Overview", true]]},
  {key: "journal", label: "My bets", short: "Bets", pages: [["journal", "Bets"], ["guard", "Session Guard"]]},
  {key: "performance", label: "Performance", pages: [["performance", "Overview"], ["record", "Closing Line Value"], ["autopsy", "Execution Review"]]}];
const listed = g => g.pages.filter(p => !p[2]);
const groupOf = page => GROUPS.find(g => g.pages.some(([k]) => k === page));
const MOBILE = ["opportunities", "journal", "record", "performance", "settings"];   // desk, bets, Add bet in the centre, performance, settings

function renderNav() {
  const page = S.route.page in PAGES ? S.route.page : "home";
  const group = groupOf(page), here = k => (group ? group.key : page) === k;
  const name = k => { const g = GROUPS.find(g => g.key === k); return g ? g.short || g.label : PAGES[k]; };
  // the sidebar lists every page under its hub, so each is one click away
  const row = ([k, label]) => `<a class="item" href="${hrefTo(k)}" ${k === page ? 'aria-current="page"' : ""}${GO_KEY[k] ? ` title="${label} · G then ${GO_KEY[k].toUpperCase()}" aria-keyshortcuts="g ${GO_KEY[k]}"` : ""}>${k === "record" ? ICON.ledger : ICON[k]}<span>${label}</span></a>`;
  document.querySelector("nav.side .items").innerHTML = GROUPS.map(g => `<div class="navh">${g.label}</div>` + listed(g).map(row).join("")).join("") + `<div class="sep"></div>` + row(["settings", "Settings"]) + navToggle();
  document.getElementById("bottom-nav").innerHTML = MOBILE.map(k => k === "record" ? `<button type="button" class="rec" ${act("log.open", {environment: S.status?.environment || ""})} ><span class="ring">${ICON.record}</span><span>Add bet</span></button>`
    : `<a href="${hrefTo(k)}" ${here(k) ? 'aria-current="page"' : ""}>${ICON[k]}<span>${name(k)}</span></a>`).join("");
  // the strip of pages inside the group; a game's own research page has its back link and needs none
  const sub = document.getElementById("subnav");
  sub.hidden = !group || S.route.parts[0] === "game";
  sub.innerHTML = sub.hidden ? "" : listed(group).map(([k, label]) => `<a href="${hrefTo(k)}" ${k === page ? 'aria-current="page"' : ""}>${label}</a>`).join("");
  document.getElementById("page-title").textContent = S.route.parts[0] === "game" ? "Game research" : PAGES[page];
  document.title = `${PAGES[page]} · Iridium`;
}

function renderLeagueBar() {
  const bar = document.getElementById("league-bar");
  const show = LEAGUE_PAGES.has(S.route.page) && !(S.route.page === "research" && S.route.parts[0] === "game");
  bar.hidden = !show;
  if (!show) return;
  const counts = {}; (S.events || []).forEach(e => counts[e.event.sport] = (counts[e.event.sport] || 0) + 1);
  const scanned = new Set(S.status?.last_sports || []);
  // leagues with no games step behind one More button, unless one of them is the league in view or nothing has games yet
  const quiet = SPORTS.filter(s => S.events && S.events.length && !counts[s] && s !== S.league);
  const shown = moreLeagues ? SPORTS : SPORTS.filter(s => !quiet.includes(s));
  bar.innerHTML = ["all", ...shown].map(s => { const n = s === "all" ? (S.events || []).length : (counts[s] || 0); const off = s !== "all" && S.events && !scanned.has(s);
    const mark = GENERIC[SPORT_ICON[s] || "all"];
    return `<button class="league ${off ? "off" : ""}${rise && quiet.includes(s) ? " rev" : ""}" aria-pressed="${s === S.league}" ${act("league", s)}>${mark}${s === "all" ? "All leagues" : SPORT_NAMES[s]}${S.events ? `<span class="n">${n}</span>` : ""}</button>`; }).join("")
    + (quiet.length ? `<button class="league more" aria-expanded="${moreLeagues}" ${act("league.more")}>${moreLeagues ? "Fewer" : `More · ${quiet.length}`}</button>` : "");
}
let moreLeagues = false, rise = false;                    // rise: the leagues just revealed arrive once, on the click that opened them
on("league.more", () => { moreLeagues = !moreLeagues; rise = moreLeagues; renderLeagueBar(); rise = false; document.querySelector("#league-bar .more")?.focus(); });
on("league", l => { S.league = l; const r = S.route; go(r.page, r.parts, {...r.params, league: l === "all" ? null : l}); });

function renderStatus() {
  const st = S.status;
  const el = document.getElementById("status-chips");
  if (!st) { el.innerHTML = S.errors.status ? `<span class="pill"><span class="dot" style="background:var(--bad)"></span>Server unreachable</span>` : ""; return; }
  const mode = st.last_mode || st.mode;
  el.innerHTML = `<span class="pill ${esc(mode)}"><span class="dot"></span>${esc(mode.toUpperCase())}</span><span class="pill">Last scan · ${st.last_scan ? esc(when(st.last_scan)) : "Never"}</span>${st.credits_remaining ? `<span class="pill${lowCredits ? " low" : ""}"${lowCredits ? ` title="${esc(lowCredits)}"` : ""}>${lowCredits ? '<span class="dot"></span>' : ""}${esc(st.credits_remaining)} credits${lowCredits ? '<span class="sr-only"> (running low)</span>' : ""}</span>` : ""}` + focusChip();
  creditCheck(st);
  if (st.running && !scanning) scanState("Scanning…", true); else if (!st.running && !scanning) scanState("Scan", false);   // the button follows the server's real state
}

/** The selection in focus: one chip in the top bar with a one-step route to each view of it (board, markets, research).
 * Recording it is on the selection itself (the panel, the Markets row, the phone card): the top bar has one Record bet. */
function focusChip() {
  const f = S.focus; if (!f) return "";
  const onBoard = (S.board?.picks || []).some(p => p.selection_key === f.key);
  const page = S.route.page, gameOpen = page === "research" && S.route.parts[1] === f.eventId;
  return `<span class="selchip hide-m" role="group" aria-label="Selection in focus: ${esc(f.label)}, ${esc(f.sub)}" title="${esc(f.label)} · ${esc(f.sub)}">${onBoard ? `<a href="${hrefTo("opportunities", [], {open: f.key})}" ${page === "opportunities" ? 'aria-current="true"' : ""}>Opportunities</a>` : ""}<a href="${hrefTo("markets", [], {sel: f.key})}" ${page === "markets" ? 'aria-current="true"' : ""}>All markets</a><a href="${hrefTo("research", ["game", f.eventId])}" ${gameOpen ? 'aria-current="true"' : ""}>Research</a></span>`;
}
document.addEventListener("iridium:focus", renderStatus);
let scanning = false;
function scanState(text, busy) { const b = document.getElementById("scan-btn"); if (!b) return; b.disabled = busy; b.textContent = text; b.setAttribute("aria-busy", busy ? "true" : "false"); }
// A warning before the problem: the credits pill turns to the warning style when what is left above the reserve would not cover
// two more scans at the current settings. The estimate is the server's own arithmetic over the saved settings (it makes no request
// to the odds provider and spends nothing); it is re-read only when the count or the scan changes.
let lowCredits = "", creditKey = null;
async function creditCheck(st) {
  const key = String(st.credits_remaining) + "|" + (st.scan_id ?? "");
  if (key === creditKey) return;
  creditKey = key;
  let note = "";
  try {
    const e = await api("/api/scan/estimate");
    const per = Number(e.total), left = Number(e.remaining) - Number(e.reserve || 0);
    if (e.remaining != null && per > 0 && left < 2 * per) {
      const n = Math.max(0, Math.floor(left / per));
      note = `${n === 0 ? "Not enough for another scan" : "Enough for about one more scan"} at the current settings: a scan uses about ${per} credits${Number(e.reserve) ? `, and ${Number(e.reserve)} are kept in reserve` : ""}. Narrow the leagues in Settings or wait for the quota to renew.`;
    }
  } catch (err) { note = ""; }
  if (note !== lowCredits) { lowCredits = note; renderStatus(); }
}
async function runScan() {
  const sel = scanPrefs();
  if (!sel.sports.length) { toast("Pick at least one league to scan in Settings.", true); return; }
  if (scanning) return;
  if (!(await run("scan.before", sel))) return;                 // a feature may stop a scan before it starts (js/slots.js)
  scanning = true;
  const prevBoard = S.board, prevEvents = S.events;
  scanState("Scanning…", true); announce("Scan started");
  try {
    const r = await post(`/api/scan?sports=${sel.sports.join(",")}${sel.mode ? "&mode=" + sel.mode : ""}${sel.alert ? "&alert=1" : ""}`);
    scanState("Loading…", true);
    S.scanErrors = r.errors || [];
    S.ledger = null; J.data = null;
    await loadAll();
    const d = diffBoards(prevBoard, S.board, prevEvents, S.events);
    S.sinceScan = d;
    const changes = d ? [d.prices.length && `${d.prices.length} price change${d.prices.length === 1 ? "" : "s"}`, d.eligibility.length && `${d.eligibility.length} eligibility change${d.eligibility.length === 1 ? "" : "s"}`, d.stale.length && `${d.stale.length} stale`, d.research.length && `${d.research.length} research update${d.research.length === 1 ? "" : "s"}`].filter(Boolean).join(", ") : "";
    if (S.status) { creditKey = null; await creditCheck(S.status); }                       // the count just changed: is it low now?
    toast(`Scan complete: ${r.n_events} games, ${r.n_signals} signals, ${r.eligibility?.eligible || 0} eligible${changes ? " · " + changes : (d ? " · nothing changed" : "")}${r.errors?.length ? " · " + r.errors.length + " warnings (see Settings)" : ""}${lowCredits ? " · credits are running low" : ""}`, lowCredits ? "warn" : false);
    announce(`Scan complete. ${r.n_events} games, ${r.eligibility?.eligible || 0} eligible. ${changes || ""}`);
    if (S.route.page === "opportunities" || S.route.page === "home") emit();
  } catch (e) {
    if (e.status === 409 && /credits/i.test(e.message)) { toast(e.message + " The last valid board stays in view; narrow the leagues in Settings or wait for the quota to renew.", true); announce("Scan refused by the credit reserve"); }
    else { toast("Scan failed: " + e.message, true); announce("Scan failed"); }
  }
  scanning = false;
  scanState("Scan", false);
}
on("scan.run", runScan);
// the sidebar opens to its labelled list and closes back to icons; the choice is kept in this browser
const navWide = () => document.documentElement.dataset.nav === "wide";
const navToggle = () => `<button type="button" class="navtog" ${act("nav.toggle")} aria-expanded="${navWide()}" title="${navWide() ? "Collapse" : "Expand"} the sidebar"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 6 6 6-6 6"/></svg><span>${navWide() ? "Collapse" : "Expand"}</span></button>`;
try { if (localStorage.getItem("iridium.nav") === "wide") document.documentElement.dataset.nav = "wide"; } catch (e) {}
on("nav.toggle", () => { const w = !navWide(); if (w) document.documentElement.dataset.nav = "wide"; else delete document.documentElement.dataset.nav; try { localStorage.setItem("iridium.nav", w ? "wide" : "icons"); } catch (e) {}
  // the button is updated where it stands, so the sidebar's own elements can travel between the two widths
  const b = document.querySelector("nav.side .navtog"); if (b) { b.setAttribute("aria-expanded", w); b.title = (w ? "Collapse" : "Expand") + " the sidebar"; b.querySelector("span").textContent = w ? "Collapse" : "Expand"; } });

// the top bar deepens its tint only once content has scrolled under it (at rest it is one lit surface with the page)
(function scrolled() { let last = null; const f = () => { const on_ = window.scrollY > 6; if (on_ !== last) { last = on_; document.documentElement.classList.toggle("scrolled", on_); } }; window.addEventListener("scroll", f, {passive: true}); f(); })();

// proximity glow: Scan brightens as the pointer comes near
(function glow() {
  const targets = [["#scan-btn", 200]];      // 13 December 2026: the logo no longer answers the pointer; Scan still does
  let raf = null, mx = -1e4, my = -1e4;
  const apply = () => { raf = null; for (const [sel, R] of targets) { const el = document.querySelector(sel); if (!el) continue; const b = el.getBoundingClientRect(); const cx = b.left + b.width / 2, cy = b.top + b.height / 2; const dx = Math.max(0, Math.abs(mx - cx) - b.width / 2), dy = Math.max(0, Math.abs(my - cy) - b.height / 2); const d = Math.hypot(dx, dy); const g = Math.max(0, Math.min(1, 1 - d / R)); el.style.setProperty("--g", (g * g).toFixed(3)); } };
  window.addEventListener("pointermove", e => { mx = e.clientX; my = e.clientY; if (!raf) raf = requestAnimationFrame(apply); }, {passive: true});
  window.addEventListener("pointerleave", () => { mx = my = -1e4; apply(); });
})();

let holding = false;             // a page handoff is on its way out: the destination is drawn when it lands, not before
function renderPage() {
  const root = document.getElementById("page");
  if (holding) { renderNav(); renderStatus(); return; }
  renderNav(); renderLeagueBar(); renderStatus();
  const page = S.route.page;
  root.dataset.page = page;                              // the stylesheet can address one page (its sub-text colour)
  if (page !== "autopsy") countRows(null);              // and the Autopsy's role table rises again
  if (page !== "journal") popDays(null);                // leaving the Journal: its calendar arrives again when it is next opened
  const waited = !!root.querySelector(".skpage");      // a placeholder is on screen: when the real page replaces it, it rises in like any arrival
  try {
    if (page === "home") renderHome(root);
    else if (page === "markets") renderMarkets(root);
    else if (page === "research") { renderResearch(root); afterRenderResearch(); }
    else if (page === "performance") renderPerformance(root);
    else if (page === "journal") renderJournal(root);
    else if (page === "settings") renderSettings(root);
    else if (page === "autopsy") renderAutopsy(root);
    else if (page === "record") renderRecord(root);
    else if (page === "guard") renderGuard(root);
    else renderOpportunities(root);
  } catch (e) { console.error(e); root.innerHTML = `<div class="errbox" role="alert">This panel could not be drawn: ${esc(e.message)} <button class="btn ghost sm" ${act("reload")}>Reload</button>${slot("error.foot", e.message, "page")}</div>`; }
  if (waited && lastPage !== null && !root.querySelector(".skpage")) arrive(root);
}
onChange(() => { renderPage(); renderDock(); if (!holding) returnFocus(document.getElementById("page")); });
let lastPage = null;
const scrollMemo = {}; let pendingScroll = null;
const routeKey = r => r.page + "/" + r.parts.join("/");
/** Restore a remembered scroll position once the page has enough content to hold it (async pages fill in after a skeleton). */
function restoreScroll() { if (pendingScroll == null) return; if (document.documentElement.scrollHeight - window.innerHeight >= pendingScroll.y - 2 || ++pendingScroll.tries > 4) { window.scrollTo({top: Math.min(pendingScroll.y, document.documentElement.scrollHeight)}); pendingScroll = null; } }
onRoute(r => { if (lastPage !== null) scrollMemo[lastPage] = window.scrollY;
  const key = routeKey(r);
  // A different page is handed over (motion.js): the navigation answers at once, the old page leaves, then land() draws the new one.
  // The same page (a filter, a tab, a league) and the first paint are drawn straight away, as before.
  if (lastPage === null) { land(r, false); return; }
  if (key === lastPage) { swap(() => land(S.route, false)); return; }      // a tab, a league, a filter: the two states cross-fade
  closeDialogs();
  const detail = isDetail(lastPage, key);
  holding = true; renderNav(); renderStatus();
  handoff([document.getElementById("league-bar"), document.getElementById("page")], detail, () => land(parseRoute(), true, detail));
});
const parseRoute = () => S.route;
function land(r, moved, detail) { holding = false; const first = lastPage === null;      // the first paint arrives in motion too
  closeDialogs(); renderPage(); renderDock();
  const key = routeKey(r); const back = scrollMemo[key] != null && !r.params.open && !r.params.sel && key !== lastPage;
  if (back) { pendingScroll = {y: scrollMemo[key], tries: 0}; restoreScroll(); } else if (key !== lastPage) { pendingScroll = null; window.scrollTo({top: 0}); }   // a tab or filter change on the same page keeps its place
  if (r.page === "research" && r.parts[0] === "game") { const e = (S.events || []).find(x => x.event.id === r.parts[1]); if (e) noteRecent({href: location.hash, label: r.params.player ? `${r.params.player} · ${r.params.team}` : (r.params.team ? `${r.params.team} stats` : `${e.event.away} @ ${e.event.home}`), hint: SPORT_NAMES[e.event.sport] + (r.params.player ? " · player" : (r.params.team ? " · team" : " · game"))}); }
  if (lastPage !== null && key !== lastPage) { const h = document.getElementById("page-title"); if (h) { if (!returning()) h.focus({preventScroll: true}); announce(h.textContent); } }   // keyboard focus lands on the new page's heading (or on the row a game was opened from)
  if (key !== lastPage && lastPage !== null) revalidate(r.page);
  lastPage = key;
  const page = document.getElementById("page");
  returnFocus(page);
  if (moved && !detail) arrive(page); else if (first) introDone().then(() => arrive(page)); }      // the first rise waits for the intro video to leave: it would play unseen under it
onChange(restoreScroll);

// ------------------------------------------------------------------ shown at once, re-read behind the page
// A page that has been read before is drawn from that copy the moment it is opened, and read again behind it; it is redrawn only
// if something changed. The note in the top bar says how long ago the screen last matched the server's record.
const PAGE_DATA = {home: [H, loadHome], journal: [J, loadJournal], performance: [P, loadPerformance], record: [R, loadRecord]};
async function revalidate(page) {
  const d = PAGE_DATA[page];
  if (d) { const [st, load] = d; if (!st.data || st.loading) return; const before = JSON.stringify(st.data); await load(); if (S.route.page === page && JSON.stringify(st.data) !== before) { emit(); each("page.changed", page); } return; }
  if (S.board && Date.now() - (S.lastOk.board || 0) > 5000 && !document.querySelector("#drawer-root [role=dialog], #modal-root [role=dialog]")) {
    try { const before = JSON.stringify(S.board); S.board = await api(boardUrl()); S.lastOk.board = Date.now(); delete S.errors.board; if (S.route.page === page && JSON.stringify(S.board) !== before) { emit(); each("page.changed", page); } } catch (e) {}
  }
}
/** Read a page's data ahead of the click, once the pointer or keyboard focus has settled on its link. Only this machine's own
 *  record is read: nothing that reaches a data provider or spends a credit. */
function warm(href) {
  const parts = href.replace(/^#\/?/, "").split("?")[0].split("/").filter(Boolean), page = parts[0] || "home";
  const d = PAGE_DATA[page];
  if (d) { const [st, load] = d; if (!st.data && !st.loading && !st.error && S.status) load().then(() => { if (S.route.page === page) emit(); }); return; }
  if (page === "research" && parts[1] === "game" && parts[2]) warmGame(parts[2]);
}
(function prefetch() {
  let t = 0, last = null;
  const settle = e => { const a = e.target instanceof Element && e.target.closest('a[href^="#/"]'); if (!a || a === last) return; last = a; clearTimeout(t); t = setTimeout(() => warm(a.getAttribute("href")), e.type === "pointerover" ? 90 : 0); };
  document.addEventListener("pointerover", settle, {passive: true});
  document.addEventListener("focusin", settle);
  document.addEventListener("touchstart", settle, {passive: true});
  document.addEventListener("pointerout", e => { if (e.target instanceof Element && e.target.closest('a[href^="#/"]') === last) { last = null; clearTimeout(t); } }, {passive: true});
})();
function renderSynced() {
  const el = document.getElementById("synced"); if (!el) return;
  const at = S.syncedAt; if (!at) { el.hidden = true; return; }
  const s = Math.max(0, Math.round((Date.now() - at) / 1000)), late = s > 150;
  const ago_ = s < 5 ? "just now" : (s < 60 ? s + "s ago" : Math.round(s / 60) + " min ago");
  el.hidden = !late; el.classList.toggle("late", late);      // said only when a re-read did not get through: Last scan beside it already gives the time
  el.querySelector("span").textContent = "Synced " + ago_;
  el.title = `This screen last matched Iridium's record ${ago_}. Prices are as of the last scan.` + (late ? " The last re-read did not get through." : "");
}
setInterval(renderSynced, 5000);
/** One re-read of what the open page shows: a new scan reloads everything; otherwise the board is re-read so the status overlay keeps
 *  ageing (kickoff, freshness). Runs every minute, and at once when the window comes back into view after half a minute away. */
async function refresh() {
  const before = S.status?.last_scan; await loadStatus();
  if (S.status?.last_scan !== before) { await loadScan(); emit(); renderSynced(); return; }
  renderStatus();
  if (S.board && !document.querySelector("#drawer-root [role=dialog], #modal-root [role=dialog]")) { try { S.board = await api(boardUrl()); S.lastOk.board = Date.now(); if (S.route.page === "opportunities" || S.route.page === "home") emit(); } catch (e) {} }
  // the games list re-reads its own clock (which games have started) when nobody is typing in it; no request is made
  if (S.route.page === "research" && !S.route.parts.length && !(document.activeElement && document.activeElement.matches("input, select, textarea"))) emit();
  renderSynced();
}
const cameBack = () => { if (!document.hidden && S.syncedAt && Date.now() - S.syncedAt > 30000) refresh(); };
document.addEventListener("visibilitychange", cameBack); addEventListener("focus", cameBack);

// ------------------------------------------------------------------ keys: G then a letter goes to a page, / opens the command menu
(function keys() {
  let armed = 0;
  const BY_KEY = Object.fromEntries(Object.entries(GO_KEY).map(([page, k]) => [k, page]));
  document.addEventListener("keydown", e => {
    if (e.ctrlKey || e.metaKey || e.altKey || e.defaultPrevented || !(e.target instanceof Element)) return;
    if (e.target.closest("input, select, textarea, [contenteditable]") || document.querySelector('#modal-root [role=dialog], #drawer-root [role=dialog][aria-modal="true"], #cmdk-root .cmdk, #intro')) { armed = 0; return; }
    const k = e.key.toLowerCase();
    if (k === "/") { e.preventDefault(); document.querySelector('[data-act="cmdk.open"]')?.click(); return; }
    if (armed && Date.now() - armed < 1500 && BY_KEY[k]) { armed = 0; e.preventDefault(); go(BY_KEY[k]); return; }
    if (S.route.page === "opportunities" && oppKeys(e)) { armed = 0; return; }   // J K M R on the contracts list (G then a letter still goes to a page)
    armed = k === "g" ? Date.now() : 0;
  });
  const combo = IS_MAC ? MOD + "K" : MOD + " K";
  const hint = document.querySelector(".topbtn kbd"); if (hint) hint.textContent = combo;
  const btn = document.querySelector(".topbtn"); if (btn) btn.title = `Search and commands · ${combo} or /`;
})();

(async function boot() {
  initMotion(); setShift(swapClick);   /* the light starts with the page, behind the intro video; waiting for the video to leave left it black, then late, then a hitch when it moved */
  quietUnavailable();
  route();
  renderPage();
  const landed = !location.hash.replace(/^#\/?/, "");            // opened at the bare address, not at a page someone chose
  await loadAll();
  // a desk with nothing in its journal opens on the contracts, where the first steps are; Home stays one click away
  if (landed && S.status && !(S.status.journal?.n > 0) && !location.hash.replace(/^#\/?/, "")) go("opportunities", [], {}, true);
  if (S.status && !S.status.user?.setup_done) introLeaving().then(openSetup);   // the first-run dialog opens as the intro video begins to leave, under the fading plate: the desk is not shown bare, then covered (Aidan, 26 December 2026: "a quick refresh before the welcome")
  renderSynced();
  each("app.ready", S.status);                                  // a feature may act once the desk's state is known (js/slots.js)
  setInterval(refresh, 60000);
})();
