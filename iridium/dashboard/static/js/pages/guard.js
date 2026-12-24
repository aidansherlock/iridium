// ============================================================================
// Session Guard: the day so far, the user's own rules, and the week (iridium/engine/guard.py). The same rules are read when a bet is
// written down: the form names the rule and asks why, and the reason is kept. Every figure is the server's. Iridium never places,
// changes or cancels an order, and nothing on this page leaves the computer except the weekly message the user sends to their phone.
// ============================================================================
import {S, api, post, esc, act, on, emit, toast, money, minus, pts, pct, go, skel, errorBox, boardUrl, closeDialogs} from "../core.js";
import {addSlot} from "../slots.js";
import {sentence} from "../core.js";

const G = {data: null, error: null, loading: false};
const usd = (x, d = 0) => x == null ? `<span class="miss">Unknown</span>` : minus(money(x, d));
const tone = x => !x ? "" : x > 0 ? "pos" : "neg";
const bets = n => `${n.toLocaleString()} Bet${n === 1 ? "" : "s"}`;
const fill = (v, most) => most ? Math.max(0, Math.min(100, 100 * v / most)).toFixed(1) : 0;

async function load() {
  G.loading = true;
  try { G.data = await api("/api/guard?full=1"); G.error = null; } catch (e) { G.error = e.message; }
  G.loading = false;
}
/** The day changed: a bet, a deposit or a rule. The tickets and the board read it again. */
async function changed() {
  S.guardTick = (S.guardTick || 0) + 1; G.data = null;
  if (S.board) { try { S.board = await api(boardUrl()); } catch (e) {} }
}
addSlot("records.changed", () => { changed().then(emit); });
on("gd.reload", () => { G.data = G.error = null; emit(); });

export function renderGuard(root) {
  if (G.error && !G.data) { root.innerHTML = errorBox(G.error, "gd.reload"); return; }
  if (!G.data) { root.innerHTML = skel.page(skel.tiles(4, "") + skel.card(6, 260)); if (!G.loading) load().then(emit); return; }
  const g = G.data;
  root.innerHTML = `<div class="gd">${top(g)}${tiles(g)}<div class="grid two rc-grid"><div>${ruleCard(g)}</div><div>${week(g)}${past(g)}</div></div>
    <p class="muted small">Gambling problem? Call or text <a href="tel:18004262537">1-800-GAMBLER</a>.</p></div>`;
}

function top(g) {
  const shut = g.closed.length;
  return `<div class="rc-head"><h2>Today</h2><span class="chip ${shut ? "warn" : "good"}">${shut ? "Tickets closed" : "Tickets open"}</span>${g.environment === "demo" ? `<span class="chip warn">DEMO DATA</span>` : ""}</div>
    ${[...g.closed.map(t => `<div class="warnbox"><b>${esc(sentence(t.name))}</b> ${esc(t.text)}</div>`)].join("")}`;
}

function tiles(g) {
  const s = g.state, r = g.rules, stop = r.loss_pct != null && s.bankroll ? r.loss_pct * s.bankroll : null;
  const tile = (value, label, sub, bar = "") => `<div class="tile"><div class="v">${value}</div><div class="l">${label}</div>${bar}<div class="s">${sub}</div></div>`;
  const meter = (v, most, cls = "") => most == null ? "" : `<div class="bar ${cls}" aria-hidden="true"><i style="width:${fill(v, most)}%"></i></div>`;
  const share = s.side_share ? `${pct(s.side_share, 0)} in parlays or outside sport` : "";
  return `<div class="tiles">
    ${tile(r.budget == null ? s.bets : `${s.bets} of ${r.budget}`, "Bets today", s.since_result == null ? "No result yet" : `Last result ${s.since_result} min ago`, meter(s.bets, r.budget, r.budget != null && s.bets >= r.budget ? "bad" : ""))}
    ${tile(`<span class="${tone(s.result)}">${usd(s.result, 2)}</span>`, "Result today", stop == null ? (r.loss_pct == null ? "Loss stop is off" : "Set your bankroll for a loss stop") : `Stop at ${minus(money(-stop, 2))}`, meter(-s.low, stop, "bad"))}
    ${tile(usd(s.risked, 2), "Risked today", share || (s.usual == null ? "No usual stake yet" : `Usual stake ${money(s.usual, 2)}`))}
    <div class="tile"><div class="v">${s.deposits}</div><div class="l">Deposits today</div><form class="watchform gd-dep" style="grid-template-columns:repeat(auto-fit,minmax(96px,1fr))" data-submit="gd.deposit" aria-label="Note a deposit"><label><span>Amount ($)</span><input name="amount" type="number" min="0.01" step="0.01" inputmode="decimal" required></label><button type="submit" class="btn ghost sm">Add deposit</button></form></div></div>`;
}
on("gd.deposit", async d => {
  const amount = Number(d.amount);
  if (!(amount > 0)) return toast("Enter the amount you deposited", true);
  try { await post("/api/guard/deposit", {amount}); toast("Deposit noted"); } catch (e) { return toast(e.message, true); }
  await changed(); emit();
});

// ---------------------------------------------------------------- the rules
const num = (name, v, unit, o) => `<span class="gd-n"><input type="number" name="${name}" value="${v ?? ""}" min="${o.min}" max="${o.max}" step="${o.step || 1}" aria-label="${o.label}" inputmode="decimal" ${o.need ? "required" : `placeholder="Off"`}><i>${unit}</i></span>`;
const flip = (name, v, label) => `<label class="switch"><input type="checkbox" name="${name}" ${v ? "checked" : ""} aria-label="${label}">${v ? "On" : "Off"}</label>`;
const hour = (name, v, label) => `<select name="${name}" aria-label="${label}">${Array.from({length: 24}, (_, i) => name === "hours_to" ? i + 1 : i).map(h => `<option value="${h}" ${h === v ? "selected" : ""}>${h % 12 || 12}${h % 24 < 12 ? "am" : "pm"}</option>`).join("")}</select>`;
const p100 = x => x == null ? null : +(100 * x).toFixed(2);

function ruleCard(g) {
  const r = g.rules, own = Object.fromEntries(g.own.map(x => [x.rule, x])), gap = Object.fromEntries(g.unknown.map(x => [x.rule, x.text]));
  const row = (rule, control, sub) => {
    const o = own[rule];
    return `<li><div><b>${esc(sentence(g.names[rule]))}</b><span class="sub">${gap[rule] ? `<span class="warn">${esc(gap[rule])}</span>` : sub}</span>${o ? `<span class="sub">Your history: ${bets(o.n)}, <b class="${tone(o.pnl)}">${usd(o.pnl)}</b></span>` : ""}</div><div class="gd-c">${control}</div></li>`;
  };
  return `<section class="card" aria-labelledby="gd-r"><h2 id="gd-r">Your rules</h2><form data-submit="gd.rules" aria-label="Session Guard rules"><ul class="gd-rules">
    ${row("budget", num("budget", r.budget, "a day", {min: 1, max: 50, label: "Bets a day"}), "Tickets close after this many bets")}
    ${row("win", num("win_pct", p100(r.win_pct), "%", {min: 0.1, max: 100, step: 0.1, label: "Win size, percent of bankroll"}) + num("win_minutes", r.win_minutes, "min", {min: 1, max: 1440, label: "Minutes to wait", need: true}), "A pause after a win over this share of bankroll")}
    ${row("loss", num("loss_pct", p100(r.loss_pct), "%", {min: 0.1, max: 100, step: 0.1, label: "Loss stop, percent of bankroll"}), "Down this share of bankroll ends the day")}
    ${row("size", num("size_multiple", r.size_multiple, "× usual", {min: 1, max: 100, step: 0.1, label: "Times your usual stake"}), "A larger stake asks why")}
    ${row("hours", hour("hours_from", r.hours_from, "First hour") + `<i>to</i>` + hour("hours_to", r.hours_to, "Last hour"), g.environment === "demo" ? "Not used on sample data" : "Eastern. Outside it, research only")}
    ${row("redeposit", flip("redeposit", r.redeposit, "Close tickets after a second deposit"), "A second one closes tickets until 6 AM")}
    ${row("live", flip("live", r.live, "Allow bets after the start"), `Allowing it also needs ${g.state.live_record} of ${g.live_needed} settled live bets`)}
    ${row("parlays", flip("parlays", r.parlays, "Allow parlays"), r.parlays ? "Allowed" : "No stake is suggested while off")}
    ${row("short", flip("short", r.short, "Allow crypto markets under an hour"), r.short ? "Allowed" : "No stake is suggested while off")}
    </ul><label class="f gd-why" data-gd-why hidden>Why loosen it<input name="reason" type="text" maxlength="300" autocomplete="off"></label><div class="gd-save"><button type="submit" class="btn sm">Save rules</button></div></form></section>`;
}
document.addEventListener("change", e => { const l = e.target.closest?.(".gd-rules .switch"); if (l) l.lastChild.textContent = e.target.checked ? "On" : "Off"; });
on("gd.rules", async (d, f) => {
  const share = v => v === "" ? null : Number(v) / 100, plain = v => v === "" ? null : Number(v);
  const rules = {budget: plain(d.budget), win_pct: share(d.win_pct), win_minutes: Number(d.win_minutes), loss_pct: share(d.loss_pct), size_multiple: plain(d.size_multiple), hours_from: Number(d.hours_from), hours_to: Number(d.hours_to),
    ...Object.fromEntries(["redeposit", "live", "parlays", "short"].map(k => [k, f.elements[k].checked]))};
  try { await post("/api/guard/rules", {rules, reason: d.reason}); }
  catch (e) {
    if (/reason/.test(e.message)) { const w = f.querySelector("[data-gd-why]"); w.hidden = false; w.querySelector("input").focus(); }
    return toast(e.message, true);
  }
  toast("Rules saved"); await changed(); emit();
});

// ---------------------------------------------------------------- the week, and the history under the same rules
const line = (label, sub, value) => `<li><div><b>${label}</b><span class="sub">${sub}</span></div><div class="gd-c"><b>${value}</b></div></li>`;
const would = x => x.known ? `<span class="${tone(x.pnl)}">${usd(x.pnl, 2)}</span>` : `${x.n ? `<span class="muted">No results yet</span>` : ""}`;
const told = (x, what) => !x.n ? "None" : x.known ? `${x.n} · ${x.known} settled · ${what}` : `${x.n}`;
function week(g) {
  const m = g.mirror, c = m.close;
  return `<section class="card" aria-labelledby="gd-w"><div class="flex between"><h2 id="gd-w">This week</h2>${g.channels.length ? `<button type="button" class="btn ghost sm" ${act("gd.send")}>Send to phone</button>` : ""}</div><ul class="gd-rules">
    ${line("Tickets stopped", told(m.blocked, "would have returned") + (m.walked_away ? ` · ${m.walked_away} more you walked away from` : ""), would(m.blocked))}
    ${line("Tickets skipped", told(m.skipped, "would have returned"), would(m.skipped))}
    ${line("Overrides", told(m.overrides, "returned"), would(m.overrides))}
    ${line("Against the Pinnacle close", c.n ? `${c.beat} of ${c.n} tickets beat it after the fee` : "After the fee", c.mean == null ? `<span class="muted">No close yet</span>` : `<span class="${tone(c.mean)}">${minus(pts(c.mean, 1))}</span>`)}
    ${line("Costliest pattern", m.pattern ? `${esc(sentence(m.pattern.name))} · ${bets(m.pattern.n)}` : bets(m.bets), m.pattern ? `<span class="neg">${usd(m.pattern.pnl, 2)}</span>` : `<span class="muted">None</span>`)}
    ${g.channels.length ? `<li><div><b>Send it every week</b><span class="sub">Counts only. No amounts leave this computer</span></div><div class="gd-c"><label class="switch"><input type="checkbox" data-change="gd.weekly" ${g.rules.mirror_push ? "checked" : ""} aria-label="Send the week to my phone">${g.rules.mirror_push ? "On" : "Off"}</label></div></li>` : ""}</ul></section>`;
}
on("gd.weekly", async (a, el) => { try { await post("/api/guard/rules", {rules: {mirror_push: el.checked}}); } catch (e) { toast(e.message, true); } await load(); emit(); });
on("gd.send", async () => { try { const r = await post("/api/guard/mirror/send"); const bad = Object.values(r.sent).find(v => /error/i.test(v)); toast(bad || "Sent to your phone", !!bad); } catch (e) { toast(e.message, true); } });

function past(g) {
  if (!g.all.n) return `<section class="card" aria-labelledby="gd-p"><h2 id="gd-p">Your history under these rules</h2><div class="muted small">No trades imported yet.</div><div class="gd-save"><button type="button" class="btn ghost sm" ${act("gd.import")}>Import trades</button></div></section>`;
  const row = (label, x) => `<div class="rc-line rc-what"><span>${label}<span class="sub">${bets(x.n)}</span></span><div class="bar ${x.pnl < 0 ? "bad" : "good"}"><i style="width:${fill(Math.abs(x.pnl || 0), Math.max(Math.abs(g.all.pnl || 0), Math.abs(g.kept.pnl || 0)))}%"></i></div><b class="${tone(x.pnl)}">${usd(x.pnl)}</b></div>`;
  return `<section class="card" aria-labelledby="gd-p"><h2 id="gd-p">Your history under the default rules <span class="chip outline">Hindsight</span></h2>${row("As it happened", g.all)}${row("Bets no rule stopped", g.kept)}</section>`;
}
on("gd.import", () => go("autopsy"));

// ---------------------------------------------------------------- the bet form: the rule, and why
const why = list => `<div class="warnbox gd-ask" role="status">${list.map(t => `<div><b>${esc(sentence(t.name))}</b> ${esc(t.text)}</div>`).join("")}
  <label class="f">Record it anyway because<input name="guard_reason" type="text" maxlength="300" autocomplete="off"></label><div class="gd-save"><button type="button" class="btn ghost sm" ${act("gd.stop")}>Do not place it</button></div></div>`;
addSlot("logform.guard", pre => `<div data-gd-ask style="grid-column:1/-1">${pre.guard?.length ? why(pre.guard) : ""}</div>`);
addSlot("logform.opened", async pre => {
  if (pre.guard?.length) return;
  try { const g = await api("/api/guard"), box = document.querySelector("#logf [data-gd-ask]"); if (box && !box.innerHTML && g.closed.length) box.innerHTML = why(g.closed); } catch (e) {}
});
on("gd.stop", async (a, el) => {
  const d = Object.fromEntries([...new FormData(el.closest("form"))].filter(([k, v]) => v !== "" && !["quote", "flags", "idem"].includes(k)));
  try { await post("/api/guard/stopped", d); } catch (e) { return toast(e.message, true); }
  closeDialogs("modal"); toast("Noted. Nothing was recorded as a bet."); G.data = null; emit();
});

// ---------------------------------------------------------------- the ticket: what you did with it
addSlot("ticket.foot", t => t.eligible && !t.reasons.length ? `<div class="watchform gd-did"><label><span>${t.guard?.length ? "Why" : "Why, If you skip"}</span><input name="why" type="text" maxlength="300" autocomplete="off"></label>
  <button type="button" class="btn ghost sm" ${act("gd.did", {key: t.selection_key, action: "skipped"})}>Skip it</button><button type="button" class="btn ghost sm" ${act("gd.did", {key: t.selection_key, action: "posted"})}>I Posted A Bid</button></div>` : "");
on("gd.did", async (a, el) => {
  try { await post("/api/ticket/action", {selection_key: a.key, action: a.action, reason: el.parentElement.querySelector("[name=why]").value}); } catch (e) { return toast(e.message, true); }
  toast(a.action === "skipped" ? "Skipped. It is still graded." : "Bid noted"); G.data = null;
});
