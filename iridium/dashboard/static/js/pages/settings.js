// ============================================================================
// Settings: five sections (venues and scope, bankroll and caps, data feed, display, data and workspace), then data health,
// and help. The first two are one form with Save Changes and Discard; the rest apply as they are changed.
// ============================================================================
import {S, SPORTS, SPORT_NAMES, esc, act, money, when, ageText, api, post, toast, optimistic, on, emit, modal, closeBtn, closeDialogs, loadStatus, bookName, T, skeleton, errorBox, prefs, setPref, applyAppearance, copyBtn, ago, settingsChanged, motionPref, copyText, shiftRun} from "../core.js";
import {boardUrl, go} from "../core.js";
import {sentence} from "../core.js";
import {slot, each} from "../slots.js";
import {invalidateRecords} from "../logform.js";

const ST = {health: null, healthError: null, estimate: null, estimateKey: null};
// NBA and NFL are the leagues the desk is built around; the rest sit under Secondary Leagues (Advanced).
const PRIMARY = ["nba", "nfl"];
const leagueChecks = (list, on_) => list.map(s => `<label class="check"><input type="checkbox" data-change="st.league" data-arg="${esc(JSON.stringify(s))}" ${on_.has(s) ? "checked" : ""}>${SPORT_NAMES[s]}</label>`).join("");
export const scanPrefs = () => { let saved = {}; try { saved = JSON.parse(localStorage.getItem("iridium.scan") || "{}"); } catch (e) {} const sports = Array.isArray(saved.sports) ? saved.sports : (S.status?.sports || SPORTS); return {sports, mode: saved.mode || "", alert: !!saved.alert}; };   // an intentional empty list stays empty
const savePrefs = p => { try { localStorage.setItem("iridium.scan", JSON.stringify(p)); } catch (e) {} };

const vcount = n => n ? String(n) : "None";
/** The jump list: one button per section heading, made from the headings the page has, so a section added by a feature is listed too. */
function jumpList(root) {
  const hs = [...root.querySelectorAll("h2")]; hs.forEach((h, i) => { h.id = "set-s" + i; h.tabIndex = -1; h.dataset.sj = ""; });
  root.insertAdjacentHTML("afterbegin", `<nav class="sjump" aria-label="Settings sections">${hs.map(h => `<button type="button" class="btn link" ${act("st.jump", h.id)}>${esc(h.textContent.trim())}</button>`).join("")}</nav>`);
}
on("st.jump", id => { const h = document.getElementById(id); if (!h) return; const d = h.closest("details"); if (d) d.open = true; h.scrollIntoView({block: "start"}); h.focus({preventScroll: true}); });
export function renderSettings(root) {
  const saved = scanPrefs(); const on_ = new Set(saved.sports); const u = S.status?.user || {};
  const st = S.status || {};
  const errs = (S.scanErrors || []).length ? `<div class="warnbox" style="margin-top:12px"><b>Warnings from the last scan</b>${S.scanErrors.slice(0, 12).map(e => `<div class="small">· ${esc(e)}</div>`).join("")}</div>` : "";
  const credits = st.credits_remaining == null || st.credits_remaining === "" ? "Not reported" : esc(String(st.credits_remaining));
  const kellyTxt = st.kelly_fraction != null ? `${Number(st.kelly_fraction) % 1 === 0 ? st.kelly_fraction : Number(Number(st.kelly_fraction).toFixed(3))}×` : "Unavailable";
  const repriceNote = settingsChanged() ? `<span class="chip warn">Applies next scan</span>` : "";
  const mine = new Set(u.my_books || []); const preset = presetOf(mine) || "custom";
  const dir = (S.books?.directory || []).filter(b => !RETIRED.includes(b.key) || mine.has(b.key));
  const scopes = (S.board?.available_scopes || []).length ? S.board.available_scopes : SCOPES.map(([key, label]) => ({key, label}));
  const scope = prefs().boardScope || S.board?.scope || "";
  const sub = t => `<div class="sgroup">${t}</div>`;
  const pctIn = (name, label, dflt) => `<label class="f"${name === "max_exposure_pct" ? ' title="Total open risk"' : ""}>${label}<input name="${name}" type="number" inputmode="numeric" min="1" max="100" step="1" value="${Math.round(100 * (u[name] ?? dflt))}" required></label>`;
  root.innerHTML = `<div class="sgrid" style="align-items:start"><div class="scol"><form id="setform" class="scol" data-submit="st.savePage" novalidate>
    <div class="card sc"><div class="sh"><h2>Venues</h2></div>
      <div class="vlist one" role="radiogroup" aria-label="Venue preset">${PRESETS.map(([k, l, , long]) => `<label class="vrow" title="${esc(l)}"><input type="radio" name="venue_preset" value="${k}" ${preset === k ? "checked" : ""}><span>${esc(long)}</span></label>`).join("")}</div>
      <details class="sdet" id="set-venues" ${document.getElementById("set-venues")?.open ? "open" : ""}><summary>Individual venues · <span id="set-vcount">${vcount(mine.size)}</span></summary>
        <div class="vlist" style="margin-top:10px">${venueRows(dir, mine)}</div>
        <div class="small">None ticked: US venues</div></details>
      <div class="form" style="margin-top:14px"><label class="f" title="Default board scope. Saving costs no credits.">Default scope<select name="board_scope">${scope ? "" : `<option value="" selected>Automatic</option>`}${scopes.map(s => `<option value="${esc(s.key)}" ${scope === s.key ? "selected" : ""}>${esc(sentence(s.label))}</option>`).join("")}</select></label></div>
      <div class="srows" style="margin-top:10px">${slot("settings.profile", u)}</div></div>
    <div class="card sc"><div class="sh"><h2>Bankroll</h2>${repriceNote}</div>
      <div class="form two"><div><label class="f">Bankroll ($)<input name="bankroll" type="number" inputmode="decimal" min="1" step="1" value="${u.bankroll ?? 1000}" required></label>
          <div class="flex" style="gap:8px;margin-top:8px" role="group" aria-label="Quick bankroll">${[250, 1000, 5000].map(v => `<button type="button" class="chipbtn" ${act("st.pageBank", v)}>${money(v)}</button>`).join("")}</div></div>
        <label class="f" title="Monthly goal">Goal ($)<input name="monthly_goal" type="number" inputmode="decimal" min="0" step="10" value="${u.monthly_goal ?? 300}"></label></div>
      ${sub("Stake")}
      <div class="form three"><label class="f" title="Unit: one normal bet">Unit ($)<input name="unit_size" type="number" inputmode="decimal" min="0.5" step="0.5" value="${u.unit_size ?? 10}" required></label>
        ${slot("setup.sizing", u)}</div>
      <div class="sgroup" title="Exposure caps">Caps (% of bankroll)</div>
      <div class="form two">${pctIn("max_exposure_pct", "Total open", 0.15)}${pctIn("max_event_exposure_pct", "Per game", 0.05)}${pctIn("max_team_exposure_pct", "Per team", 0.05)}${pctIn("max_venue_exposure_pct", "Per venue", 0.5)}</div>
      ${sub("Profile")}
      <div class="form two"><label class="f">Name<input name="display_name" maxlength="40" placeholder="Optional" value="${esc(u.display_name || "")}" autocomplete="off"></label>
        ${slot("setup.more", u)}</div>
      <details class="sdet"><summary>Stake sizing</summary><div class="small">The suggested stake is ${esc(kellyTxt)} the full Kelly stake for the price and no-vig probability, capped at ${+(100 * (st.max_stake_pct ?? 0.03)).toFixed(1)}% of bankroll, then fitted under the caps above after what is already open. Bets on one game or one team share a cap. It is zero at or below the no-vig price and zero while the price or the reference is not current. ${st.sizing && (st.sizing.kelly_source === "starter" || st.sizing.max_source === "starter") ? "This is the starter size, half of Iridium's standard." : ""}</div></details></div>
  <div class="setup-actions" id="setbar" hidden><span class="small muted" id="setbar-note" role="status" style="margin-right:auto;align-self:center">Unsaved changes</span><button type="button" class="btn ghost" ${act("st.pageDiscard")}>Discard</button><button class="btn" id="setbar-save">Save changes</button></div>
  </form>${appearanceCard(u)}</div>
  <div class="scol">
    <div class="card sc"><div class="sh"><h2>Data feed</h2>${st.live_possible ? `<span class="chip good">Licensed feed configured</span>` : `<span class="chip warn">Demo mode</span>`}</div>
      <div class="srows">${slot("settings.data", st)}
        <div><span>Mode</span><b><select data-change="st.mode" aria-label="Mode"><option value="" ${!saved.mode ? "selected" : ""}>Auto (${st.live_possible ? "Live" : "Demo"})</option><option value="demo" ${saved.mode === "demo" ? "selected" : ""}>Demo</option><option value="live" ${saved.mode === "live" ? "selected" : ""} ${st.live_possible ? "" : "disabled"}>Live</option></select></b></div>
        <div><span>Credits left</span><b>${credits}${st.credits_remaining != null && st.credits_remaining !== "" && ST.health?.credits?.used != null ? ` <small>${esc(String(ST.health.credits.used))} used last scan</small>` : ""}</b></div>
        <div><span>Next scan</span><b id="scan-estimate">${estimateHtml(saved)}</b></div>
        ${slot("settings.scan", st)}
        ${st.automation?.enabled ? `<div><span>Automation</span><b><span class="chip warn">Every ${Number(st.automation.rescan_min)} min</span> <small>Inside ${st.automation.horizon_hours} h, reserve ${st.automation.credits_reserve} credits</small></b></div>` : ""}
        ${st.analyst_external ? `<div><span>AI Explanations</span><b><span class="chip warn">External</span> <small>Evidence sent to api.anthropic.com, never your stake or bankroll</small></b></div>` : ""}</div>
      <div class="sgroup">Leagues</div>
      <div class="scanbox">${leagueChecks(PRIMARY, on_)}</div>
      <details class="sdet" ${SPORTS.some(s => !PRIMARY.includes(s) && on_.has(s)) ? "open" : ""}><summary>More leagues</summary><div class="small muted" style="margin:6px 0">Each league costs credits per scan</div><div class="scanbox">${leagueChecks(SPORTS.filter(s => !PRIMARY.includes(s)), on_)}</div></details>
      <div class="flex" style="margin-top:10px"><button class="btn ghost sm" ${act("st.all", true)}>All</button><button class="btn ghost sm" ${act("st.all", false)}>None</button></div>
      <div class="sgroup">Alerts</div>
      <div class="srows"><div><span>Push alerts</span><b><label class="switch"><input type="checkbox" data-change="st.alert" ${saved.alert ? "checked" : ""}>Each scan</label> <button class="btn link" ${act("st.alertTest")}>Test</button><span class="muted small" id="alert-out"></span></b></div>
        <div><span>Watch alerts</span><b><label class="switch"><input type="checkbox" data-change="st.notifyWatches" ${u.notify_watches === false ? "" : "checked"}>On trigger</label> <small>${st.watches_active || 0} Active</small></b></div></div>
      <div style="display:grid;gap:10px;margin-top:12px;grid-template-columns:repeat(auto-fit,minmax(220px,1fr))">
        <label class="f">Discord webhook<input id="al-discord" type="password" autocomplete="off" spellcheck="false" placeholder="https://discord.com/api/webhooks/..." value="${esc(u.discord_webhook || "")}"></label>
        <label class="f">ntfy topic<input id="al-ntfy" type="text" autocomplete="off" spellcheck="false" maxlength="64" value="${esc(u.ntfy_topic || "")}"></label>
        <label class="f" title="Minimum edge that triggers an alert">Min edge (%)<input id="al-edge" type="number" inputmode="decimal" min="0" max="50" step="0.1" value="${esc(u.alert_min_edge ?? 2)}"></label></div>
      <div class="flex" style="margin-top:10px"><button class="btn ghost sm" ${act("st.alertSave")}>Save alerts</button><button class="btn ghost sm" ${act("st.alertSend")} title="Send a test notification">Send test</button><span class="muted small" id="alert-out2" role="status"></span></div>
      <details class="sdet"><summary>Providers</summary><div class="small">Odds and prices: The Odds API (Pinnacle, US books, Kalshi and Polymarket as indicative prices through The Odds API, exchanges), each with the book's own update time. Records and player logs in a commercial build: nflverse, CollegeFootballData, CollegeBasketballData, Retrosheet and Lahman where those terms allow. ESPN, the MLB Stats API, the NHL API and Baseball Savant are not used in commercial mode. Player props are fetched per game on demand.<br><br>To run live, get a free key at the-odds-api.com and paste it into <b>API key</b> above, then Check and save. There is no file to edit and no restart. Two things are still set in the <b>.env</b> file next to the app and need a restart: the alert channel (ntfy, Pushover or Telegram; alerts fire on eligibility changes only) and AUTO_RESCAN_MIN, which turns on automatic rescans.</div></details></div>
    <div class="card sc"><div class="sh"><h2>Workspace</h2></div>
      <div class="srows tail"><div><span>Backup</span><b><button class="btn ghost sm" ${act("st.backup")} aria-label="Back up now" title="Saved to data/backups">Back up</button></b></div>
        <div><span>Diagnostics</span><b><button class="btn ghost sm" ${act("st.diagnostics")}>View</button> <small>Credentials redacted · no bankroll, stakes or profit</small></b></div>
        <div><span>Feedback</span><b><button class="btn ghost sm" ${act("st.feedback")} title="${st.contact_configured ? "Opens your mail app" : (st.support?.discord ? "Copies diagnostics for Discord" : "No contact address set")}" aria-label="Send feedback">Send</button> <small>Nothing is sent automatically</small></b></div>
        ${slot("settings.support", st)}
        <div><span title="UI preferences">Preferences</span><b><button class="btn ghost sm" ${act("ap.reset")} aria-label="Reset UI preferences">Reset UI</button> <small>Never your records</small></b></div>
        <div><span>Policies</span><b><a class="btn link" href="/privacy" target="_blank" rel="noopener">Privacy</a><a class="btn link" href="/terms" target="_blank" rel="noopener">Terms</a><a class="btn link" href="/risk" target="_blank" rel="noopener">Risk</a><a class="btn link" href="/security" target="_blank" rel="noopener">Security</a></b></div>
        <div><span>Version</span><b title="Schema v${st.schema_version ?? ""}">${esc(st.version || "")}</b></div>
        ${(st.last_mode || st.mode) === "demo" ? `<div><span>Demo dataset</span><b><button class="btn ghost sm" ${act("st.presentation", "seed")}>Seed</button> <button class="btn ghost sm" ${act("st.presentation", "reset")}>Reset</button> <small>${st.presentation?.seeded ? `Synthetic, seeded ${esc(when(st.presentation.seeded_at))}` : "Synthetic, demo only"}</small></b></div>` : ""}</div></div></div>
  </div>
  <div class="card"><div class="sh"><h2>Data health</h2><button class="btn ghost sm" ${act("st.health")}>Refresh</button></div><div id="health-body">${ST.health ? healthHtml(ST.health) : (ST.healthError ? errorBox(ST.healthError, "st.health") : skeleton(2))}</div>${errs}</div>
  <details class="card soft sdet"><summary><h2 style="display:inline;margin:0">Help</h2></summary><div class="small" style="line-height:1.8;margin-top:10px">
    <b>Contracts</b>: exact contracts with the price you can get, the no-vig probability (Pinnacle with the margin removed), EV at that price and the suggested stake. Eligible means +EV at a fresh price at a book you use; everything else is the watch list. Select a row for the detail panel: Prices (the price ruler, the venue ladder), Evidence and the thresholds. <b>Markets</b>: how Pinnacle moved, scored 0 to 100 (descriptive), with hit rates of past ratings. <b>Research</b>: every game, the books, stats windows, players and props. <b>Bankroll</b>: paper results, signal grading and your bets, kept apart. <b>Bets</b>: what you bet, in the units of the day you placed it, with an audit trail. <b>Ctrl+K</b> opens the command menu.<br>Back up the database with <code>python -m iridium backup</code>; a backup is also taken before each schema upgrade. Iridium never places bets.<br><b>Your API key</b> is saved only in the .env file on this computer and is sent only to The Odds API, to check it and to fetch prices. A free key is at the-odds-api.com. <b>Diagnostics</b> redact credentials and carry no bankroll, stakes or profit. <b>Feedback</b> opens your mail app or copies the diagnostics; nothing is sent automatically. <b>AI explanations</b>, when turned on, send the evidence packet to api.anthropic.com and never your stake or bankroll. <b>Preferences, Reset UI</b> clears density, columns, panel size, pins and saved views, never your records. <b>More leagues</b> are thinner markets and each one costs credits on every scan. A price at a book you marked as limited comes off the board. The health check reads the files, the data folder, the database, your key and the stats source, and costs no credits.${slot("settings.help", st)}</div></details>`;
  jumpList(root);
  // Data And Workspace: rows run from the narrowest button to the widest, measured as drawn, so a row a feature adds finds its own place
  const tail = root.querySelector(".srows.tail"), bw = r => [...r.querySelectorAll(".btn:not(.link)")].reduce((s, b) => s + b.offsetWidth, 0);
  if (tail) [...tail.children].sort((x, y) => bw(x) - bw(y)).forEach(r => tail.appendChild(r));
  wireForm(root.querySelector("#setform"));
  if (!ST.health && !ST.healthError) loadHealth();
  loadEstimate(saved);
}
// ---- the inline form. What is typed survives a re-render of the page (a league ticked, a glow changed), and the Save Changes
// bar shows only while the form differs from what is saved. Nothing is sent until Save Changes.
const RETIRED = ["barstool"];                                                // closed in 2023: offered only to someone who already has it ticked
const SCOPES = [["us_markets", "US Markets"], ["us_all", "US All"], ["my_books", "My venues"], ["all", "All global"]];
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
    if (t.name === "venue_preset") { if (t.value === "custom") f.querySelector("#set-venues").open = true; else { const want = new Set(presetBooks(t.value)); for (const b of f.querySelectorAll('input[name="book"]')) b.checked = want.has(b.value); f.querySelector("#set-vcount").textContent = vcount(want.size); } }
    if (t.name === "book") { const now = new Set([...f.querySelectorAll('input[name="book"]:checked')].map(b => b.value)); const r = f.querySelector(`input[name="venue_preset"][value="${presetOf(now) || "custom"}"]`); if (r) r.checked = true; f.querySelector("#set-vcount").textContent = vcount(now.size); }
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
  if (e.mode !== "live") return `<span>0 Credits</span> <small>Demo, no API use</small>`;
  return `<span class="${e.allowed ? "" : "warn"}" title="${e.n_leagues} league${e.n_leagues === 1 ? "" : "s"} × ${e.regions} regions × ${e.markets} markets + ${e.scores_credits} scores${e.remaining != null ? ` · ${e.remaining} left, reserve ${e.reserve}` : ""}">About ${e.total} credits</span>${e.allowed ? "" : ` <small><span class="warn">blocked by the reserve</span></small>`}`;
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
on("st.diagnostics", async () => { const d = await api("/api/diagnostics"); const txt = JSON.stringify(d, null, 2); modal(`<div class="flex between"><h2 style="margin:0">Diagnostics</h2>${closeBtn()}</div><div class="muted small" style="margin:4px 0 10px">Credentials redacted; bankroll, stakes and profit left out. Nothing is sent anywhere.</div><pre class="explain" style="max-height:50vh;overflow:auto;font-size:var(--fs-12)">${esc(txt)}</pre><div style="margin-top:8px">${copyBtn(txt, "Copy diagnostics", "Diagnostics copied")}</div>`, "", "Diagnostics"); });
on("st.feedback", async () => { const f = await api("/api/feedback"); const txt = JSON.stringify(f.diagnostics, null, 2);
  modal(`<div class="flex between"><h2 style="margin:0">Feedback · Iridium ${esc(f.version)}</h2>${closeBtn()}</div><p class="small" style="margin:8px 0">${esc(f.note)}</p>${f.mailto ? `<a class="btn" href="${esc(f.mailto)}">Open mail to ${esc(f.contact)}</a>` : ""} ${copyBtn(txt, "Copy diagnostics", "Diagnostics copied")}<details style="margin-top:12px"><summary class="small muted" style="cursor:pointer">What will be included</summary><pre class="explain" style="max-height:40vh;overflow:auto;font-size:var(--fs-12)">${esc(txt)}</pre></details>`, "", "Feedback"); });
on("st.presentation", async action => { toast(action === "seed" ? "Seeding the demo dataset…" : "Resetting the demo dataset…"); const r = await post(`/api/presentation?action=${action}`); await loadStatus(); const {loadAll} = await import("../core.js"); await loadAll(); emit(); toast(action === "seed" ? `Demo dataset seeded: ${r.presentation.features.settled_bets} settled bets, ${r.presentation.features.pending_bets} pending, ${r.presentation.features.watches} watches.` : `Demo dataset removed: ${r.removed.journal} bets, ${r.removed.watches} watches.`); });
function appearanceCard(u = {}) {
  const p = prefs(); const glow = p.glow || "standard";
  const seg = (name, opts, cur) => `<div class="seg" role="group" aria-label="${esc(name)}">${opts.map(([k, l]) => `<button type="button" aria-pressed="${cur === k}" ${act("ap." + name, k)}>${l}</button>`).join("")}</div>`;
  return `<div class="card sc"><div class="sh"><h2>Display</h2></div><div class="srows">
    <div><span>Definitions</span><b><label class="switch"><input type="checkbox" data-change="ap.beginner" ${u.beginner_mode !== false ? "checked" : ""}>"?" by metrics</label></b></div>
    <div><span title="Background light">Background</span><b><label class="switch" title="Off holds it still"><input type="checkbox" data-change="ap.ambient" ${p.ambient === "off" ? "" : "checked"}>Moving</label></b></div>
    <div><span>Density</span><b>${seg("density", [["comfortable", "Comfortable"], ["compact", "Compact"]], p.density === "compact" ? "compact" : "comfortable")}</b></div>
    <div><span>Glow</span><b>${seg("glow", [["standard", "Standard"], ["subtle", "Subtle"], ["off", "Off"]], glow)}</b></div>
    <div><span>Motion</span><b>${seg("motion", [["auto", "Auto"], ["full", "Full"], ["reduced", "Reduced"]], motionPref())}${motionPref() === "auto" && document.documentElement.dataset.motion === "reduced" ? " <small>System: reduced</small>" : ""}</b></div></div></div>`;
}
on("ap.ambient", (a, el) => { setPref("ambient", el.checked ? "on" : "off"); document.documentElement.dataset.light = el.checked ? "on" : "off"; });   // js/motion.js watches the attribute
on("ap.glow", g => { setPref("glow", g); applyAppearance(); emit(); });
on("ap.density", d => { setPref("density", d); applyAppearance(); emit(); });
on("ap.motion", m => { setPref("motion", m); applyAppearance(); emit(); });
on("ap.beginner", async (a, el) => { const v = el.checked; if (!(await optimistic(() => { S.beginner = v; }, () => post("/api/settings", {beginner_mode: v}), () => { S.beginner = !v; el.checked = !v; }, "The definitions setting"))) return; await loadStatus(); emit(); toast(el.checked ? "Definitions on." : "Definitions off."); });
on("ap.reset", () => modal(`<h2>Reset UI preferences?</h2><p class="muted small">Density, columns, Lens size, pins and saved views in this browser go back to their defaults. Your bankroll, journal and every recorded call stay as they are.</p><div class="flex" style="justify-content:flex-end"><button class="btn ghost" ${act("modal.close")}>Cancel</button><button class="btn" ${act("ap.resetConfirm")}>Reset</button></div>`, "narrow", "Reset UI preferences"));
on("ap.resetConfirm", () => { try { localStorage.removeItem("iridium.prefs"); localStorage.removeItem("iridium.opp"); } catch (e) {} closeDialogs(); toast("UI preferences reset; reloading."); setTimeout(() => location.reload(), 600); });
function healthHtml(h) {
  const sports = Object.entries(h.sports || {});
  return `<div class="kv"><b>Pinnacle quotes</b><span>${h.pinnacle_quote_age_min?.n ? `<span title="Average age ${esc(ageText(h.pinnacle_quote_age_min.avg))}, oldest ${esc(ageText(h.pinnacle_quote_age_min.max))}">${h.pinnacle_quote_age_min.n} games · ${Math.round(100 * (h.stale_share || 0))}% stale</span>` : "no quotes yet"}</span>
    <b>Database</b><span title="${esc(Object.entries(h.db || {}).map(([k, v]) => k + " " + v).join(" · "))}">schema v${h.schema_version}</span></div>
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

// ---- first-run setup / settings dialog
let setupBooks = new Set();
// The venues a preset stands for, from the directory's own groups (iridium/markets/__init__.py). The first-run default is the
// US sportsbooks and markets together: with only the markets, every row on the board reads Indicative Quote until a resting
// bid target exists, so a new reader would see no stake at all.
// One venue per row: a tick, a two-letter mark and the name, in A to Z order. The mark is drawn from the name; no logo file is shipped.
const venueMark = n => { const w = String(n).match(/[A-Za-z0-9]+/g) || ["?"]; return esc((w.length > 1 ? w[0][0] + w[1][0] : w[0].slice(0, 2)).toUpperCase()); };   // two words: their initials; one word: its first two letters
const venueRows = (dir, mine) => [...dir.map(b => [b.key, b.name]), ...[...mine].filter(k => !dir.some(b => b.key === k)).map(k => [k, bookName(k)])]
  .sort((a, b) => a[1].localeCompare(b[1], undefined, {sensitivity: "base"}))
  .map(([k, n]) => `<label class="vrow"><input type="checkbox" name="book" value="${esc(k)}" ${mine.has(k) ? "checked" : ""}><span class="vmark" aria-hidden="true">${venueMark(n)}</span><span>${esc(n)}</span></label>`).join("");
const PRESETS = [["us_markets", "US Markets & exchanges", ["us_markets"], "US markets"], ["us_all", "US Sportsbooks + markets", ["us_markets", "us_books"], "US books + markets"], ["custom", "Custom selection", [], "Custom"]];
const DEFAULT_PRESET = "us_all";
const presetBooks = k => { const groups = (PRESETS.find(p => p[0] === k) || [])[2] || []; return (S.books?.directory || []).filter(b => groups.includes(b.group)).map(b => b.key); };
const presetOf = books => { const mine = [...books].sort().join(","); const hit = PRESETS.find(([k]) => k !== "custom" && mine && presetBooks(k).sort().join(",") === mine); return hit ? hit[0] : (books.size ? "custom" : null); };
export function openSetup() {
  const u = S.status?.user || {}; setupBooks = new Set(u.my_books || []);
  const dir = (S.books?.directory || []);
  const firstRun = !u.setup_done;
  const preset = presetOf(setupBooks) || (firstRun ? DEFAULT_PRESET : "custom");
  const feed = slot("setup.feed", u);
  const label = t => `<div class="muted small" style="margin-bottom:8px">${t}</div>`;
  // never a trap: the dialog always has its close button, and a first visit can go straight to the board with the defaults
  modal(`<div class="flex between"><h2 style="margin:0">${firstRun ? "Welcome to Iridium" : "Settings"}</h2>${closeBtn()}</div>
    ${slot("setup.top", u)}
    <form data-submit="st.saveSetup" class="form setup-form" style="margin-top:14px">
      <div style="grid-column:1/-1">${label("1 · Where do you trade?")}
        <div class="vlist one" role="radiogroup" aria-label="Venues counted toward the plan">${PRESETS.map(([k, l]) => `<label class="vrow"><input type="radio" name="venue_preset" value="${k}" data-change="st.preset" ${preset === k ? "checked" : ""}><span>${esc(l)}</span></label>`).join("")}</div>
</div>
      <div style="grid-column:1/-1">${label("2 · Bankroll")}<label class="f">Bankroll ($)<input name="bankroll" type="number" min="1" step="1" value="${u.bankroll ?? 1000}" required data-input="st.bankroll" autofocus></label>
        <div class="flex" style="gap:8px;margin-top:8px" role="group" aria-label="Quick bankroll">${[250, 1000, 5000].map(v => `<button type="button" class="chipbtn" ${act("st.bankFill", v)}>${money(v)}</button>`).join("")}</div></div>
      <div style="grid-column:1/-1">${label("3 · Data source")}
        <div class="small">${S.status?.live_possible ? "An Odds API key is saved: scans use live prices." : "Explore the built-in demo snapshot. It costs nothing and needs no account."}</div>
        ${feed ? `<details class="sdet"><summary>Paste the Odds API key</summary><div style="margin-top:8px">${feed}</div></details>` : ""}</div>
      <details class="sdet setup-advanced" style="grid-column:1/-1" ${firstRun ? "" : "open"}><summary>Advanced risk &amp; Book rules</summary><div class="form">
        <label class="f" style="grid-column:1/-1">Name <span style="text-transform:none;letter-spacing:0">(optional)</span><input name="display_name" maxlength="40" value="${esc(u.display_name || "")}" autocomplete="off"></label>
        <label class="f">Unit: One normal bet ($)<input name="unit_size" type="number" min="0.5" step="0.5" value="${u.unit_size ?? 10}" required data-input="st.unitTouched"></label>
        <label class="f">Monthly goal ($)<input name="monthly_goal" type="number" min="0" step="10" value="${u.monthly_goal ?? 300}"></label>
        <label class="f">Total exposure limit (% Of bankroll)<input name="max_exposure_pct" type="number" min="1" max="100" step="1" value="${Math.round(100 * (u.max_exposure_pct ?? 0.15))}"></label>
        <label class="f">Per game (% Of bankroll)<input name="max_event_exposure_pct" type="number" min="1" max="100" step="1" value="${Math.round(100 * (u.max_event_exposure_pct ?? 0.05))}"></label>
        <label class="f">Per team (% Of bankroll)<input name="max_team_exposure_pct" type="number" min="1" max="100" step="1" value="${Math.round(100 * (u.max_team_exposure_pct ?? 0.05))}"></label>
        <label class="f">Per venue (% Of bankroll)<input name="max_venue_exposure_pct" type="number" min="1" max="100" step="1" value="${Math.round(100 * (u.max_venue_exposure_pct ?? 0.5))}"></label>
        ${slot("setup.sizing", u)}
        <div style="grid-column:1/-1"><div class="muted small" style="margin-bottom:8px">My books <span style="text-transform:none;letter-spacing:0">(used with Custom selection; none selected = the US venues)</span></div>
          <div class="vlist" id="bookpick">${dir.slice(0, 17).map(b => `<label class="vrow"><input type="checkbox" data-change="st.book" data-arg="${esc(JSON.stringify(b.key))}" ${setupBooks.has(b.key) ? "checked" : ""}><span>${esc(b.name)}</span></label>`).join("")}${[...setupBooks].filter(k => !dir.slice(0, 17).some(b => b.key === k)).map(k => `<label class="vrow"><input type="checkbox" data-change="st.book" data-arg="${esc(JSON.stringify(k))}" checked><span>${esc(bookName(k))}</span></label>`).join("")}</div>
          <div class="flex" style="margin-top:10px"><select id="bookmore" aria-label="Add another book"><option value="">Add another book</option>${dir.slice(17).map(b => `<option value="${esc(b.key)}">${esc(b.name)}</option>`).join("")}</select><button type="button" class="btn ghost sm" ${act("st.addBook")}>Add</button></div></div>
        ${slot("setup.more", u)}
        <label class="switch" style="grid-column:1/-1"><input type="checkbox" name="beginner_mode" ${u.beginner_mode !== false ? "checked" : ""}>Show "?" definitions next to metric names</label>
      </div></details>
      <div class="setup-actions" style="grid-column:1/-1">${firstRun ? `<button type="button" class="btn ghost" ${act("st.exploreDefaults")}>Explore desk with US defaults</button>` : `<button type="button" class="btn ghost" ${act("modal.close")}>Cancel</button>`}<button class="btn">${firstRun ? "Save &amp; Open contracts" : "Save"}</button></div>
    </form>`, "narrow", firstRun ? "Welcome to Iridium" : "Settings");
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
on("st.addBook", () => { const s = document.getElementById("bookmore"); const k = s.value; if (!k) return; customPreset(); if (!setupBooks.has(k)) { setupBooks.add(k); document.getElementById("bookpick").insertAdjacentHTML("beforeend", `<label class="vrow"><input type="checkbox" data-change="st.book" data-arg="${esc(JSON.stringify(k))}" checked><span>${esc(bookName(k))}</span></label>`); } s.value = ""; });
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
  if (ok && !(was && was.setup_done)) go("opportunities");        // a first save lands on the contracts   // Home, Journal and performance re-read the new name, goal and bankroll
});
