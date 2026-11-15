// ============================================================================
// 6. Record a bet fast. Iridium has no sportsbook sync, on purpose: it never asks for a sportsbook login. So writing a bet
// down by hand has to be quick. Every board row (and every card on a phone) has a Record button: one tap opens Record Bet
// already filled in from that row (game, side, line, the book and its price, the suggested stake when there is one) with
// the cursor in the stake, so it is: Record, type the stake, Save. The form already existed (logform.js); this adds the
// way in, the focus, and the line that says no login is ever needed.
// ============================================================================
import {addSlot} from "../slots.js";
import {act, esc} from "../core.js";

const arg = p => ({id: p.event.id, market: p.market, side: p.side});
const name = p => `Record a bet on ${p.side}${p.point != null ? " " + p.point : ""}`;
addSlot("opp.row", p => `<button type="button" class="btn ghost sm rowrec" ${act("log.pick", arg(p))} aria-label="${esc(name(p))}" title="Record a bet you placed: the form opens filled in from this row">Record</button>`);
addSlot("opp.card", p => `<button type="button" class="btn ghost sm cardrec" ${act("log.pick", arg(p))} aria-label="${esc(name(p))}">Record</button>`);
addSlot("logform.note", () => ` Iridium never asks for a sportsbook login.`);
// opened from a row: the cursor goes straight to the stake, selected, so typing replaces it and Enter saves
addSlot("logform.opened", pre => { if (!pre || !pre.event_id || !pre.side) return; const s = document.querySelector('#logf input[name="stake"]'); if (s) { s.focus(); s.select(); } });
