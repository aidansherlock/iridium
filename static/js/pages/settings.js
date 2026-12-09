// ============================================================================
// Settings: five sections (venues and scope, bankroll and caps, data feed, display, data and workspace), then data health,
// help and quit. The first two are one form with Save Changes and Discard; the rest apply as they are changed.
// ============================================================================
import {S, SPORTS, SPORT_NAMES, esc, act, money, when, ageText, api, post, toast, optimistic, on, emit, modal, closeBtn, closeDialogs, loadStatus, bookName, T, skeleton, errorBox, prefs, setPref, applyAppearance, copyBtn, ago, settingsChanged, motionPref, copyText, shiftRun} from "../core.js";
import {boardUrl, go} from "../core.js";
import {slot, each} from "../slots.js";
import {invalidateRecords} from "../logform.js";

const ST = {health: null, healthError: null, estimate: null, estimateKey: null};
// NBA and NFL are the leagues the desk is built around; the rest sit under Secondary Leagues (Advanced).
const PRIMARY = ["nba", "nfl"];
const leagueChecks = (list, on_) => list.map(s => `<label class="check"><input type="checkbox" data-change="st.league" data-arg="${esc(JSON.stringify(s))}" ${on_.has(s) ? "checked" : ""}>${SPORT_NAMES[s]}</label>`).join("");
export const scanPrefs = () => { let saved = {}; try { saved = JSON.parse(localStorage.getItem("iridium.scan") || "{}"); } catch (e) {} const sports = Array.isArray(saved.sports) ? saved.sports : (S.status?.sports || SPORTS); return {sports, mode: saved.mode || "", alert: !!saved.alert}; };   // an intentional empty list stays empty
const savePrefs = p => { try { localStorage.setItem("iridium.scan", JSON.stringify(p)); } catch (e) {} };

export function renderSettings(root) {
  const saved = scanPrefs(); const on_ = new Set(saved.sports); const u = S.status?.user || {};
  const st = S.status || {};
  const errs = (S.scanErrors || []).length ? `<div class="warnbox" style="margin-top:12px"><b>Warnings From The Last Scan</b>${S.scanErrors.slice(0, 12).map(e => `<div class="small">· ${esc(e)}</div>`).join("")}</div>` : "";
  const credits = st.credits_remaining == null || st.credits_remaining === "" ? "Not Reported" : esc(String(st.credits_remaining));
  const kellyTxt = st.kelly_fraction != null ? `${Number(st.kelly_fraction) % 1 === 0 ? st.kelly_fraction : Number(Number(st.kelly_fraction).toFixed(3))}×` : "N/A";
  const repriceNote = settingsChanged() ? `<span class="chip warn">Applies Next Scan</span>` : "";
  const mine = new Set(u.my_books || []); const preset = presetOf(mine) || "custom";
  const dir = (S.books?.directory || []).filter(b => !RETIRED.includes(b.key) || mine.has(b.key));
  const scopes = (S.board?.available_scopes || []).length ? S.board.available_scopes : SCOPES.map(([key, label]) => ({key, label}));
  const scope = prefs().boardScope || S.board?.scope || "";
  const sub = t => `<div class="muted small" style="text-transform:uppercase;letter-spacing:.5px;margin-bottom:8px">${t}</div>`;
  const pctIn = (name, label, dflt) => `<label class="f">${label}<input name="${name}" type="number" inputmode="numeric" min="1" max="100" step="1" value="${Math.round(100 * (u[name] ?? dflt))}" required></label>`;
  root.innerHTML = `<form id="setform" data-submit="st.savePage" novalidate>
  <div class="sgrid" style="align-items:start">
    <div class="card sc"><div class="sh"><h2>Venues And Default Scope</h2></div>
      ${sub("Venue Preset")}
      <div class="bookpick" role="radiogroup" aria-label="Venue preset">${PRESETS.map(([k, , , long]) => `<label class="check"><input type="radio" name="venue_preset" value="${k}" ${preset === k ? "checked" : ""}>${esc(long)}</label>`).join("")}</div>
      <div class="muted small" style="margin-top:8px">These are the venues counted toward the plan. Every other venue's price stays on screen.</div>
      <details class="sdet" id="set-venues" ${preset === "custom" ? "open" : ""}><summary>Individual Venues</summary>
        <div class="bookpick" style="margin-top:10px">${dir.map(b => `<label class="check"><input type="checkbox" name="book" value="${esc(b.key)}" ${mine.has(b.key) ? "checked" : ""}>${esc(b.name)}</label>`).join("")}${[...mine].filter(k => !dir.some(b => b.key === k)).map(k => `<label class="check"><input type="checkbox" name="book" value="${esc(k)}" checked>${esc(bookName(k))}</label>`).join("")}</div>
        <div class="small">Ticking a venue switches the preset to Custom Venues. With none ticked, the US venues are used.</div></details>
      <div class="form" style="margin-top:14px"><label class="f">Default Board Scope<select name="board_scope">${scope ? "" : `<option value="" selected>Automatic</option>`}${scopes.map(s => `<option value="${esc(s.key)}" ${scope === s.key ? "selected" : ""}>${esc(s.label)}</option>`).join("")}</select></label></div>
      <div class="muted small" style="margin-top:8px">Saving re-reads the board from the last scan. No API credits are used.</div>
      <div class="srows" style="margin-top:10px">${slot("settings.profile", u)}</div></div>
    <div class="card sc"><div class="sh"><h2>Bankroll And Risk Caps</h2>${repriceNote}</div>
      <div class="form">
        <div style="grid-column:1/-1"><label class="f">Bankroll ($)<input name="bankroll" type="number" inputmode="decimal" min="1" step="1" value="${u.bankroll ?? 1000}" required></label>
          <div class="flex" style="gap:8px;margin-top:8px" role="group" aria-label="Quick bankroll">${[250, 1000, 5000].map(v => `<button type="button" class="chipbtn" ${act("st.pageBank", v)}>${money(v)}</button>`).join("")}</div></div>
        <label class="f">Unit: One Normal Bet ($)<input name="unit_size" type="number" inputmode="decimal" min="0.5" step="0.5" value="${u.unit_size ?? 10}" required></label>
        <label class="f">Monthly Goal ($)<input name="monthly_goal" type="number" inputmode="decimal" min="0" step="10" value="${u.monthly_goal ?? 300}"></label>
        ${slot("setup.sizing", u)}
        <div style="grid-column:1/-1">${sub("Exposure Caps (% Of Bankroll)")}<div class="form">
          ${pctIn("max_exposure_pct", "Total Open Risk", 0.15)}${pctIn("max_event_exposure_pct", "Per Game", 0.05)}${pctIn("max_team_exposure_pct", "Per Team", 0.05)}${pctIn("max_venue_exposure_pct", "Per Venue", 0.5)}</div>
          <div class="muted small" style="margin-top:8px">Total is the most that can be open at once. The other three cap one game, one team and one venue. Each is 1 to 100.</div></div>
        <label class="f" style="grid-column:1/-1">Name <span style="text-transform:none;letter-spacing:0">(optional)</span><input name="display_name" maxlength="40" value="${esc(u.display_name || "")}" autocomplete="off"></label>
        ${slot("setup.more", u)}
      </div>
      <details class="sdet"><summary>How A Stake Is Sized</summary><div class="small">The suggested stake is ${esc(kellyTxt)} the full Kelly stake for the price and no-vig probability, capped at ${+(100 * (st.max_stake_pct ?? 0.03)).toFixed(1)}% of bankroll, then fitted under the caps above after what is already open. Bets on one game or one team share a cap. It is zero at or below the no-vig price and zero while the price or the reference is not current. ${st.sizing && (st.sizing.kelly_source === "starter" || st.sizing.max_source === "starter") ? "This is the starter size, half of Iridium's standard." : ""}</div></details></div>
  </div>
  <div class="setup-actions" id="setbar" hidden><span class="small muted" id="setbar-note" role="status" style="margin-right:auto;align-self:center">Unsaved changes</span><button type="button" class="btn ghost" ${act("st.pageDiscard")}>Discard</button><button class="btn" id="setbar-save">Save Changes</button></div>
  </form>
  <div class="sgrid" style="margin-top:var(--gap)">
    <div class="card sc"><div class="sh"><h2>Data Feed And API Keys</h2>${st.live_possible ? `<span class="chip good">Licensed Feed Configured</span>` : `<span class="chip warn">Demo Mode</span>`}</div>
      <div class="srows"><div><span>Odds Feed</span><b>${st.live_possible ? "The Odds API key is saved" : "No API key"} <small>${st.live_possible ? "Scans can use live prices" : "Demo data only"}</small></b></div>
        ${slot("settings.data", st)}
        <div><span>Licence</span><b><span class="chip outline">LICENSE_MODE=${esc(st.license?.mode || "commercial")}</span> <small>${st.license?.mode === "personal" ? "Owner's machine only" : "Unlicensed direct scraping of exchanges and league sites is switched off"}</small></b></div>
        <div><span>Mode</span><b><select data-change="st.mode" aria-label="Mode"><option value="" ${!saved.mode ? "selected" : ""}>Auto (${st.live_possible ? "Live" : "Demo"})</option><option value="demo" ${saved.mode === "demo" ? "selected" : ""}>Demo</option><option value="live" ${saved.mode === "live" ? "selected" : ""} ${st.live_possible ? "" : "disabled"}>Live</option></select></b></div>
        <div><span>Credits Left</span><b>${credits}${st.credits_remaining != null && st.credits_remaining !== "" && ST.health?.credits?.used != null ? ` <small>${esc(String(ST.health.credits.used))} used by the last scan</small>` : ""}</b></div>
        <div><span>Next Scan</span><b id="scan-estimate">${estimateHtml(saved)}</b></div>
        ${slot("settings.scan", st)}
        <div><span>Scan Scope</span><b>${saved.sports.length} Of ${SPORTS.length} Leagues <small>${esc(saved.sports.map(x => SPORT_NAMES[x] || x).join(", ") || "none selected")}</small></b></div>
        <div><span>Automation</span><b>${st.automation?.enabled ? `<span class="chip warn">Every ${Number(st.automation.rescan_min)} Min</span> <small>games inside ${st.automation.horizon_hours} h, reserve ${st.automation.credits_reserve} credits</small>` : `<span class="chip outline">Off</span> <small>Manual</small>`}</b></div>
        <div><span>Push Alerts</span><b><label class="switch"><input type="checkbox" data-change="st.alert" ${saved.alert ? "checked" : ""}>After Each Scan</label> <button class="btn link" ${act("st.alertTest")}>Test</button><span class="muted small" id="alert-out"></span></b></div>
        <div><span>Watch Alerts</span><b><label class="switch"><input type="checkbox" data-change="st.notifyWatches" ${u.notify_watches === false ? "" : "checked"}>When A Watch Triggers</label> <small>${st.watches_active || 0} active</small></b></div>
        <div><span>AI Explanations</span><b>${st.analyst_external ? `<span class="chip warn">External</span> <small>Evidence packet sent to api.anthropic.com · never your stake or bankroll</small>` : `<span class="chip good">Local</span> <small>Nothing leaves this machine</small>`}</b></div></div>
      <div class="muted small" style="margin:12px 0 6px;text-transform:uppercase;letter-spacing:.6px;font-size:var(--fs-11)">Leagues To Scan</div>
      <div class="scanbox">${leagueChecks(PRIMARY, on_)}</div>
      <details class="sdet" ${SPORTS.some(s => !PRIMARY.includes(s) && on_.has(s)) ? "open" : ""}><summary>Secondary Leagues (Advanced)</summary><div class="small muted" style="margin:6px 0">Thinner markets. Each league you add costs credits on every scan.</div><div class="scanbox">${leagueChecks(SPORTS.filter(s => !PRIMARY.includes(s)), on_)}</div></details>
      <div class="flex" style="margin-top:10px"><button class="btn ghost sm" ${act("st.all", true)}>All</button><button class="btn ghost sm" ${act("st.all", false)}>None</button></div>
      <div class="muted small" style="margin:14px 0 6px;text-transform:uppercase;letter-spacing:.6px;font-size:var(--fs-11)">Alerts</div>
      <div class="small muted" style="margin-bottom:8px">A selection alerts once when it becomes eligible with a Pinnacle movement score of 75 or more and a net edge at or above your minimum. Alerts go to your own Discord channel or ntfy topic and nowhere else. Treat both addresses like passwords.</div>
      <div style="display:grid;gap:10px;grid-template-columns:repeat(auto-fit,minmax(220px,1fr))">
        <label class="f">Discord Webhook URL<input id="al-discord" type="password" autocomplete="off" spellcheck="false" placeholder="https://discord.com/api/webhooks/..." value="${esc(u.discord_webhook || "")}"></label>
        <label class="f">ntfy Topic Name<input id="al-ntfy" type="text" autocomplete="off" spellcheck="false" maxlength="64" value="${esc(u.ntfy_topic || "")}"></label>
        <label class="f">Minimum Edge Trigger (%)<input id="al-edge" type="number" inputmode="decimal" min="0" max="50" step="0.1" value="${esc(u.alert_min_edge ?? 2)}"></label></div>
      <div class="flex" style="margin-top:10px"><button class="btn ghost sm" ${act("st.alertSave")}>Save Alerts</button><button class="btn ghost sm" ${act("st.alertSend")}>Send Test Notification</button><span class="muted small" id="alert-out2" role="status"></span></div>
      <details class="sdet"><summary>Providers And Setup</summary><div class="small">Odds and prices: The Odds API (Pinnacle, US books, Kalshi and Polymarket as indicative prices through The Odds API, exchanges), each with the book's own update time. Records and player logs in a commercial build: nflverse, CollegeFootballData, CollegeBasketballData, Retrosheet and Lahman where those terms allow. ESPN, the MLB Stats API, the NHL API and Baseball Savant are not used in commercial mode. Player props are fetched per game on demand.<br><br>To run live, get a free key at the-odds-api.com and paste it into <b>Odds API Key</b> above, then Check And Save. There is no file to edit and no restart. Two things are still set in the <b>.env</b> file next to the app and need a restart: the alert channel (ntfy, Pushover or Telegram; alerts fire on eligibility changes only) and AUTO_RESCAN_MIN, which turns on automatic rescans.</div></details></div>
    <div class="scol">${appearanceCard(u)}
    <div class="card sc"><div class="sh"><h2>Data And Workspace</h2></div>
      <div class="srows"><div><span>Backup</span><b><button class="btn ghost sm" ${act("st.backup")}>Back Up Now</button> <small>To data/backups · also before each schema upgrade</small></b></div>
        <div><span>Diagnostics</span><b><button class="btn ghost sm" ${act("st.diagnostics")}>View</button> <small>Credentials redacted · no bankroll, stakes or profit</small></b></div>
        <div><span>Feedback</span><b><button class="btn ghost sm" ${act("st.feedback")}>Send Feedback</button> <small>${st.contact_configured ? "Opens your mail app · nothing is sent automatically" : (st.support?.discord ? "Copies the diagnostics · post them in the beta Discord · nothing is sent automatically" : "No contact address configured (CONTACT_EMAIL)")}</small></b></div>
        ${slot("settings.support", st)}
        <div><span>UI Preferences</span><b><button class="btn ghost sm" ${act("ap.reset")}>Reset UI Preferences</button> <small>density, columns, Lens size, pins, saved views · never your records</small></b></div>
        <div><span>Policies</span><b><a class="btn link" href="../privacy/" target="_blank" rel="noopener">Privacy</a><a class="btn link" href="../terms/" target="_blank" rel="noopener">Terms</a><a class="btn link" href="../security/" target="_blank" rel="noopener">Security</a></b></div>
        <div><span>Version</span><b>${esc(st.version || "")} <small>schema v${st.schema_version ?? ""}</small></b></div>
        ${(st.last_mode || st.mode) === "demo" ? `<div><span>Demo Dataset</span><b><button class="btn ghost sm" ${act("st.presentation", "seed")}>Seed</button> <button class="btn ghost sm" ${act("st.presentation", "reset")}>Reset</button> <small>${st.presentation?.seeded ? `Seeded ${esc(when(st.presentation.seeded_at))} · synthetic` : "Synthetic · demo environment only"}</small></b></div>` : ""}</div></div></div>
  </div>
  <div class="card"><div class="sh"><h2>Data Health</h2><button class="btn ghost sm" ${act("st.health")}>Refresh</button></div><div id="health-body">${ST.health ? healthHtml(ST.health) : (ST.healthError ? errorBox(ST.healthError, "st.health") : skeleton(2))}</div>${errs}</div>
  <details class="card soft sdet"><summary><h2 style="display:inline;margin:0">Help</h2></summary><div class="small" style="line-height:1.8;margin-top:10px">
    <b>Opportunities</b>: exact contracts with the price you can get, the no-vig probability (Pinnacle with the margin removed), EV at that price and the suggested stake. Eligible means +EV at a fresh price at a book you use; everything else is the watch list. Select a row for the detail panel: Prices (the price ruler, the venue ladder), Evidence and the thresholds. <b>Markets</b>: how Pinnacle moved, scored 0 to 100 (descriptive), with hit rates of past ratings. <b>Research</b>: every game, the books, stats windows, players and props. <b>Performance</b>: paper results, signal grading and your bets, kept apart. <b>Journal</b>: what you bet, in the units of the day you placed it, with an audit trail. <b>Ctrl+K</b> opens the command menu.<br>Back up the database with <code>python -m iridium backup</code>. Iridium never places bets.${slot("settings.help", st)}</div></details>
  <div class="card soft"><div class="flex between"><h2 style="margin:0">Quit Iridium</h2><button class="btn bad sm" ${act("st.quit")}>Quit</button></div></div>`;
  wireForm(root.querySelector("#setform"));
  if (!ST.health && !ST.healthError) loadHealth();
  loadEstimate(saved);
}
// ---- the inline form. What is typed survives a re-render of the page (a league ticked, a glow changed), and the Save Changes
// bar shows only while the form differs from what is saved. Nothing is sent until Save Changes.
const RETIRED = ["barstool"];                                                // closed in 2023: offered only to someone who already has it ticked
const SCOPES = [["us_markets", "US Markets"], ["us_all", "US All"], ["my_books", "My Venues"], ["all", "All Global"]];
const FORM = {draft: null, base: null};
const entries = f => JSON.stringify([...new FormData(f).entries()]);
function restore(f, json) {
  const ent = JSON.parse(json);
  for (const el of f.elements) { if (!el.name) continue;
    if (el.type === "checkbox" || el.type === "radio") el.checked = ent.some(([k, v]) => k === el.name && v === el.value);
    else { const hit = ent.find(([k]) => k === el.name); if (hit) el.value = hit[1]; } }
}
const RULES = {bankroll: [1, 1e9, "Enter a bankroll of at least $1."], unit_size: [0.5, 1e7, "Enter a unit of at least $0.50."], monthly_goal: [0, 1e9, "Enter 0 or more."],
  max_exposure_pct: [1, 100, "Enter 1 to 100."], max_event_exposure_pct: [1, 100, "Enter 1 to 100."], max_team_exposure_pct: [1, 100, "Enter 1 to 100."], max_venue_exposure_pct: [1, 100, "Enter 1 to 100."], max_stake_pct: [0.1, 25, "Enter 0.1 to 25."]};
function check(f) {
  let bad = 0;
  for (const [name, [lo, hi, msg]] of Object.entries(RULES)) { const el = f.elements[name]; if (!el) continue;
    const x = Number(el.value); let m = el.value === "" || !Number.isFinite(x) || x < lo || x > hi ? msg : "";
    if (!m && name === "unit_size" && x > Number(f.elements.bankroll.value)) m = "A unit cannot be larger than the bankroll.";
    const lab = el.closest("label"); let e = lab.querySelector(".ferr");
    if (m && !e) { e = document.createElement("small"); e.className = "ferr"; e.id = "set-err-" + name; e.setAttribute("role", "alert"); lab.appendChild(e); el.setAttribute("aria-describedby", e.id); }
    if (e) { if (m) e.textContent = m; else { e.remove(); el.removeAttribute("aria-describedby"); } }
    el.setAttribute("aria-invalid", String(!!m)); if (m) bad++; }
  return bad;
}
function paint(f) {
  const dirty = FORM.draft != null && FORM.draft !== FORM.base; const bad = dirty ? check(f) : 0;
  const bar = f.querySelector("#setbar"); bar.hidden = !dirty;
  f.querySelector("#setbar-note").textContent = bad ? `Fix ${bad} field${bad === 1 ? "" : "s"} to save` : "Unsaved changes";
  f.querySelector("#setbar-save").disabled = bad > 0;
}
function wireForm(f) {
  if (!f) return;
  FORM.base = entries(f);
  if (FORM.draft && FORM.draft !== FORM.base) restore(f, FORM.draft); else FORM.draft = null;
  const edit = ev => { const t = ev.target;
    if (t.name === "venue_preset") { if (t.value === "custom") f.querySelector("#set-venues").open = true; else { const want = new Set(presetBooks(t.value)); for (const b of f.querySelectorAll('input[name="book"]')) b.checked = want.has(b.value); } }
    if (t.name === "book") { const now = new Set([...f.querySelectorAll('input[name="book"]:checked')].map(b => b.value)); const r = f.querySelector(`input[name="venue_preset"][value="${presetOf(now) || "custom"}"]`); if (r) r.checked = true; }
    FORM.draft = entries(f); paint(f); };
  // a tick, a choice or a list pick redraws parts of the form: that cross-fades like a tab does; typing stays instant
  const pick = ev => /^(checkbox|radio|select-one)$/.test(ev.target.type);
  f.addEventListener("input", ev => pick(ev) ? shiftRun(() => edit(ev)) : edit(ev)); f.addEventListener("change", ev => { if (!pick(ev)) edit(ev); });
  paint(f);
}
on("st.pageBank", v => { const f = document.getElementById("setform"); if (!f) return; f.elements.bankroll.value = v; f.elements.bankroll.dispatchEvent(new Event("input", {bubbles: true})); });
on("st.pageDiscard", () => { FORM.draft = null; emit(); toast("Changes discarded."); });
on("st.savePage", async (d, f) => {
  if (check(f)) { f.querySelector('[aria-invalid="true"]')?.focus(); return; }
  const books = d.venue_preset && d.venue_preset !== "custom" ? presetBooks(d.venue_preset) : [...f.querySelectorAll('input[name="book"]:checked')].map(b => b.value);
  const body = {bankroll: +d.bankroll, unit_size: +d.unit_size, monthly_goal: +d.monthly_goal || 0, max_exposure_pct: +d.max_exposure_pct / 100, max_event_exposure_pct: +d.max_event_exposure_pct / 100,
    max_team_exposure_pct: +d.max_team_exposure_pct / 100, max_venue_exposure_pct: +d.max_venue_exposure_pct / 100, my_books: books, setup_done: true, display_name: (d.display_name || "").trim()};
  each("setup.save", d, body);                                  // the fields a feature put in the form (js/slots.js)
  const save = f.querySelector("#setbar-save"); save.disabled = true;
  let stored;
  try { stored = await post("/api/settings", body); } catch (e) { save.disabled = false; toast("Your settings were not saved: " + e.message, true); return; }
  if (d.board_scope) setPref("boardScope", d.board_scope);
  if (S.status) S.status.user = {...S.status.user, ...stored};
  FORM.draft = null;
  await loadStatus();
  if (S.board) { try { S.board = await api(boardUrl()); S.lastOk.board = Date.now(); } catch (e) {} }   // the stored prices, read again for the new venues, scope and caps: no scan, no credits
  await invalidateRecords(); emit(); toast("Settings saved. The board was re-read from the last scan; no credits used.");
});
function estimateHtml(saved) {
  const e = ST.estimate; const key = saved.sports.join(",") + "|" + saved.mode;
  if (!e || ST.estimateKey !== key) return `<span class="muted">estimating…</span>`;
  if (e.error) return `<span class="miss">${esc(e.error)}</span>`;
  if (e.mode !== "live") return `<span>0 Credits</span> <small>Demo · no API use</small>`;
  return `<span class="${e.allowed ? "" : "warn"}">About ${e.total} Credits</span> <small>${e.n_leagues} league${e.n_leagues === 1 ? "" : "s"} × ${e.regions} regions × ${e.markets} markets + ${e.scores_credits} scores${e.remaining != null ? ` · ${e.remaining} left, reserve ${e.reserve}` : ""}${e.allowed ? "" : ` · <span class="warn">blocked by the reserve</span>`}</small>`;
}
async function loadEstimate(saved) {
  const key = saved.sports.join(",") + "|" + saved.mode;
  if ((ST.estimate && ST.estimateKey === key) || ST.estimateAsking === key) return;      // one request per choice of leagues, even when the page is redrawn before the answer
  ST.estimateAsking = key;
  try { ST.estimate = await api(`/api/scan/estimate?sports=${encodeURIComponent(saved.sports.join(","))}${saved.mode ? "&mode=" + saved.mode : ""}`); } catch (e) { ST.estimate = {error: e.message}; }
  ST.estimateKey = key; ST.estimateAsking = null; const el = document.getElementById("scan-estimate"); if (el) el.innerHTML = estimateHtml(saved);
}
on("st.notifyWatches", async (a, el) => { const v = el.checked; if (await optimistic(() => {}, () => post("/api/settings", {notify_watches: v}), () => { el.checked = !v; }, "The alert setting")) { await loadStatus(); toast(v ? "Watch alerts on." : "Watch alerts off."); } });
on("st.backup", async () => { const r = await post("/api/backup"); toast(`Backup written: ${r.path} (schema v${r.schema_version})`); });
on("st.diagnostics", async () => { const d = await api("/api/diagnostics"); const txt = JSON.stringify(d, null, 2); modal(`<div class="flex between"><h2 style="margin:0">Diagnostics</h2>${closeBtn()}</div><div class="muted small" style="margin:4px 0 10px">Credentials redacted; bankroll, stakes and profit left out. Nothing is sent anywhere.</div><pre class="explain" style="max-height:50vh;overflow:auto;font-size:var(--fs-12)">${esc(txt)}</pre><div style="margin-top:8px">${copyBtn(txt, "Copy Diagnostics", "Diagnostics copied")}</div>`, "", "Diagnostics"); });
on("st.feedback", async () => { const f = await api("/api/feedback"); const txt = JSON.stringify(f.diagnostics, null, 2);
  modal(`<div class="flex between"><h2 style="margin:0">Feedback · Iridium ${esc(f.version)}</h2>${closeBtn()}</div><p class="small" style="margin:8px 0">${esc(f.note)}</p>${f.mailto ? `<a class="btn" href="${esc(f.mailto)}">Open Mail To ${esc(f.contact)}</a>` : ""} ${copyBtn(txt, "Copy Diagnostics", "Diagnostics copied")}<details style="margin-top:12px"><summary class="small muted" style="cursor:pointer">What will be included</summary><pre class="explain" style="max-height:40vh;overflow:auto;font-size:var(--fs-12)">${esc(txt)}</pre></details>`, "", "Feedback"); });
on("st.presentation", async action => { toast(action === "seed" ? "Seeding the demo dataset…" : "Resetting the demo dataset…"); const r = await post(`/api/presentation?action=${action}`); await loadStatus(); const {loadAll} = await import("../core.js"); await loadAll(); emit(); toast(action === "seed" ? `Demo dataset seeded: ${r.presentation.features.settled_bets} settled bets, ${r.presentation.features.pending_bets} pending, ${r.presentation.features.watches} watches.` : `Demo dataset removed: ${r.removed.journal} bets, ${r.removed.watches} watches.`); });
function appearanceCard(u = {}) {
  const p = prefs(); const glow = p.glow || "standard";
  const seg = (name, opts, cur) => `<div class="seg" role="group" aria-label="${esc(name)}">${opts.map(([k, l]) => `<button type="button" aria-pressed="${cur === k}" ${act("ap." + name, k)}>${l}</button>`).join("")}</div>`;
  return `<div class="card sc"><div class="sh"><h2>Display, Motion And Audio</h2></div><div class="srows">
    <div><span>Definitions</span><b><label class="switch"><input type="checkbox" data-change="ap.beginner" ${u.beginner_mode !== false ? "checked" : ""}>"?" Next To Metric Names</label></b></div>
    <div><span>Glow</span><b>${seg("glow", [["standard", "Standard"], ["subtle", "Subtle"], ["off", "Off"]], glow)}</b></div>
    <div><span>Motion</span><b>${seg("motion", [["auto", "Auto (System)"], ["full", "Full"], ["reduced", "Reduced"]], motionPref())} <small>${motionPref() === "auto" && document.documentElement.dataset.motion === "reduced" ? "System: reduced" : ""}</small></b></div>
    <div><span>Background Light</span><b><label class="switch"><input type="checkbox" data-change="ap.ambient" ${p.ambient === "off" ? "" : "checked"}>Moving</label> <small>Off holds it still</small></b></div>
    <div><span>Density</span><b>${seg("density", [["comfortable", "Comfortable"], ["compact", "Compact"]], p.density === "compact" ? "compact" : "comfortable")}</b></div>
    <div><span>Intro</span><b><label class="switch"><input type="checkbox" data-change="ap.introOn" ${p.intro === "off" ? "" : "checked"}>Play On Launch</label> <button class="btn ghost sm" ${act("ap.intro")}>Replay Intro</button></b></div>
    <div><span>Intro Audio</span><b>${seg("sound", [["off", "Sound Off"], ["on", "Sound On"]], p.introSound === true ? "on" : "off")}</b></div></div></div>`;
}
on("ap.ambient", (a, el) => { setPref("ambient", el.checked ? "on" : "off"); document.documentElement.dataset.light = el.checked ? "on" : "off"; });   // js/motion.js watches the attribute
on("ap.sound", v => { setPref("introSound", v === "on"); emit(); });
on("ap.introOn", (a, el) => { setPref("intro", el.checked ? "on" : "off"); });
on("ap.glow", g => { setPref("glow", g); applyAppearance(); emit(); });
on("ap.density", d => { setPref("density", d); applyAppearance(); emit(); });
on("ap.motion", m => { setPref("motion", m); applyAppearance(); emit(); });
on("ap.intro", async () => { const m = await import("../intro.js"); m.replayIntro(); });
on("ap.beginner", async (a, el) => { const v = el.checked; if (!(await optimistic(() => { S.beginner = v; }, () => post("/api/settings", {beginner_mode: v}), () => { S.beginner = !v; el.checked = !v; }, "The definitions setting"))) return; await loadStatus(); emit(); toast(el.checked ? "Definitions on." : "Definitions off."); });
on("ap.reset", () => modal(`<h2>Reset UI Preferences?</h2><p class="muted small">Density, columns, Lens size, pins and saved views in this browser go back to their defaults. Your bankroll, journal and every recorded call stay as they are.</p><div class="flex" style="justify-content:flex-end"><button class="btn ghost" ${act("modal.close")}>Cancel</button><button class="btn" ${act("ap.resetConfirm")}>Reset</button></div>`, "narrow", "Reset UI preferences"));
on("ap.resetConfirm", () => { try { localStorage.removeItem("iridium.prefs"); localStorage.removeItem("iridium.opp"); } catch (e) {} closeDialogs(); toast("UI preferences reset; reloading."); setTimeout(() => location.reload(), 600); });
function healthHtml(h) {
  const sports = Object.entries(h.sports || {});
  const ok = h.scan_age_min != null && h.scan_age_min < 120;
  return `<div class="kv"><b>Last Scan</b><span>${h.last_scan ? esc(when(h.last_scan)) + " (" + esc(ago(h.scan_age_min)) + ")" : "never"} · ${esc(h.environment || "")} · provider ${esc(h.provider || "N/A")}</span>
    <b>Pinnacle Quotes</b><span>${h.pinnacle_quote_age_min?.n ? `${h.pinnacle_quote_age_min.n} games, average age ${esc(ageText(h.pinnacle_quote_age_min.avg))}, oldest ${esc(ageText(h.pinnacle_quote_age_min.max))}, stale share ${Math.round(100 * (h.stale_share || 0))}%` : "no quotes yet"}</span>
    <b>Last Settlement</b><span>${h.last_settlement ? `${esc(when(h.last_settlement.ran_at))}: ${h.last_settlement.graded_close} closes, ${h.last_settlement.graded_results} results, ${h.last_settlement.journal_settled} journal bets` : "not run yet"}</span>
    <b>Database</b><span>${Object.entries(h.db || {}).map(([k, v]) => k + " " + v).join(" · ")} · schema v${h.schema_version}</span>
    <b>API Credits</b><span>${h.credits_remaining == null || h.credits_remaining === "" ? "Not Reported" : esc(String(h.credits_remaining))}</span></div>
    ${sports.length ? `<div class="tblwrap" style="margin-top:10px"><table class="tbl compact"><thead><tr><th>League</th><th class="num">Games</th><th class="num">Analysed</th><th>Status</th></tr></thead><tbody>${sports.map(([k, v]) => `<tr><td>${esc(SPORT_NAMES[k] || k)}</td><td class="num">${v.events}</td><td class="num">${v.analysed}</td><td><span class="chip ${v.status === "ok" ? "good" : (v.status === "no_events" ? "outline" : "bad")}">${esc(v.status.replace("_", " "))}</span>${v.error ? ` <span class="muted small">${esc(v.error)}</span>` : ""}</td></tr>`).join("")}</tbody></table></div>` : ""}
    ${(h.errors || []).length ? `<div class="warnbox" style="margin-top:10px">${h.errors.slice(0, 6).map(e => `<div>· ${esc(e)}</div>`).join("")}</div>` : ""}${slot("settings.health", h)}`;
}
async function loadHealth() { try { ST.health = await api("/api/health"); ST.healthError = null; } catch (e) { ST.healthError = e.message; } const el = document.getElementById("health-body"); if (el) el.innerHTML = ST.health ? healthHtml(ST.health) : errorBox(ST.healthError, "st.health"); }
on("st.health", () => { ST.health = null; loadHealth(); });
on("st.league", (s, el) => { const p = scanPrefs(); const set = new Set(p.sports); if (el.checked) set.add(s); else set.delete(s); savePrefs({...p, sports: [...set]}); emit(); });
on("st.all", all => { const p = scanPrefs(); savePrefs({...p, sports: all ? SPORTS.slice() : []}); emit(); });
on("st.mode", (a, el) => { savePrefs({...scanPrefs(), mode: el.value}); emit(); });
on("st.alert", (a, el) => { savePrefs({...scanPrefs(), alert: el.checked}); });
const alertFields = () => ({discord_webhook: document.getElementById("al-discord").value.trim(), ntfy_topic: document.getElementById("al-ntfy").value.trim(), alert_min_edge: Number(document.getElementById("al-edge").value)});
async function saveAlerts() {
  const want = alertFields(), out = document.getElementById("alert-out2");
  if (!Number.isFinite(want.alert_min_edge) || want.alert_min_edge < 0 || want.alert_min_edge > 50) { out.textContent = "Enter a minimum edge from 0 to 50."; return false; }
  const got = await post("/api/settings", want);
  const bad = got.discord_webhook !== want.discord_webhook ? "That is not a Discord webhook address, so it was not saved." : (got.ntfy_topic !== want.ntfy_topic ? "An ntfy topic is letters, digits, dashes and underscores, so it was not saved." : "");
  await loadStatus(); const o = document.getElementById("alert-out2"); if (o) o.textContent = bad || "Saved.";
  return !bad;
}
on("st.alertSave", async () => { try { await saveAlerts(); } catch (e) { document.getElementById("alert-out2").textContent = "Not saved: " + e.message; } });
on("st.alertSend", async () => { try { if (!(await saveAlerts())) return; const r = await post("/api/alerts/test"); document.getElementById("alert-out2").textContent = r.none ? "No channel is set up yet: add a webhook or a topic." : Object.entries(r).map(([k, v]) => `${k}: ${/^2\d\d$/.test(v) ? "sent" : v}`).join(" · ").slice(0, 160); } catch (e) { document.getElementById("alert-out2").textContent = "Failed: " + e.message; } });
on("st.alertTest", async () => { const out = document.getElementById("alert-out"); out.textContent = "sending…"; try { const r = await post("/api/alert-test"); out.textContent = JSON.stringify(r).slice(0, 120); } catch (e) { out.textContent = "failed: " + e.message; } });
on("st.quit", () => modal(`<h2>Quit Iridium?</h2><p class="muted small">The local server stops and this page will no longer respond. Start Iridium again from the app icon.</p><div class="flex" style="justify-content:flex-end"><button class="btn ghost" ${act("modal.close")}>Cancel</button><button class="btn bad" ${act("st.quitConfirm")}>Quit</button></div>`, "narrow", "Quit"));
on("st.quitConfirm", async () => { try { await post("/api/shutdown"); } catch (e) {} closeDialogs(); document.getElementById("app").innerHTML = `<div class="empty" style="padding:80px 20px"><h2>Iridium has stopped.</h2><p class="muted">You can close this tab. Open the Iridium app again to restart.</p></div>`; });

// ---- first-run setup / settings dialog
let setupBooks = new Set();
// The venues a preset stands for, from the directory's own groups (iridium/markets/__init__.py). The first-run default is the
// US sportsbooks and markets together: with only the markets, every row on the board reads Indicative Quote until a resting
// bid target exists, so a new reader would see no stake at all.
const PRESETS = [["us_markets", "US Markets & Exchanges", ["us_markets"], "US Prediction Markets & Exchanges"], ["us_all", "US Sportsbooks + Markets", ["us_markets", "us_books"], "US Sportsbooks + Markets"], ["custom", "Custom Selection", [], "Custom Venues"]];
const DEFAULT_PRESET = "us_all";
const presetBooks = k => { const groups = (PRESETS.find(p => p[0] === k) || [])[2] || []; return (S.books?.directory || []).filter(b => groups.includes(b.group)).map(b => b.key); };
const presetOf = books => { const mine = [...books].sort().join(","); const hit = PRESETS.find(([k]) => k !== "custom" && mine && presetBooks(k).sort().join(",") === mine); return hit ? hit[0] : (books.size ? "custom" : null); };
export function openSetup() {
  const u = S.status?.user || {}; setupBooks = new Set(u.my_books || []);
  const dir = (S.books?.directory || []);
  const firstRun = !u.setup_done;
  const preset = presetOf(setupBooks) || (firstRun ? DEFAULT_PRESET : "custom");
  const feed = slot("setup.feed", u);
  const label = t => `<div class="muted small" style="text-transform:uppercase;letter-spacing:.5px;margin-bottom:8px">${t}</div>`;
  // never a trap: the dialog always has its close button, and a first visit can go straight to the board with the defaults
  modal(`<div class="flex between"><h2 style="margin:0">${firstRun ? "Welcome To Iridium" : "Settings"}</h2>${closeBtn()}</div>
    ${slot("setup.top", u)}
    <form data-submit="st.saveSetup" class="form setup-form" style="margin-top:14px">
      <div style="grid-column:1/-1">${label("1 · Where Do You Trade?")}
        <div class="bookpick" role="radiogroup" aria-label="Venues counted toward the plan">${PRESETS.map(([k, l]) => `<label class="check"><input type="radio" name="venue_preset" value="${k}" data-change="st.preset" ${preset === k ? "checked" : ""}>${esc(l)}</label>`).join("")}</div>
        <div class="muted small" style="margin-top:6px">These are the venues counted toward the plan. Every other venue's price stays on screen, and the Venue Scope bar on Market Desk switches in one click.</div></div>
      <div style="grid-column:1/-1">${label("2 · Bankroll")}<label class="f">Bankroll ($)<input name="bankroll" type="number" min="1" step="1" value="${u.bankroll ?? 1000}" required data-input="st.bankroll" autofocus></label>
        <div class="flex" style="gap:8px;margin-top:8px" role="group" aria-label="Quick bankroll">${[250, 1000, 5000].map(v => `<button type="button" class="chipbtn" ${act("st.bankFill", v)}>${money(v)}</button>`).join("")}</div></div>
      <div style="grid-column:1/-1">${label("3 · Data Source")}
        <div class="small">${S.status?.live_possible ? "An Odds API key is saved: scans use live prices." : "Explore the built-in demo snapshot. It costs nothing and needs no account."}</div>
        ${feed ? `<details class="sdet"><summary>Paste The Odds API Key</summary><div style="margin-top:8px">${feed}</div></details>` : ""}</div>
      <details class="sdet setup-advanced" style="grid-column:1/-1" ${firstRun ? "" : "open"}><summary>Advanced Risk &amp; Book Rules</summary><div class="form">
        <label class="f" style="grid-column:1/-1">Name <span style="text-transform:none;letter-spacing:0">(optional)</span><input name="display_name" maxlength="40" value="${esc(u.display_name || "")}" autocomplete="off"></label>
        <label class="f">Unit: One Normal Bet ($)<input name="unit_size" type="number" min="0.5" step="0.5" value="${u.unit_size ?? 10}" required data-input="st.unitTouched"></label>
        <label class="f">Monthly Goal ($)<input name="monthly_goal" type="number" min="0" step="10" value="${u.monthly_goal ?? 300}"></label>
        <label class="f">Total Exposure Limit (% Of Bankroll)<input name="max_exposure_pct" type="number" min="1" max="100" step="1" value="${Math.round(100 * (u.max_exposure_pct ?? 0.15))}"></label>
        <label class="f">Per Game (% Of Bankroll)<input name="max_event_exposure_pct" type="number" min="1" max="100" step="1" value="${Math.round(100 * (u.max_event_exposure_pct ?? 0.05))}"></label>
        <label class="f">Per Team (% Of Bankroll)<input name="max_team_exposure_pct" type="number" min="1" max="100" step="1" value="${Math.round(100 * (u.max_team_exposure_pct ?? 0.05))}"></label>
        <label class="f">Per Venue (% Of Bankroll)<input name="max_venue_exposure_pct" type="number" min="1" max="100" step="1" value="${Math.round(100 * (u.max_venue_exposure_pct ?? 0.5))}"></label>
        ${slot("setup.sizing", u)}
        <div style="grid-column:1/-1"><div class="muted small" style="text-transform:uppercase;letter-spacing:.5px;margin-bottom:8px">My Books <span style="text-transform:none;letter-spacing:0">(used with Custom Selection; none selected = the US venues)</span></div>
          <div class="bookpick" id="bookpick">${dir.slice(0, 17).map(b => `<label class="check"><input type="checkbox" data-change="st.book" data-arg="${esc(JSON.stringify(b.key))}" ${setupBooks.has(b.key) ? "checked" : ""}>${esc(b.name)}</label>`).join("")}${[...setupBooks].filter(k => !dir.slice(0, 17).some(b => b.key === k)).map(k => `<label class="check"><input type="checkbox" data-change="st.book" data-arg="${esc(JSON.stringify(k))}" checked>${esc(bookName(k))}</label>`).join("")}</div>
          <div class="flex" style="margin-top:10px"><select id="bookmore" aria-label="Add another book"><option value="">Add Another Book</option>${dir.slice(17).map(b => `<option value="${esc(b.key)}">${esc(b.name)}</option>`).join("")}</select><button type="button" class="btn ghost sm" ${act("st.addBook")}>Add</button></div></div>
        ${slot("setup.more", u)}
        <label class="switch" style="grid-column:1/-1"><input type="checkbox" name="beginner_mode" ${u.beginner_mode !== false ? "checked" : ""}>Show "?" definitions next to metric names</label>
      </div></details>
      <div class="setup-actions" style="grid-column:1/-1">${firstRun ? `<button type="button" class="btn ghost" ${act("st.exploreDefaults")}>Explore Desk With US Defaults</button>` : `<button type="button" class="btn ghost" ${act("modal.close")}>Cancel</button>`}<button class="btn">${firstRun ? "Save &amp; Open Opportunities" : "Save"}</button></div>
    </form>`, "narrow", firstRun ? "Welcome To Iridium" : "Settings");
}
const customPreset = () => { const r = document.querySelector('input[name="venue_preset"][value="custom"]'); if (r) r.checked = true; const d = document.querySelector(".setup-advanced"); if (d) d.open = true; };
on("st.preset", (a, el) => { if (el.value === "custom") customPreset(); });
on("st.bankFill", v => { const f = document.querySelector('form[data-submit="st.saveSetup"]'); if (!f) return; f.bankroll.value = v; if (!f.unit_size.dataset.touched) f.unit_size.value = Math.max(1, Math.round(v / 100)); f.bankroll.focus(); });
on("st.exploreDefaults", async () => {            // the defaults, recorded so the dialog does not come back on every load; everything stays editable in Settings
  const books = presetBooks(DEFAULT_PRESET);
  closeDialogs("modal");
  try { await post("/api/settings", {setup_done: true, my_books: books}); if (S.status) S.status.user = {...S.status.user, setup_done: true, my_books: books}; if (S.board) S.board = await api(boardUrl()); } catch (e) { toast("Your defaults could not be saved: " + e.message, true); }
  go("opportunities"); emit();
});
on("settings.open", () => openSetup());
on("st.bankroll", (a, el) => { const un = el.form.unit_size; if (!un.dataset.touched) un.value = Math.max(1, Math.round(el.value / 100)); });
on("st.unitTouched", (a, el) => { el.dataset.touched = 1; });
on("st.book", (k, el) => { if (el.checked) setupBooks.add(k); else setupBooks.delete(k); customPreset(); });
on("st.addBook", () => { const s = document.getElementById("bookmore"); const k = s.value; if (!k) return; customPreset(); if (!setupBooks.has(k)) { setupBooks.add(k); document.getElementById("bookpick").insertAdjacentHTML("beforeend", `<label class="check"><input type="checkbox" data-change="st.book" data-arg="${esc(JSON.stringify(k))}" checked>${esc(bookName(k))}</label>`); } s.value = ""; });
on("st.saveSetup", async d => {
  const body = {bankroll: +d.bankroll, unit_size: +d.unit_size, monthly_goal: +d.monthly_goal, max_exposure_pct: (+d.max_exposure_pct || 15) / 100, max_event_exposure_pct: (+d.max_event_exposure_pct || 5) / 100,
    max_team_exposure_pct: (+d.max_team_exposure_pct || 5) / 100, max_venue_exposure_pct: (+d.max_venue_exposure_pct || 50) / 100, my_books: (d.venue_preset && d.venue_preset !== "custom" ? presetBooks(d.venue_preset) : [...setupBooks]), beginner_mode: d.beginner_mode === "on", setup_done: true, display_name: (d.display_name || "").trim()};
  each("setup.save", d, body);                                  // a feature adds the fields it put in the dialog (js/slots.js)
  // the new bankroll, unit and name are on screen at once; if the server refuses, they go back and the dialog reopens
  const was = S.status ? S.status.user : null, wasBeginner = S.beginner;
  const ok = await optimistic(() => { if (S.status) S.status.user = {...was, ...body}; S.beginner = body.beginner_mode; closeDialogs("modal"); toast(was && was.setup_done ? "Saved. The board is re-read for your venues and limits; no credits used." : "Saved. Now press Scan (top right) to see the demo board."); emit(); },
    () => post("/api/settings", body), () => { if (S.status) S.status.user = was; S.beginner = wasBeginner; emit(); openSetup(); }, "Your settings");
  if (ok && S.board) { try { S.board = await api(boardUrl()); S.lastOk.board = Date.now(); } catch (e) {} }   // the stored prices, read again for the new venues, bankroll and limits: no scan, no credits
  if (ok) { await invalidateRecords(); emit(); }
  if (ok && !(was && was.setup_done)) go("opportunities");        // a first save lands on the contracts   // Home, Journal and Performance re-read the new name, goal and bankroll
});
