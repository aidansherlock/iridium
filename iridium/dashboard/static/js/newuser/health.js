// ============================================================================
// 7. Never a blank screen. Every page already had an empty state; this makes the bad moments useful too.
//   * Every error state (a page that could not load, a page that could not be drawn) now says what to do next in plain
//     words and has Copy Diagnostics, so a report can be sent without hunting through Settings.
//   * The install check ("doctor") runs when the dashboard first opens. Anything wrong is shown in plain words with the fix:
//     at the top of the first-run dialog, and on Home until it is resolved. When nothing is wrong, nothing is shown.
//   * Settings > Backup, Diagnostics And Feedback has Run Check, which also tests the saved key and the stats source.
// The checks are iridium/newuser/doctor.py. A failed check never stops Iridium: it reports, it does not gate.
// ============================================================================
import {addSlot} from "../slots.js";
import {S, on, act, esc, api, modal, closeBtn, copyText, toast, emit} from "../core.js";

// ---- error states
const HINT = {
  page: "Reload usually clears it. If it comes back, copy the diagnostics and send them with Feedback (Settings).",
  load: "Iridium's own server did not answer. If you closed Iridium, open it again; otherwise press Retry.",
};
addSlot("error.foot", (msg, kind) => `<span class="errnext"><span>${HINT[kind === "page" ? "page" : "load"]}</span><button type="button" class="btn ghost sm" ${act("nu.copyDiag", String(msg || ""))}>Copy Diagnostics</button></span>`);
on("nu.copyDiag", async msg => {
  let d;
  try { d = await api("/api/diagnostics"); }
  catch (e) { d = {note: "The server could not be reached, so this is what the page itself knows.", server_error: e.message}; }   // still something to send
  const out = {...d, page: {error: msg, address: location.hash, when: new Date().toISOString(), browser: navigator.userAgent}};
  await copyText(JSON.stringify(out, null, 2), "Diagnostics copied. Paste them into your message.");
});

// ---- the install check
let D = null, asked = false;
async function check(net = false) {
  try { D = await api("/api/doctor" + (net ? "?net=1" : "")); } catch (e) { D = null; }
  for (const el of document.querySelectorAll("[data-doctor]")) el.innerHTML = problems();
  return D;
}
const wrong = () => (D?.checks || []).filter(c => !c.ok);
const row = c => `<div class="drow ${esc(c.level)}"><b>${esc(c.name)}</b><span>${esc(c.plain)}${c.fix ? ` <span class="dfix">${esc(c.fix)}</span>` : ""}</span></div>`;
const problems = () => wrong().length ? `<div class="dbox" role="alert"><div class="dh">${wrong().length === 1 ? "One Thing Needs Fixing" : wrong().length + " Things Need Fixing"}</div>${wrong().map(row).join("")}</div>` : "";
const first = () => { if (!asked) { asked = true; check(false); } return `<div data-doctor>${problems()}</div>`; };   // once per page load, local checks only
addSlot("setup.top", u => u.setup_done ? "" : first());
addSlot("home.top", () => first());
addSlot("settings.support", () => `<div><span>Health Check</span><b><button type="button" class="btn ghost sm" ${act("nu.doctor")}>Run Check</button> <small>Files, data folder, database, your key and the stats source · costs no credits</small></b></div>`);
on("nu.doctor", async () => {
  toast("Checking…");
  const d = await check(true);
  if (!d) { toast("The check could not run: the server did not answer.", true); return; }
  const bad = d.checks.filter(c => !c.ok).length;
  modal(`<div class="flex between"><h2 style="margin:0">Health Check</h2>${closeBtn()}</div>
    <p class="small" style="margin:8px 0 12px">${bad ? `${bad} thing${bad === 1 ? "" : "s"} to look at. The rest is fine.` : "Everything checks out."}</p>
    <div class="dlist">${d.checks.map(c => `<div class="drow ${esc(c.level)}"><b><i class="ddot" aria-hidden="true"></i>${esc(c.name)}</b><span>${esc(c.plain)}${c.fix ? ` <span class="dfix">${esc(c.fix)}</span>` : ""}</span></div>`).join("")}</div>`, "narrow", "Health check");
  emit();
});
