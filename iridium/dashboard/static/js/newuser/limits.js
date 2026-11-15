// ============================================================================
// 2. Sportsbook limits. Books limit accounts that win, sometimes within days, and nobody warns a new bettor. Two short
// notes say so (in setup, and in the detail panel next to the price), and a book can be marked as limited in
// Settings > Profile. A limited book's prices come off the board at once and no stake is ever suggested there
// (iridium/newuser/limits.py). The notes follow the Definitions switch; the setting itself is always available.
// ============================================================================
import {addSlot} from "../slots.js";
import {S, on, act, esc, modal, closeBtn, closeDialogs, post, toast, bookName, loadStatus, loadScan, emit} from "../core.js";

const limited = () => S.status?.user?.limited_books || [];
const NOTE = "Sportsbooks often limit accounts that win, sometimes within days.";

addSlot("setup.more", () => `<div class="nunote" style="grid-column:1/-1"><b>Good to know.</b> ${NOTE} If a book limits you, mark it in Settings and Iridium stops pricing there.</div>`);
addSlot("settings.profile", () => `<div><span>Limited Books</span><b>${limited().length ? limited().map(k => esc(bookName(k))).join(", ") : "None"} <button type="button" class="btn link" ${act("nu.limited")}>${limited().length ? "Change" : "Mark A Book"}</button> <small>Prices at a limited book come off the board</small></b></div>`);
addSlot("lens.top", p => { const v = p.best_venue; if (!v || S.beginner === false || v.raw_price != null) return "";   // a sportsbook price (prediction markets do not limit winners)
  return `<div class="lnote">${NOTE} Limited at ${esc(bookName(v.venue))}? <button type="button" class="btn link" ${act("nu.limited")}>Mark It</button></div>`; });

let pick = new Set();
on("nu.limited", () => {
  pick = new Set(limited());
  const dir = S.books?.directory || [], mine = S.status?.user?.my_books || [];
  const keys = [...new Set([...limited(), ...mine, ...dir.slice(0, 17).map(b => b.key)])];
  modal(`<div class="flex between"><h2 style="margin:0">Books That Limited You</h2>${closeBtn()}</div>
    <p class="muted small" style="margin:6px 0 12px">Tick a book that has cut your stakes or closed your account. Its prices come off the board at once and Iridium never suggests a stake there. Untick it to bring it back.</p>
    <div class="bookpick">${keys.map(k => `<label class="check"><input type="checkbox" data-change="nu.limitedPick" data-arg="${esc(JSON.stringify(k))}" ${pick.has(k) ? "checked" : ""}>${esc(bookName(k))}</label>`).join("")}</div>
    <div class="flex" style="justify-content:flex-end;margin-top:16px;gap:10px"><button type="button" class="btn ghost" ${act("modal.close")}>Cancel</button><button type="button" class="btn" ${act("nu.limitedSave")}>Save</button></div>`, "narrow", "Limited books");
});
on("nu.limitedPick", (k, el) => { if (el.checked) pick.add(k); else pick.delete(k); });
on("nu.limitedSave", async () => {
  const list = [...pick];
  await post("/api/settings", {limited_books: list});
  closeDialogs("modal");
  await loadStatus(); if (S.board) await loadScan();           // the board is read again: the stake is off that book's rows now
  emit();
  toast(list.length ? `${list.map(bookName).join(", ")} marked as limited. Scan again to price the next best book.` : "No books are marked as limited.");
});
