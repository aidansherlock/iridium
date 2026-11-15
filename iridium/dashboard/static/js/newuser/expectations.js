// ============================================================================
// 1. Honest expectations. The top complaint about every tool like this is "the picks lose". So before a new user sees a
// single price, the first-run dialog says three things in plain words, once. The same three are one click away on
// Performance and Journal ("What To Expect"), where a short record is most likely to be misread.
// The links follow the Definitions switch (Settings > Display): with it off, they are gone. Nothing here changes a number.
// ============================================================================
import {addSlot} from "../slots.js";
import {S, on, act, modal, closeBtn} from "../core.js";

const POINTS = [
  ["A good bet still loses often.", "Positive expected value means the price was better than the true odds. It does not mean the pick wins. Expect losing days and losing weeks."],
  ["A short record proves little.", "Until you have a few hundred bets, a hot or cold run is mostly luck. Judge the method, not last week."],
  ["Beating the closing line is not profit.", "It is a sign you got a good price. Money only shows over many bets, and it is never guaranteed."],
];
const list = () => `<ol class="expect">${POINTS.map(([h, s]) => `<li><b>${h}</b><span>${s}</span></li>`).join("")}</ol>`;

// the first-run step: above the form, only until setup has been saved once
addSlot("setup.top", u => u.setup_done ? "" : `<div class="expectbox" id="expect"><div class="expect-h">Before You Start</div>${list()}</div>`);
// Performance and Journal
addSlot("page.note", page => S.beginner === false ? "" : `<div class="pagenote"><button type="button" class="btn link" ${act("nu.expect")}>What To Expect</button><span class="muted small">${page === "journal" ? "why a short record proves little" : "what these numbers can and cannot tell you"}</span></div>`);
on("nu.expect", () => modal(`<div class="flex between"><h2 style="margin:0">What To Expect</h2>${closeBtn()}</div>${list()}<p class="muted small" style="margin:10px 0 0">Iridium finds prices. It cannot make a pick win.</p>`, "narrow", "What to expect"));
