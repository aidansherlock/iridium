// ============================================================================
// motion: the slow drift of the page's two light sources, the handoff between pages, cards lifting in as they arrive or scroll into
// view, the pointer response of game cards and buttons, and the short move into Game Research and back to the row it came from.
//
// It plays only when Settings > Motion resolves to Full (html[data-motion="full"], see applyAppearance in core.js). Reduced shows
// every state at once and leaves the light at rest. Everything is driven with the Web Animations API and timers, not CSS
// keyframes, because the stylesheet zeroes CSS animation time whenever the SYSTEM asks for reduced motion, even with Full chosen.
// Sequencing runs on timers; the animations are only the picture, so a page still lands if frames are dropped or the tab is hidden.
// ============================================================================

import {createFlow} from "./flow.js";
import {prefs, setPref} from "./core.js";

const root = document.documentElement;
const motionOn = () => root.dataset.motion === "full";
const live = () => motionOn() && !document.hidden;               // nothing is animated in a tab nobody is looking at
const OUT = "cubic-bezier(.22,1,.36,1)";
const TAB = {out: 120, beat: 0, in: 200};                        // between pages: the old page is gone in an eighth of a second and the new one is drawn at once (it was 350 + 250 + 300: the destination waited 600 ms)
const DETAIL = {out: 100, beat: 0, in: 240};                     // into Game Research and back: one short handoff
const visible = el => !!el && el.getClientRects().length > 0;

// ------------------------------------------------------------------ ambient light
// The page's light is the original pair of sources in app.css: cyan upper left (body::before), violet upper right (html::before).
// Here the gradient moves: each source wanders a slow closed path on its own side (out toward the middle, down the page, back to its
// corner), growing and easing as it goes. The two periods differ, so the picture never repeats in step, and neither path crosses the
// middle, so the hues stay apart. With Motion on, flow.js draws that same light on a canvas and lets a slow current carry its shape
// (html.flowing hides the still layers while it does); where WebGL is missing, the sources drift as rigid layers instead.
let ambient = [], flow, flowTried = false;
const lightHeld = () => prefs().ambient === "off";      // Settings > Display > Background Light (the top bar button was taken out on 2 December 2026, owner)
function paintLightButton() {
  const b = document.getElementById("ambient-pause");
  if (!b) return;
  const off = lightHeld();
  b.setAttribute("aria-pressed", off ? "true" : "false");
  b.textContent = off ? "Play light" : "Pause light";
}
paintLightButton();
document.getElementById("ambient-pause")?.addEventListener("click", () => { setPref("ambient", lightHeld() ? "on" : "off"); paintLightButton(); syncAmbient(); });
function syncAmbient() {
  for (const a of ambient) a.cancel();
  ambient = [];
  if (!flowTried) { flowTried = true; try { flow = createFlow(); } catch (e) { flow = null; } if (flow) flow.ready.then(ok => { if (!ok) flow = null; syncAmbient(); }); }
  if (flow) {
    if (motionOn() && !lightHeld()) {
      if (!document.querySelector("#intro:not(.out)")) flow.play();      // the opening mark covers the whole page: the light holds its first frame under it and moves as the mark dissolves, so the two never share a frame
      // two frames of the still picture, drawn while the canvas is invisible, then the fade. Showing it on the same turn as the context was created flashed an empty black buffer and the field appeared to hitch as it started.
      flow.ready.then(ok => ok && requestAnimationFrame(() => requestAnimationFrame(() => { if (flow && motionOn() && !lightHeld()) root.classList.add("flowing"); })));
    } else { flow.pause(); root.classList.remove("flowing"); }
    return;
  }
  if (!motionOn() || lightHeld()) return;
  const drift = (el, path, ms) => el.animate(path.map(([at, x, y, s]) => ({offset: at, transform: `translate(${x}vw,${y}vh) scale(${s})`, easing: "ease-in-out"})), {pseudoElement: "::before", duration: ms, iterations: Infinity});
  try {
    ambient = [
      drift(document.body, [[0, 0, 0, 1], [0.25, 11, 4, 1.28], [0.5, 4, 14, 1.12], [0.75, -7, 7, 1.36], [1, 0, 0, 1]], 24000),   // cyan, upper left
      drift(root, [[0, 0, 0, 1], [0.3, -10, 7, 1.32], [0.55, 3, 15, 1.14], [0.8, -7, 2, 1.4], [1, 0, 0, 1]], 31000),             // violet, upper right
    ];
  } catch (e) { /* no pseudo-element animation: the light rests */ }
}
// Choosing a page in the sidebar (the rail, or the phone's bottom bar, which is the same set of tabs) sends the light ahead for a
// moment: the current surges while the old page leaves and settles as the new one lands. Only those tabs do this: a tab inside a
// page, a league, a game, the command menu and the keyboard leave the light at its own pace.
document.addEventListener("click", e => {
  if (e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || !(e.target instanceof Element) || !live()) return;
  const a = e.target.closest('nav.side a.item, #bottom-nav a[href^="#/"]');
  if (!a || a.getAttribute("aria-current") === "page") return;                 // already there: nothing changes, so nothing moves
  if (flow) flow.surge();
  else for (const d of ambient) { d.updatePlaybackRate(7); setTimeout(() => { try { d.updatePlaybackRate(1); } catch (err) {} }, 800); }   // without WebGL the drifting layers hurry instead
}, true);
/** Where the light's current is, in seconds at its own pace (null without the canvas). For the checks in docs/qa/motion. */
export const lightClock = () => (flow ? flow.clock : null);
/** `ready` defaults to already settled. The still light is CSS, so it is on screen before any script. The canvas is built on the
 *  next frame: creating the graphics context can take a moment, and that must not sit in front of the first paint. It then fades
 *  in over the still picture, already moving, including during the reveal. Waiting until the reveal had left left a black plate up
 *  for the whole load and a hitch when the field finally started. */
export function initMotion(ready = Promise.resolve()) {
  let lit = false;
  new MutationObserver(() => { if (lit) syncAmbient(); if (!motionOn()) settle(); }).observe(root, {attributes: true, attributeFilter: ["data-motion", "data-light"]});   // Settings > Motion
  ready.then(() => requestAnimationFrame(() => { lit = true; syncAmbient(); const intro = document.getElementById("intro"); if (intro) new MutationObserver(syncAmbient).observe(intro, {attributes: true, attributeFilter: ["class"]}); }));
  const page = document.getElementById("page");
  new MutationObserver(queueEdges).observe(page, {childList: true, subtree: true});
  new ResizeObserver(queueEdges).observe(page);
  addEventListener("scroll", queueEdges, {passive: true, capture: true});   // capture: the KPI strip scrolls sideways on a phone
  addEventListener("resize", queueEdges);
  queueEdges();
}

// ------------------------------------------------------------------ bars rise once
// When a bar chart first appears for a team or player its bars grow from the baseline, left to right, and their values appear with
// them. `key` names the chart (game, team, player, stat): a re-render of the same chart (stepping the line, changing the window)
// leaves it standing. Pass no root to forget the last chart, so coming back to it later plays again.
let barsSeen = null;
export function riseBars(root, key) {
  if (!root) { barsSeen = null; return; }
  if (key === barsSeen) return;
  barsSeen = key;
  if (!live()) return;
  root.querySelectorAll(".bars svg").forEach(svg => {
    const rects = [...svg.querySelectorAll("rect")], step = Math.min(14, 240 / Math.max(1, rects.length));
    rects.forEach((r, i) => {
      r.style.transformBox = "fill-box"; r.style.transformOrigin = "50% 100%";
      r.animate([{transform: "scaleY(0)"}, {transform: "scaleY(1)"}], {duration: 320, delay: i * step, easing: OUT, fill: "backwards"});
      const v = r.nextElementSibling; if (v && v.matches("text.v")) v.animate([{opacity: 0}, {opacity: 1}], {duration: 180, delay: i * step + 180, easing: "ease-out", fill: "backwards"});
    });
  });
}

// ------------------------------------------------------------------ calendar days pop in
// When the Journal's calendar shows a different month or year (or the page is opened), its days pop in one after another in date
// order and each settled day's figure counts up from zero to its value. `key` names what the calendar shows: a re-render of the
// same month (a day picked, new data) leaves it standing. Pass no root to forget it, so coming back to the page plays again.
let daysSeen = null;
export function popDays(root, key) {
  if (!root) { daysSeen = null; return; }
  if (key === daysSeen) return;
  daysSeen = key;
  if (!live()) return;
  root.querySelectorAll(".cal .day:not(.pad)").forEach((el, i) => {
    const delay = i * 18;
    el.animate([{opacity: 0, transform: "scale(.6)"}, {transform: "scale(1.06)", offset: .7}, {transform: "none"}], {duration: 340, delay, easing: OUT, fill: "backwards"});
    const b = el.querySelector("b"), end = b ? b.textContent : "", v = parseFloat(end);
    if (!b || !isFinite(v)) return;                                   // "open" and quiet days have no figure to count
    const sign = end[0], t0 = performance.now() + delay;
    const tick = now => {
      if (!b.isConnected) return;
      const k = Math.min(1, Math.max(0, (now - t0) / 600));
      b.textContent = k < 1 ? sign + (Math.abs(v) * (1 - Math.pow(1 - k, 3))).toFixed(2) : end;      // always ends on the exact figure drawn
      if (k < 1) requestAnimationFrame(tick);
    };
    b.textContent = sign + "0.00"; requestAnimationFrame(tick);
  });
}

// ------------------------------------------------------------------ a table's rows rise and its figures count up
// For a small summary table that appears with a report (the Autopsy's order-role table): each row rises in turn and every signed
// figure in it counts up from zero to the value drawn. `key` names the report: a redraw of the same one leaves it standing.
let rowsSeen = null;
export function countRows(root, key) {
  if (!root) { rowsSeen = null; return; }
  if (key === rowsSeen) return;
  rowsSeen = key;
  if (!live()) return;
  root.querySelectorAll("tbody tr").forEach((tr, i) => {
    const delay = 120 + i * 90;
    tr.animate([{opacity: 0, transform: "translateY(9px)"}, {opacity: 1, transform: "none"}], {duration: 300, delay, easing: OUT, fill: "backwards"});
    tr.querySelectorAll("td.num > b").forEach(b => {
      const end = b.textContent, m = end.match(/^(\D*)(\d+(?:\.(\d+))?)(.*)$/); if (!m) return;      // "Unknown" has nothing to count
      const v = parseFloat(m[2]), dp = (m[3] || "").length, t0 = performance.now() + delay;
      const tick = now => {
        if (!b.isConnected) return;
        const k = Math.min(1, Math.max(0, (now - t0) / 600));
        b.textContent = k < 1 ? m[1] + (v * (1 - Math.pow(1 - k, 3))).toFixed(dp) + m[4] : end;       // always ends on the exact figure drawn
        if (k < 1) requestAnimationFrame(tick);
      };
      b.textContent = m[1] + (0).toFixed(dp) + m[4]; requestAnimationFrame(tick);
    });
  });
}

// ------------------------------------------------------------------ reflective edges
// A card's edge ring (app.css) is painted from the two light sources in window coordinates, so each card is told where it sits.
// (background-attachment:fixed would do this for free, but it stops applying while a card is transformed: the lift, the tilt.)
// This is placement, not motion: it runs with Motion reduced too.
const EDGED = ".card,.hcard,.hact,.hlist,a.game";
let edgesQueued = false;
function edges() {
  edgesQueued = false;
  const els = [...document.querySelectorAll(EDGED)], at = els.map(el => el.getBoundingClientRect());   // read everything, then write
  els.forEach((el, i) => { const x = -Math.round(at[i].left), y = -Math.round(at[i].top);      // only what moved is written
    if (el._ex !== x) { el._ex = x; el.style.setProperty("--ex", x + "px"); } if (el._ey !== y) { el._ey = y; el.style.setProperty("--ey", y + "px"); } });
}
function queueEdges() { if (!edgesQueued) { edgesQueued = true; requestAnimationFrame(edges); } }

// ------------------------------------------------------------------ the handoff between pages
// The outgoing page fades where it stands, then the destination arrives. A click made in the middle takes over at once: whatever
// the address says when the fade is done is what lands, so rapid clicks end on the last one.
let phase = "idle", fades = [], pending = null, timer = 0;
export const handoffIdle = () => phase === "idle";
function settle() {
  clearTimeout(timer);
  for (const f of fades) f.cancel();
  fades = []; phase = "idle";
  const land = pending; pending = null;
  if (land) land();
}
/** `els` leave and arrive together. `detail` picks the short handoff. `land` puts the destination on the page. Returns the time until it lands (0 = it already has). */
export function handoff(els, detail, land) {
  pending = land;
  if (!live()) { settle(); return 0; }
  if (phase === "out") return 0;                                // already leaving: only the destination changed
  els = els.filter(Boolean);
  const T = detail ? DETAIL : TAB;
  const from = phase === "in" ? Number(getComputedStyle(els[0]).opacity) : 1;
  clearTimeout(timer);
  for (const f of fades) f.cancel();
  phase = "out";
  const ms = T.out * from, lead = ms + T.beat;
  fades = els.map(el => el.animate([{opacity: from}, {opacity: 0}], {duration: ms, easing: "ease-in", fill: "forwards"}));
  timer = setTimeout(() => {
    const go = pending; pending = null;
    go();
    phase = "in";
    for (const f of fades) f.cancel();
    // the short handoff settles upward a few pixels; a tab change simply arrives (its cards do the lifting, see arrive())
    fades = els.map(el => el.animate(detail ? [{opacity: 0, transform: "translateY(6px)"}, {opacity: 1, offset: 0.45}, {opacity: 1, transform: "none"}] : [{opacity: 0}, {opacity: 1}], {duration: T.in, easing: detail ? OUT : "ease-out"}));
    timer = setTimeout(() => { phase = "idle"; fades = []; }, T.in);
  }, lead);
  return lead;
}

// ------------------------------------------------------------------ a change within a page
// A tab, a league or a filter in the address swaps part of the page without leaving it. Where the browser has View Transitions the
// old state and the new one cross-fade (the browser does the work from two snapshots: nothing on the page is animated by us). Without
// them, or with Motion reduced, the new state is simply drawn. A second change made while one is fading is drawn at once.
let vt = null, fresh = false;
const HOLD = 350;
/** A click on a tab, a filter or a row: what it changes on the page cross-fades. `run` is the click's own handler. */
export function swapClick(run) {
  if (!live() || typeof document.startViewTransition !== "function") { run(); return; }
  if (vt) { const old = vt; vt = null; try { old.skipTransition(); } catch (e) {} run(); return; }      // a click during a fade: drawn at once
  let ran = false, t;
  // A handler that reads from the desk first (a venue scope, a reload) holds the old picture until its answer is drawn, for at most
  // HOLD ms, so the fade is from the old state to the new one and never to a half-drawn page.
  const go = () => { if (ran) return; ran = true; fresh = true; const done = () => setTimeout(() => { fresh = false; }, 200);
    return Promise.race([Promise.resolve(run()), new Promise(r => setTimeout(r, HOLD))]).then(done, done); };
  try { t = document.startViewTransition(go); } catch (e) { go(); return; }
  vt = t;
  for (const p of [t.ready, t.finished, t.updateCallbackDone]) p.catch(() => {});
  t.finished.finally(() => { if (vt === t) vt = null; });
  setTimeout(go, 120);                                                               // a hidden or stalled frame: the click still acts
}
export function swap(draw) {
  if (!live() || typeof document.startViewTransition !== "function") { draw(); return; }
  if (vt && fresh) { draw(); return; }                                                // the same click also changed the address: one fade covers both
  if (vt) { const old = vt; vt = null; try { old.skipTransition(); } catch (e) {} draw(); return; }
  let drawn = false;
  const once = () => { if (!drawn) { drawn = true; draw(); } };
  let t;
  try { t = document.startViewTransition(once); } catch (e) { once(); return; }
  vt = t;
  for (const p of [t.ready, t.finished, t.updateCallbackDone]) p.catch(() => {});      // a skipped fade is not an error
  t.finished.finally(() => { if (vt === t) vt = null; });
  setTimeout(once, 120);                                                              // a hidden or stalled frame: the page is still drawn
}

// ------------------------------------------------------------------ arriving on a page
const LIFT = [{opacity: 0, transform: "translateY(20px)"}, {opacity: 1, transform: "none"}];
const WIPE = "linear-gradient(90deg,#000 0 45%,transparent 60%)";
let io = null;
/** The page's surfaces, in reading order: each card is one unit (a dense table moves as one surface); layout grids are opened up. */
function units(el, out = []) {
  for (const c of el.children) { if (c.matches(".home, .hgrid, .grid")) units(c, out); else if (c.offsetParent !== null) out.push(c); }
  return out;
}
// Inside a surface, every row and box rises too, one after another just behind the surface itself (owner, 2 December 2026:
// every element arrives in motion). Only the outermost of nested pieces moves, so nothing fades twice, and a long table stops
// after ROWS rows: the rest are there with the card.
const RISE = [{opacity: 0, transform: "translateY(9px)"}, {opacity: 1, transform: "none"}];
const PIECES = "tbody tr, .hrow, .tile, .erow, .lrow, .book, .cell, .tier, a.game, li, dl > div, h2, .btn, .chip, .seg, label.f";
const ROWS = 28;
function rise(el, delay) { el.animate(RISE, {duration: 300, delay, easing: OUT, fill: "backwards"}); }
function riseInside(u, base) {
  let k = 0;
  for (const r of u.querySelectorAll(PIECES)) {
    if (k >= ROWS) break;
    const outer = r.parentElement && r.parentElement.closest(PIECES);
    if ((outer && u.contains(outer) && outer !== u) || r.offsetParent === null) continue;
    rise(r, base + 80 + k++ * 20);
  }
}
/** The frame around the page: on the first arrival the navigation and the top bar's controls rise in; the league strip does on every arrival. */
let framed = false;
function riseFrame() {
  const sel = framed ? "#subnav > *, #league-bar > *" : "nav.side a.item, .bottom a, header.top > *:not(#page-title), #subnav > *, #league-bar > *";
  framed = true;
  let k = 0;
  for (const r of document.querySelectorAll(sel)) if (r.offsetParent !== null) rise(r, Math.min(k++, 16) * 24);
}
function lift(el, delay) { el.classList.remove("rv-wait"); el.animate(LIFT, {duration: 320, delay, easing: OUT, fill: "backwards"}); riseInside(el, delay); }
/** The page title sweeps in left to right. `delay` holds it back until the destination lands. */
export function sweepTitle(delay = 0) {
  const h = document.getElementById("page-title");
  if (!h || !live()) return;
  for (const a of h.getAnimations()) a.cancel();
  const frames = [{maskPosition: "100% 0", webkitMaskPosition: "100% 0"}, {maskPosition: "0 0", webkitMaskPosition: "0 0"}];
  Object.assign(h.style, {maskImage: WIPE, webkitMaskImage: WIPE, maskSize: "250% 100%", webkitMaskSize: "250% 100%", maskRepeat: "no-repeat", webkitMaskRepeat: "no-repeat"});
  const a = h.animate(frames, {duration: 700, delay, easing: "cubic-bezier(.3,.6,.3,1)", fill: "both"});
  const clear = () => { for (const k of ["maskImage", "webkitMaskImage", "maskSize", "webkitMaskSize", "maskRepeat", "webkitMaskRepeat"]) h.style[k] = ""; a.cancel(); };
  a.onfinish = clear; a.oncancel = () => { for (const k of ["maskImage", "webkitMaskImage", "maskSize", "webkitMaskSize", "maskRepeat", "webkitMaskRepeat"]) h.style[k] = ""; };
}
/** Call when a different page has just been put on screen: cards in view lift in together, cards below the fold wait for their
 *  leading edge to enter the viewport and then stay settled. A re-render (new data, a filter) replaces the cards and they are simply there. */
export function arrive(page) {
  if (io) io.disconnect();
  io = null;
  if (!live() || !("IntersectionObserver" in window)) return;
  io = new IntersectionObserver(entries => {
    for (const e of entries) {
      if (!e.isIntersecting) continue;
      io.unobserve(e.target);
      if (e.boundingClientRect.top < window.innerHeight * 0.45) e.target.classList.remove("rv-wait");   // arrived in one jump (End, a fling): readable at once
      else lift(e.target, 0);
    }
  }, {rootMargin: "0px 0px -8% 0px"});
  riseFrame();
  let n = 0;
  for (const u of units(page)) {
    if (u.getBoundingClientRect().top < window.innerHeight * 0.92) lift(u, Math.min(n++, 7) * 30);          // the first card starts with the page; the last waits 210 ms, not 550
    else { u.classList.add("rv-wait"); io.observe(u); }
  }
}
document.addEventListener("focusin", e => {                    // keyboard: a card that receives focus is shown, not animated
  const u = e.target instanceof Element && e.target.closest(".rv-wait");
  if (u) { if (io) io.unobserve(u); u.classList.remove("rv-wait"); }
});

// ------------------------------------------------------------------ pointer response
// A game card turns a little toward the pointer and eases level when the pointer leaves (its lit edge already follows the pointer).
// The turn is sized so a card's edge travels about as far as a small tile's would: a wide card turns less.
const tilts = new Map();
let tiltRaf = 0, tiltLast = 0, over = null;
function tiltFrame(now) {
  const dt = Math.min(0.05, (now - tiltLast) / 1000), k = (1 - Math.pow(0.001, dt)) * 0.5;    // most of the way in about 0.3 s, no overshoot
  tiltLast = now;
  let moving = false;
  for (const [el, s] of tilts) {
    s.x += (s.tx - s.x) * k; s.y += (s.ty - s.y) * k; s.h += (s.th - s.h) * k; s.p += (s.tp - s.p) * Math.min(1, k * 3);
    const rest = Math.abs(s.tx - s.x) + Math.abs(s.ty - s.y) + Math.abs(s.th - s.h) + Math.abs(s.tp - s.p) < 0.04;
    if (rest && !s.th) { el.style.transform = ""; tilts.delete(el); continue; }                 // level again: nothing left on the element
    el.style.transform = `perspective(900px) rotateX(${s.x.toFixed(2)}deg) rotateY(${s.y.toFixed(2)}deg) translateZ(${(s.h * 4).toFixed(1)}px) scale(${(1 - s.p * 0.015).toFixed(4)})`;
    if (!rest) moving = true;
  }
  tiltRaf = moving ? requestAnimationFrame(tiltFrame) : 0;       // no frames are requested once everything has settled
}
function wake() { if (!tiltRaf) { tiltLast = performance.now(); tiltRaf = requestAnimationFrame(tiltFrame); } }
function release(el) { const s = tilts.get(el); if (s) { s.tx = s.ty = s.th = s.tp = 0; wake(); } }
function onPointer(e) {
  const t = e.target instanceof Element ? e.target : null;
  const btn = t && t.closest(".btn");
  if (btn) { const r = btn.getBoundingClientRect(); btn.style.setProperty("--bx", (e.clientX - r.left).toFixed(0) + "px"); btn.style.setProperty("--by", (e.clientY - r.top).toFixed(0) + "px"); }
  const card = t && e.pointerType !== "touch" && motionOn() ? t.closest("a.game") : null;      // touch gets a press instead (below)
  if (over && over !== card) release(over);
  over = card;
  if (!card) return;
  const r = card.getBoundingClientRect(), px = (e.clientX - r.left) / r.width - 0.5, py = (e.clientY - r.top) / r.height - 0.5;
  const max = Math.min(5, Math.max(1.2, Math.asin(Math.min(1, 5.6 / (r.width / 2))) * 180 / Math.PI));
  let s = tilts.get(card);
  if (!s) tilts.set(card, s = {x: 0, y: 0, h: 0, p: 0, tx: 0, ty: 0, th: 0, tp: 0});
  s.ty = px * 2 * max; s.tx = -py * 2 * max * 0.7; s.th = 1;
  if (e.type === "pointerdown") s.tp = 1;
  wake();
}
document.addEventListener("pointermove", onPointer, {passive: true});
document.addEventListener("pointerdown", onPointer, {passive: true});
document.addEventListener("pointerup", () => { const s = over && tilts.get(over); if (s) { s.tp = 0; wake(); } }, {passive: true});
root.addEventListener("pointerleave", () => { if (over) { release(over); over = null; } });
// Touch has no hover to turn toward, so a card or button gives under the finger and comes back: a press and a release.
const PRESSABLE = ".btn, .topbtn, .seg button, .tabs button, .tab, .chipbtn, button.chip, .league, nav.side a.item, .bottom a, .bottom .rec";
let pressed = null;
document.addEventListener("pointerdown", e => {
  if (e.pointerType !== "touch" || !(e.target instanceof Element)) return;
  pressed = e.target.closest(motionOn() ? "a.game, " + PRESSABLE : PRESSABLE);           // a control's press is feedback and plays in every Motion mode; the card's is motion
  if (pressed) pressed.classList.add("pressed");
}, {passive: true});
function letGo() { const el = pressed; pressed = null; if (el) setTimeout(() => el.classList.remove("pressed"), 140); }   // long enough to see on a quick tap
document.addEventListener("pointerup", letGo, {passive: true});
document.addEventListener("pointercancel", letGo, {passive: true});

// ------------------------------------------------------------------ into Game Research, and back to where it was opened
// Clicking a game (a Research card, an Up Next row, a Game Research button) is acknowledged on the element at once with an ice-blue
// edge; the navigation starts on the same click. Coming back, focus returns to that element and the edge fades from it.
const GAME_LINK = 'a[href^="#/research/game/"]';
let picked = null, origin = null, wanted = null;
document.addEventListener("click", e => {
  if (e.defaultPrevented || e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || !(e.target instanceof Element)) return;
  const a = e.target.closest(GAME_LINK);
  if (!a) return;
  if (motionOn()) a.classList.add("ack");
  picked = {href: a.getAttribute("href"), at: performance.now()};
}, true);
const isGame = key => key.startsWith("research/game/");
/** Call when the address changes from page `from` to page `to` (route keys). True when this is the short handoff: opening a game, or
 *  going back from a game to the page it was opened from. */
export function isDetail(from, to) {
  const pick = picked; picked = null;
  if (isGame(to)) { if (!isGame(from) && pick && performance.now() - pick.at < 1000) origin = {key: from, href: pick.href}; else if (!isGame(from)) origin = null; return true; }
  if (isGame(from) && origin && origin.key === to) { wanted = {href: origin.href, tries: 0}; origin = null; return true; }
  if (!isGame(from)) origin = null;
  return false;
}
/** Call after every render: once the row that opened the game is back on the page, put focus on it and let the edge fade from it. */
let kept = null;   // the row focus was just returned to: a redraw in the next moment (the page re-reading its data) replaces that row, and focus must not fall to the body
export function returnFocus(page) {
  if (!wanted) {
    if (kept && performance.now() < kept.until && document.activeElement === document.body) { const a = [...page.querySelectorAll(GAME_LINK)].find(x => x.getAttribute("href") === kept.href); if (visible(a)) a.focus({preventScroll: true}); }
    return;
  }
  const a = [...page.querySelectorAll(GAME_LINK)].find(x => x.getAttribute("href") === wanted.href);
  if (!visible(a)) { if (++wanted.tries > 6) wanted = null; return; }   // an async page fills in after its skeleton
  kept = {href: wanted.href, until: performance.now() + 1000};
  wanted = null;
  const b = a.getBoundingClientRect();
  if (b.top < 70 || b.bottom > window.innerHeight - 8) a.scrollIntoView({block: "center"});
  a.focus({preventScroll: true});
  if (live()) a.animate([{boxShadow: "0 0 0 1px rgba(191,228,255,.9),0 0 0 5px rgba(191,228,255,.16)"}, {boxShadow: "0 0 0 1px rgba(191,228,255,0),0 0 0 12px rgba(191,228,255,0)"}], {duration: 900, easing: "ease-out"});
}
/** True while a return to the opening row is still waiting for that row to be drawn (the page heading should not take focus). */
export const returning = () => !!wanted;

// ------------------------------------------------------------------ a disclosure unfolds
// Opening a "more" section (a details element) lets its body ease down into place. Only a click does this: a section that is drawn
// already open is simply there.
document.addEventListener("click", e => {
  const d = e.target instanceof Element && e.target.closest("summary")?.parentElement;
  if (!d || !live()) return;
  requestAnimationFrame(() => { if (d.open) for (const c of d.children) if (c.tagName !== "SUMMARY") c.animate([{opacity: 0, transform: "translateY(-6px)"}, {opacity: 1, transform: "none"}], {duration: 240, easing: OUT}); });
});
