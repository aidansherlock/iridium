// ============================================================================
// core: state, API client, router, formatters, safe DOM, actions, dialogs, panels
// Text is always escaped; behaviour is bound with data-act / data-arg, never inline JS.
// ============================================================================
import {enter, leave, onDismiss} from "./sheets.js";
import {slot} from "./slots.js";
export const SPORTS = ["mlb", "nfl", "ncaaf", "soccer", "wnba", "nba", "nhl", "ncaamb", "tennis"];
export const SPORT_NAMES = {mlb: "MLB", nfl: "NFL", ncaaf: "NCAAF", soccer: "Soccer", wnba: "WNBA", nba: "NBA", nhl: "NHL", ncaamb: "NCAAMB", tennis: "Tennis"};
// A league's name from the app's own key ("nfl") or the odds feed's ("americanfootball_nfl" reads NFL, "soccer_epl" reads EPL).
export const sportName = k => { const s = String(k ?? ""), rest = s.split("_").slice(1); return SPORT_NAMES[s] || SPORT_NAMES[rest.join("_")] || (rest.length ? rest.join(" ").toUpperCase() : s); };
export const FAM = {pinnacle: "Pinnacle", market: "Market", model: "Model", trend: "Trends", matchup: "Matchup", situational: "Situation"};
export const SIG_TYPE = {psr: "Movement score", value_gap: "Value gap", better_number: "Better number", wide_market: "wide market", arbitrage: "arbitrage", stat_edge: "stat edge", totals_lean: "totals lean", regression_fade: "regression fade", h2h_edge: "head-to-head", pitcher_form: "pitcher form", pitcher_form_total: "pitcher form (total)", pitcher_cold: "pitcher cold", pitcher_cold_total: "pitcher cold (total)", pitcher_vs_opp: "pitcher vs opponent", model_edge: "model edge", congestion: "congestion", rest_edge: "rest edge"};
export const sigType = t => SIG_TYPE[t] || String(t || "").replace(/_/g, " ");
export const MARKET_LABEL = {h2h: "Moneyline", spreads: "Spread", totals: "Total", prop: "Player prop"};
const MARKET_LABEL_SPORT = {mlb: {spreads: "Run line"}, nhl: {spreads: "Puck line"}, tennis: {spreads: "Game spread", totals: "Total games"}, soccer: {spreads: "Goal line"}};
export const REASON_SHORT = {nonpositive_net_ev: "no value at this price", no_price_at_my_books: "not at your books", no_price: "no price", quote_expired: "price expired", quote_stale: "price stale",
  quote_clock_unknown: "no update time", quote_clock_error: "clock error", quote_unverified: "indicative price", reference_stale: "reference stale", reference_expired: "reference expired", reference_clock_unknown: "reference clock unknown",
  insufficient_depth: "too little depth", fee_unknown: "fee unknown", contract_mismatch: "contract differs", market_suspended: "suspended", below_minimum: "below minimum",
  event_started: "game started", insufficient_history: "too little history", unvalidated_model: "model experimental", missing_inputs: "inputs missing", synthetic_data: "demo data", exposure_limit: "exposure limit", line_changed: "line changed", settlement_unknown: "settlement unknown", exposure_unknown: "exposure unknown", settlement_suspect: "possibly settles differently", settlement_basis: "settles differently", source_failed: "feed failed; retained", venue_minimum: "venue minimum"};
export const REASON_TEXT = {
  exposure_unknown: "Your open bets or saved limits could not be read, so no stake is sized.",
  no_pinnacle_reference: "Pinnacle has no price on this line. The reference shown is a fallback, so no stake is sized.",
  settlement_suspect: "Three or more venues of one group all price this side far above the reference price. That usually means they settle the bet by a different rule, so no stake is shown until the rule is read.",
  settlement_basis: "This venue settles the bet on a different period of play than the reference price (regulation time only against overtime included), or its rule has not been read. They are different bets, so no stake is shown.",
  settlement_unknown: "The venue has not published how this contract settles a tie or a push, so the payoff cannot be mapped and no stake is shown.", source_failed: "The price feed failed on this refresh; the last valid observation is shown as stale and carries no stake.", venue_minimum: "The approved size is below this venue's minimum order.",
  nonpositive_net_ev: "The best usable price is at or below the no-vig price: no expected value, so no stake.", no_price_at_my_books: "None of your sportsbooks price this side right now.", no_price: "No price on this side right now.",
  quote_expired: "The offer is older than the freshness limit; re-scan to refresh it.", quote_stale: "The offer is older than the freshness limit for this feed and time to start; no stake until it is re-verified.",
  quote_clock_unknown: "The feed did not say when this price was last updated, so its freshness cannot be verified.", quote_clock_error: "The book's price time is later than our capture time or the current time, or our capture time is later than the time being evaluated. That is a data error, so the price is not treated as current.", quote_unverified: "The venue price is indicative (a displayed price, not an executable offer with size).",
  reference_stale: "The reference price is older than the freshness limit, so the estimate is not current.", reference_expired: "The reference price is far too old to estimate from.", reference_clock_unknown: "The reference feed gave no update time for its price.",
  insufficient_depth: "The order book cannot fill the intended quantity at an acceptable price.", fee_unknown: "The venue's fee for this market is unknown; Iridium never assumes it is zero.", contract_mismatch: "The venue contract settles differently from this selection.",
  market_suspended: "The market is suspended.", below_minimum: "The approved size is below the venue minimum or the minimum bet.", event_started: "The game has started.", insufficient_history: "Too little price history to score the move.",
  unvalidated_model: "The model is experimental and never sizes a stake.", missing_inputs: "Inputs are missing.", synthetic_data: "Demo data: research only, never a recommendation.", exposure_limit: "Paused: this stake would pass one of your exposure caps. Free up risk or raise the cap in Settings.", line_changed: "The line changed since the price was quoted."};
export const ELIG_LABEL = {eligible: "Eligible", watch_price: "Watch price", watch_data: "Watch data", stale: "Stale price", unverified: "Unverified", expired: "Expired", suspended: "Suspended", research_only: "Research only"};
// The same states in a sentence, for someone seeing the board for the first time (shown as the label's tooltip).
export const ELIG_WHY = {eligible: "Positive EV after fees at a fresh price, at a venue you use.", watch_price: "The evidence is there, but this price is not good enough yet.", watch_data: "The price may be fine, but a piece of data is missing or unconfirmed.", stale: "This price is too old to act on. Scan again.", unverified: "The price could not be confirmed on the last refresh.", expired: "The game has started or the price is past its limit.", suspended: "The venue has taken this market down for now.", research_only: "Demo data: for learning the desk. Nothing here is a live price."};
/** The state a decision is in NOW (the read-time overlay), falling back to the stored state. */
export const stateOf = p => (p.current && p.current.eligibility) || p.eligibility;
/** The ONE list a pick belongs to, on Home and on Opportunities alike: playable (eligible, or research-only on demo data),
 *  expired (the game started or the price is far past its limit), or watching (everything else: the evidence is there, the price or data is not). */
export const scopeOf = p => { const s = stateOf(p); return s === "eligible" || s === "research_only" ? "playable" : (s === "expired" ? "expired" : "watching"); };
/** True when a pick's price is a record, not an offer: the game has started or the pick has expired. It is then shown as "Last Observed". */
export const lastObserved = p => stateOf(p) === "expired" || (p.current?.minutes_to_start != null && p.current.minutes_to_start <= 0);
export const TIP = {
  fair: "No-vig probability: Pinnacle's price with the bookmaker's margin (the vig) removed. It is the market's estimate of the chance, not Iridium's.",
  ev: "EV (%): expected return per $1 risked at this exact price, after fees. +3% is $3 per $100 on average. At or below 0 there is no stake.",
  signal_clv: "Signal CLV (pp): how far the no-vig reference moved toward the signal's side between the signal and the close. It measures the reference's movement, not a price anyone took.",
  wager_clv: () => `Bet CLV (pp): the Pinnacle closing no-vig probability for the exact contract and signed line minus the probability implied by the price you took. Positive means you beat the close. Only closes captured within ${S.status?.quote_policy?.close_window_min ?? 180} minutes of the start qualify. It is separate from Signal CLV, which measures the reference's own move.`,
  gap: "Model minus no-vig, in probability points (pp), for the same contract and the same scan. Positive means the model rates this side higher than the market does. Both numbers are on one basis, P(win | decided): a push is a refund, so it is left out of both and shown beside the model's number.",
  edge: "Edge in probability points (pp): the no-vig probability minus the probability implied by the offered price. A difference between two chances, so it is not a percentage return.",
  psr: "Movement score (0-100): how notable the move at Pinnacle was. It describes an observation; it is not a win probability.",
  confluence: "Confluence (0-100): how many kinds of evidence point the same way. Kinds of evidence share data, so agreement is not proof.",
  clv: "CLV (closing line value): did the no-vig reference move further in this side's favour by game time? Only qualified closes (inside the close window) count.",
  kelly: () => `Suggested stake: ${kellyX()} of the full Kelly stake for this price and no-vig probability, capped at ${maxBetPct()} of bankroll, then fitted under your exposure limits. Zero at or below the no-vig price, and zero while the price or the reference is not current.`,
  units: "Units: your standard bet size. Results are kept in the units that applied when each bet was placed, so a later change of unit size never rewrites history.",
  steam: "A fast one-directional move at the reference book (a full big move inside 90 minutes).",
  divergence: "Reference divergence: Pinnacle moved toward this side while the soft-book average has not repriced. The cause is not observable from prices.",
  key: "Key number: margins games land on most often (3 and 7 in football, 1 in baseball). Crossing one changes the value of a spread a lot.",
  freshness: "Freshness (0-1): how recent the games behind a trend are. Under 0.30 means it is mostly last season: shown, never a signal on its own.",
  h2h: "Head-to-head: past games between these two teams. Each game's weight decays with age and a prior season is penalised, so a 6-1 record from last year cannot pose as this year's edge. Effective sample is the weighted count; freshness says how recent the games are.",
  ats: "Against the spread: did the team beat the closing point spread? A team can lose the game and still do that.",
  ou: "Over/under: did the game's combined score go over the closing total?",
  hitrate: "Hit rate: in the chosen window, how often the number landed over today's selected line. 7 of 10 is shown as 7/10 with its uncertainty range.",
  line: "The line is the number the bet is about (1.5 hits, 24.5 points). Prices only apply at the exact line they were quoted at.",
  median: "Median: the middle value of the games; a steadier guide than the average when one huge game skews things.",
  roi: "ROI: profit divided by the total amount staked. +5% ROI = $5 kept for every $100 bet.",
  drawdown: "Max drawdown: the largest fall of your running profit from a peak to the trough that followed. It shows how much pain the strategy has already cost.",
  exposure: "Actual exposure: the money at risk in pending journal bets plus the board's earlier stakes. Paper orders are kept apart. Before / after shows the figure with and without the stake on screen.",
  cumulative: "Cumulative rows overlap: 85+ contains every selection rated 85 or higher, so it includes the 86+ row. Read one row at a time and never add them.",
  bands: "Rating bands are disjoint: each selection is counted in one band only, so the rows can be added.",
  observations: "Decision observations: one per priced selection per scan, the board's record of what it saw and decided, eligible or not.",
  paper_clv: "Paper CLV (pp): the qualified close for each paper order's decision minus the probability implied by the order's price. Orders without a qualified close are counted, not scored. No 95% range below 30 closes.",
  paper_orders: "Paper orders: one simulated order per selection, opened at its first eligible scan at the price then available, settled on the final score. Nothing is placed.",
  price_drift: "Price drift: the price you recorded against the price the board suggested, as a fraction. Positive means you got a better price.",
  stake_ratio: "Stake ratio: the stake you recorded divided by the suggested stake. 1.00 means you followed the suggestion; 0 means a pass.",
  stress: "Stress scenarios: every pending bet on one team or one game is assumed to lose together, and the loss is shown against bankroll.",
  snapshot: "A snapshot freezes the selection, the price and its clocks, the reference, the assumptions and the data mode as of this scan. Bankroll, name and stake stay out unless ticked.",
  fip: "FIP (fielding independent pitching): (13 HR + 3 (BB + HBP) - 2 K) / IP + 3.15. When HR or HBP are missing from the source the K/BB proxy is shown instead and is not FIP.",
  line_source: "Line: the market line when player props are loaded (mkt), otherwise the player's median (med). Prices apply only at that exact line.",
  zones: "Batter zones: batting average by the zone of the at-bat's last pitch (hits / at-bats, counts shown). Pitcher zones: the share of all pitches in each zone. Catcher's view; colours are shrunk toward the league average in small samples.",
  divergence_col: "Divergence: how far Pinnacle's no-vig probability sits from the soft-book average, in probability points. Pinnacle moved; the soft books have not repriced.",
  watch: "A watch fires once, when the best usable price reaches the target or the eligibility state changes, then expires at kickoff. It notifies on your alert channels and never places a bet.",
  evidence_groups: "Evidence is grouped by its data: price movement and book prices share one price feed, and the L5, L10 and L20 windows overlap, so each group counts as one line of evidence, not several.",
  eligibility: "Eligible: +EV at a fresh price at a book you use. Watch: the evidence exists but the price or data does not. Research only: demo data.",
  quote: "Quote age on the bookmaker's own clock. Fresh (under 90 min), stale (older), expired (unusable).",
};

// ------------------------------------------------------------------ state
export const S = {status: null, board: null, pinnacle: null, events: null, arbs: null, books: null, ledger: null, journal: null, logos: null,
  errors: {}, ages: {}, lastOk: {}, league: "all", route: {page: "opportunities", params: {}}, beginner: true, scanErrors: [], focus: null};
// the selection in focus (set by Opportunities, Markets and Research; read by the top bar and the Record Bet dialog) survives a reload
try { S.focus = JSON.parse(sessionStorage.getItem("iridium.focus") || "null"); } catch (e) { S.focus = null; }
export function setFocus(f) { S.focus = f; try { if (f) sessionStorage.setItem("iridium.focus", JSON.stringify(f)); else sessionStorage.removeItem("iridium.focus"); } catch (e) {} document.dispatchEvent(new CustomEvent("iridium:focus")); }
/** True when a required source (status or board) failed on its last read while older data is still shown. */
export const degraded = () => !!(S.errors.status || S.errors.board) && !!(S.status || S.board);
export const degradedSince = () => { const t = Math.min(...["status", "board"].filter(k => S.errors[k]).map(k => S.lastOk[k] || 0)); return isFinite(t) && t > 0 ? new Date(t) : null; };
/** The command key as this machine shows it: the Command sign on Apple keyboards, Ctrl elsewhere. */
export const IS_MAC = /Mac|iPhone|iPad|iPod/.test((navigator.userAgentData && navigator.userAgentData.platform) || navigator.platform || "");
export const MOD = IS_MAC ? "⌘" : "Ctrl";
const listeners = new Set();
export const onChange = fn => listeners.add(fn);
export const emit = () => listeners.forEach(f => { try { f(); } catch (e) { console.error(e); } });

// ------------------------------------------------------------------ API + request versioning
const TOKEN = document.querySelector('meta[name="iridium-token"]')?.content || "";
export async function api(path, opts) {
  const read = !(opts && opts.method && opts.method !== "GET");
  if (!read) opts.headers = {...(opts.headers || {}), "X-Iridium-Token": TOKEN};   // every mutation carries the session token
  if (read) syncing(1);
  let r;
  try { r = await fetch(path, opts); } finally { if (read) syncing(-1); }
  if (!r.ok) {
    let m = r.statusText, d = null;
    try { d = await r.json(); m = d.detail || m; } catch (e) {}
    const err = new Error(m); err.status = r.status; err.data = d; throw err;
  }
  if (read) S.syncedAt = Date.now();        // the screen last matched the server's record now (the "Synced" note in the top bar)
  const ct = r.headers.get("content-type") || "";
  return ct.includes("json") ? r.json() : r.text();
}
let reads = 0;
function syncing(d) { reads = Math.max(0, reads + d); document.documentElement.classList.toggle("syncing", reads > 0); }
/** A key for one creating action. The server keeps its first answer to a key and repeats it, so a double click or a retry after a
 *  dropped connection never creates a second record. */
export const idemKey = () => (crypto.randomUUID ? crypto.randomUUID() : Date.now().toString(36) + "-" + Math.random().toString(36).slice(2));
export const post = (path, body, key) => api(path, {method: "POST", headers: {"Content-Type": "application/json", ...(key ? {"Idempotency-Key": key} : {})}, body: JSON.stringify(body || {})});
const creating = {};
/** POST that creates a record. `what` names the thing being created: a repeat while the first request is in flight, or after it
 *  failed, reuses the same key; the key is retired once the server has answered. */
export async function create(path, body, what = path) { const key = (creating[what] = creating[what] || idemKey()); const r = await post(path, body, key); delete creating[what]; return r; }
export const patch = (path, body) => api(path, {method: "PATCH", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body || {})});
export const del = path => api(path, {method: "DELETE", keepalive: true});   // keepalive: a delete confirmed as the page closes still arrives
const seq = {};
export class Stale extends Error {}
/** Run an async fetch keyed by `key`; if a newer call for the same key started meanwhile, the result is thrown away. */
export async function latest(key, fn) {
  const id = (seq[key] = (seq[key] || 0) + 1);
  const out = await fn();
  if (seq[key] !== id) throw new Stale("superseded");
  return out;
}
export const isStale = e => e instanceof Stale;

// ------------------------------------------------------------------ formatters (one place for every number)
export const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
export const attr = v => esc(JSON.stringify(v));
// Units, kept apart on purpose: pct / signed are percentages (rates, ROI, EV as a share of the money risked);
// pts is a DIFFERENCE between two probabilities, shown in probability points ("+0.29 pp"), never with a % sign.
// Precision never hides a meaningful value: a nonzero number that would round to zero at the usual precision gets the
// decimals it needs (up to two more), so +0.04% is never shown as +0.0% and $0.40 is never shown as $0.
const prec = (v, d, max = d + 2) => { let k = d; while (v !== 0 && Math.abs(v) < 0.5 * Math.pow(10, -k) && k < max) k++; return k; };
export const pct = (x, d = 1) => x == null ? "Unavailable" : (100 * x).toFixed(prec(100 * x, d)) + "%";
export const signed = (x, d = 1) => x == null ? "Unavailable" : ((x >= 0 ? "+" : "") + (100 * x).toFixed(prec(100 * x, d)) + "%");
export const pts = (x, d = 2) => x == null ? "Unavailable" : ((x >= 0 ? "+" : "") + (100 * x).toFixed(prec(100 * x, d, 3)) + " pp");
/** pts() for templates: the unit is wrapped so the interface's Title Case leaves it as "pp". */
export const ptsH = (x, d = 2) => pts(x, d).replace(/ pp$/, ' <span class="u">pp</span>');
export const PP = '<span class="u">pp</span>';
export const money = (x, d = 0) => { if (x == null) return "Unavailable"; const k = prec(x, d) > d ? 2 : d; return (x < 0 ? "-$" : "$") + Math.abs(x).toLocaleString(undefined, {minimumFractionDigits: k, maximumFractionDigits: k}); };
/** A Date as the reader's own calendar day, YYYY-MM-DD. Never toISOString(): that is the UTC day, a day off east or west of Greenwich. */
export const localDay = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
/** "just now", "5 min ago", "age unknown": one phrasing everywhere. */
export const ago = min => min == null ? "age unknown" : (min < 0 ? "clock error" : min < 1 ? "just now" : ageText(min) + " ago");
/** Sentence case for a value the server sends in lower case: the first letter only. (The name is older than the rule.) A venue's
 *  name is a name, so bookName capitalises each word itself. */
/** A label the server sends in Title Case, shown in sentence case: the first word keeps its capital, an all-caps word (US) stays. */
export const sentence = s => String(s || "").replace(/(?<=[\s-])[A-Z](?=[a-z])/g, c => c.toLowerCase());
export const titleCase = s => String(s || "").replace(/^[a-z]/, c => c.toUpperCase());
export const amerNum = dec => dec >= 2 ? Math.round((dec - 1) * 100) : Math.round(-100 / (dec - 1));
export const amer = dec => (!dec || dec <= 1) ? "Unavailable" : fmtAm(amerNum(dec));
export const fmtAm = a => a == null ? "Unavailable" : (a > 0 ? "+" + a : String(a));
/** The engine sends 0 for a net EV and an edge it did not work out (a stale quote, an unusable one). When the quote's cost and the
 *  no-vig price differ, an edge of exactly 0 is that placeholder: the figure is not there, and the reader is told so. */
export const priced = p => { const v = p.best_venue; return !!v && v.decimal > 1 && !(p.ev === 0 && p.edge === 0 && Math.abs(p.fair_prob - 1 / v.decimal) > 0.0005); };
export const evPct = x => x == null ? "Unavailable" : ((x >= 0 ? "+" : "") + (100 * x).toFixed(2) + "%");
export const stakeTxt = x => x == null ? "Unavailable" : money(x, x < 10 ? 2 : 0);
export const isDemo = () => (S.status?.last_mode || S.status?.mode) === "demo";
export const fmtLine = (m, p) => p == null || m === "h2h" ? "" : (m === "spreads" ? (p > 0 ? "+" + p : String(p)) : String(p));
export const fmtPt = (m, p) => { const l = fmtLine(m, p); return l ? " " + l : ""; };
export const mktLabel = (sport, m) => (MARKET_LABEL_SPORT[sport] || {})[m] || MARKET_LABEL[m] || m;
export const when = iso => { if (!iso) return "Unavailable"; const d = new Date(iso); return d.toLocaleString([], {weekday: "short", hour: "numeric", minute: "2-digit"}); };
export const clock = iso => { if (!iso) return "Unavailable"; return new Date(iso).toLocaleTimeString([], {hour: "numeric", minute: "2-digit"}); };
/** "Nov 11, 6:34 PM": a price or verification time always carries its date, so a two-day-old price never reads like one from today. */
export const stamp = iso => iso ? new Date(iso).toLocaleString([], {month: "short", day: "numeric", hour: "numeric", minute: "2-digit"}) : "Unavailable";
/** The full timestamp shown on inspection (title text): weekday, date, time to the second and the time zone. */
export const stampFull = iso => iso ? new Date(iso).toLocaleString([], {weekday: "short", year: "numeric", month: "short", day: "numeric", hour: "numeric", minute: "2-digit", second: "2-digit", timeZoneName: "short"}) : "not reported by the feed";
export const dshort = iso => { if (!iso) return ""; const d = new Date(iso.length <= 10 ? iso + "T12:00:00" : iso); return d.toLocaleDateString([], {month: "short", day: "numeric"}); };
export const dlong = iso => { if (!iso) return ""; const d = new Date(iso.length <= 10 ? iso + "T12:00:00" : iso); return d.toLocaleDateString([], {weekday: "short", month: "short", day: "numeric"}); };
/** Display only: a hyphen that opens a figure is drawn as the minus sign (U+2212), so signed figures are equally wide in a column of tabular figures.
 *  IBM Plex Sans is shipped unmodified, so the font cannot do this itself. Never use it on text that is copied, exported or parsed. */
export const minus = s => String(s).replace(/(^|[\s(>])-(?=[$.\d])/g, "$1−");
/** The short name of the time zone a stored time is shown in ("EST"), to print beside it. */
export const tzName = iso => { try { return new Intl.DateTimeFormat([], {timeZoneName: "short"}).formatToParts(iso ? new Date(iso) : new Date()).find(x => x.type === "timeZoneName").value; } catch (e) { return ""; } };
export const ageText = min => min == null ? "age unknown" : (min < 0 ? "clock error" : min < 1 ? "just now" : (min < 60 ? Math.round(min) + " min" : (min < 1440 ? (min / 60).toFixed(1) + " h" : Math.round(min / 1440) + " d")));
export const unitSize = () => Number(S.status?.user?.unit_size || 10);
export const units = stake => { if (!(stake > 0)) return ""; const u = (stake / unitSize()).toFixed(1).replace(/\.0$/, ""); return u + (u === "1" ? " Unit" : " Units"); };
/** A metric label. In beginner mode it carries a small focusable "?" that opens the plain-words definition (click, tap or
 *  keyboard); nothing appears on hover. Outside beginner mode it is the plain word. */
export const T = (key, text) => (S.beginner && TIP[key]) ? `<span class="term"><span>${esc(text).replace("(pp)", "(" + PP + ")")}</span><button type="button" class="def" ${act("term.explain", key)} aria-label="What does ${esc(text)} mean?">?</button></span>` : esc(text).replace("(pp)", "(" + PP + ")");
export const kellyX = () => { const k = S.status?.kelly_fraction; return k != null ? (Number(k) % 1 === 0 ? String(k) : String(Number(k.toFixed(2)))) + "× Kelly" : "fractional Kelly"; };
export const maxBetPct = () => { const m = S.status?.max_stake_pct; return m != null ? Math.round(100 * m) + "%" : "the max bet"; };
export const tipText = key => { const t = TIP[key]; return typeof t === "function" ? t() : (t || ""); };
export const TERM_NAMES = {cumulative: "Cumulative rows", bands: "Rating bands", observations: "Decision observations", paper_orders: "Paper orders", paper_clv: "Paper CLV (pp)", price_drift: "Price drift", stake_ratio: "Stake ratio", stress: "Stress scenarios", snapshot: "Share snapshot", fip: "FIP", line_source: "Line", zones: "Strike zones", divergence_col: "Divergence", watch: "Watch this contract", evidence_groups: "Evidence groups",
  gap: "Model − No-Vig (pp)", fair: "No-vig probability", ev: "EV (%)", psr: "Movement score", confluence: "Confluence", clv: "CLV", signal_clv: "Signal CLV (pp)", wager_clv: "Bet CLV (pp)", edge: "Edge (pp)", kelly: "Suggested stake", units: "Units", steam: "Fast move", divergence: "Reference divergence", key: "Key number", freshness: "Freshness", h2h: "Head-to-head", ats: "Against the spread", ou: "Over/under", hitrate: "Hit rate", line: "Line", median: "Median", roi: "ROI", drawdown: "Max drawdown", exposure: "Exposure", eligibility: "Eligibility", quote: "Quote age"};
export const BOOK_SHORT = {pinnacle: "PIN", draftkings: "DK", fanduel: "FD", betmgm: "MGM", williamhill_us: "CZR", kalshi: "KAL", polymarket: "POLY", betrivers: "BR", bovada: "BOV", betonlineag: "BOL", espnbet: "ESPN", fanatics: "FAN", novig: "NOV", prophetx: "PX", hardrockbet: "HR", fliff: "FLF", bet365: "365", lowvig: "LV", circa: "CIR", superbook: "SB", betus: "BUS", mybookieag: "MYB", ballybet: "BAL", betparx: "PARX", unibet_us: "UNI", pointsbetus: "PB", wynnbet: "WYNN", demo_soft_a: "BKA", demo_soft_b: "BKB", demo_soft_c: "BKC"};
export const bookShort = k => BOOK_SHORT[k] || (k || "").replace(/_/g, "").slice(0, 4).toUpperCase();
export const bookName = k => { const d = (S.books?.directory || []).find(b => b.key === k); return d ? d.name : (k || "").replace(/_/g, " ").replace(/\b[a-z]/g, c => c.toUpperCase()); };
export const myBooks = () => (S.status?.user?.my_books) || [];
export const scanBooks = () => (S.status?.last_user?.my_books) || [];
export const TEAM_CODES = {"New York Yankees": "NYY", "New York Mets": "NYM", "Boston Red Sox": "BOS", "St. Louis Cardinals": "STL", "San Diego Padres": "SD", "Atlanta Braves": "ATL", "Chicago Cubs": "CHC", "Chicago White Sox": "CWS", "Houston Astros": "HOU", "Seattle Mariners": "SEA", "Philadelphia Phillies": "PHI", "Milwaukee Brewers": "MIL", "Pittsburgh Pirates": "PIT", "Los Angeles Dodgers": "LAD", "San Francisco Giants": "SF", "Tampa Bay Rays": "TB", "Kansas City Royals": "KC", "Kansas City Chiefs": "KC", "Buffalo Bills": "BUF", "Philadelphia Eagles": "PHI", "Dallas Cowboys": "DAL", "San Francisco 49ers": "SF", "Detroit Lions": "DET", "Baltimore Ravens": "BAL", "Cincinnati Bengals": "CIN", "Green Bay Packers": "GB", "Miami Dolphins": "MIA", "New England Patriots": "NE", "Las Vegas Raiders": "LV", "Boston Celtics": "BOS", "Denver Nuggets": "DEN", "Oklahoma City Thunder": "OKC", "New York Knicks": "NYK", "Los Angeles Lakers": "LAL", "Los Angeles Clippers": "LAC", "Golden State Warriors": "GSW", "Milwaukee Bucks": "MIL", "Dallas Mavericks": "DAL", "Minnesota Timberwolves": "MIN", "Florida Panthers": "FLA", "Edmonton Oilers": "EDM", "New York Rangers": "NYR", "Colorado Avalanche": "COL", "Boston Bruins": "BOS", "Toronto Maple Leafs": "TOR", "Dallas Stars": "DAL", "Carolina Hurricanes": "CAR", "Las Vegas Aces": "LV", "New York Liberty": "NY", "Minnesota Lynx": "MIN", "Connecticut Sun": "CON", "Seattle Storm": "SEA", "Phoenix Mercury": "PHX", "Manchester City": "MCI", "Manchester United": "MUN", "Tottenham Hotspur": "TOT", "Newcastle United": "NEW", "Aston Villa": "AVL", "Arsenal": "ARS", "Liverpool": "LIV", "Chelsea": "CHE", "Georgia Bulldogs": "UGA", "Alabama Crimson Tide": "ALA", "Ohio State Buckeyes": "OSU", "Michigan Wolverines": "MICH", "Texas Longhorns": "TEX", "Oregon Ducks": "ORE", "Penn State Nittany Lions": "PSU", "Notre Dame Fighting Irish": "ND", "Duke Blue Devils": "DUKE", "Kansas Jayhawks": "KU", "UConn Huskies": "CONN", "Houston Cougars": "HOU", "Purdue Boilermakers": "PUR", "Arizona Wildcats": "ARIZ"};
export const isPlayerName = n => !!(S.events && S.events.some(e => e.event.sport === "tennis" && (e.event.home === n || e.event.away === n)));
export const abbr = n => { if (!n) return ""; if (TEAM_CODES[n]) return TEAM_CODES[n]; const p = String(n).replace(/[^A-Za-z0-9 ]/g, "").split(" ").filter(Boolean); if (p.length === 1) return p[0].slice(0, 3).toUpperCase(); if (p.length === 2) return (isPlayerName(n) ? p[1] : p[0]).slice(0, 3).toUpperCase(); return p.map(x => x[0]).join("").slice(0, 3).toUpperCase(); };
export const shortTeam = n => { const parts = String(n || "").split(" "); return parts.length > 2 ? parts[parts.length - 1] : n; };
export const evOf = id => (S.events || []).find(e => e.event.id === id);
export const inLeague = sport => S.league === "all" || sport === S.league;
export const sigOf = (id, market, side) => (S.pinnacle || []).find(x => x.event_id === id && x.market === market && x.side === side);

// ------------------------------------------------------------------ crests (neutral monogram only; no team, league or sportsbook images)
export function crest(sport, team, size = "") {
  const key = `${sport}|${team}`;
  const mono = (S.logos?.teams?.[key]?.monogram) || abbr(team);
  return `<span class="crest mono ${size}" aria-hidden="true">${esc(mono)}</span>`;
}
export const teamBlock = (sport, team, record, size = "", cls = "") => `<div class="team ${cls}">${crest(sport, team, size)}<div class="grow"><div class="nm" title="${esc(team)}">${esc(team)}</div>${record ? `<div class="trec">${esc(record)}</div>` : ""}</div></div>`;

// ------------------------------------------------------------------ actions (event delegation; no inline handlers)
const ACT = {};
export const on = (name, fn) => { ACT[name] = fn; };
export const act = (name, arg, extra = "") => `data-act="${esc(name)}" data-arg="${attr(arg ?? null)}"${extra}`;
// A click on a tab, a filter or a table row changes what the page shows: app.js hands in the cross-fade (motion.js) for those.
const SHIFTS = '[role="tab"],.seg button,.subtabs button,.tabs button,.tab,tr.clickable,button.chip,.chipbtn,.bs,.day,.rowbtn,.copybtn,tr[data-act],[data-act="since.dismiss"],[data-act="dock.remove"],[data-act="st.all"],[data-act="nu.keyShow"],[data-act="st.alertTest"]';
let shift = run => run();
export const setShift = f => { shift = f; };
/** Run a change that a page makes outside the click dispatcher (a form's own listener) with the same cross-fade. */
export const shiftRun = run => shift(run);
function fire(el, ev) {
  const name = el.dataset.act; const fn = ACT[name];
  if (!fn) return;
  let arg = null;
  try { arg = JSON.parse(el.dataset.arg || "null"); } catch (e) {}
  ev.preventDefault();
  const run = () => Promise.resolve(fn(arg, el, ev)).catch(err => { if (!isStale(err)) { console.error(err); toast(err.message || String(err), true); } });
  if (ev.type === "click" && ev.detail > 0 && (el.matches(SHIFTS) || el.closest("tr.clickable")) && !el.closest("dialog,[role=dialog]")) shift(run); else run();   // the keyboard and dialogs stay instant
}
document.addEventListener("click", ev => {
  const el = ev.target.closest("[data-act]");
  if (!el || el.disabled) return;
  if (ev.target.closest("a[href]") && !el.matches("a[href]")) return;   // let real links inside act rows work
  if (el.matches('a[href]:not([href="#"])') && (ev.metaKey || ev.ctrlKey || ev.shiftKey || ev.altKey || ev.button !== 0)) return;   // modified clicks keep native behaviour
  if (ev.target !== el && ev.target.closest("input, select, textarea, label, details, summary")) return;   // native controls inside a row keep their behaviour
  fire(el, ev);
});
document.addEventListener("keydown", ev => {
  if (ev.key !== "Enter" && ev.key !== " ") return;
  const el = ev.target.closest("[data-act]");
  if (!el || el.matches("button, a, input, select, textarea")) return;   // native controls handle themselves
  fire(el, ev);
});
for (const [evName, attr] of [["change", "change"], ["input", "input"]]) {
  document.addEventListener(evName, ev => {
    const el = ev.target.closest(`[data-${attr}]`);
    if (!el) return;
    const fn = ACT[el.dataset[attr]]; if (!fn) return;
    let arg = null; try { arg = JSON.parse(el.dataset.arg || "null"); } catch (e) {}
    const run = () => Promise.resolve(fn(arg, el, ev)).catch(err => { if (!isStale(err)) toast(err.message || String(err), true); });
    if (evName === "change" && el.matches("select")) shift(run); else run();      // a choice from a list changes the page like a tab does
  });
}
document.addEventListener("submit", ev => {
  const f = ev.target.closest("form[data-submit]");
  if (!f) return;
  const fn = ACT[f.dataset.submit]; if (!fn) return;
  ev.preventDefault();
  const d = Object.fromEntries(new FormData(f).entries());
  Promise.resolve(fn(d, f, ev)).catch(err => { if (!isStale(err)) toast(err.message || String(err), true); });
});

// ------------------------------------------------------------------ toast, dialogs (focus trap, inert background, Escape, return focus)
/** A short message at the foot of the window. `action` adds one button to it ({label, run, gone}): `run` on a press, `gone` when
 *  the message leaves without one (its time is up, another message replaces it, the page closes). */
export function toast(msg, bad = false, action = null) {
  const t = document.getElementById("toast");
  const prev = t._gone; t._gone = null; t._run = null; clearTimeout(t._h);
  if (prev) prev();                                                     // a message that is replaced has left
  t.textContent = msg; t.className = bad === "warn" ? "warn" : bad ? "bad" : "";     // three kinds: done (plain), warning ("warn"), error (true)
  const hide = () => { t.style.display = "none"; const g = t._gone; t._gone = null; t._run = null; if (g) g(); };
  if (action) {
    const b = document.createElement("button"); b.type = "button"; b.className = "tact"; b.textContent = action.label;
    if (action.keys) { const k = document.createElement("kbd"); k.textContent = action.keys; b.appendChild(k); }
    t._gone = action.gone || null;
    t._run = () => { t._gone = null; t._run = null; clearTimeout(t._h); t.style.display = "none"; action.run(); };
    b.addEventListener("click", t._run); t.appendChild(b);
  }
  t.style.display = "flex"; t._h = setTimeout(hide, action ? 5200 : 4600);
}
addEventListener("pagehide", () => { const t = document.getElementById("toast"); const g = t && t._gone; if (g) { t._gone = null; g(); } });
/** A reversible action, with no "are you sure?" in front of it: `apply` changes the screen at once and the message offers Undo for
 *  five seconds (its button, or Ctrl/Cmd+Z). Undo runs `revert`. Otherwise `commit` sends the request when the message leaves; if the
 *  server refuses, `revert` runs and the reason is shown. */
export function undoable(msg, {apply, commit, revert}) {
  apply();
  let settled = false;
  const finish = async () => { if (settled) return; settled = true; try { await commit(); } catch (e) { revert(); toast(`Not done: ${e.message}`, true); announce("That change was not made."); } };
  const undo = () => { if (settled) return; settled = true; revert(); toast("Restored."); announce("Restored."); };
  toast(msg, false, {label: "Undo", keys: `${MOD} Z`, run: undo, gone: finish});
  announce(`${msg} Undo is available for five seconds: ${IS_MAC ? "Command" : "Control"} Z.`);
}
document.addEventListener("keydown", e => {
  if (!(e.ctrlKey || e.metaKey) || e.shiftKey || e.altKey || e.key.toLowerCase() !== "z") return;
  if (e.target instanceof Element && e.target.closest("input, textarea, select, [contenteditable]")) return;   // a field keeps its own undo
  const t = document.getElementById("toast"); if (t && t._run) { e.preventDefault(); t._run(); }
});
/** Do it on screen first, then on the server. If the server refuses, `revert` puts the screen back and the reason is shown, so
 *  nothing is left half done. Resolves true when the server accepted. */
export async function optimistic(apply, commit, revert, what = "That change") {
  apply();
  try { await commit(); return true; }
  catch (e) { revert(); toast(`${what} was not saved: ${e.message}`, true); announce(`${what} was not saved.`); return false; }
}
/** One short message for screen readers (a dedicated live region, so a whole changing page is never announced). */
export function announce(msg) { const a = document.getElementById("announce"); if (!a) return; a.textContent = ""; setTimeout(() => { a.textContent = msg; }, 30); }
// tabs: arrow keys move between tabs in a tablist and activate them (the buttons already carry data-act). Roving tabindex: only the
// selected tab is in the Tab order, and a page that rerenders its tablist puts focus back on the selected tab (see roveTabs/restoreTabFocus).
document.addEventListener("keydown", ev => {
  if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(ev.key)) return;
  const tab = ev.target.closest('[role="tab"]'); if (!tab) return;
  const tabs = [...tab.closest('[role="tablist"]').querySelectorAll('[role="tab"]')];
  let i = tabs.indexOf(tab);
  i = ev.key === "ArrowLeft" ? (i - 1 + tabs.length) % tabs.length : (ev.key === "ArrowRight" ? (i + 1) % tabs.length : (ev.key === "Home" ? 0 : tabs.length - 1));
  ev.preventDefault(); tabs[i].focus(); tabs[i].click();
});
let pendingTabFocus = null;
document.addEventListener("click", ev => { const tab = ev.target.closest('[role="tab"]'); if (tab && tab.closest('[role="tablist"]')) pendingTabFocus = tab.closest('[role="tablist"]').getAttribute("aria-label") || tab.closest('[role="tablist"]').id || "tabs"; }, true);
/** Apply roving tabindex to every tablist inside `root`, and if a tab was just activated by keyboard or click, focus the selected tab of its rerendered list. */
export function roveTabs(root) {
  root.querySelectorAll('[role="tablist"]').forEach(list => {
    const tabs = [...list.querySelectorAll('[role="tab"]')];
    const sel = tabs.find(t => t.getAttribute("aria-selected") === "true") || tabs[0];
    tabs.forEach(t => t.setAttribute("tabindex", t === sel ? "0" : "-1"));
    const key = list.getAttribute("aria-label") || list.id || "tabs";
    if (sel && pendingTabFocus === key && document.activeElement && (document.activeElement === document.body || !document.activeElement.isConnected)) sel.focus({preventScroll: true});
  });
  pendingTabFocus = null;
}
let lastFocus = null;
const FOCUSABLE = 'a[href],button:not([disabled]),input:not([disabled]),select:not([disabled]),textarea:not([disabled]),[tabindex]:not([tabindex="-1"])';
export function trap(root) {
  root.addEventListener("keydown", e => {
    if (e.key !== "Tab") return;
    const items = [...root.querySelectorAll(FOCUSABLE)].filter(x => x.offsetParent !== null);
    if (!items.length) return;
    const first = items[0], last = items[items.length - 1];
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  });
}
// ---- Back closes what is open before it leaves the page. Every dialog, sheet and the command menu adds one history entry (same
// address); Back removes it and closes the top one. Closing any other way takes the entry back out, and a link followed from
// inside a dialog replaces the entry, so history never keeps a step that does nothing.
const dialogDepth = () => (history.state && history.state.iridiumDialog) || 0;
let selfBack = 0, byBack = false;                      // byBack: this close IS the Back step, so there is no entry left to take out
const closers = [];                                    // other layers (the command menu) say how to close themselves: fn() -> true if it closed something
export const onBack = fn => closers.push(fn);
export function pushDialog() { try { history.pushState({iridiumDialog: dialogDepth() + 1}, ""); } catch (e) {} }
export function popDialog(n = 1) { if (n > 0) setTimeout(() => { const k = Math.min(n, dialogDepth()); if (k > 0) { selfBack++; history.go(-k); } }, 0); }   // deferred: a navigation in the same tick replaces the entry instead (nav)
addEventListener("popstate", () => {
  if (selfBack) { selfBack--; return; }
  if (closers.some(f => f())) return;
  byBack = true;
  try { if (document.querySelector("#modal-root [role=dialog]")) closeDialogs("modal"); else if (document.querySelector("#drawer-root [role=dialog]")) closeDialogs("drawer"); } finally { byBack = false; }
});
/** Go to an in-app address. With a dialog's history entry on top, the entry is replaced, not stacked on. */
export function nav(hash) { if (dialogDepth()) { history.replaceState(null, "", hash); route(); } else location.hash = hash; }
document.addEventListener("click", e => {             // a real link inside a dialog or the command menu
  if (!dialogDepth() || e.defaultPrevented || e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || !(e.target instanceof Element)) return;
  const a = e.target.closest('a[href^="#/"]'); if (!a || a.target) return;
  e.preventDefault(); nav(a.getAttribute("href"));
});
// A blocking dialog takes the page away (inert, focus held inside it, a scrim behind it): a form, a confirmation, a phone sheet.
// A side panel does not: on a desktop the drawer is a panel beside the page, and the page stays usable next to it. It still has
// its own step in the history (Back closes it), Escape closes it, and going to another page closes it.
function openDialog(rootId, html, cls, label, blocking = true) {
  lastFocus = document.activeElement;
  const root = document.getElementById(rootId);
  const arriving = !root.querySelector("[role=dialog]");            // replacing an open dialog's content is not a new arrival
  if (arriving) pushDialog();
  root.innerHTML = html;
  if (arriving) enter(root);
  const dlg = root.querySelector('[role="dialog"]');
  if (dlg) { dlg.setAttribute("aria-label", label || "Dialog"); if (blocking) trap(dlg); const f = dlg.querySelector("[autofocus]") || dlg.querySelector(FOCUSABLE); if (f) f.focus(); }
  if (!blocking) return dlg;
  document.getElementById("app").setAttribute("inert", "");
  for (const id of ["bottom-nav", "dock"]) { const x = document.getElementById(id); if (x) x.setAttribute("inert", ""); }     // every background control, including the mobile nav and the dock, is inert
  return dlg;
}
export function modal(html, cls = "", label = "Dialog") {
  const dlg = openDialog("modal-root", `<div class="modal-bg"><div class="modal ${esc(cls)}" role="dialog" aria-modal="true">${html}</div></div>`, cls, label);
  const bg = document.querySelector("#modal-root .modal-bg");
  if (bg) bg.addEventListener("click", e => { if (e.target === bg) closeDialogs("modal"); });
  return dlg;
}
export function drawer(html, cls = "", label = "Details") {
  const side = !window.matchMedia("(max-width: 1023px)").matches;      // desktop: a panel beside the page. A phone: a blocking sheet over it.
  return openDialog("drawer-root", `<div class="drawer ${side ? "side " : ""}${esc(cls)}" role="dialog" aria-modal="${side ? "false" : "true"}">${html}</div>`, cls, label, !side);
}
export function closeDialogs(which = "all") {
  let n = 0;
  for (const k of ["modal", "drawer"]) if (which === "all" || which === k) { const r = document.getElementById(k + "-root"); const d = r.querySelector("[role=dialog]"); if (d) { n++; leave(r.firstElementChild, d._v || 0); } r.innerHTML = ""; }   // gone from the app at once; what is seen leaving is handed to sheets.js
  if (!byBack) popDialog(n);
  if (!document.querySelector('#modal-root [role=dialog], #drawer-root [role=dialog][aria-modal="true"]')) {   // nothing blocking is left (a side panel does not count)
    if (!document.getElementById("intro")) document.getElementById("app").removeAttribute("inert");   // while the intro video is up the app stays inert
    for (const id of ["bottom-nav", "dock"]) { const x = document.getElementById(id); if (x) x.removeAttribute("inert"); }
  }
  if (!document.querySelector("#modal-root [role=dialog], #drawer-root [role=dialog]")) { if (lastFocus && lastFocus.focus) { try { lastFocus.focus(); } catch (e) {} } }
}
onDismiss(which => closeDialogs(which));                // a sheet dragged away on a phone
on("modal.close", () => closeDialogs("modal"));
on("drawer.close", () => closeDialogs("drawer"));
on("term.explain", key => { modal(`<div class="flex between"><h2 style="margin:0">${esc(TERM_NAMES[key] || key)}</h2>${closeBtn()}</div><div class="defbox" style="margin-top:10px;max-width:none">${esc(tipText(key))}</div>`, "narrow", "Definition"); });
document.addEventListener("keydown", e => { if (e.key === "Escape") { if (document.querySelector("#modal-root [role=dialog]")) closeDialogs("modal"); else closeDialogs("drawer"); } });
export const closeBtn = (which = "modal") => `<button class="btn ghost sm" ${act(which + ".close")} aria-label="Close">Close ✕</button>`;

// ------------------------------------------------------------------ panels: skeleton / error / empty states per panel
export const skeleton = (n = 3) => Array.from({length: n}, () => `<div class="skeleton" style="margin-bottom:10px"></div>`).join("");
/** Placeholders shaped like what is loading, built from the page's own layout classes so nothing moves when the data lands:
 *  bar(width %, height px) is one line of text; tiles, rows and card are the three surfaces every data page is made of. */
const bar = (w, h = 12) => `<i class="skl" style="width:${w}%;height:${h}px"></i>`;
const times = (n, f) => Array.from({length: n}, (_, i) => f(i)).join("");
export const skel = {
  bar,
  tiles: (n = 6, cls = "six") => `<div class="tiles ${cls}">${times(n, () => `<div class="tile sk">${bar(46, 22)}${bar(62, 10)}${bar(78, 10)}</div>`)}</div>`,
  rows: (n = 6, head = true) => `<div class="card flush sk">${head ? `<div class="skrow head">${bar(12, 9)}${bar(20, 9)}${bar(14, 9)}${bar(10, 9)}${bar(10, 9)}</div>` : ""}${times(n, i => `<div class="skrow">${bar(14 + (i * 7) % 9)}${bar(26 - (i * 5) % 8)}${bar(16)}${bar(9)}${bar(11)}</div>`)}</div>`,
  card: (lines = 4, min = 0) => `<div class="card sk"${min ? ` style="min-height:${min}px"` : ""}>${bar(28, 15)}${times(lines, i => bar(88 - (i * 13) % 34))}</div>`,
  /** Wrap a page's placeholders: one label for screen readers, nothing announced per bar. */
  page: html => `<div class="skpage" role="status" aria-busy="true"><span class="sr-only">Loading</span><div aria-hidden="true">${html}</div></div>`,
};
export const errorBox = (msg, retry) => `<div class="errbox" role="alert"><span>${esc(msg)}</span>${retry ? `<button class="btn ghost sm" ${act(retry)}>Retry</button>` : ""}${slot("error.foot", msg, "load")}</div>`;
/** Color tokens for inline SVG and canvas drawing: the same values as the CSS custom properties in app.css (docs/BRAND.md).
 *  cyan = selection / primary series, violet = secondary analytical series, blue = tertiary, green/amber/red = economic meaning only. */
export const C = {canvas: "#0A0D13", panel: "#11161F", elevated: "#182030", selected: "#212B3D", line: "#395574", line2: "#4A6A8C", t1: "#F5F9FF", t2: "#BBCADD", t3: "#8FA7C4", context: "#A8C7E8",
  cyan: "#38DDF8", blue: "#5C9DFF", violet: "#B29AFF", volt: "#C6F432", good: "#3CE1AF", warn: "#FFD166", bad: "#FF7E97", onBright: "#07111F", white: "#FFFFFF"};

export const LOGO_MARK = `<svg class="mark" viewBox="0 0 256 256" aria-hidden="true"><defs><linearGradient id="eg" gradientUnits="userSpaceOnUse" x1="62" y1="0" x2="156" y2="0"><stop offset="0" stop-color="#38DDF8"/><stop offset=".5" stop-color="#5C9DFF"/><stop offset="1" stop-color="#B29AFF"/></linearGradient></defs><line x1="91.2" y1="210.6" x2="127.4" y2="58.7" stroke="url(#eg)" stroke-width="58.4" stroke-linecap="round"/><circle cx="181.5" cy="69.5" r="24.5" fill="#fff"/></svg>`;
export const emptyState = (msg, actionHtml = "") => `<div class="card empty">${LOGO_MARK}<div>${msg}</div>${actionHtml ? `<div style="margin-top:12px">${actionHtml}</div>` : ""}</div>`;
// before the first read has answered there is no telling whether a scan exists: the list's shape is shown, not "No Scan Yet"
export const noScan = () => S.loaded ? emptyState(`<b>No scan yet</b><div class="muted small" style="margin-top:6px">A scan reads today's games and prices. Until you add an API key it runs on demo data and costs nothing.</div>`, `<button class="btn sm" ${act("scan.run")}>Scan now</button>`) : skel.page(skel.rows(8));
export const leagueEmpty = () => emptyState(`No ${esc(SPORT_NAMES[S.league] || "")} games in the last scan`, `<a class="btn ghost sm" href="${hrefTo("settings")}">Leagues to scan</a>`);
export const demoBanner = () => degradedBanner();   // demo status is the DEMO pill in the top bar and the Research only labels on the data
/** Shown whenever retained data is older than the last failed refresh: the data stays, its state is not hidden. */
export const degradedBanner = () => { if (!degraded()) return ""; const t = degradedSince(); const which = ["status", "board"].filter(k => S.errors[k]).map(k => k + ": " + S.errors[k]).join(" · "); return `<div class="errbox" role="alert"><span><b>Status refresh failed</b>${t ? ` since ${esc(t.toLocaleTimeString([], {hour: "numeric", minute: "2-digit"}))}` : ""}: figures are the last received; no stake is actionable until it succeeds. <span class="small">${esc(which)}</span></span><button class="btn ghost sm" ${act("reload")}>Retry</button></div>`; };

// ------------------------------------------------------------------ router (hash based deep links, league preserved)
const routeListeners = [];
export const onRoute = fn => routeListeners.push(fn);
export function parseHash() {
  const raw = location.hash.replace(/^#\/?/, "");
  const [path, qs] = raw.split("?");
  const parts = path.split("/").filter(Boolean);
  const params = Object.fromEntries(new URLSearchParams(qs || ""));
  // the desk opens on the contracts; the older names of the tracker's pages still land where they used to
  const page = {tracker: "journal", reports: "performance", clv: "record"}[parts[0]] || parts[0] || "opportunities";
  return {page, parts: parts.slice(1), params};
}
export function go(page, parts = [], params = {}, replace = false) {
  const q = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => { if (v != null && v !== "") q.set(k, v); });
  if (!("league" in params) && S.league !== "all") q.set("league", S.league);
  const h = "#/" + [page, ...parts.map(encodeURIComponent)].join("/") + (q.toString() ? "?" + q.toString() : "");
  if (replace) { history.replaceState(null, "", h); route(); } else nav(h);
}
export function route() {
  const r = parseHash();
  if (r.params.league && (r.params.league === "all" || SPORTS.includes(r.params.league))) S.league = r.params.league;
  S.route = r;
  routeListeners.forEach(f => { try { f(r); } catch (e) { console.error(e); } });
}
window.addEventListener("hashchange", route);
export const hrefTo = (page, parts = [], params = {}) => { const q = new URLSearchParams(); Object.entries(params).forEach(([k, v]) => { if (v != null && v !== "") q.set(k, v); }); if (!("league" in params) && S.league !== "all") q.set("league", S.league); return "#/" + [page, ...parts.map(encodeURIComponent)].join("/") + (q.toString() ? "?" + q.toString() : ""); };

// ------------------------------------------------------------------ data loading (independent panels; a failure never clears other data)
export async function loadStatus() {
  try { S.status = await api("/api/status"); S.beginner = !!S.status.user?.beginner_mode; delete S.errors.status; S.lastOk.status = Date.now(); }
  catch (e) { S.errors.status = e.message; }       // the last good status stays on screen, marked degraded
}
export async function loadScan() {
  const parts = [["board", boardUrl()], ["pinnacle", "/api/pinnacle"], ["events", "/api/events"], ["arbs", "/api/arbs"]];
  const none = !!S.status && !S.status.last_scan && !S.errors.status;      // a desk that has never scanned has no board to read: asking would only log four 404s in a new user's console
  await Promise.all(parts.map(async ([k, url]) => {
    if (none) { S[k] = null; delete S.errors[k]; return; }
    try { S[k] = await api(url); S.ages[k] = Date.now(); S.lastOk[k] = Date.now(); delete S.errors[k]; }
    catch (e) { if (e.status === 404) { S[k] = null; delete S.errors[k]; } else S.errors[k] = e.message; }   // keep the retained data; the failure is shown beside it
  }));
  try { S.books = await api("/api/books"); } catch (e) { S.errors.books = e.message; }
  try { S.logos = await api("/api/logos"); } catch (e) { S.logos = S.logos || null; }
  S.loaded = true;
}
export async function loadLedger(env) {
  try { S.ledger = await api("/api/ledger" + (env ? `?environment=${env}` : "")); delete S.errors.ledger; } catch (e) { S.errors.ledger = e.message; }
}
export async function loadAll() { await loadStatus(); await loadScan(); emit(); }
export const settingsChanged = () => { if (S.board?.scope && S.board.scope !== "all") return false;   // a scoped board is re-read with today's venues, bankroll and limits: nothing waits for a scan
  const a = JSON.stringify((S.status?.user?.my_books || []).slice().sort()), b = JSON.stringify(scanBooks().slice().sort()); return S.board && S.status?.last_user && (a !== b || Math.abs((S.status.user.bankroll || 0) - (S.status.last_user.bankroll || 0)) > 0.5); };
export const rescanBanner = () => settingsChanged() ? `<div class="warnbox">Settings changed since the last scan; stakes still use the old ones. <button class="btn link" style="padding:0" ${act("scan.run")}>Scan now</button></div>` : "";

// ------------------------------------------------------------------ workspace preferences (remembered in this browser)
const PREFS_KEY = "iridium.prefs";
let _prefs = null;
export function prefs() { if (!_prefs) { try { _prefs = JSON.parse(localStorage.getItem(PREFS_KEY) || "{}"); } catch (e) { _prefs = {}; } } return _prefs; }
export function setPref(key, value) { const p = prefs(); p[key] = value; try { localStorage.setItem(PREFS_KEY, JSON.stringify(p)); } catch (e) {} }
/** The board, read for the venue scope the reader last chose (none chosen: the server picks, their own venues or the US set). Reading a scope spends no API credit. */
export const boardUrl = () => { const s = prefs().boardScope; return "/api/board" + (s ? "?scope=" + encodeURIComponent(s) : ""); };
/** Appearance: glow Standard / Subtle / Off, motion Full / System (follow the system) / Reduced, density comfortable / compact.
 *  Applied as data attributes the stylesheet reads; data-motion is the EFFECTIVE value, so System becomes "reduced" when the system asks for it.
 *  Motion is Full until someone chooses otherwise: the intro video and the page motion are part of the product, and a machine with
 *  animation effects switched off system-wide would otherwise never show them. System and Reduced are one click away in Settings. */
const systemReduced = () => !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
export const motionPref = () => (["auto", "full", "reduced"].includes(prefs().motion) ? prefs().motion : "full");
export const reducedMotion = () => { const m = motionPref(); return m === "reduced" || (m === "auto" && systemReduced()); };
export function applyAppearance() {
  const p = prefs(); const h = document.documentElement;
  h.dataset.glow = ["standard", "subtle", "off"].includes(p.glow) ? p.glow : "standard";
  h.dataset.motion = reducedMotion() ? "reduced" : "full";
  h.dataset.motionPref = motionPref();
  h.dataset.density = p.density === "compact" ? "compact" : "comfortable";
}
if (window.matchMedia) { try { window.matchMedia("(prefers-reduced-motion: reduce)").addEventListener("change", () => applyAppearance()); } catch (e) {} }
/** Copy text to the clipboard with a visible confirmation (works although page text is not selectable). */
export async function copyText(text, what = "Copied") {
  try { await navigator.clipboard.writeText(text); }
  catch (e) { const ta = document.createElement("textarea"); ta.value = text; ta.style.position = "fixed"; ta.style.opacity = "0"; document.body.appendChild(ta); ta.select(); try { document.execCommand("copy"); } catch (e2) {} ta.remove(); }
  toast(what); announce(what);
}
export const copyBtn = (text, label = "Copy", what = "Copied") => `<button type="button" class="copybtn" ${act("copy", {text, what})}>${esc(label)}</button>`;      // its name is the words on it; `what` is only what the toast says afterwards
on("copy", a => copyText(a.text, a.what || "Copied"));
/** Recent research (teams, games, players) for the command menu: the last eight distinct pages. */
export function noteRecent(item) { const p = prefs(); const list = (p.recent || []).filter(x => x.href !== item.href); list.unshift({...item, at: Date.now()}); setPref("recent", list.slice(0, 8)); }
export const recentResearch = () => prefs().recent || [];
