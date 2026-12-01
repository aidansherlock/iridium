// ============================================================================
// 7. The last three UI tips. Iridium already had most of the twenty; these finish the three that were partial.
//   a. Shortcut hints. The keys were already shown where they act (the rail's tooltips, the command menu's rows, the Undo
//      message). What was missing is one place that lists them all: press ? for it; it is also in Settings > Help and in
//      the command menu. Close buttons say Esc.
//   b. Shown at once, re-read behind the page. A page already drew its last copy at once and re-read behind it (app.js).
//      Now the top bar says so when that re-read changed what is on screen: "Updated Just Now", for eight seconds.
//      Nothing is kept across a reload on purpose: a board read back from disk could show a stake on a price that has
//      since gone stale.
//   c. Hit areas larger than the control, for the smallest ones (the ? beside a term, text links, small buttons): CSS only,
//      under "R15-7" in app.css.
// ============================================================================
import {addSlot} from "../slots.js";
import {S, on, onChange, act, modal, closeBtn, MOD, IS_MAC, announce} from "../core.js";

const K = k => `<kbd>${k}</kbd>`;
const ROWS = () => [
  ["Anywhere", [[`${K("G")} then ${K("H")} ${K("O")} ${K("M")} ${K("R")} ${K("P")} ${K("J")} ${K("S")}`, "Go to Home, Opportunities, Markets, Research, Performance, Journal, Settings"],
    [`${K(IS_MAC ? MOD + "K" : MOD + " K")} or ${K("/")}`, "Open the command menu: pages, teams, players, saved views"],
    [K("Esc"), "Close the dialog, the detail panel or the menu that is open"],
    [`${K(IS_MAC ? MOD + "Z" : MOD + " Z")}`, "Undo, while the Undo message is on screen"],
    [K("?"), "This list"]]],
  ["On A List Or A Board", [[`${K("↑")} ${K("↓")}`, "Move between rows"], [K("Enter"), "Open the row in focus"]]],
  ["On Opportunities", [[`${K("J")} ${K("K")}`, "Next or previous contract"], [K("Enter"), "Open or close the contract's detail"], [K("M")
, "Pin the contract in the comparison dock, or take it out"], [K("R"), "Record a bet, filled in from the contract"]]],
  ["On Tabs", [[`${K("←")} ${K("→")}`, "Previous or next tab"], [`${K("Home")} ${K("End")}`, "First or last tab"]]],
];
function openKeys() {
  modal(`<div class="flex between"><h2 style="margin:0">Keyboard Shortcuts</h2>${closeBtn()}</div>
    ${ROWS().map(([h, rows]) => `<h3 class="keysh">${h}</h3><dl class="keys">${rows.map(([k, what]) => `<div><dt>${k}</dt><dd>${what}</dd></div>`).join("")}</dl>`).join("")}`, "narrow", "Keyboard shortcuts");
}
on("keys.open", openKeys);
document.addEventListener("keydown", e => {
  if (e.key !== "?" || e.ctrlKey || e.metaKey || e.altKey || e.defaultPrevented || !(e.target instanceof Element)) return;
  if (e.target.closest("input, select, textarea, [contenteditable]") || document.querySelector("#modal-root [role=dialog], #cmdk-root .cmdk, #intro")) return;
  e.preventDefault(); openKeys();
});
addSlot("settings.help", () => `<div class="helprow"><b>Keyboard</b>: every shortcut on one page. <button type="button" class="btn link" ${act("keys.open")}>Keyboard Shortcuts</button> <span class="muted">or press <kbd>?</kbd></span></div>`);
// a close button says its key (the hint is added where the button is drawn, so no dialog has to know)
new MutationObserver(() => { for (const b of document.querySelectorAll('[data-act$=".close"]:not([title])')) b.title = "Close · Esc"; }).observe(document.body, {childList: true, subtree: true});

// b. the re-read behind the page changed what is shown
// The board's price ages tick on every read, which is not news. For the pages drawn from the board, "changed" means a row
// arrived or left, or a row's state, stake or best price moved.
const digest = () => (S.board?.picks || []).map(p => [p.selection_key, p.current?.eligibility || p.eligibility, p.stake, p.best_venue?.venue, p.best_venue?.decimal].join("~")).join("|");
let seen = null, before = null;
onChange(() => { before = seen; seen = digest(); });           // app.js redraws (emit) and then reports the change, so `before` is what was on screen
const FROM_BOARD = new Set(["opportunities", "markets", "research", "settings"]);
let h = 0;
addSlot("page.changed", page => {
  if (FROM_BOARD.has(page) && (page === "settings" || page === "research" || before === seen)) return;
  const el = document.getElementById("synced"); if (!el) return;
  el.dataset.changed = "1"; clearTimeout(h); h = setTimeout(() => { delete el.dataset.changed; }, 8000);
  announce("This page was updated with newer data.");
});
