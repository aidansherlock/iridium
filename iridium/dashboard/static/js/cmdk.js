// ============================================================================
// Command menu (Ctrl/Cmd+K, or the search control in the top bar): navigation, teams and players, saved views,
// recent research, opportunities on the board, appearance. Arrow keys move, Enter opens, Escape closes.
// ============================================================================
import {grow, leave} from "./sheets.js";
import {S, SPORTS, SPORT_NAMES, esc, act, fmtPt, hrefTo, go, on, recentResearch, prefs, setPref, applyAppearance, toast, announce, trap, pushDialog, popDialog, onBack, nav, MOD, IS_MAC} from "./core.js";

const K = {open: false, q: "", sel: 0, items: []};
const ICON = {page: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M4 6h16M4 12h16M4 18h10"/></svg>', team: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="9"/><path d="M3 12h18"/></svg>',
  pick: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 17l5-6 4 4 5-8 4 5"/></svg>', view: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M4 5h16v14H4z"/><path d="M4 10h16"/></svg>',
  recent: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg>', player: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="8" r="4"/><path d="M4 21c0-4 4-6 8-6s8 2 8 6"/></svg>',
  appearance: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="4"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M5 5l2 2M17 17l2 2M5 19l2-2M17 7l2-2"/></svg>'};

function sources() {
  const items = [];
  const pages = {home: "Home", opportunities: "Opportunities", markets: "Markets", research: "Research", performance: "Performance", journal: "Journal", settings: "Settings", autopsy: "Execution Autopsy"};
  // a row's tag (at its right) is only for what the group heading does not already say: a page row shows that page's own icon instead
  const goKey = {home: "H", opportunities: "O", markets: "M", research: "R", performance: "P", journal: "J", settings: "S", autopsy: "A"};   // the same keys work without the menu: G, then the letter
  Object.entries(pages).forEach(([k, l]) => items.push({group: "Go To", iconHtml: document.querySelector(`nav.side a.item[href^="#/${k}"] svg`)?.outerHTML, icon: "page", label: l, keys: ["G", goKey[k]], run: () => go(k)}));
  ["all", ...SPORTS].forEach(s => items.push({group: "Leagues", icon: "page", label: s === "all" ? "All Leagues" : SPORT_NAMES[s], run: () => { S.league = s; const r = S.route; go(r.page === "opportunities" || r.page === "markets" || r.page === "research" ? r.page : "opportunities", [], {league: s === "all" ? null : s}); }}));
  const seen = new Set();
  (S.events || []).forEach(e => { [e.event.home, e.event.away].forEach(t => { if (seen.has(t)) return; seen.add(t); items.push({group: "Teams And Games", icon: "team", label: t, hint: `${SPORT_NAMES[e.event.sport]} · ${e.event.away} @ ${e.event.home}`, run: () => go("research", ["game", e.event.id])}); }); });
  const players = prefs().players || {};
  Object.entries(players).forEach(([name, p]) => items.push({group: "Players", icon: "player", label: name, hint: `${p.team} · ${SPORT_NAMES[p.sport] || p.sport}`, run: () => go("research", ["game", p.eventId], {tab: "stats", team: p.team, player: name})}));
  (S.board?.picks || []).forEach(p => items.push({group: "On The Board", icon: "pick", label: `${p.side}${fmtPt(p.market, p.point)} · ${p.event.away} @ ${p.event.home}`, hint: `${SPORT_NAMES[p.event.sport]} · ${p.market}`, run: async () => { const m = await import("./pages/opportunities.js"); if (S.route.page !== "opportunities") { go("opportunities"); setTimeout(() => m.openPick(p.selection_key), 300); } else m.openPick(p.selection_key); }}));
  let views = []; try { views = JSON.parse(localStorage.getItem("iridium.opp") || "{}").views || []; } catch (e) {}
  views.forEach(v => items.push({group: "Saved Views", icon: "view", label: v.name, run: async () => { const m = await import("./pages/opportunities.js"); m.applyView(v); }}));
  recentResearch().forEach(r => items.push({group: "Recent Research", icon: "recent", label: r.label, hint: r.hint || "", run: () => nav(r.href)}));
  const glow = prefs().glow || "standard";
  ["standard", "subtle", "off"].forEach(g => items.push({group: "Appearance", icon: "appearance", label: `Glow: ${g[0].toUpperCase() + g.slice(1)}${glow === g ? " (Current)" : ""}`, run: () => { setPref("glow", g); applyAppearance(); toast(`Glow set to ${g}`); }}));
  items.push({group: "Appearance", icon: "appearance", label: `Density: ${prefs().density === "compact" ? "Compact (Current)" : "Compact"}`, run: () => { setPref("density", prefs().density === "compact" ? "comfortable" : "compact"); applyAppearance(); }});
  items.push({group: "Appearance", icon: "appearance", label: "Replay Intro", run: async () => { const m = await import("./intro.js"); m.replayIntro(); }});
  items.push({group: "Help", icon: "view", label: "Keyboard Shortcuts", keys: ["?"], run: () => document.body.dispatchEvent(new KeyboardEvent("keydown", {key: "?", bubbles: true}))});   // the same key press the list answers to (js/features/tips.js)
  return items;
}
const wordStart = (text, q) => text.split(/[^a-z0-9]+/).some(w => w.startsWith(q));
const score = (it, q) => { if (!q) return it.dim ? 0 : 1; const l = it.label.toLowerCase(), h = (it.hint || "").toLowerCase(); if (l.startsWith(q)) return 5; if (wordStart(l, q)) return 4; if (l.includes(q)) return 3; if (wordStart(h, q)) return 2.5; if (h.includes(q)) return 2; return q.split(/\s+/).every(w => l.includes(w) || h.includes(w)) ? 1 : 0; };
function results() { const q = K.q.trim().toLowerCase(); const all = K.items.map(it => ({it, s: score(it, q)})).filter(x => x.s > 0); if (!q) return all.map(x => x.it).slice(0, 40); return all.sort((a, b) => b.s - a.s).map(x => x.it).slice(0, 40); }
function render() {
  const root = document.getElementById("cmdk-root"); if (!root) return;
  if (!K.open) { leave(root.firstElementChild); root.innerHTML = ""; if (!document.getElementById("intro")) document.getElementById("app").removeAttribute("inert"); return; }
  const res = results(); K.sel = Math.min(K.sel, Math.max(0, res.length - 1));
  let last = null;
  const list = res.map((it, i) => { const g = it.group !== last ? `<div class="grp">${esc(it.group)}</div>` : ""; last = it.group; return g + `<button type="button" class="ci" role="option" aria-selected="${i === K.sel}" ${act("cmdk.run", i)} >${it.iconHtml || ICON[it.icon] || ""}<span>${esc(it.label)}</span>${it.hint ? `<span class="k">${esc(it.hint)}</span>` : ""}${it.keys ? `<span class="k keys">${it.keys.map(k => `<kbd>${esc(k)}</kbd>`).join(" ")}</span>` : ""}</button>`; }).join("");
  const existing = root.querySelector(".cmdk");
  if (existing) { existing.querySelector(".res").innerHTML = list || `<div class="grp">No match</div>`; return; }
  root.innerHTML = `<div class="cmdk" role="dialog" aria-modal="true" aria-label="Command menu"><div class="box"><input type="search" placeholder="Go to a page, find a team or player, open a saved view…" aria-label="Search commands" data-input="cmdk.q" autocomplete="off"><div class="res" role="listbox">${list || `<div class="grp">No match</div>`}</div><div class="hint"><span><kbd>↑</kbd> <kbd>↓</kbd> move</span><span><kbd>Enter</kbd> open</span><span><kbd>Esc</kbd> close</span><span class="grow"></span><span><kbd>${esc(IS_MAC ? MOD + "K" : MOD + " K")}</kbd> or <kbd>/</kbd> opens this</span></div></div></div>`;
  document.getElementById("app").setAttribute("inert", "");
  trap(root.querySelector(".cmdk"));
  if (document.documentElement.dataset.motion === "full") {      // it grows out of the Search button, which is where it lives, and goes back to it (sheets.js)
    const m = root.querySelector(".cmdk"), btn = document.querySelector("header.top .topbtn");
    m.animate([{opacity: 0}, {opacity: 1}], {duration: 160, easing: "ease-out"}); grow(m.querySelector(".box"), btn && btn.getClientRects().length ? btn : null);
  }
  const inp = root.querySelector("input"); inp.value = K.q; inp.focus();
  if (document.documentElement.dataset.motion !== "full" && !document.hidden) root.querySelector(".cmdk").animate([{opacity: 0}, {opacity: 1}], {duration: 200, easing: "ease"});   // Motion reduced: it cross-fades in, nothing scales
  root.querySelector(".cmdk").addEventListener("click", e => { if (e.target.classList.contains("cmdk")) close(); });
}
export function openMenu() { if (K.open) return; K.open = true; K.q = ""; K.sel = 0; K.items = sources(); pushDialog(); render(); announce("Command menu open"); }
function close(fromBack = false) { if (!K.open) return false; K.open = false; render(); if (!fromBack) popDialog(1); return true; }
onBack(() => close(true));                                   // the Back button closes the menu before it leaves the page
on("cmdk.q", (a, el) => { K.q = el.value; K.sel = 0; render(); });
on("cmdk.run", i => { const it = results()[i]; if (!it) return; close(); Promise.resolve(it.run()).catch(e => toast(e.message, true)); });
on("cmdk.open", openMenu);
document.addEventListener("keydown", e => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); if (K.open) close(); else openMenu(); return; }
  if (!K.open) return;
  const res = results();
  if (["Escape", "ArrowDown", "ArrowUp", "Enter"].includes(e.key)) e.stopPropagation();
  if (e.key === "Escape") { e.preventDefault(); close(); }
  else if (e.key === "ArrowDown") { e.preventDefault(); K.sel = Math.min(res.length - 1, K.sel + 1); render(); scrollSel(); }
  else if (e.key === "ArrowUp") { e.preventDefault(); K.sel = Math.max(0, K.sel - 1); render(); scrollSel(); }
  else if (e.key === "Enter") { e.preventDefault(); const it = res[K.sel]; if (it) { close(); Promise.resolve(it.run()).catch(err => toast(err.message, true)); } }
}, true);
function scrollSel() { const el = document.querySelector('#cmdk-root .ci[aria-selected="true"]'); if (el) el.scrollIntoView({block: "nearest"}); }
