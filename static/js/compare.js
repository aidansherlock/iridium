// ============================================================================
// Comparison dock: pin two or three opportunities, players or pitchers and open a side-by-side view.
// Shared metrics, windows and units are aligned row by row; a missing value is written as missing, never blank.
// Pitch mix and velocity are listed only when the data source supplies them (it does not yet: see DATA_SOURCES.md).
// No similarity rating is computed: the view compares inputs, it does not score likeness or predict a winner.
// ============================================================================
import {C, S, esc, act, pct, pts, money, amer, fmtPt, mktLabel, when, clock, ageText, units, SPORT_NAMES, ELIG_LABEL, api, toast, announce, modal, closeBtn, on, prefs, setPref, stateOf, bookName, hrefTo, skeleton, errorBox, ago, kellyX, ptsH, PP} from "./core.js";
import {actionable} from "./lens.js";

export const D = {items: (prefs().dock || []).slice(0, 3)};
const save = () => setPref("dock", D.items);
const idOf = it => it.type === "opp" ? "opp:" + it.key : `${it.type}:${it.sport}:${it.team}:${it.name}`;
const evPct = x => x == null ? "N/A" : ((x >= 0 ? "+" : "") + (100 * x).toFixed(2) + "%");
const MISS = `<span class="miss">not available</span>`;
const num = (x, d = 2) => x == null ? MISS : Number(x).toFixed(d);

export function pin(item) {
  const id = idOf(item);
  if (D.items.some(x => idOf(x) === id)) { toast("Already in the comparison dock."); return; }
  if (D.items.length >= 3) { toast("The dock holds three. Remove one to add another.", true); return; }
  D.items.push(item); save(); renderDock(); toast(`Pinned ${item.label} for comparison`); announce(`Pinned ${item.label}`);
}
/** Pin it, or take it out when it is already there (the M key on the contracts list). */
export function togglePin(item) {
  const i = D.items.findIndex(x => idOf(x) === idOf(item));
  if (i < 0) { pin(item); return; }
  D.items.splice(i, 1); save(); renderDock(); toast(`Removed ${item.label} from the comparison dock`); announce(`Removed ${item.label}`);
}
export function renderDock() {
  const el = document.getElementById("dock"); if (!el) return;
  if (!D.items.length) { el.innerHTML = ""; el.hidden = true; return; }
  el.hidden = false;
  const kinds = new Set(D.items.map(i => i.type));
  el.innerHTML = `<span class="dk">Compare</span>${D.items.map((it, i) => `<span class="pin lit"><span title="${esc(it.label)}">${esc(it.label)}</span><small>${esc(it.type === "opp" ? "pick" : it.type)}</small><button type="button" ${act("dock.remove", i)} aria-label="Remove ${esc(it.label)} from the dock">✕</button></span>`).join("")}${D.items.length < 3 ? `<span class="pin empty">${3 - D.items.length} more</span>` : ""}
    <button class="btn sm" ${act("dock.compare")} ${D.items.length < 2 || kinds.size > 1 ? "disabled" : ""} title="${kinds.size > 1 ? "Pin items of one kind to compare them" : ""}">Open Comparison</button><button class="btn link" ${act("dock.clear")} aria-label="Clear the dock">Clear</button>`;
}
on("dock.pin", pin);
on("dock.remove", i => { D.items.splice(i, 1); save(); renderDock(); });
on("dock.clear", () => { D.items = []; save(); renderDock(); });
on("dock.compare", async () => {
  const kind = D.items[0]?.type; if (!kind || D.items.length < 2) return;
  modal(`<div class="flex between"><h2 style="margin:0">Compare ${esc(kind === "opp" ? "opportunities" : kind + "s")}</h2>${closeBtn()}</div><div id="cmp-body" style="margin-top:12px">${skeleton(4)}</div>`, "", "Comparison");
  const body = document.getElementById("cmp-body");
  try { body.innerHTML = kind === "opp" ? compareOpps() : await comparePlayers(kind); }
  catch (e) { body.innerHTML = errorBox(e.message); }
});

const grid = (cols, rowsHtml) => `<div class="cmp" style="--n:${cols.length}"><div class="cr h"><div></div>${cols.map(c => `<div>${c}</div>`).join("")}</div>${rowsHtml}</div>`;
const row = (label, cells, note = "") => `<div class="cr"><div>${label}${note ? `<span class="sub">${note}</span>` : ""}</div>${cells.map(c => `<div>${c}</div>`).join("")}</div>`;
/** Mark the best of comparable numeric cells (higher or lower is better) without hiding ties. */
function best(vals, higher = true) { if (higher == null) return vals.map(() => false); const nums = vals.map(v => (v == null || isNaN(v)) ? null : Number(v)); const ok = nums.filter(v => v != null); if (ok.length < 2) return nums.map(() => false); const target = higher ? Math.max(...ok) : Math.min(...ok); return nums.map(v => v != null && v === target && ok.filter(x => x === target).length === 1); }
const cell = (txt, isBest) => isBest ? `<span class="best">${txt}</span>` : txt;

function compareOpps() {
  const picks = D.items.map(it => (S.board?.picks || []).find(p => p.selection_key === it.key) || null);
  const cols = D.items.map((it, i) => picks[i] ? `${esc(it.label)}<span class="sub">${esc(it.sub || "")}</span>` : `${esc(it.label)}<span class="sub miss">no longer on the board</span>`);
  const g = (fn, higher = true, fmt = x => x) => { const vals = picks.map(p => p ? fn(p) : null); const b = best(vals, higher); return vals.map((v, i) => cell(v == null ? MISS : fmt(v), b[i])); };
  const rows = [
    row("Game", picks.map(p => p ? `${esc(p.event.away)} @ ${esc(p.event.home)}<span class="sub">${esc(SPORT_NAMES[p.event.sport])} · ${esc(when(p.event.commence))}</span>` : MISS)),
    row("Status", picks.map(p => p ? `<span class="elig ${esc(stateOf(p))}">${esc(ELIG_LABEL[stateOf(p)] || stateOf(p))}</span>` : MISS)),
    row("Best Usable Price", picks.map(p => p ? (p.best_venue ? `${p.best_venue.raw_price != null ? "$" + Number(p.best_venue.raw_price).toFixed(2) + " (" + amer(p.best_venue.decimal) + " after fees)" : amer(p.best_venue.decimal)}<span class="sub">${esc(p.best_venue.name || bookName(p.best_venue.venue))} · ${esc(p.best_venue.quote_status)}</span>` : MISS) : MISS)),
    row("No-Vig Probability", g(p => p.fair_prob, null, v => pct(v)), "the market's chance, not a score"),
    row("EV (%)", g(p => p.best_venue ? p.ev : null, true, v => evPct(v)), "after fees"),
    row(`Edge (${PP})`, g(p => p.best_venue ? p.edge : null, true, v => ptsH(v))),
    row("Suggested Stake", g(p => actionable(p) && p.stake > 0 ? p.stake : 0, true, v => money(v, 2) + (v > 0 ? " · " + units(v) : "")), `${kellyX()}, under your limits`),
    row("Movement Score", g(p => p.psr || null, true, v => Math.round(v) + " / 100")),
    row("Confluence", g(p => p.confluence, true, v => Math.round(v) + " / 100")),
    row("Signals On This Side", picks.map(p => p ? String((p.signals || []).filter(s => s.side === p.side && s.market === p.market).length) : MISS)),
    row("Conflicts", picks.map(p => p ? String((p.conflicts || []).length) : MISS)),
    row("Offer Verified", picks.map(p => p ? (p.current?.offer?.verified_age_min != null ? esc(ago(p.current.offer.verified_age_min)) : MISS) : MISS)),
    row("Model Estimate", g(p => p.model_prob, null, v => pct(v)), "experimental, never sizes a stake"),
    row("Open", picks.map(p => p ? `<button class="btn link" ${act("dock.open", p.selection_key)}>Open On Board</button>` : MISS)),
  ];
  return grid(cols, rows.join("")) + `<p class="muted small" style="margin-top:10px">Green: better where comparable. Different lines or markets are not.</p>`;
}
on("dock.open", async key => { const {closeDialogs} = await import("./core.js"); closeDialogs("modal"); const m = await import("./pages/opportunities.js"); if (S.route.page !== "opportunities") { const {go} = await import("./core.js"); go("opportunities"); setTimeout(() => m.openPick(key), 300); } else m.openPick(key); });

async function comparePlayers(kind) {
  const reps = await Promise.all(D.items.map(async it => {
    try {
      const team = await api(`/api/team/${it.sport}/${encodeURIComponent(it.team)}?event=${encodeURIComponent(it.eventId || "")}`);
      let player = null; try { player = await api(`/api/player/${it.sport}/${encodeURIComponent(it.team)}/${encodeURIComponent(it.name)}?event=${encodeURIComponent(it.eventId || "")}${it.stat ? "&stat=" + encodeURIComponent(it.stat) : ""}`); } catch (e) { player = null; }
      return {it, team, player, st: (team.starter && team.starter.name === it.name) ? team.starter : null};
    } catch (e) { return {it, error: e.message}; }
  }));
  const cols = reps.map(r => `${esc(r.it.label)}<span class="sub">${esc(r.it.team)}${r.error ? ` · <span class="miss">${esc(r.error)}</span>` : ""}</span>`);
  if (kind === "pitcher") return comparePitchers(reps, cols);
  // players: the pinned stat (or the player's first stat), aligned windows
  const statKey = reps.find(r => r.player)?.player?.stat;
  const win = (r, k) => r.player ? (r.player.windows || []).find(w => w.key === k) : null;
  const vals = (fn, higher = true, fmt = x => x) => { const v = reps.map(fn); const b = best(v, higher); return v.map((x, i) => cell(x == null ? MISS : fmt(x), b[i])); };
  const rows = [
    row("Stat", reps.map(r => r.player ? esc(r.player.stats.find(s => s.key === r.player.stat)?.label || r.player.stat) : MISS)),
    row("Handedness", reps.map(r => r.player?.hand ? esc(r.player.hand) : MISS)),
    row("Line", reps.map(r => r.player?.line != null ? `${r.player.line}<span class="sub">${esc(r.player.line_source || "")}</span>` : MISS)),
    ...["L5", "L10", "L20", "season"].map(k => row(`Average · ${k}`, vals(r => win(r, k)?.avg, true, v => Number(v).toFixed(1)), "same window for every column")),
    ...["L5", "L10", "season"].map(k => row(`Over Rate · ${k}`, reps.map(r => { const w = win(r, k); return w && w.pct != null ? `<span data-hit>${Math.round(100 * w.pct)}% (${w.hits}/${w.n - w.pushes})</span>` : MISS; }), "vs each player's own line; shown with its count")),
    row("Median · L10", vals(r => win(r, "L10")?.median, true, v => Number(v).toFixed(1))),
    row("Home / Away Over Rate", reps.map(r => r.player?.splits ? `${r.player.splits.home?.pct != null ? `<span data-hit>${Math.round(100 * r.player.splits.home.pct)}% (${r.player.splits.home.hits}/${r.player.splits.home.n - r.player.splits.home.pushes})</span>` : "N/A"} / ${r.player.splits.away?.pct != null ? `<span data-hit>${Math.round(100 * r.player.splits.away.pct)}% (${r.player.splits.away.hits}/${r.player.splits.away.n - r.player.splits.away.pushes})</span>` : "N/A"}` : MISS)),
    row("Games Logged", reps.map(r => r.player ? String(r.player.windows?.find(w => w.key === "season")?.n ?? r.player.bars?.length ?? 0) : MISS)),
  ];
  return grid(cols, rows.join("")) + `<p class="muted small" style="margin-top:10px">Rates are against each player's own line${statKey ? ` (${esc(statKey)})` : ""}.</p>`;
}
function comparePitchers(reps, cols) {
  const st = reps.map(r => r.st || null);
  const vals = (fn, higher = true, fmt = x => x) => { const v = st.map(s => s ? fn(s) : null); const b = best(v, higher); return v.map((x, i) => cell(x == null ? MISS : fmt(x), b[i])); };
  const kw = (s, k) => (s.k_windows || []).find(w => w.key === k);
  const bars = s => (s.bars || []);
  const perStart = (s, f) => { const b = bars(s).filter(x => x[f] != null); return b.length ? b.reduce((a, x) => a + Number(x[f]), 0) / b.length : null; };
  const scale = Math.max(1, ...st.map(s => s ? Math.max(...bars(s).map(b => b.k || 0), 0) : 0));
  const spark = s => { const b = bars(s).slice(-10); return b.length ? `<svg viewBox="0 0 120 34" width="120" height="34" aria-label="strikeouts per start, last ${b.length} starts, shared scale">${b.map((x, i) => `<rect x="${i * 12}" y="${(30 - 30 * (x.k || 0) / scale).toFixed(1)}" width="9" height="${(30 * (x.k || 0) / scale).toFixed(1)}" rx="1.5" fill="${x.hit === true ? C.good : (x.hit === false ? C.bad : C.t3)}"><title>${esc(x.date)} vs ${esc(x.opponent)}: ${x.k} K</title></rect>`).join("")}</svg><span class="sub">last ${b.length} starts · bars share one scale (max ${scale} K)</span>` : MISS; };
  const matchups = (s, r) => { const opp = r.it.opponent; if (!opp) return MISS; const games = bars(s).filter(b => b.opponent === opp); if (!games.length) return `<span class="sub">no logged start vs ${esc(opp)}</span>`;
    const tw = (r.team?.windows?.bars || []); return games.map(g => { const t = tw.find(x => x.date === g.date); return `<div>${esc(g.date)} ${g.home ? "vs" : "at"} ${esc(opp)}: ${g.ip} IP, ${g.er} ER, ${g.k} K${g.decision ? " · " + esc(g.decision) : ""}${t ? ` · final ${t.for}-${t.against}` : ` · <span class="miss">final score not in the logs</span>`}</div>`; }).join(""); };
  const rows = [
    row("Handedness", reps.map(r => r.player?.hand ? esc(r.player.hand) + "HP" : MISS), "from the player record"),
    row("ERA · Season", vals(s => s.era_season, false, v => Number(v).toFixed(2)), "starts this season below"),
    row("Starts This Season", st.map(s => s ? String(s.starts_this_season) : MISS)),
    row("ERA · Last 5", vals(s => s.era_l5, false, v => Number(v).toFixed(2))),
    row("FIP / K-BB proxy", reps.map(r => r.team?.stats?.sp_fip != null ? Number(r.team.stats.sp_fip).toFixed(2) + `<span class="sub">${r.team.stats.sp_fip_kind === 1 ? "FIP" : "K/BB proxy (HR, HBP missing)"}</span>` : MISS)),
    row("Strikeouts Per Start · L5", vals(s => kw(s, "L5")?.avg, true, v => Number(v).toFixed(1))),
    row("Strikeouts Per Start · L10", vals(s => kw(s, "L10")?.avg, true, v => Number(v).toFixed(1))),
    row("Strikeouts Per Start · Season", vals(s => kw(s, "season")?.avg, true, v => Number(v).toFixed(1))),
    row("Walks Per Start · L10", vals(s => { const b = bars(s).slice(-10).filter(x => x.walks != null); return b.length ? b.reduce((a, x) => a + x.walks, 0) / b.length : null; }, false, v => Number(v).toFixed(1))),
    row("Hits Allowed Per Start · L10", vals(s => { const b = bars(s).slice(-10).filter(x => x.hits != null); return b.length ? b.reduce((a, x) => a + x.hits, 0) / b.length : null; }, false, v => Number(v).toFixed(1))),
    row("Home ERA", vals(s => s.splits?.home?.era, false, v => Number(v).toFixed(2)), st.map(s => s?.splits?.home ? `${s.splits.home.starts} starts` : "").join(" · ")),
    row("Away ERA", vals(s => s.splits?.away?.era, false, v => Number(v).toFixed(2))),
    row("Avg. Pitches · L10", vals(s => s.avg_pitches, true, v => Math.round(v))),
    row("Rest Pattern", st.map(s => s ? `${s.typical_rest_days ? "every " + s.typical_rest_days + " d" : "N/A"}<span class="sub">now on ${s.rest_now} days</span>` : MISS)),
    row("Strikeouts, Last 10 Starts", st.map(s => s ? spark(s) : MISS), "shared scale"),
    row("Prior Starts Vs This Opponent", reps.map((r, i) => st[i] ? matchups(st[i], r) : MISS), "verified from game logs; final scores where the team log has them"),
    row("Pitch Mix", st.map(() => `<span class="miss">not available from the current data source (needs Statcast pitch-level data)</span>`)),
    row("Velocity", st.map(() => `<span class="miss">not available from the current data source (needs Statcast pitch-level data)</span>`)),
  ];
  return grid(cols, rows.join("")) + `<p class="muted small" style="margin-top:10px">Green: better where lower or higher is clearly better.</p>`;
}
