// ============================================================================
// Player props (docs/CHANGES.md, Round 17). Everything the props build adds to the pages comes through this file and
// the slots in ../slots.js. The server computes; this file only draws (GET /api/propboard/{event}, engine/propboard.py).
//   2. Credits: Settings > Data Connections shows what an automated prop sweep may spend today, what it has spent, and
//      estimated against actual credits on the last prop call (GET /api/prop-credits, engine/propcredits.py).
//   7. The props board on a game's Lineups tab. For every price: the book's clock, our fetch clock and a freshness chip.
//      Both sides of every line, or the words that a side is not offered. At a prediction market: the price after fees,
//      and a chip that opens the settlement rule in plain language. Hit rates are always "33% (4/12)". With
//      PROP_PRICING=display: a fair probability with its source and the edge in points. After the game: the grade, the
//      value with its source and version, the rule, or "pending" and why. Nothing here sizes a bet.
// ============================================================================
import {addSlot} from "../slots.js";
import {on, act, api, esc, stamp, modal, closeBtn, toast} from "../core.js";

// ------------------------------------------------------------------ 2. credits
const P = {budget: null, at: 0};
async function loadBudget() {
  if (P.budget && Date.now() - P.at < 30000) return;
  try { P.budget = await api("/api/prop-credits"); P.at = Date.now(); } catch (e) { return; }
  const el = document.getElementById("prop-budget"); if (el) el.innerHTML = budgetHtml();
}
function budgetHtml() {
  const b = P.budget; if (!b) return `<span class="muted">reading…</span>`;
  const per = Object.entries(b.per_game || {}).filter(([, n]) => n).map(([s, n]) => `${esc(s.toUpperCase())} ${n}`).join(" · ");
  const last = b.last ? ` · last call estimated ${b.last.estimated}, actual ${b.last.actual} (${esc(stamp(b.last.ts))})` : "";
  return (b.automated ? `${b.spent_today} Of ${b.daily_budget} Credits Today` : "Automatic Sweeps Off")
    + ` <small data-part="prop-credits">${b.automated ? `every ${b.sweep_min} min · ` : "set PROP_DAILY_CREDITS to turn them on · "}per game: ${per || "n/a"}${last}</small>`;
}
addSlot("settings.scan", () => { loadBudget(); return `<div><span>Player Props</span><b id="prop-budget">${budgetHtml()}</b></div>`; });

// ------------------------------------------------------------------ 8. the prop feed in Data Health
// Books and markets present per league, what disappeared or opened, how old book clocks were when captured (p50 / p90),
// rows the parser dropped by reason, player names waiting for a link, and credits estimated against actual.
const secs = x => x == null ? "N/A" : (x < 90 ? `${Math.round(x)} s` : `${(x / 60).toFixed(1)} min`);
addSlot("settings.health", h => {
  const p = h.props; if (!p) return "";
  const st = p.staleness || {}, pr = p.presence || {}, cw = p.crosswalk || {}, cr = p.credits || {};
  const leagues = Object.entries(pr.leagues || {});
  const dropped = Object.entries(p.dropped || {});
  const recent = (pr.recent || []).slice(0, 8);
  return `<h3 style="margin:14px 0 6px">Player Props Feed</h3><div class="kv" data-part="prop-health">
    <b>Price Staleness</b><span data-part="staleness">${st.n ? `book clock to capture, last ${st.hours} h: p50 ${secs(st.p50_s)}, p90 ${secs(st.p90_s)} over ${st.n} prices${st.without_book_clock ? ` · ${st.without_book_clock} with no book clock` : ""}` : "no live prop prices captured in the last 24 h"}</span>
    <b>Books And Markets</b><span data-part="presence">${leagues.length ? leagues.map(([lg, v]) => `${esc(lg.toUpperCase())}: ${v.books.length} book${v.books.length === 1 ? "" : "s"}, ${v.markets.length} market${v.markets.length === 1 ? "" : "s"} across ${v.events} game${v.events === 1 ? "" : "s"}${v.books_removed.length ? ` · <span class="warn">${v.books_removed.map(esc).join(", ")}</span>` : ""}`).join(" · ") : "no prop sweep recorded yet"}</span>
    <b>Came And Went</b><span data-part="feed-events">${recent.length ? recent.map(e => `<div>· ${esc(e.note)}: <b>${esc(e.status)}</b> <span class="muted">(${esc(stamp(e.at))})</span></div>`).join("") : "nothing disappeared and no market opened in the last 48 h"}</span>
    <b>Rows Dropped</b><span data-part="dropped">${dropped.length ? dropped.map(([k, v]) => `${esc(k.replace(/_/g, " "))} ${v}`).join(" · ") : "none: every outcome was stored"}</span>
    <b>Unmatched Players</b><span data-part="unmatched">${cw.unmatched ?? 0} waiting for a link · ${cw.players ?? 0} players known</span>
    <b>Prop Credits</b><span data-part="prop-credits-health">${cr.calls_logged ? `estimated ${cr.estimated}, actual ${cr.actual} over the last ${cr.calls_logged} call${cr.calls_logged === 1 ? "" : "s"} · today ${cr.spent_today}${cr.automated ? ` of ${cr.daily_budget}` : " (automatic sweeps off)"}` : "no prop call logged yet"}</span></div>`;
});

// ------------------------------------------------------------------ 7. the props board
// The Research page re-draws itself whenever it re-reads its data. The board keeps what it has across those re-draws:
// the last board read, which sections the person opened, and any line history already loaded.
const B = {id: null, board: null, at: 0, open: new Set(), touched: false, hist: {}};
document.addEventListener("toggle", e => { const d = e.target; if (d && d.matches && d.matches("details.pbsec")) { if (d.open) B.open.add(d.dataset.sec); else B.open.delete(d.dataset.sec); B.touched = true; } }, true);
let cssLoaded = false;
function css() { if (cssLoaded) return; cssLoaded = true; const l = document.createElement("link"); l.rel = "stylesheet"; l.href = "../static/css/props.css"; document.head.append(l); }
const hms = iso => iso ? new Date(iso).toLocaleTimeString([], {hour: "2-digit", minute: "2-digit", second: "2-digit"}) : "";
const am = a => a == null ? "N/A" : (a > 0 ? "+" + a : String(a));
const pc = (x, d = 1) => x == null ? "N/A" : (100 * x).toFixed(d) + "%";
const cents = x => x == null ? "N/A" : (100 * x).toFixed(1) + "¢";
/** A hit rate is never a bare percentage: "33% (4/12)". */
export const hitRate = c => !c || !c.n ? `<span class="muted" data-hit="none">no games</span>` : `<span data-hit>${Math.round(100 * c.k / c.n)}% (${c.k}/${c.n})</span>`;
const STATUS_WORD = {fresh: "fresh", stale: "stale", expired: "expired", unknown: "unverified · no book time", unverified: "unverified", suspended: "suspended"};

/** One price: the odds, a freshness chip, and both clocks. The clocks also travel as attributes, so nothing is shown without them. */
function price(q) {
  if (!q) return "";
  const st = q.freshness?.status || "unknown";
  const cls = st === "unknown" ? "unverified" : st;
  return `<span class="pq" data-as-of="${esc(q.source_ts || "")}" data-fetched="${esc(q.captured_ts || "")}" data-status="${esc(st)}">
    <b>${am(q.american)}</b> <span class="age ${esc(cls)}" data-chip="freshness"><i></i>${esc(STATUS_WORD[st] || st)}</span>
    <small class="clk">${q.source_ts ? `as of ${esc(hms(q.source_ts))} (book clock)` : "no book clock"} · fetched ${esc(hms(q.captured_ts))}</small></span>`;
}
const ruleChip = b => `<button type="button" class="chip rulechip${b.rule_known ? "" : " warn"}" ${act("prop.rule", b.rule_id)} data-rule="${esc(b.rule_id || "")}">${b.protected ? "Protected · " : ""}${b.rule_known ? "Settlement Rule" : "Unknown Rule"}</button>`;

function hitLine(r) {
  if (!r.hit) return `<div class="pbhit muted small" data-part="hit-note">Hit rate not shown: ${esc(r.hit_note || "no game log")}</div>`;
  const strip = (r.hit.strip || []).map(g => `<i class="${g.hit === true ? "h" : (g.hit === false ? "m" : "p")}" title="${esc(g.date)}: ${esc(g.value)}"></i>`).join("");
  return `<div class="pbhit small"><span class="muted">${r.line != null ? `Over ${r.line}` : `${r.threshold || 1}+`}</span> L5 ${hitRate(r.hit.L5)} · L10 ${hitRate(r.hit.L10)} · L20 ${hitRate(r.hit.L20)}${r.hit.season ? ` · Season ${hitRate(r.hit.season)}` : ""}
    <span class="strip" aria-label="Game by game against the line, oldest first">${strip}</span></div>`;
}
function fairLine(r, sideA, sideB, pricing) {
  if (pricing !== "display") return "";
  if (!r.fair) return r.fair_note ? `<div class="muted small" data-part="fair-note">${esc(r.fair_note)}</div>` : "";
  const e = r.edge || {};
  const edge = s => e[s] == null ? "" : ` · edge at best ${s} ${(100 * e[s]) >= 0 ? "+" : ""}${(100 * e[s]).toFixed(1)} pts`;
  return `<div class="small" data-part="fair">Fair (display only, no stake): ${sideA} ${pc(r.fair[sideA.toLowerCase()])} · ${sideB} ${pc(r.fair[sideB.toLowerCase()])} <span class="muted">· ${esc(r.fair.source)}</span>${edge(sideA.toLowerCase())}</div>`;
}
const historyBtn = (ev, r) => r.player_id ? `<button type="button" class="btn link sm" ${act("prop.history", {e: ev, p: r.player_id, m: r.market_key, id: `${r.market_key}|${r.player_id}|${r.threshold || ""}`})}>Line History</button>` : "";
const histSlot = r => { const k = `${r.market_key}|${r.player_id}|${r.threshold || ""}`; return `<div class="pbhist" data-hist="${esc(k)}">${B.hist[k] || ""}</div>`; };

function ouRow(b, r) {
  const rows = r.books.map(k => `<tr data-ou data-class="book"><td data-label="Book">${esc(k.name)}</td><td data-side="over" data-label="Over">${price(k.over) || `<span class="muted small">Over not offered</span>`}</td>
    <td data-side="under" data-label="Under">${price(k.under) || `<span class="muted small">${esc(k.under_note || "Under not offered at " + k.name)}</span>`}</td></tr>`).join("");
  const best = r.best_over || r.best_under ? `<span class="small">Best fresh price: ${r.best_over ? `Over ${am(r.best_over.american)} ${esc(r.best_over.name)}` : "no fresh Over"} · ${r.best_under ? `Under ${am(r.best_under.american)} ${esc(r.best_under.name)}` : "no fresh Under"}</span>`
    : `<span class="muted small">${esc(r.line_note || "No fresh price at this line, so no Best Price is marked.")}</span>`;
  return `<div class="pbrow" data-kind="ou"><div class="pbh"><b>${esc(r.player)}</b> <span class="muted">${esc(r.stat_label)} · line ${r.line ?? "N/A"}${r.line_current ? "" : " (most-quoted line; no current line)"}</span>${historyBtn(b.event_id, r)}</div>
    ${hitLine(r)}<div class="tblwrap" tabindex="0" role="group" aria-label="Table"><table class="tbl compact pbt"><thead><tr><th>Book</th><th>Over</th><th>Under</th></tr></thead><tbody>${rows}</tbody></table></div>
    ${best}${fairLine(r, "Over", "Under", b.pricing)}${r.alts.length ? `<div class="muted small">Other lines quoted: ${r.alts.map(a => `${a.line} (${a.books} book${a.books === 1 ? "" : "s"})`).join(", ")}</div>` : ""}${histSlot(r)}</div>`;
}
function ynRow(b, r) {
  const rows = r.books.map(k => {
    const venue = k.class === "prediction";
    const fee = q => !venue || !q ? "" : (q.fee_known ? `<span class="small fee" data-fee="known">after fee ${cents(q.price_after_fee)} <span class="muted">(price ${cents(q.price)} + fee ${cents(q.fee)})</span></span>` : `<span class="small warn fee" data-fee="unknown">fee unknown</span>`);
    return `<tr data-yn data-class="${esc(k.class)}"><td data-label="Book">${esc(k.name)}${k.protected ? ` <span class="chip prot" title="A Protected contract settles at the fair price when the player leaves in the first half without reaching the target">Protected</span>` : ""}
        ${(k.flags || []).includes("duplicate_leg") ? `<span class="chip warn" title="This book listed the same leg twice: a data error, so its price is not used">data error</span>` : ""}</td>
      <td data-side="yes" data-label="Yes">${price(k.yes) || `<span class="muted small">Yes side not offered</span>`}${fee(k.yes)}</td>
      <td data-side="no" data-label="No">${price(k.no) ? price(k.no) + fee(k.no) : `<span class="muted small" data-part="not-offered">${esc(k.no_note ? k.no_note.replace(/\(as of ([^)]+)\)/, (m, t) => `(as of ${hms(t) || t})`) : "No side not offered at " + k.name)}</span>`}</td>
      <td data-label="Settles">${ruleChip(k)}${k.warning ? `<div class="warn small">${esc(k.warning)}</div>` : ""}${venue && (k.vs_sportsbook || []).length ? `<details class="small"><summary class="muted">Settles differently from a sportsbook</summary>${k.vs_sportsbook.map(d => `<div>· ${esc(d)}</div>`).join("")}</details>` : ""}</td></tr>`; }).join("");
  const model = (r.model || []).map(m => `<div class="pbmodel small" data-model>${esc(m.venue)} Yes ${am(m.american)} · fair ${pc(m.fair)} <span class="muted">(${esc(m.source)})</span> · edge ${m.edge_pts == null ? "not shown: fee unknown" : `${m.edge_pts >= 0 ? "+" : ""}${m.edge_pts.toFixed(1)} pts after fee`} · price updated ${esc(hms(m.updated))} <span class="muted">· indicative price: display only, no stake</span></div>`).join("");
  const field = r.field.length ? `<div class="muted small">Field also lists: ${[...new Set(r.field.map(f => f.name))].map(esc).join(", ")} (not a player; counted when the vig is removed across the field)</div>` : "";
  return `<div class="pbrow" data-kind="yn"><div class="pbh"><b>${esc(r.player)}</b> <span class="muted">${esc(r.stat_label)}${r.threshold > 1 ? ` · ${r.threshold}+` : ""}${r.entity === "team" ? " · team entry, not a player" : ""}</span>${historyBtn(b.event_id, r)}</div>
    ${r.entity === "player" ? hitLine(r) : ""}<div class="tblwrap" tabindex="0" role="group" aria-label="Table"><table class="tbl compact pbt"><thead><tr><th>Book Or Venue</th><th>Yes</th><th>No</th><th>How It Settles</th></tr></thead><tbody>${rows}</tbody></table></div>
    ${fairLine(r, "Yes", "No", b.pricing)}${model}${field}${histSlot(r)}</div>`;
}
const GRADE_CLS = {win: "good", loss: "bad", push: "", void: "", fair_price: "warn", pending: "warn"};
function gradesHtml(b) {
  if (!b.grades.length) return `<div class="muted small" data-part="grades-empty">Nothing is graded yet. After the game each prop is graded from official statistics by the venue's own rule${b.grading?.note ? `: ${esc(b.grading.note)}` : "."}</div>`;
  return `<div class="tblwrap" tabindex="0" role="group" aria-label="Table"><table class="tbl compact pbt"><thead><tr><th>Player</th><th>Proposition</th><th>Venue</th><th>Result</th><th>Value</th><th>Rule</th><th>Note</th></tr></thead><tbody>
    ${b.grades.map(g => `<tr data-grade="${esc(g.grade)}"><td>${esc(g.player)}</td><td>${esc(g.stat)} ${esc(g.op)} ${g.k}</td><td>${esc(g.venue)}${g.contract_id ? ` <span class="muted small">${esc(g.contract_id)}</span>` : ""}</td>
      <td><span class="chip ${GRADE_CLS[g.grade] || ""}">${esc(g.grade === "fair_price" ? "fair price" : g.grade)}</span></td>
      <td>${g.graded_value == null ? "N/A" : esc(g.graded_value)}${g.source ? ` <span class="muted small">${esc(g.source)} v${esc(g.value_version ?? "?")}${g.versions > 1 ? ` of ${g.versions}` : ""}</span>` : ""}</td>
      <td>${ruleChip({rule_id: g.rule_id, rule_known: !/sportsbook|exchange|:any$/.test(g.rule_id || "")})}</td><td class="small">${esc(g.note || "")}</td></tr>`).join("")}</tbody></table></div>`;
}
function betsHtml(b) {
  if (!b.bets.length) return "";
  return `<h3>Your Prop Bets On This Game</h3>${b.bets.map(x => { const c = x.clv || {};
    return `<div class="small pbbet" data-bet>${esc(x.player || "")} ${esc(x.stat || "")} ${esc(x.side || "")} ${x.line ?? ""} at ${am(x.odds_decimal >= 2 ? Math.round((x.odds_decimal - 1) * 100) : Math.round(-100 / (x.odds_decimal - 1)))} · ${esc(x.result === "FAIR_PRICE" ? "Fair price" : (x.result || "PENDING"))}
      · ${c.status === "qualified" ? `Bet CLV ${(100 * c.clv_points) >= 0 ? "+" : ""}${(100 * c.clv_points).toFixed(1)} pts against the close at the same line <span class="muted">(${esc(c.reference_source || "")}, close ${esc(hms(c.close_ts))})</span>` : `<span class="muted">Bet CLV not available: ${esc(c.note || (c.reasons || []).join(", "))}</span>`}</div>`; }).join("")}`;
}
function boardHtml(b) {
  const head = `<div class="dbanner ${esc(b.label)}"><span class="chip">${b.label === "demo" ? "DEMO" : "LIVE"}</span><span>${b.label === "demo" ? "Synthetic prices generated for the demo. Never live." : "Provider feed."} Price ages are measured at ${esc(hms(b.now))}.
    ${b.pricing === "display" ? "Fair prices are shown for comparison only." : "Fair prices are off in this build (PROP_PRICING)."} Props never carry a stake.</span></div>
    ${b.coverage.hit_rates ? `<div class="muted small" data-part="coverage">Hit rates are blank: ${esc(b.coverage.hit_rates)}</div>` : ""}`;
  const sec = (key, title, n, body, first) => `<details class="pbsec" data-sec="${esc(key)}"${(B.touched ? B.open.has(key) : first) ? " open" : ""}><summary><b>${esc(title)}</b> <span class="muted small">${n}</span></summary>${body}</details>`;
  const ou = b.ou.map(m => sec("ou:" + m.market, m.label, `${m.rows.length} player${m.rows.length === 1 ? "" : "s"}`, m.rows.map(r => ouRow(b, r)).join(""), false)).join("");
  const yn = b.yesno.map((m, i) => sec("yn:" + m.market, m.label, `${m.rows.length} entr${m.rows.length === 1 ? "y" : "ies"}`, m.rows.map(r => ynRow(b, r)).join(""), i === b.yesno.length - 1)).join("");
  if (!b.ou.length && !b.yesno.length) return head + `<div class="muted small">No prop prices are stored for this game yet.</div>`;
  return head + (yn ? `<h3>Yes / No Props</h3>${yn}` : "") + (ou ? `<h3>Over / Under Props</h3>${ou}` : "") + `<h3>Graded Results</h3>${gradesHtml(b)}` + betsHtml(b);
}
let loading = null;
async function loadBoard(id, force = false) {
  if (loading === id && !force) return;
  loading = id;
  let b;
  try { b = await api(`/api/propboard/${encodeURIComponent(id)}`); }
  catch (e) { loading = null; const el = document.getElementById("props-board-body"); if (el && !B.board) el.innerHTML = `<div class="muted small">${esc(e.message || "The props board could not be read.")}</div>`; return; }
  loading = null;
  if (B.id !== id) return;
  if (!B.touched && !B.board) for (const m of b.yesno.slice(-1)) B.open.add("yn:" + m.market);      // what is open by default is remembered like a choice
  B.board = b; B.at = Date.now();
  const el = document.getElementById("props-board-body");
  if (el && el.dataset.event === id) { el.innerHTML = boardHtml(b); el.dataset.ready = "1"; }
}
addSlot("research.props", e => { css(); const id = e.event.id;
  if (B.id !== id) Object.assign(B, {id, board: null, at: 0, open: new Set(), touched: false, hist: {}});
  if (!B.board || Date.now() - B.at > 30000) queueMicrotask(() => loadBoard(id));        // drawn at once from what it has; re-read behind it
  return `<div class="card pb" id="props-board"><div class="flex between"><h2 style="margin:0">Props Board</h2><button type="button" class="btn ghost sm" ${act("prop.reload", id)}>Refresh</button></div>
    <div id="props-board-body" data-event="${esc(id)}"${B.board ? ' data-ready="1"' : ""}>${B.board ? boardHtml(B.board) : `<div class="muted small">Reading the stored prop prices…</div>`}</div></div>`; });
on("prop.reload", id => loadBoard(id, true));
on("prop.rule", async id => {
  let r; try { r = await api(`/api/proprule?id=${encodeURIComponent(id)}`); } catch (e) { toast("That rule could not be read.", true); return; }
  modal(`<div class="flex between"><h2 style="margin:0">${r.known ? "How This Settles" : "Settlement Rule Unknown"}</h2>${closeBtn()}</div>
    <p class="muted small">${esc(r.venue)}${r.protected ? " · Protected contract" : ""}${(r.kalshi_series || []).length ? " · " + r.kalshi_series.map(s => esc(s.series)).join(", ") : ""}</p>
    <ul class="small" data-part="rule">${r.plain.map(x => `<li>${esc(x)}</li>`).join("")}</ul>
    ${r.known ? "" : `<p class="small warn">This price is left out of any cross-venue comparison that depends on the rule.</p>`}
    ${r.terms_url ? `<p class="muted small">Contract terms: ${esc(r.terms_url)}</p>` : ""}`, "", "Settlement rule");
});
on("prop.history", async a => {
  const el = document.querySelector(`[data-hist="${CSS.escape(a.id)}"]`); if (!el) return;
  if (el.innerHTML) { el.innerHTML = ""; delete B.hist[a.id]; return; }
  let h; try { h = await api(`/api/props/${encodeURIComponent(a.e)}/history?player_id=${encodeURIComponent(a.p)}&market_key=${encodeURIComponent(a.m)}`); } catch (e) { el.innerHTML = `<div class="muted small">No history.</div>`; return; }
  const books = Object.entries(h.books || {});
  if (!books.length) { el.innerHTML = `<div class="muted small">No stored history for this line yet.</div>`; return; }
  el.innerHTML = B.hist[a.id] = `<div class="small muted">Open, each change and the latest quote, per book (${h.sweeps} sweep${h.sweeps === 1 ? "" : "s"}; the last sweep before the start is the close).</div>` + books.map(([, rows]) => {
    const first = rows.filter(x => x.outcome === rows[0].outcome);
    const ys = first.map(x => x.decimal), lo = Math.min(...ys), hi = Math.max(...ys), W = 120, H = 22;
    const pts = first.map((x, i) => `${first.length === 1 ? W / 2 : (i * W / (first.length - 1)).toFixed(1)},${(hi === lo ? H / 2 : H - 2 - (x.decimal - lo) * (H - 4) / (hi - lo)).toFixed(1)}`).join(" ");
    return `<div class="pbhrow" data-history><b>${esc(rows[0].name)}</b> <svg class="spark" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img" aria-label="Price over time"><polyline points="${pts}" fill="none" stroke="currentColor" stroke-width="1.5"/></svg>
      ${first.map(x => `<span class="hstep">${esc(x.outcome)}${x.point != null ? " " + x.point : ""} ${am(x.american)} <span class="muted">${esc(x.change)} ${esc(hms(x.captured_ts))}</span></span>`).join(" → ")}</div>`; }).join("");
});
