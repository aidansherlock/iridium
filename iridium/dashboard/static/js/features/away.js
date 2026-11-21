// ============================================================================
// 3. Why testers stop. A desk that scanned before and then not for a week is asked once, on its next launch, why. Two
// taps: a reason, and that is it ("Other" opens one text line). The server decides whether to ask (iridium/features/
// away.py): never before a first scan, never twice in a month. The answer stays on this computer and is included in the
// diagnostics a tester copies into feedback; nothing is sent automatically.
// ============================================================================
import {addSlot} from "../slots.js";
import {S, on, act, esc, api, post, modal, closeBtn, closeDialogs, toast} from "../core.js";
import {introDone} from "../intro.js";

let Q = null;
async function maybeAsk(status) {
  if (!status?.user?.setup_done) return;                      // a first-run desk is being set up, not asked why it left
  let a; try { a = await api("/api/away"); } catch (e) { return; }
  if (!a.ask) return;
  await introDone();
  if (document.querySelector("#modal-root [role=dialog]")) return;      // never on top of another dialog; it will ask next launch
  Q = a;
  modal(`<div class="flex between"><h2 style="margin:0">It Has Been ${Number(a.days)} Days</h2>${closeBtn()}</div>
    <p class="muted" style="margin:6px 0 12px">What kept you from scanning? One tap is enough. It helps decide what gets worked on first.</p>
    <div class="awayopts">${a.reasons.map(r => `<button type="button" class="btn ghost" ${act("away.pick", r.key)}>${esc(r.label)}</button>`).join("")}</div>
    <form class="awayother" data-submit="away.other" hidden><label class="small" for="away-text">What was it?</label><div class="flex"><input id="away-text" name="text" maxlength="500" autocomplete="off" placeholder="A few words is plenty"><button class="btn sm">Send</button></div></form>
    <p class="muted small" style="margin:12px 0 0">Kept on this computer and added to the diagnostics you copy when you send feedback. Nothing is sent by itself. You will not be asked again for a month.</p>`, "narrow", "Why you stopped scanning");
  post("/api/away", {shown: true}).catch(() => {});           // on screen: answered or not, it does not come back for a month
}
addSlot("app.ready", status => { maybeAsk(status); });
on("away.pick", async (key, el) => {
  if (key === "other") { const f = el.closest("[role=dialog]").querySelector(".awayother"); f.hidden = false; f.querySelector("input").focus(); return; }
  await post("/api/away", {reason: key}); closeDialogs("modal"); toast("Thanks. Noted on this computer.");
});
on("away.other", async d => { await post("/api/away", {reason: "other", text: d.text || ""}); closeDialogs("modal"); toast("Thanks. Noted on this computer."); });
