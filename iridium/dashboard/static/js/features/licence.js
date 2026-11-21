// ============================================================================
// L. Credits, notices and the licence mode. The facts come from the server (GET /api/licence, iridium/data/sources.py):
//   * Settings shows the notices and a Credits And Data Sources button;
//   * the Credits screen prints every attribution line word for word, and says which sources this build does not use, and why.
// Nothing here loads an image: team, league and sportsbook marks are not shown anywhere in Iridium.
// ============================================================================
import {addSlot} from "../slots.js";
import {S, on, act, api, esc, modal, closeBtn} from "../core.js";

const NOTICE = "For information only, with no promise of profit. 21 and over, or the legal age in your state. Gambling problem? Call or TEXT 1-800-GAMBLER.";
addSlot("settings.support", st => `<div><span>Credits</span><b><button class="btn ghost sm" ${act("lic.open")}>Credits And Data Sources</button> <small>${st.license?.mode === "personal" ? "Personal mode · every source" : `Commercial mode${st.license?.gated?.length ? ` · ${st.license.gated.length} sources not used` : ""}`}</small></b></div>
  <div><span>Notice</span><b><small data-notice="short">${esc(NOTICE)}</small></b></div>`);

on("lic.open", async () => {
  const d = await api("/api/licence");
  const li = xs => xs.map(x => `<li>${esc(x)}</li>`).join("");
  modal(`<div class="flex between"><h2 style="margin:0">Credits And Data Sources</h2>${closeBtn()}</div>
    <h3>Notices</h3><ul class="small" data-part="notices">${li(d.notices)}</ul>
    <h3>Credits</h3><ul class="small" data-part="credits">${li(d.credits)}</ul>
    <h3>${d.mode === "personal" ? "Personal Mode: Every Source Is In Use" : "Not Used In This Build"}</h3>
    ${d.gated.length ? `<ul class="small" data-part="gated">${d.gated.map(g => `<li><b>${esc(g.name)}</b>: ${esc(g.takes)}. ${esc(g.why ? g.why[0].toUpperCase() + g.why.slice(1) + "." : "")}</li>`).join("")}</ul>
      <p class="muted small">Where one of these would have filled a screen, the screen says the data is not available. Nothing is substituted.</p>` : `<p class="muted small">Nothing is switched off.</p>`}
    <p class="muted small">${esc(d.note)} Terms read ${esc(d.terms_read)}. The full table is in docs/DATA_LICENSES.md.</p>`, "", "Credits and data sources");
});
