// ============================================================================
// The improvement round (docs/CHANGES.md, Round 15). One file per numbered item, switched on by one import under its own
// heading here and added by its own commit, so any one of them can be reverted by itself. An item reaches the pages only
// through the slots in ../slots.js, or through lines no other item touches.
// ============================================================================
// -- 2 learn mode
import "./learn.js";

// -- 3 why testers stop
import "./away.js";

// -- 5 depth view
import "./depth.js";

// -- 7 the last three UI tips
import "./tips.js";

// -- Kalshi order-book logger: status in Settings > Data Health
import "./orderbook.js";

// -- L credits, notices and the licence mode
import "./licence.js";

// -- 2..8 player props: credits, clocks, history, grading, feed presence
import "./props.js";

// -- maker desk: the limit plan and cancel guards in Price Details, the guards panel, its settings
import "./makerdesk.js";

// -- edge guard: the bet ticket and the parlay check in Price Details
import "./ticket.js";

// -- overlapping totals in Price Details
import "./middles.js";

// -- three risk meters in the Risk tab and under the board's portfolio summary
import "./riskmeters.js";
