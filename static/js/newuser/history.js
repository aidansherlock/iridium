// ============================================================================
// 5. Your history is yours. Another tool put its users' own bet history behind a paywall. Iridium's Journal, history and CSV
// export already work with no API key, in demo or live; iridium/tests/test_newuser_history.py pins that so it cannot be
// broken quietly. This file only says so where a new user will see it: one line at the top of the Journal.
// It follows the Definitions switch.
// ============================================================================
import {addSlot} from "../slots.js";
import {S} from "../core.js";

addSlot("page.note", page => page !== "journal" || S.beginner === false ? "" : `<div class="pagenote yours"><span class="muted small"><b>Your history is yours.</b> It works with no key, in demo or live, and Export CSV gives you all of it.</span></div>`);
