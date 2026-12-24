// ============================================================================
// 4. Go live without editing a file. Setup and Settings > Data Connections have a "Paste Your Odds API Key" field. The
// server checks the key with The Odds API (a request that costs no credits), saves it to the .env file on this computer
// and switches to it without a restart (iridium/newuser/apikey.py). The key is typed into a password field, sent once to
// this app's own server, and never shown again, logged or kept by the page.
// The top bar keeps saying DEMO until a live scan has replaced the demo data on screen: live and demo never mix.
// ============================================================================
import {addSlot} from "../slots.js";
import {S, on, act, post, toast, announce, loadStatus, emit, modal, closeDialogs} from "../core.js";

const field = where => `<span class="keybox"><input type="password" data-nukey="${where}" aria-label="Odds API key" placeholder="Paste your Odds API key" autocomplete="off" autocapitalize="off" spellcheck="false" maxlength="80"><button type="button" class="btn ghost sm" aria-pressed="false" ${act("nu.keyShow", where)}>Show</button><button type="button" class="btn ghost sm" ${act("nu.keySave", where)}>Check and save</button></span>`;
const NOTE = "Saved only in the .env file on this computer. Sent only to the Odds API, to check it.";

addSlot("setup.feed", u => u.setup_done || S.status?.live_possible ? "" : `<div class="nunote" style="grid-column:1/-1"><b>Have an Odds API key?</b> Optional: paste it to go live now, or do it later in Settings. A free key is at the-odds-api.com.<div style="margin-top:8px">${field("setup")}</div><small class="keynote">${NOTE}</small></div>`);
addSlot("settings.data", st => `<div title="${st.live_possible ? "Paste another to replace" : "Free at the-odds-api.com"}"><span title="Odds API key">API key</span><b>${field("settings")}<small class="keynote">Kept in .env on this computer. Sent only to the Odds API.</small>${st.live_possible ? `<button type="button" class="btn ghost sm" style="margin-top:8px" ${act("nu.keyClear")}>Clear key</button>` : ""}</b></div>`);

let busy = false;
// Clear Key: asked once, then the key leaves .env and the running app. The desk goes back to demo data; no record is touched.
on("nu.keyClear", () => modal(`<h2>Clear the saved key?</h2><p class="muted small">The Odds API key is removed from the .env file on this computer. Scans use demo data until you save a key again. Your journal and every recorded call stay as they are.</p><div class="flex" style="justify-content:flex-end"><button class="btn ghost" ${act("modal.close")}>Cancel</button><button class="btn" ${act("nu.keyClearConfirm")}>Clear key</button></div>`));
on("nu.keyClearConfirm", async () => {
  try { await post("/api/key/clear", {}); closeDialogs(); await loadStatus(); emit(); toast("Key cleared. This desk is back on demo data."); announce("Odds API key cleared."); }
  catch (e) { toast(e.message || "The key could not be cleared.", true); }
});
on("nu.keyShow", (where, btn) => { const i = document.querySelector(`input[data-nukey="${where}"]`); if (!i) return; const show = i.type === "password"; i.type = show ? "text" : "password"; btn.textContent = show ? "Hide" : "Show"; btn.setAttribute("aria-pressed", String(show)); });   // what was pasted, shown only on request; a saved key is never sent back to the page
on("nu.keySave", async (where, btn) => {
  const input = document.querySelector(`input[data-nukey="${where}"]`);
  const key = (input?.value || "").trim();
  if (!key) { toast("Paste your Odds API key first.", true); input?.focus(); return; }
  if (busy) return;
  busy = true; btn.disabled = true; const label = btn.textContent; btn.textContent = "Checking…";
  try {
    const r = await post("/api/key", {key});
    input.value = "";                                            // the page keeps no copy
    await loadStatus(); emit();
    const live = r.mode === "live";
    toast(live ? `Key checked and saved. Live is on: press Scan for live prices${r.credits_remaining != null ? ` (${r.credits_remaining} credits left)` : ""}.` : "Key checked and saved. This desk is set to demo, so scans stay demo until that is changed.");
    announce("Odds API key saved.");
  } catch (e) {
    toast(e.message || "The key could not be saved.", true); announce("The key was not saved.");
    const again = document.querySelector(`input[data-nukey="${where}"]`); if (again) { again.focus(); again.select(); }
  } finally {
    busy = false; const b = document.querySelector(`[data-act="nu.keySave"][data-arg='${JSON.stringify(where)}']`) || btn; b.disabled = false; b.textContent = label;
  }
});
// Enter in the field checks the key; it never submits the form the field happens to sit in
document.addEventListener("keydown", e => {
  if (e.key !== "Enter" || !(e.target instanceof HTMLInputElement) || !e.target.dataset.nukey) return;
  e.preventDefault(); e.stopPropagation();
  e.target.closest(".keybox")?.querySelector("button")?.click();
}, true);
