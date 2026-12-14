// ============================================================================
// 2. Learn mode. Four short lessons on the four ideas every number in Iridium rests on: the no-vig price, EV after fees,
// closing-line value and Kelly sizing. Each ends with three questions; every answer is graded at once and the right one is
// explained. Offered once on Home after first-run setup (with Not Now), and always in Settings > Help.
// Nothing here is sent anywhere or changes a number; the best score per lesson is remembered in this browser only.
// The examples are arithmetic, not results: no lesson says a bet wins or a method profits.
// ============================================================================
import {addSlot} from "../slots.js";
import {S, on, act, esc, modal, closeBtn, prefs, setPref, kellyX, emit, announce} from "../core.js";

// Each question: the question, three answers, the index of the right one, and why it is right.
export const LESSONS = [
  {id: "novig", title: "The No-Vig Price", sub: "What the market thinks the chance is",
    body: () => ["A sportsbook's prices include its margin, called the vig. That is why both sides of a coin-flip game are priced at -110 and not +100.",
      "Turn each price into a chance and the two add up to more than 100%. At -110 each side implies 52.4%, so the pair adds to 104.8%. The extra 4.8% is the margin.",
      "Take the margin out and you have the no-vig probability: here, 50% each. Iridium takes it from Pinnacle, a book with a small margin, and treats it as the market's estimate of the chance. It is an estimate, and it can be wrong."],
    quiz: [
      ["Both sides of a game are -110. What is the no-vig probability of each side?", ["52.4%", "50%", "55%"], 1, "52.4% is what -110 implies with the margin still in. The two sides add to 104.8%; scaled back to 100%, each is 50%."],
      ["The two sides of a market imply 53% and 51%. What is the 4% above 100?", ["The book's margin", "The chance of a push", "A pricing error you can bet"], 0, "Implied chances always add to more than 100% at a sportsbook. The extra is the margin the book keeps."],
      ["What does the no-vig probability tell you?", ["Which side will win", "Iridium's own prediction", "The market's estimate of the chance, with the margin removed"], 2, "It comes from Pinnacle's prices, not from Iridium, and it is an estimate. It says how likely, never what will happen."]]},
  {id: "ev", title: "EV After Fees", sub: "What a price is worth on average",
    body: () => ["Expected value (EV) is what a bet returns on average if it could be placed many times: the chance the bet wins times the profit, minus the chance of losing times the stake.",
      "Example: the no-vig chance is 50% and the price is +110. Per $100 staked: 0.50 × $110 minus 0.50 × $100 = +$5, which is +5% EV. At +100 the same bet is worth exactly $0.",
      "Fees come out first. A prediction-market contract that pays $1 and costs $0.50 with a $0.02 fee really costs $0.52. Iridium works out EV after fees, and shows no stake when a fee is unknown."],
    quiz: [
      ["The no-vig chance is 50% and the price is +100. What is the EV?", ["0%", "+5%", "+50%"], 0, "0.50 × $100 minus 0.50 × $100 = $0. A fair price is worth nothing on average, in either direction."],
      ["The no-vig chance is 50% and the price is +110. What is the EV per $100 staked?", ["+$10", "+$55", "+$5"], 2, "0.50 × $110 minus 0.50 × $100 = +$5. Half the time you win $110, half the time you lose $100."],
      ["A contract pays $1, costs $0.50 plus a $0.02 fee, and the no-vig chance is 52%. What is the EV per contract?", ["+$0.02", "About $0.00: the fee used up the edge", "+$0.52"], 1, "0.52 × $1 = $0.52 back on average, and it cost $0.52 with the fee. Without the fee it looked like +$0.02."]]},
  {id: "clv", title: "Closing-Line Value", sub: "Whether you got a good price",
    body: () => ["The closing line is the last price before the game starts. By then the market has seen the most information, so it is the best public estimate of the chance.",
      "Closing-line value (CLV) compares the price you took with that final estimate. Iridium shows it in probability points: the closing no-vig probability minus the probability your price implied.",
      "Example: you took +150, which implies 40%. The close says 43%. Your CLV is +3 points: you paid for a 40% chance and got a 43% one. That is a good price. It is not a win: this bet still loses more often than it wins."],
    quiz: [
      ["You took +150 (it implies 40%). The closing no-vig probability is 43%. What is your CLV?", ["-3 points", "+3 points", "+43 points"], 1, "43% minus 40% = +3 probability points. The market ended up rating your side higher than the price you paid."],
      ["What does positive CLV mean?", ["You got a better price than the market's final estimate", "The bet won", "You made a profit"], 0, "CLV is about the price, not the result. Good prices and results only line up over many bets, and never for certain."],
      ["You beat the close on a bet and it lost. What should you conclude?", ["The method is broken", "The closing line was wrong", "Nothing from one bet: CLV is judged over many"], 2, "A bet with a 43% chance loses 57% of the time. One result says almost nothing; a few hundred start to."]]},
  {id: "kelly", title: "Kelly Sizing", sub: "How much an edge justifies",
    body: () => ["Kelly sizing answers one question: how much of the bankroll does this edge justify? A bigger edge gives a bigger stake. No edge gives no stake.",
      "Full Kelly is the chance the bet wins times the net odds, minus the chance of losing, all divided by the net odds. At even money with a 55% chance: (0.55 × 1 minus 0.45) ÷ 1 = 10% of bankroll.",
      `Full Kelly assumes the 55% is exactly right, and it never is. So Iridium stakes a fraction of it (this desk uses ${kellyX()}), caps any one bet and fits it under your exposure limits. At or below the no-vig price the stake is zero.`],
    quiz: [
      ["Even money, and a 55% chance the bet wins. What is the full Kelly stake?", ["55% of bankroll", "5% of bankroll", "10% of bankroll"], 2, "(0.55 × 1 minus 0.45) ÷ 1 = 0.10. The edge is 10 points on an even-money price, so full Kelly is 10%."],
      ["Full Kelly says 10% of bankroll. What does quarter Kelly stake?", ["2.5%", "40%", "7.5%"], 0, "A quarter of 10% is 2.5%. A fraction gives up some growth for much smaller swings, and forgives an estimate that is a little off."],
      ["The best price you can get is exactly the no-vig price. What stake does Kelly give?", ["One unit", "Zero", "The max bet"], 1, "With no edge the formula gives zero. That is why Iridium shows no stake at or below the no-vig price."]]},
];

const scores = () => prefs().learn || {};
const done = () => LESSONS.every(l => scores()[l.id] === l.quiz.length);
const chip = l => { const s = scores()[l.id]; return s == null ? `<span class="chip outline">Not Started</span>` : `<span class="chip ${s === l.quiz.length ? "good" : "warn"}">${s} Of ${l.quiz.length}</span>`; };

function openList() {
  modal(`<div class="flex between"><h2 style="margin:0">Learn</h2>${closeBtn()}</div>
    <p class="muted small" style="margin:4px 0 12px">Four short lessons on the ideas behind every number here. About two minutes each, with three questions at the end.</p>
    <div class="learnlist">${LESSONS.map((l, i) => `<button type="button" class="learnrow" ${act("learn.lesson", l.id)}><span class="ln">${i + 1}</span><span class="lt"><b>${esc(l.title)}</b><small>${esc(l.sub)}</small></span>${chip(l)}</button>`).join("")}</div>
    <p class="muted small" style="margin:12px 0 0">The examples are arithmetic. None of them says a bet wins.</p>`, "narrow", "Learn");
}
let run = null;      // the lesson open now: {id, picked: [index or null, ...]}
function openLesson(id) {
  const l = LESSONS.find(x => x.id === id); if (!l) return;
  run = {id, picked: l.quiz.map(() => null)};
  modal(`<div class="flex between"><h2 style="margin:0">${esc(l.title)}</h2>${closeBtn()}</div>
    <div class="lesson">${l.body().map(p => `<p>${esc(p)}</p>`).join("")}</div>
    <h3 class="quizh">Check Yourself</h3>
    <div class="quiz">${l.quiz.map(([q, opts], qi) => `<div class="qa" role="group" aria-label="Question ${qi + 1}"><div class="qq"><span>${qi + 1}.</span> ${esc(q)}</div>
      <div class="opts">${opts.map((o, oi) => `<button type="button" class="opt" ${act("learn.pick", [qi, oi])}>${esc(o)}</button>`).join("")}</div><div class="why" data-why="${qi}" aria-live="polite"></div></div>`).join("")}</div>
    <div class="lscore" data-lscore aria-live="polite"></div>
    <div class="flex" style="margin-top:12px;justify-content:space-between"><button type="button" class="btn ghost sm" ${act("learn.open")}>All Lessons</button><span data-lnext></span></div>`, "narrow", l.title);
}
on("learn.open", openList);
on("learn.lesson", openLesson);
on("learn.pick", ([qi, oi], el) => {
  const l = run && LESSONS.find(x => x.id === run.id); if (!l || run.picked[qi] != null) return;      // an answer is graded once
  run.picked[qi] = oi;
  const [, , right, why] = l.quiz[qi], ok = oi === right;
  const group = el.closest(".qa");
  group.querySelectorAll(".opt").forEach((b, i) => { b.disabled = true; if (i === right) b.classList.add("right"); else if (i === oi) b.classList.add("wrong"); });
  group.querySelector("[data-why]").innerHTML = `<b class="${ok ? "ok" : "no"}">${ok ? "Right." : "Not quite."}</b> ${esc(why)}`;
  if (run.picked.some(x => x == null)) return;
  const score = run.picked.filter((x, i) => x === l.quiz[i][2]).length;
  const best = Math.max(score, scores()[l.id] || 0); setPref("learn", {...scores(), [l.id]: best});
  const root = el.closest("[role=dialog]"), next = LESSONS[LESSONS.findIndex(x => x.id === l.id) + 1];
  root.querySelector("[data-lscore]").innerHTML = `<b>${score} Of ${l.quiz.length}</b> ${score === l.quiz.length ? "All three right." : "Read the notes under the ones you missed, then try again if you like."}`;
  root.querySelector("[data-lnext]").innerHTML = (score < l.quiz.length ? `<button type="button" class="btn ghost sm" ${act("learn.lesson", l.id)}>Try Again</button> ` : "") + (next ? `<button type="button" class="btn sm" ${act("learn.lesson", next.id)}>Next: ${esc(next.title)}</button>` : `<button type="button" class="btn sm" ${act("learn.open")}>Done</button>`);
  announce(`${score} of ${l.quiz.length}.`);
  if (S.route.page === "home") emit();      // the Home offer leaves once all four are done
});

// ---- where it is offered
// first run: a line in the setup dialog, and a card on Home afterwards until it is used up or declined
addSlot("setup.more", u => u.setup_done ? "" : `<div class="nunote" style="grid-column:1/-1" data-learn-note>New to the numbers? After you save, Home offers <b>four two-minute lessons</b> with a short quiz each. They are always in Settings &gt; Help.</div>`);
addSlot("setup.save", () => { if (!S.status?.user?.setup_done && prefs().learnOffer == null) setPref("learnOffer", "on"); });
addSlot("home.top", () => prefs().learnOffer !== "on" || S.beginner === false || done() ? "" : `<div class="learnoffer" data-learn-offer><span class="lo-t"><b>New To The Numbers?</b> Four short lessons explain no-vig, EV after fees, closing-line value and Kelly sizing. About two minutes each.</span><button type="button" class="btn sm" ${act("learn.open")}>Start Lessons</button><button type="button" class="btn ghost sm" ${act("learn.later")}>Not Now</button></div>`);
on("learn.later", () => { setPref("learnOffer", "off"); emit(); });
// always: Settings > Help
addSlot("settings.help", () => `<div class="helprow"><b>Learn</b>: four short lessons with a quiz each (no-vig, EV after fees, closing-line value, Kelly sizing). <button type="button" class="btn link" ${act("learn.open")}>Open Lessons</button>${done() ? ` <span class="chip good">All Four Done</span>` : ""}</div>`);
