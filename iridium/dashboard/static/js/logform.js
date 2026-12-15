// ============================================================================
// Log a bet: one validated dialog used by Opportunities, Markets, Research (props) and Journal.
// Odds are required (no invented price); props record player, stat, side and the exact line.
// ============================================================================
import {S, SPORTS, SPORT_NAMES, esc, act, amer, bookName, unitSize, modal, closeDialogs, closeBtn, post, idemKey, announce, toast, on, evOf, sigOf, api, emit, money, stateOf, ELIG_LABEL} from "./core.js";
import {slot, each} from "./slots.js";

export function openLogForm(pre = {}) {
  const today = new Date().toISOString().slice(0, 10);
  const u = unitSize();
  const games = (S.events || []).map(e => `<option value="${esc(e.event.id)}" ${e.event.id === pre.event_id ? "selected" : ""}>${esc(SPORT_NAMES[e.event.sport])} · ${esc(e.event.away)} @ ${esc(e.event.home)}</option>`).join("");
  const isProp = pre.market === "prop";
  const known = !!(pre.side && pre.event_label);      // opened from a contract: the game, side and line are already filled in, so only the price paid, the stake and the book are asked
  // the stake is whatever you actually risked. A suggestion, when there is one, is shown exactly and kept separately; a pass has no default.
  const stakePre = pre.stake != null ? Number(pre.stake) : (pre.units != null ? Number(pre.units) * u : 0);
  const unitsPre = u ? stakePre / u : 0;
  const sugg = pre.suggested_stake != null ? `<div class="infobox">Suggested <b>${money(pre.suggested_stake, 2)}</b> at ${esc(pre.suggested_american || "")}${pre.suggestion_note ? ` · ${esc(pre.suggestion_note)}` : ""}</div>` : (pre.pass ? `<div class="infobox">Suggested <b>no stake</b>${pre.suggestion_note ? ` · ${esc(pre.suggestion_note)}` : ""}</div>` : "");
  modal(`<div class="flex between"><h2 style="margin:0">Record Bet</h2>${closeBtn()}</div><p class="muted small" style="margin:4px 0 10px">A bet you placed yourself. Nothing is sent to a sportsbook.${slot("logform.note", pre)}</p>
    ${sugg}
    <form data-submit="journal.submit" class="form" id="logf">
      ${known ? `<div class="logsum" style="grid-column:1/-1"><b>${esc(pre.side)}${pre.point != null && pre.point !== "" ? " " + esc(String(pre.point)) : ""}</b> <span class="muted">${esc([SPORT_NAMES[pre.sport], pre.event_label].filter(Boolean).join(" · "))}</span></div>` : ""}
      <label class="f">Odds (American)<input name="odds_american" value="${esc(pre.odds_american || "")}" placeholder="-110" required inputmode="numeric"></label>
      <label class="f">Stake ($)<input name="stake" type="number" step="0.01" min="0" value="${stakePre.toFixed(2)}" data-change="journal.stake" data-arg="${u}" required></label>
      <label class="f">Units<input name="units" type="number" step="0.01" min="0" value="${unitsPre.toFixed(2)}" data-change="journal.units" data-arg="${u}"></label>
      <label class="f">Sportsbook<input name="venue" value="${esc(pre.venue || "")}" placeholder="draftkings"></label>
      <details class="sdet" style="grid-column:1/-1" ${known ? "" : "open"}><summary>${known ? "Game, Line And Other Details (Filled In)" : "Game And Details"}</summary><div class="form" style="margin-top:10px">
      <label class="f">Game<select name="event_id" data-change="journal.prefill"><option value="">Not From The Scan</option>${games}</select></label>
      <label class="f">Sport<select name="sport">${SPORTS.map(s => `<option value="${s}" ${s === pre.sport ? "selected" : ""}>${SPORT_NAMES[s]}</option>`).join("")}</select></label>
      <label class="f">Matchup<input name="event_label" value="${esc(pre.event_label || "")}" placeholder="Away @ Home"></label>
      <label class="f">Market<select name="market" data-change="journal.market">${["h2h", "spreads", "totals", "prop"].map(m => `<option value="${m}" ${m === pre.market ? "selected" : ""}>${({h2h: "Moneyline", spreads: "Spread / Run Line", totals: "Total", prop: "Player Prop"})[m]}</option>`).join("")}</select></label>
      <label class="f" id="f-side">${isProp ? "Over / Under" : "Side"}${isProp ? `<select name="side"><option ${pre.side === "Over" ? "selected" : ""}>Over</option><option ${pre.side === "Under" ? "selected" : ""}>Under</option></select>` : `<input name="side" value="${esc(pre.side || "")}" placeholder="Team, Over, Under" required autofocus>`}</label>
      <label class="f" id="f-player" ${isProp ? "" : "hidden"}>Player<input name="prop_player" value="${esc(pre.prop_player || "")}" placeholder="Player name"></label>
      <label class="f" id="f-stat" ${isProp ? "" : "hidden"}>Stat<input name="prop_stat" value="${esc(pre.prop_stat || "")}" placeholder="H, TB, PTS"></label>
      <label class="f">Line<input name="point" value="${pre.point ?? ""}" placeholder="-1.5, 8.5, 24.5" inputmode="decimal"></label>
      <label class="f">Date<input name="placed_on" type="date" value="${esc(pre.placed_on || today)}"></label>
      <label class="f">Tier<select name="tier"><option value="">N/A</option>${["A", "B", "C"].map(t => `<option ${t === pre.tier ? "selected" : ""}>${t}</option>`).join("")}</select></label>
      <label class="f">Movement Score<input name="psr" type="number" min="0" max="100" value="${pre.psr !== "" && pre.psr != null ? Number(pre.psr).toFixed(0) : ""}" placeholder="0-100"></label>
      <label class="f">Result<select name="result">${["PENDING", "WIN", "LOSS", "PUSH", "VOID", "FAIR_PRICE"].map(r => `<option ${r === pre.result ? "selected" : ""}>${r === "FAIR_PRICE" ? "FAIR PRICE" : r}</option>`).join("")}</select></label>
      <label class="f" style="grid-column:1/-1">Notes<input name="notes" value="${esc(pre.notes || "")}" placeholder="Why You Took It, What You Saw"></label>
      </div></details>
      <input type="hidden" name="idem" value="${esc(pre.idem || idemKey())}"><input type="hidden" name="environment" value="${esc(pre.environment || S.status?.environment || "")}"><input type="hidden" name="confluence" value="${pre.confluence ?? ""}"><input type="hidden" name="fair_prob" value="${pre.fair_prob ?? ""}"><input type="hidden" name="commence" value="${esc(pre.commence || "")}"><input type="hidden" name="flags" value="${esc(JSON.stringify(pre.flags || []))}"><input type="hidden" name="decision_id" value="${pre.decision_id ?? ""}"><input type="hidden" name="price_source" value="${esc(pre.price_source || "user")}"><input type="hidden" name="suggested_stake" value="${pre.suggested_stake ?? ""}"><input type="hidden" name="suggested_odds_decimal" value="${pre.suggested_odds_decimal ?? ""}"><input type="hidden" name="data_label" value="${esc(pre.data_label || "")}"><input type="hidden" name="sample_version" value="${esc(pre.sample_version || "")}"><input type="hidden" name="quote" value="${esc(pre.quote ? JSON.stringify(pre.quote) : "")}">
      ${pre.data_label === "fixture" ? `<div class="infobox" style="grid-column:1/-1">Fixture data (sample ${esc(pre.sample_version || "")}): this entry is saved in the Demo cohort with the fixture label and never counts as live.</div>` : ""}
      ${slot("logform.guard", pre)}
      <div style="grid-column:1/-1;display:flex;gap:10px;justify-content:flex-end;margin-top:6px"><button type="button" class="btn ghost" ${act("modal.close")}>Cancel</button><button class="btn good">Save To Journal</button></div>
    </form>`, "narrow", "Record bet");
  each("logform.opened", pre);
}

on("journal.prefill", (arg, el) => { const e = evOf(el.value); if (!e) return; const f = el.form; f.sport.value = e.event.sport; f.event_label.value = `${e.event.away} @ ${e.event.home}`; f.commence.value = e.event.commence; });
on("journal.units", (u, el) => { el.form.stake.value = (Number(el.value) * u).toFixed(2); });
on("journal.stake", (u, el) => { el.form.units.value = (Number(el.value) / u).toFixed(2); });
on("journal.market", (arg, el) => {
  const isProp = el.value === "prop"; const f = el.form;
  f.querySelector("#f-player").hidden = !isProp; f.querySelector("#f-stat").hidden = !isProp;
  const sideWrap = f.querySelector("#f-side"); const cur = f.side.value;
  sideWrap.innerHTML = isProp ? `Over / Under<select name="side"><option>Over</option><option>Under</option></select>` : `Side<input name="side" value="${esc(cur && cur !== "Over" && cur !== "Under" ? cur : "")}" placeholder="Team, Over, Under" required>`;
});
export async function invalidateRecords() {
  // anything that reads the journal or paper record reloads on its next render
  each("records.changed");
  try { const {J} = await import("./pages/journal.js"); J.data = null; } catch (e) {}
  try { const {P} = await import("./pages/performance.js"); P.data = null; } catch (e) {}
  try { const {H} = await import("./pages/home.js"); H.data = null; } catch (e) {}
  try { S.status = await api("/api/status"); } catch (e) {}
}
// ------------------------------------------------------------------ inline validation
// A field says what is wrong while it is being typed and when it is left, under the field, instead of only at Save. The rules are
// the server's own (iridium/journal.py), which stays the judge: nothing here stops a save, it only saves the round trip. A value
// the server accepts but that looks like a slip (American odds between -100 and +100) gets a note, not an error.
const RULES = {
  odds_american: v => v === "" ? "Enter the price you actually took." : (!isFinite(+v) || +v === 0) ? "Odds must be a number such as -110 or +140." : Math.abs(+v) < 100 ? ["warn", "American odds are usually -100 or lower, or +100 or higher. Check this price."] : "",
  stake: v => v === "" ? "Enter the stake." : !(+v >= 0) ? "Stake must be zero or more." : "",
  point: (v, f) => { const m = f.elements.market ? f.elements.market.value : ""; return v === "" ? (["spreads", "totals", "prop"].includes(m) ? "A line is required for spreads, totals and props." : "") : !isFinite(+v) ? "The line must be a number such as -1.5 or 8.5." : ""; },
  side: v => v === "" ? "Say which side you took." : "",
  note: v => v === "" ? "Say why the entry is being changed." : "",
};
function validate(el, leaving) {
  const rule = RULES[el.name], f = el.form, lab = el.closest("label.f");
  if (!rule || !f || !lab || !f.closest("#modal-root")) return;
  let m = lab.querySelector(".ferr");
  const v = el.value.trim();
  if (v === "" && !leaving && !m) return;                       // an untouched empty field is not an error yet
  let r = rule(v, f), tone = "bad";
  if (Array.isArray(r)) [tone, r] = r;
  if (!r) { el.removeAttribute("aria-invalid"); el.removeAttribute("aria-describedby"); if (m) m.remove(); return; }
  if (!m) { m = document.createElement("small"); m.className = "ferr"; m.id = "ferr-" + el.name; m.setAttribute("role", "alert"); lab.appendChild(m); el.setAttribute("aria-describedby", m.id); }
  if (m.textContent !== r) m.textContent = r;
  m.classList.toggle("warn", tone === "warn");
  if (tone === "warn") el.removeAttribute("aria-invalid"); else el.setAttribute("aria-invalid", "true");
}
document.addEventListener("input", e => { if (e.target instanceof HTMLInputElement) validate(e.target, false); });
document.addEventListener("focusout", e => {
  const el = e.target;
  if (!(el instanceof HTMLInputElement) || (e.relatedTarget instanceof Element && e.relatedTarget.closest('[data-act="modal.close"]'))) return;   // leaving by Cancel or Close is not leaving the field unfinished
  setTimeout(() => validate(el, true), 0);        // after the event: a dialog that closed in the same moment is no longer in #modal-root, and says nothing as it goes
});
document.addEventListener("change", e => { const f = e.target instanceof HTMLSelectElement && e.target.name === "market" && e.target.form; if (f && f.elements.point) validate(f.elements.point, !!f.querySelector(".ferr")); });

on("journal.submit", async d => {
  const typed = {...d};                    // exactly what the form held, to put it back if the server refuses
  const key = d.idem; delete d.idem;       // one key per opened form: a second press, or a retry, can never record the bet twice
  ["point", "psr", "confluence", "fair_prob", "units", "stake", "decision_id", "suggested_stake", "suggested_odds_decimal", "environment"].forEach(k => { if (d[k] === "") delete d[k]; });
  try { d.flags = JSON.parse(d.flags || "[]"); } catch (e) { d.flags = []; }
  d.venue = (d.venue || "").trim().toLowerCase();
  ["data_label", "sample_version"].forEach(k => { if (!d[k]) delete d[k]; });
  // the prefilled book quote is kept only while the form still describes exactly that quote; any change makes it your own price
  let q = null; try { q = d.quote ? JSON.parse(d.quote) : null; } catch (e) { q = null; }
  delete d.quote;
  if (q) {
    const same = Number(d.odds_american) === Number(q.american) && d.venue === String(q.book || "").toLowerCase() && Number(d.point) === Number(q.line) && String(d.side || "").toLowerCase() === String(q.side || "").toLowerCase();
    if (same) d.quote = q; else d.price_source = "user";
  }
  closeDialogs("modal"); toast("Bet recorded in your journal.");
  try { await post("/api/journal", d, key); }
  catch (e) {
    let flags = []; try { flags = JSON.parse(typed.flags || "[]"); } catch (err) {}
    openLogForm({...typed, flags, guard: e.data?.guard, quote: q, idem: key, stake: typed.stake === "" ? null : Number(typed.stake), suggested_stake: typed.suggested_stake === "" ? null : Number(typed.suggested_stake)});
    toast(`Not recorded: ${e.message}`, true); announce("The bet was not recorded; the form is open again.");
    return;
  }
  await invalidateRecords();
  emit();
});

/** Prefill from a board decision or a signal (price and line bound to the exact quote). */
export function logPick(eventId, market, side) {
  const p = (S.board?.picks || []).find(x => x.event.id === eventId && x.market === market && x.side === side);
  const e = evOf(eventId);
  const sig = sigOf(eventId, market, side);
  const ev = p ? p.event : (e ? e.event : null);
  const sv = e?.markets?.[market]?.sides?.[side];
  const best = p ? (p.best_venue || p.best_anywhere) : (sv?.best ? {venue: sv.best.book, decimal: sv.best.decimal, name: sv.best.name} : null);
  const actionable = p ? (p.current ? p.current.actionable || stateOf(p) === "research_only" : p.stake > 0) : false;
  const note = p && !actionable ? (p.current && p.current.changed ? `the recommendation is no longer current (${ELIG_LABEL[stateOf(p)] || stateOf(p)})` : (p.reasons || [])[0] || "") : "";
  openLogForm({
    sport: ev?.sport, event_id: eventId, event_label: ev ? `${ev.away} @ ${ev.home}` : "", commence: ev?.commence, market, side, point: p ? p.point : sv?.point,
    odds_american: best ? amer(best.decimal) : "", venue: best?.venue || "", tier: p?.tier || "", psr: p ? p.psr : (sig ? sig.score : ""), confluence: p?.confluence || "", fair_prob: p?.fair_prob ?? sv?.fair ?? "",
    stake: p && actionable && p.stake > 0 ? p.stake : 0, suggested_stake: p && actionable && p.stake > 0 ? p.stake : null, suggested_odds_decimal: best?.decimal ?? null, suggested_american: best ? amer(best.decimal) : "",
    pass: !!p && !(actionable && p.stake > 0), suggestion_note: note, historical: !!p && !actionable,
    flags: sig ? (sig.evidence?.flags || []) : [], decision_id: p?.decision_id, price_source: best ? "book_quote" : "user",
  });
}
on("log.pick", a => logPick(a.id, a.market, a.side));
on("log.open", a => openLogForm(a && typeof a === "object" ? a : {}));
