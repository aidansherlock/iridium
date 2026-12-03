// ============================================================================
// 10. Support in sight. Feedback used to live only in Settings, and with no contact address configured it was a dead end
// ("No contact address is configured"). Now the Feedback button and the beta Discord link are at the foot of Home, in
// every error state and in Settings, with one honest sentence about replies. Feedback opens a dialog that copies the
// sanitized diagnostics (no credentials, no bankroll, stakes or profit) and says where to post them. Nothing is sent
// automatically, by anyone. The link and the sentence come from the server (iridium/newuser/support.py).
// ============================================================================
import {addSlot} from "../slots.js";
import {S, on, act, esc, api, modal, closeBtn, copyBtn} from "../core.js";

const DEFAULT = {discord: "https://discord.gg/vU9kkAEnsh", note: "A real person reads every message. Replies are not instant.", email: false};   // used only if the server has never answered
const sup = () => S.status?.support || DEFAULT;
const discord = (label = "Beta Discord") => sup().discord ? `<a class="btn ghost sm" href="${esc(sup().discord)}" target="_blank" rel="noopener noreferrer">${label} <span aria-hidden="true">↗</span><span class="sr-only"> (opens in a new tab)</span></a>` : "";
const feedback = `<button type="button" class="btn ghost sm" ${act("nu.feedback")}>Send Feedback</button>`;

addSlot("home.foot", () => `<div class="hsupport"><span class="hs-t">Stuck, or found a bug?</span>${feedback}${discord()}<span class="muted small">${esc(sup().note)}</span></div>`);
addSlot("error.foot", () => `<span class="errnext errhelp"><span>Need a hand? ${esc(sup().note)}</span>${feedback}${discord()}</span>`);
addSlot("settings.support", () => sup().discord ? `<div><span>Beta Discord</span><b>${discord("Open")} <small>${esc(sup().note)}</small></b></div>` : "");

async function openFeedback() {
  let f = null;
  try { f = await api("/api/feedback"); } catch (e) { f = null; }                 // the server may be the thing that is broken
  const txt = f ? JSON.stringify(f.diagnostics, null, 2) : JSON.stringify({note: "The server did not answer, so this is what the page itself knows.", address: location.hash, when: new Date().toISOString(), browser: navigator.userAgent}, null, 2);
  const where = sup().discord ? "post them in <b>#feedback</b> on the beta Discord" : (f && f.mailto ? "send them by mail" : "send them to whoever gave you Iridium");
  modal(`<div class="flex between"><h2 style="margin:0">Feedback${f ? " · Iridium " + esc(f.version) : ""}</h2>${closeBtn()}</div>
    <p class="small" style="margin:8px 0">Say what you were doing and what you expected. Then copy the diagnostics and ${where}. They hold no credentials and none of your bankroll, stakes or profit. Nothing is sent automatically.</p>
    <p class="muted small" style="margin:0 0 12px">${esc(sup().note)}</p>
    <div class="flex" style="gap:10px;flex-wrap:wrap">${copyBtn(txt, "Copy Diagnostics", "Diagnostics copied. Paste them into your message.")}${discord("Open The Beta Discord")}${f && f.mailto ? `<a class="btn ghost sm" href="${esc(f.mailto)}">Open Mail To ${esc(f.contact)}</a>` : ""}</div>
    <details style="margin-top:12px"><summary class="small muted" style="cursor:pointer">What will be included</summary><pre class="explain" style="max-height:40vh;overflow:auto;font-size:var(--fs-12)">${esc(txt)}</pre></details>`, "", "Feedback");
}
on("nu.feedback", openFeedback);
on("st.feedback", openFeedback);          // Settings' own Send Feedback opens the same dialog (it used to stop at "no contact address")
