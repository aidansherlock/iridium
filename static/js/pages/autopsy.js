// ============================================================================
// The Autopsy page: the user's own trade history, read on this computer. It opens on the Report Card (js/pages/reportcard.js); Fill
// Detail is the older four-part report on one Kalshi file (iridium/engine/autopsy.py):
//   Fee Tax & Early Exits · Combos vs Straight & Price-Bucket Calibration · Settlement Anomalies · Pinnacle CLV & Pick-Off Log
// The page sends the chosen file's text to this machine's own server and draws what comes back. It holds no fee schedule and
// works nothing out: every figure is the server's, and a figure the server could not know is shown as Unknown.
// The Active Cancel Guards panel (js/features/makerdesk.js) sits at the top.
// ============================================================================
import {S, api, post, esc, act, on, emit, toast, announce, pct, pts, money, minus, stamp, skel, errorBox, copyBtn} from "../core.js";
import {G, guardsSlot, loadGuards} from "../features/makerdesk.js";
import {countRows} from "../motion.js";
import {R, reportCard, hasTrades, loadCard, forget, counts, demoDesk} from "./reportcard.js";

export const X = {batches: null, id: null, report: null, loading: false, error: null, busy: "", view: "card"};
const MAX_FILE = 9_000_000;                 // the server takes a 10 MB request; the text is wrapped in JSON on the way
const FORMAT = {activity_csv: "Activity CSV", positions_2026_csv: "Positions CSV (2026 layout)", positions_2025_csv: "Positions CSV (2025 layout)", fills_json: "Fills JSON", demo: "Sample data"};
const WHY = {no_event: "with no game recorded for them", combo: "combo fills, which have no single game", ambiguous: "that fit more than one recorded game", no_timezone: "with no time zone on the fill time",
  no_fill_time: "with no fill time in the export", no_pinnacle_quotes: "on a recorded game with no Pinnacle price", not_moneyline: "on contracts that are not moneylines", three_way_no_side: "on the NO side of a three-way market", no_side: "with no side given"};
const FLAG = {post_tipoff: "After start", stale_at_fill: "Stale at fill", adverse_after_fill: "Adverse move after"};
const usd = x => x == null ? `<span class="miss">Unknown</span>` : minus(money(x, 2));
const cents = x => x == null ? `<span class="miss">Unknown</span>` : (100 * x).toFixed(1) + "¢";
const prob = x => x == null ? `<span class="miss">Unknown</span>` : pct(x);
const clv = x => x == null ? `<span class="miss">Unknown</span>` : `<b class="${x > 0 ? "pos" : (x < 0 ? "neg" : "")}">${minus(pts(x))}</b>`;
const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
const nOf = (n, what) => `<span class="sub">n = ${n}${what ? " " + what : ""}</span>`;

async function loadList() { X.batches = (await api("/api/autopsy")).batches; }
async function loadReport(id) { X.report = await api(`/api/autopsy?batch_id=${id}`); X.id = id; }
async function first() {
  X.loading = true; X.error = null;
  try { await Promise.all([loadList(), loadCard(), G.data ? null : loadGuards()]); const demo = await demoDesk(), mine = X.batches.find(b => !b.is_demo) || (demo ? X.batches[0] : null);      // a live desk opens on the user's own file, never on a sample left behind
    if (mine) await loadReport(mine.id);
    // a demo desk with nothing read yet opens on the labelled sample, as its own button would load it
    else if (demo && !X.batches.length && !hasTrades()) {
      try { const r = await post("/api/autopsy/demo");
        if (!X.busy && !X.report && !hasTrades()) { X.report = r.autopsy; X.id = r.batch_id; R.demo = true; R.venue = ""; R.card = r.card; await loadList(); } }      // a file read meanwhile stays in front
      catch (e) { /* the page still opens, with its own button to load the sample */ }
    }
  } catch (e) { X.error = e.message; }
  X.loading = false;
}

export function renderAutopsy(root) {
  if (X.batches == null && !X.error && !X.loading) { root.innerHTML = skel.page(skel.card(3, 150) + skel.tiles(5, "") + skel.card(6, 260)); first().then(emit); return; }
  if (X.loading && X.batches == null) return;
  if (X.error && X.batches == null) { root.innerHTML = errorBox(X.error, "xa.reload"); return; }
  root.innerHTML = guardsSlot(true) + importCard() + (hasTrades() || X.report ? views() + (X.view === "card" ? (hasTrades() ? reportCard() : cardNote()) : (X.report ? report(X.report) : detailNote())) : emptyNote());
  const roles = root.querySelector(".xa-roles"); if (roles) countRows(roles, `${X.id}|${X.report.pinnacle?.matched_count}`); else countRows(null);
}
const views = () => `<div class="subtabs" role="tablist" aria-label="Trade history views">${[["card", "Report card"], ["detail", "Fill detail"]].map(([k, l]) => `<button type="button" role="tab" aria-selected="${X.view === k}" ${act("xa.view", k)}>${l}</button>`).join("")}</div>`;
on("xa.view", v => { X.view = v; emit(); });
on("rc.forgetYes", () => forget(async () => { X.report = null; X.id = null; await loadList(); }));
on("xa.reload", () => { X.batches = null; X.error = null; emit(); });

function importCard() {
  const many = (X.batches || []).length > 1;
  const pick = many ? `<label class="xa-pick">Import<select data-change="xa.pick" aria-label="Choose an import to read">${X.batches.map(b => `<option value="${b.id}" ${b.id === X.id ? "selected" : ""}>${b.is_demo ? "DEMO DATA · " : ""}${esc(b.filename || "Import " + b.id)} · ${b.row_count} fills · ${esc(stamp(b.imported_at))}</option>`).join("")}</select></label>` : "";
  return `<section class="card xa-import" aria-labelledby="xa-h"><h2 id="xa-h">Read your trade history</h2>
    <p class="muted small" title="A Kalshi or Polymarket US export. Read on this computer, never uploaded.">Read here, never uploaded</p>
    <div class="xa-drop" data-xa-drop aria-busy="${X.busy ? "true" : "false"}"><b>${X.busy ? esc(X.busy) : "Drop A File here"}</b>
      <span class="xa-or"><input id="xa-file" class="sr-only" type="file" accept=".csv,.json,.txt,text/csv,application/json" data-change="xa.file" ${X.busy ? "disabled" : ""}><label class="btn ghost sm" for="xa-file">Choose file</label>
      <button type="button" class="btn ghost sm" ${act("xa.demo")} ${X.busy ? "disabled" : ""} title="The sample is made up and badged DEMO DATA wherever it appears.">Load demo autopsy (Sample data)</button></span></div>${pick}</section>`;
}
const cardNote = () => `<div class="card soft small">Drop this file in again to build its Report card.</div>`;
const detailNote = () => `<div class="card soft small">Fill detail reads Kalshi files only.</div>`;
const emptyNote = () => `<div class="card soft small">No export read yet. Choose a file or load the sample (made up).</div>`;

async function send(run, doing) {
  if (X.busy) return;
  X.busy = doing; emit();
  try { const r = await run(); if (r.autopsy) { X.report = r.autopsy; X.id = r.batch_id; } R.demo = !!r.demo; R.venue = ""; R.card = r.card; X.view = "card"; await loadList(); announce("Report ready"); return r; }
  catch (e) { toast(e.message, true); }
  finally { X.busy = ""; emit(); }
}
async function importFile(file) {
  if (!file) return;
  if (file.size > MAX_FILE) { toast(`That file is ${(file.size / 1e6).toFixed(1)} MB; the limit is 9 MB. Export a shorter date range.`, true); return; }
  const r = await send(async () => post("/api/autopsy/import", {filename: file.name, content: await file.text()}), "Reading…");
  if (r) toast(`${plural(r.trades.new_fills, "new fill")} from ${file.name}${r.trades.known_fills ? `, ${r.trades.known_fills} already here` : ""}${r.summary.skipped_count ? `, ${plural(r.summary.skipped_count, "cash row")} skipped` : ""}${r.summary.unknown_unit_rows ? `, ${r.summary.unknown_unit_rows} price${r.summary.unknown_unit_rows === 1 ? "" : "s"} left unknown` : ""}.`);
}
on("xa.file", (a, el) => importFile(el.files && el.files[0]));
on("xa.demo", () => send(() => post("/api/autopsy/demo"), "Loading the sample…"));
on("xa.pick", async (a, el) => { try { await loadReport(Number(el.value)); } catch (e) { toast(e.message, true); } emit(); });
const zone = ev => ev.target instanceof Element && ev.target.closest("[data-xa-drop]");
document.addEventListener("dragover", ev => { const z = zone(ev); if (z) { ev.preventDefault(); z.classList.add("over"); } });
document.addEventListener("dragleave", ev => { const z = zone(ev); if (z && !z.contains(ev.relatedTarget)) z.classList.remove("over"); });
document.addEventListener("drop", ev => { const z = zone(ev); if (!z) return; ev.preventDefault(); z.classList.remove("over"); importFile(ev.dataTransfer && ev.dataTransfer.files[0]); });

// ---------------------------------------------------------------- the report
function report(r) {
  // the maker saving is the shared figure (it prices a parlay at the parlay rate), so this view and the Report card show one number
  const b = r.batch, s = r.summary, p = r.pinnacle, f = {...r.fees, counterfactual_maker_fee_savings: (r.execution_summary || r.fees).counterfactual_maker_fee_savings};
  const head = `<div class="xa-head"><h2>${esc(b.filename || "Import " + b.id)}</h2>${b.is_demo ? `<span class="chip warn">DEMO DATA</span>` : ""}<span class="muted small">${esc(FORMAT[b.source_format] || b.source_format)} · ${plural(b.row_count, "fill")} · read ${esc(stamp(b.imported_at))}${b.skipped_count ? ` · ${plural(b.skipped_count, "cash row")} skipped` : ""}</span></div>`;
  const warns = (b.warnings || []).map(w => `<div class="warnbox">${esc(w)}</div>`).join("");
  const picked = s.picked_off_fills == null
    ? `<div class="v xa-unk">Unknown (0 matched)</div><div class="l">Picked-Off / Post-tipoff fills</div><div class="s">no Pinnacle record on this computer for these ${p.graded_fills} entries</div>`
    : `<div class="v">${s.picked_off_fills}</div><div class="l">Picked-Off / Post-tipoff fills</div><div class="s">of ${p.matched_count} matched · ${p.picked_off.post_tipoff} after the start · ${p.unmatched_count} unknown</div>`;
  const tiles = `<div class="tiles xa-tiles">
    <div class="tile"><div class="v">${s.total_fills}</div><div class="l">Total fills</div><div class="s">${f.taker_fills} taker · ${f.maker_zero_fills + f.maker_fee_fills} maker · ${f.unknown_fee_fills} unknown</div></div>
    <div class="tile"><div class="v">${usd(s.taker_fees_paid)}</div><div class="l">Taker fees paid</div><div class="s">from ${plural(f.taker_fills, "taker fill")}</div></div>
    <div class="tile"><div class="v">${usd(f.counterfactual_maker_zero_savings)}</div><div class="l">Maker counterfactual savings</div><div class="s">resting on a no-fee series · ${usd(f.counterfactual_maker_fee_savings)} on a fee tier</div></div>
    <div class="tile">${picked}</div>
    <div class="tile"><div class="v">${s.combo_share == null ? "Unavailable" : pct(s.combo_share)}</div><div class="l">Combo (KXMVE) Share</div><div class="s">${s.combo_fills} of ${s.total_fills} fills</div></div></div>`;
  return head + warns + counts(r.execution_summary) + tiles + `<div class="grid two xa-grid">${feeCard(f)}${comboCard(r.combos)}${anomalyCard(r.settlement_anomalies)}${pinnacleCard(p)}</div>`;
}
const tbl = (label, head, rows) => `<div class="tblwrap" tabindex="0" role="region" aria-label="${esc(label)}, scrolls sideways when narrow"><table class="tbl compact"><thead><tr>${head}</tr></thead><tbody>${rows}</tbody></table></div>`;
const th = (label, num = false) => `<th scope="col"${num ? ' class="num"' : ""}>${label}</th>`;

function feeCard(f) {
  const row = (k, v, sub = "") => `<tr><td>${k}${sub ? `<span class="sub">${sub}</span>` : ""}</td><td class="num"><b>${v}</b></td></tr>`;
  return `<section class="card" aria-labelledby="xa-fee"><h2 id="xa-fee">Fee tax & early exits</h2><p class="muted small">What you paid in taker fees, and what resting orders would have cost instead.</p>
    ${tbl("Fees", th("Fill role") + th("Fills", true), row("Taker", f.taker_fills, "crossed the spread and paid the taker fee") + row("Maker, No fee", f.maker_zero_fills, "rested and paid nothing") + row("Maker, Fee tier", f.maker_fee_fills, "rested on a series that charges makers") + row("Unknown", f.unknown_fee_fills, "the fee does not match the published schedule, or is missing"))}
    ${tbl("Fee totals", th("Fees") + th("Amount", true), row("Total fees paid", usd(f.total_fees_paid), f.fee_missing_fills ? `${f.fee_missing_fills} fill${f.fee_missing_fills === 1 ? " carries" : "s carry"} no fee in the export` : "") + row("Taker fees paid", usd(f.taker_fees_paid)) + row("Saved if rested, No-fee series", usd(f.counterfactual_maker_zero_savings), "the same fills as resting orders") + row("Saved if rested, Fee-tier series", usd(f.counterfactual_maker_fee_savings)) + row("Double-fee early exits", f.early_exit_round_trips, "positions bought and sold before settling") + row("Exit fees paid", usd(f.early_exit_fees), f.early_exit_fee_missing ? `${f.early_exit_fee_missing} exit fees not in the export` : "a second fee on the same position"))}
    <p class="muted xs">${esc(f.note)}</p></section>`;
}
function comboCard(c) {
  const side = (name, x) => `<tr><td>${name}</td><td class="num">${x.fills}</td><td class="num">${usd(x.volume)}</td><td class="num">${usd(x.fees)}</td><td class="num">${usd(x.realized_pnl)}${nOf(x.pnl_n, "settled")}</td></tr>`;
  const cal = c.calibration.map(b => `<tr><td>${esc(b.bucket)}</td><td class="num">${b.n}</td><td class="num">${b.avg_entry_all_in == null ? "Unavailable" : pct(b.avg_entry_all_in)}${b.fee_drag_pts != null ? `<span class="sub">fee ${minus(pts(b.fee_drag_pts))}</span>` : ""}</td><td class="num">${b.actual_win_rate == null ? "Unavailable" : `<b>${pct(b.actual_win_rate)}</b>`}</td><td class="num">${b.win_interval ? `${pct(b.win_interval.lo)} to ${pct(b.win_interval.hi)}` : "Unavailable"}</td><td class="num">${b.expected_wins == null ? "Unavailable" : b.expected_wins.toFixed(2)}</td><td class="num">${b.n ? b.wins : "Unavailable"}</td><td class="num">${b.fees == null ? "Unavailable" : usd(b.fees)}</td><td class="num">${b.realized_pnl == null ? "Unavailable" : usd(b.realized_pnl)}${b.pnl_n ? nOf(b.pnl_n, "settled") : ""}</td></tr>`).join("");
  return `<section class="card" aria-labelledby="xa-combo"><h2 id="xa-combo">Combos vs straight & price-bucket calibration</h2><p class="muted small">Whether combo contracts cost you more than straight ones, and how often each price range paid out.</p>
    ${tbl("Combo and straight markets", th("Market") + th("Fills", true) + th("Volume", true) + th("Fees", true) + th("Realized P&L", true), side("Combo (KXMVE)", c.combo) + side("Straight", c.straight))}
    ${tbl("Calibration by entry price", th("Bucket") + th("n", true) + th("Fee-adj breakeven", true) + th("Actual win %", true) + th("95% CI", true) + th("Expected wins", true) + th("Actual wins", true) + th("Fees paid", true) + th("Realized P&L", true), cal)}
    <p class="muted xs">Straight markets that settled all or nothing. Expected wins are the prices paid added up: four fills at 25¢ call for one win. ${esc(c.note)}</p></section>`;
}
function anomalyCard(a) {
  const rows = a.items.map(x => `<tr><td class="xa-tick">${esc(x.ticker)}</td><td class="num"><b>${minus(money(x.payout, 2))}</b></td><td class="num">${x.fills}</td><td class="num">${Math.round(x.contracts)}</td></tr>`).join("");
  return `<section class="card" aria-labelledby="xa-anom"><h2 id="xa-anom">Settlement anomalies</h2><p class="muted small">Contracts that paid something other than all or nothing.</p>
    ${a.count ? tbl("Settlements between one cent and 99 cents", th("Contract") + th("Paid per contract", true) + th("Fills", true) + th("Contracts", true), rows) : `<div class="muted small">No contract in this export settled between $0.01 and $0.99.</div>`}
    <p class="muted xs">${esc(a.note)}</p></section>`;
}
function pinnacleCard(p) {
  const grp = (name, g) => `<tr><td>${name}</td><td class="num"><b>${g.count}</b></td><td class="num">${clv(g.avg_clv)}${nOf(g.clv_n)}</td><td class="num">${usd(g.realized_pnl)}${nOf(g.pnl_n, "settled")}</td></tr>`;
  const reasons = Object.entries(p.unmatched_reasons || {}).map(([k, n]) => `${n} ${esc(WHY[k] || k)}`).join(" · ");
  const unknown = p.unmatched_count ? `<div class="nunote xa-unknown"><b>Unknown: ${p.unmatched_count} of ${p.graded_fills} ${p.graded_fills === 1 ? "entry has" : "entries have"} no recorded Pinnacle path.</b> ${reasons}. ${esc(p.note)}</div>` : "";
  const flags = r => r.picked_off ? r.reasons.map(x => `<span class="chip bad">${FLAG[x] || esc(x)}</span>`).join(" ") : `<span class="chip outline">Clean</span>`;
  const log = p.log.map(r => `<tr><td>${esc(stamp(r.fill_ts))}</td><td class="xa-tick">${esc(r.ticker)}<span class="sub">${esc(String(r.side || "").toUpperCase())} · ${Math.round(r.contracts || 0)} Contracts</span></td><td class="num">${cents(r.price_dollars)}<span class="sub">${r.all_in == null ? "all-in unknown" : (100 * r.all_in).toFixed(2) + "¢ all-in"}</span></td><td class="num">${prob(r.entry_fair)}</td><td class="num">${prob(r.post_fair)}</td><td class="num">${prob(r.close_fair)}</td><td class="num">${r.post_tipoff_snipe ? `<span class="miss">No close</span>` : clv(r.clv)}</td><td>${flags(r)}</td><td>${r.receipt ? copyBtn(r.receipt.text, "Copy receipt", "Receipt copied: prices and points only") : ""}</td></tr>`).join("");
  const part = x => `${clv(x.avg)}${nOf(x.n)}`;
  const roles = (p.by_role || []).map(r => `<tr><td>${esc(r.role)}</td><td class="num"><b>${r.count}</b></td><td class="num">${part(r.gap)}</td><td class="num">${part(r.drift)}</td><td class="num">${part(r.markout)}</td></tr>`).join("");
  const b = p.bridge, step = (name, x, sub = "") => `<tr><td>${name}${sub ? `<span class="sub">${sub}</span>` : ""}</td><td class="num">${usd(x)}</td></tr>`;
  const bridge = b && b.n ? `<div class="xa-roles">` + tbl("Cost bridge", th("Cost bridge") + th("Dollars", true), step("Reference value at the fill", b.reference_value, "Pinnacle no-vig × contracts") + step("Price paid", -b.price_paid) + step("Edge before fees", b.edge_before_fees) + step("Fees paid", -b.fees) + step("<b>Expected net after fees</b>", b.net_after_fees))
      + `<p class="muted xs">n = ${b.n} of ${b.entries} entries with a reference, a price and a fee all known. ${esc(b.note)}</p></div>` : "";
  const matched = p.matched_count ? tbl("Clean and picked-off fills", th("Matched fills") + th("Fills", true) + th("Avg. CLV", true) + th("Realized P&L", true), grp("Clean", p.clean) + grp("Picked off", p.picked_off))
      + `<p class="muted xs">Picked off: ${p.picked_off.post_tipoff} after the start · ${p.picked_off.stale_at_fill} with Pinnacle already through the price · ${p.picked_off.adverse_after_fill} followed by an adverse move. ${esc(p.basis)}</p>`
      + (roles ? `<div class="xa-roles">` + tbl("Price gap and drift by order role", th("Order role") + th("Fills", true) + th("Gap at fill", true) + th("Drift to close", true) + th("Move in 15 min", true), roles)
        + `<p class="muted xs">Gap at fill is Pinnacle at the fill less the all-in price. Drift is Pinnacle from the fill to the close. A good gap with a negative drift on resting orders is the pattern of being picked off.</p></div>` : "")
      + bridge + `<div class="xa-log">${tbl("Graded fills", th("Fill") + th("Contract") + th("Price", true) + th("Pinnacle at fill", true) + th("+15 Min", true) + th("Close", true) + th("CLV", true) + th("Flag") + th("Share"), log)}</div>`
    : `<div class="muted small">No fill in this export could be matched to a Pinnacle price path recorded on this computer.</div>`;
  return `<section class="card xa-pin" aria-labelledby="xa-pin"><h2 id="xa-pin">Pinnacle CLV & pick-off log</h2><p class="muted small">Did you beat the closing line, or were your resting bids picked off after the game started?</p>${matched}${unknown}</section>`;
}
