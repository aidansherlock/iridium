// ============================================================================
// 8. Every zero stake explained. A row with no stake used to say why in the engine's shorthand ("price stale", "below
// minimum"). For someone new that is a code, not a reason. With Definitions on, the row now says it as a sentence with the
// actual numbers from that row: "Price is 47 min old, too stale to bet"; "No edge at this price: needs +124 or better".
// Nothing is recomputed: the sentence is built from the same reason code and the same ages the board already carries
// (p.current, set by the server each time the board is read).
// The codes are not hidden. In the detail panel (Risk) each constraint now shows its code under the sentence, for people
// who know them and for bug reports. With Definitions off, the rows keep the short form they always had.
// ============================================================================
import {addSlot} from "../slots.js";
import {S, esc, ageText, bookName} from "../core.js";

const age = m => m == null ? null : ageText(m);
const oldest = o => { const a = [o?.price_age_min, o?.verified_age_min].filter(x => x != null); return a.length ? Math.max(...a) : null; };
const need = p => p.min_price_american != null ? `${p.min_price_american > 0 ? "+" : ""}${p.min_price_american}` : null;
const SAY = {
  quote_stale: p => { const a = age(oldest(p.current?.offer)); return a ? `Price is ${a} old, too stale to bet` : "Price is too old to bet"; },
  quote_expired: p => { const a = age(oldest(p.current?.offer)); return a ? `Price is ${a} old: it has expired` : "Price has expired"; },
  quote_clock_unknown: () => "No time on this price, so its age is unknown",
  quote_clock_error: () => "This price's clock is wrong, so it is not trusted",
  quote_unverified: () => "A shown price, not a confirmed offer",
  reference_stale: p => { const a = age(p.current?.reference?.age_min); return a ? `True odds are ${a} old, too stale to trust` : "True odds are too old to trust"; },
  reference_expired: p => { const a = age(p.current?.reference?.age_min); return a ? `True odds are ${a} old: expired` : "True odds have expired"; },
  reference_clock_unknown: () => "No time on the true odds, so their age is unknown",
  nonpositive_net_ev: p => need(p) ? `No edge at this price: needs ${need(p)} or better` : "No edge at this price",
  no_price_at_my_books: () => "None of your books offers this",
  no_price: () => "No book offers this right now",
  event_started: () => "The game has started",
  insufficient_depth: () => "Not enough on offer to fill a bet",
  fee_unknown: p => `${p.best_venue ? esc(bookName(p.best_venue.venue)) + "'s" : "The venue's"} fee is unknown, so the real price is too`,
  contract_mismatch: () => "This venue settles the bet differently",
  settlement_basis: () => "This venue settles on a different part of the game",
  settlement_suspect: () => "Several similar venues are far off the reference, which usually means a different rule",
  exposure_unknown: () => "Your open bets could not be read",
  no_pinnacle_reference: () => "Pinnacle has no price on this line",
  settlement_unknown: () => "How this venue settles a tie is not published",
  market_suspended: () => "The book has paused this market",
  below_minimum: () => "The stake would be under the minimum bet",
  venue_minimum: () => "The stake would be under this venue's minimum",
  exposure_limit: () => "You are at your exposure limit",
  missing_inputs: () => "Some of the data this needs is missing",
  unvalidated_model: () => "Model only: never given a stake",
  insufficient_history: () => "Too little price history to judge",
  line_changed: () => "The line has moved since this price",
  source_failed: () => "The price feed failed: this is the last price seen",
  synthetic_data: () => "Demo data: for practice, never a bet",
};
/** The plain sentence for why this row has no stake, or null when there is no reason code to explain. */
export function plain(p) {
  const code = (p.current?.reasons || p.reason_codes || [])[0];
  return code && SAY[code] ? SAY[code](p) : null;
}
addSlot("stake.why", p => S.beginner === false ? null : plain(p));
// a phone card says "Stake 0" with no reason at all: it gets the same sentence
addSlot("opp.cardWhy", p => { if (S.beginner === false) return ""; const ok = p.current ? p.current.actionable || p.current.eligibility === "research_only" : p.stake > 0; const why = !(ok && p.stake > 0) ? plain(p) : null; return why ? `<div class="cardwhy">${esc(why)}</div>` : ""; });
// the code itself, under the sentence in the detail panel
addSlot("lens.reason", c => `<span class="rcode">code: ${esc(String(c))}</span>`);
