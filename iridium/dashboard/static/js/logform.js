// ============================================================================
// Log a bet: one validated dialog used by Opportunities, Markets, Research (props) and Journal.
// Odds are required (no invented price); props record player, stat, side and the exact line.
// ============================================================================
import {S, SPORTS, SPORT_NAMES, esc, act, amer, bookName, unitSize, modal, closeDialogs, closeBtn, post, idemKey, announce, toast, on, evOf, sigOf, api, emit, money, stateOf, ELIG_LABEL} from "./core.js";

export function openLogForm(pre = {}) {
  const today = new Date().toISOString().slice(0, 10);
  const u = unitSize();
  const games = (S.events || []).map(e => `<option value="${esc(e.event.id)}" ${e.event.id === pre.event_id ? "selected" : ""}>${esc(SPORT_NAMES[e.event.sport])} · ${esc(e.event.away)} @ ${esc(e.event.home)}</option>`).join("");
  const isProp = pre.market === "prop";
  // the stake is whatever you actually risked. A suggestion, when there is one, is shown exactly and kept separately; a pass has no default.
  const stakePre = pre.stake != null ? Number(pre.stake) : (pre.units != null ? Number(pre.units) * u : 0);
  const unitsPre = u ? stakePre / u : 0;
  const sugg = pre.suggested_stake != null ? `<div class="infobox">Suggested <b>${money(pre.suggested_stake, 2)}</b> at ${esc(pre.suggested_american || "")}${pre.suggestion_note ? ` · ${esc(pre.suggestion_note)}` : ""}</div>` : (pre.pass ? `<div class="infobox">Suggested <b>no stake</b>${pre.suggestion_note ? ` · ${esc(pre.suggestion_note)}` : ""}</div>` : "");
  modal(`<div class="flex between"><h2 style="margin:0">Record Bet</h2>${closeBtn()}</div><p class="muted small" style="margin:4px 0 10px">A bet you placed yourself. Nothing is sent to a sportsbook.</p>
    ${sugg}
    <form data-submit="journal.submit" class="form" id="logf">
      <label class="f">Game<select name="event_id" data-change="journal.prefill"><option value="">Not From The Scan</option>${games}</select></label>
      <label class="f">Sport<select name="sport">${SPORTS.map(s => `<option value="${s}" ${s === pre.sport ? "selected" : ""}>${SPORT_NAMES[s]}</option>`).join("")}</select></label>
      <label class="f">Matchup<input name="event_label" value="${esc(pre.event_label || "")}" placeholder="Away @ Home"></label>
      <label class="f">Market<select name="market" data-change="journal.market">${["h2h", "spreads", "totals", "prop"].map(m => `<option value="${m}" ${m === pre.market ? "selected" : ""}>${({h2h: "Moneyline", spreads: "Spread / Run Line", totals: "Total", prop: "Player Prop"})[m]}</option>`).join("")}</select></label>
      <label class="f" id="f-side">${isProp ? "Over / Under" : "Side"}${isProp ? `<select name="side"><option ${pre.side === "Over" ? "selected" : ""}>Over</option><option ${pre.side === "Under" ? "selected" : ""}>Under</option></select>` : `<input name="side" value="${esc(pre.side || "")}" placeholder="Team, Over, Under" required autofocus>`}</label>
      <label class="f" id="f-player" ${isProp ? "" : "hidden"}>Player<input name="prop_player" value="${esc(pre.prop_player || "")}" placeholder="Player name"></label>
      <label class="f" id="f-stat" ${isProp ? "" : "hidden"}>Stat<input name="prop_stat" value="${esc(pre.prop_stat || "")}" placeholder="H, TB, PTS"></label>
      <label class="f">Line<input name="point" value="${pre.point ?? ""}" placeholder="-1.5, 8.5, 24.5" inputmode="decimal"></label>
      <label class="f">Odds (American)<input name="odds_american" value="${esc(pre.odds_american || "")}" placeholder="-110" required inputmode="numeric"></label>
      <label class="f">Stake ($)<input name="stake" type="number" step="0.01" min="0" value="${stakePre.toFixed(2)}" data-change="journal.stake" data-arg="${u}" required></label>
      <label class="f">Units<input name="units" type="number" step="0.01" min="0" value="${unitsPre.toFixed(2)}" data-change="journal.units" data-arg="${u}"></label>
      <label class="f">Sportsbook<input name="venue" value="${esc(pre.venue || "")}" placeholder="draftkings"></label>
      <label class="f">Date<input name="placed_on" type="date" value="${esc(pre.placed_on || today)}"></label>
      <label class="f">Tier<select name="tier"><option value="">N/A</option>${["A", "B", "C"].map(t => `<option ${t === pre.tier ? "selected" : ""}>${t}</option>`).join("")}</select></label>
      <label class="f">Movement Score<input name="psr" type="number" min="0" max="100" value="${pre.psr !== "" && pre.psr != null ? Number(pre.psr).toFixed(0) : ""}" placeholder="0-100"></label>
      <label class="f">Result<select name="result">${["PENDING", "WIN", "LOSS", "PUSH", "VOID"].map(r => `<option ${r === pre.result ? "selected" : ""}>${r}</option>`).join("")}</select></label>
      <label class="f" style="grid-column:1/-1">Notes<input name="notes" value="${esc(pre.notes || "")}" placeholder="why you took it, what you saw"></label>
      <input type="hidden" name="idem" value="${esc(pre.idem || idemKey())}"><input type="hidden" name="environment" value="${esc(pre.environment || S.status?.environment || "")}"><input type="hidden" name="confluence" value="${pre.confluence ?? ""}"><input type="hidden" name="fair_prob" value="${pre.fair_prob ?? ""}"><input type="hidden" name="commence" value="${esc(pre.commence || "")}"><input type="hidden" name="flags" value="${esc(JSON.stringify(pre.flags || []))}"><input type="hidden" name="decision_id" value="${pre.decision_id ?? ""}"><input type="hidden" name="price_source" value="${esc(pre.price_source || "user")}"><input type="hidden" name="suggested_stake" value="${pre.suggested_stake ?? ""}"><input type="hidden" name="suggested_odds_decimal" value="${pre.suggested_odds_decimal ?? ""}"><input type="hidden" name="data_label" value="${esc(pre.data_label || "")}"><input type="hidden" name="sample_version" value="${esc(pre.sample_version || "")}"><input type="hidden" name="quote" value="${esc(pre.quote ? JSON.stringify(pre.quote) : "")}">
      ${pre.data_label === "fixture" ? `<div class="infobox" style="grid-column:1/-1">Fixture data (sample ${esc(pre.sample_version || "")}): this entry is saved in the Demo cohort with the fixture label and never counts as live.</div>` : ""}
      <div style="grid-column:1/-1;display:flex;gap:10px;justify-content:flex-end;margin-top:6px"><button type="button" class="btn ghost" ${act("modal.close")}>Cancel</button><button class="btn good">Save To Journal</button></div>
    </form>`, "narrow", "Record bet");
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
  try { const {J} = await import("./pages/journal.js"); J.data = null; } catch (e) {}
  try { const {P} = await import("./pages/performance.js"); P.data = null; } catch (e) {}
  try { const {H} = await import("./pages/home.js"); H.data = null; } catch (e) {}
  try { S.status = await api("/api/status"); } catch (e) {}
}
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
    openLogForm({...typed, flags, quote: q, idem: key, stake: typed.stake === "" ? null : Number(typed.stake), suggested_stake: typed.suggested_stake === "" ? null : Number(typed.suggested_stake)});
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
