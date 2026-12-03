// ============================================================================
// sheets: how dialogs, drawers and bottom sheets arrive and leave, and the drag that dismisses a sheet on a phone.
//
// Arriving is a short Web Animations move (transform and opacity only). Leaving never delays the app: the dialog is taken out of
// its root at once, exactly as before, and what the eye follows is that same element handed to a layer of its own, where it
// finishes moving and is removed. So every "is a dialog open?" check stays true to the moment, and anything opened in the middle
// simply appears over the one that is leaving.
//
// On a phone a drawer (the pick detail, a bet's context) and the Filters sheet follow the finger from their header: one pixel of
// travel per pixel of finger. On release the flick is projected forward (where would it come to rest?) and the sheet goes to
// whichever of open or closed is nearer that point, so a quick flick closes it from near the top and a slow pull has to pass the
// middle. Every movement of a sheet is one spring (position and velocity): arriving, settling back and closing. It starts from
// where the sheet is on screen at the speed it is moving, so a sheet can be caught at any moment, mid-arrival, mid-settle or
// mid-close, and taken the other way. Critically damped as a rule; a little bounce only when a real flick sent it back open.
//
// The movement plays only with Settings > Motion on Full (html[data-motion="full"]); what happens with Motion reduced is at the
// end of this file. The drag still works with Motion reduced: it is the control, not decoration; only the release is instant.
// ============================================================================
const root = document.documentElement;
const motionOn = () => root.dataset.motion === "full";
const OUT = "cubic-bezier(.22,1,.36,1)";
const IN = "cubic-bezier(.64,0,.78,0)";                          // OUT mirrored: what arrives on OUT leaves on IN, back along the same path
// Where things come from. A dialog grows out of the control that asked for it and goes back to it: the press that opened it,
// else the control that had focus (a key press), else its own centre.
const press = {x: 0, y: 0, t: -1e9};
document.addEventListener("pointerdown", e => { press.x = e.clientX; press.y = e.clientY; press.t = performance.now(); }, {capture: true, passive: true});
/** Set `surface`'s transform origin to where it was asked for. `from` names the control when the caller knows it. */
export function anchor(surface, from = null) {
  let x, y;
  const mid = el => { const b = el.getBoundingClientRect(); if (b.width) { x = b.left + b.width / 2; y = b.top + b.height / 2; } };
  if (from) mid(from);
  else if (performance.now() - press.t < 800) { x = press.x; y = press.y; }
  else if (document.activeElement && document.activeElement !== document.body) mid(document.activeElement);
  const r = surface.getBoundingClientRect();
  surface.style.transformOrigin = x == null ? "" : `${Math.round(x - r.left)}px ${Math.round(y - r.top)}px`;
}
const GROW = [{transform: "scale(.96)", opacity: 0}, {transform: "none", opacity: 1}];
/** A surface arrives from its origin (see anchor): it grows out of it. The matching exit is dialogOut(). */
export function grow(surface, from = null) { if (!motionOn() || document.hidden) return; anchor(surface, from); surface.animate(GROW, {duration: 200, easing: OUT}); }
const phone = () => matchMedia("(max-width: 1023px)").matches;
const isSheet = el => el.matches(".modal.sheet") || (el.matches(".drawer") && phone());   // moves vertically; a desktop drawer moves sideways
let dismiss = () => {};
/** core.js says how a dialog is closed ("modal" or "drawer"); this module never reaches into the app's state itself. */
export const onDismiss = fn => { dismiss = fn; };

// ------------------------------------------------------------------ a spring: position and velocity, so a release carries on from the finger
const springs = new WeakMap();
// Apple's two parameters: the damping ratio (1 = no overshoot) and the response in seconds (how quickly it gets there).
const SOFT = {damping: 1, response: 0.3};                        // open, close, settle: graceful, no bounce
const FLICK = {damping: 0.8, response: 0.3};                     // a little bounce, only when a flick carried it
function spring(el, from, to, v0, apply, done, kind = SOFT) {
  stop(el);
  const w = 2 * Math.PI / kind.response, K = w * w, C = 2 * kind.damping * w;
  let x = from, v = v0, last = performance.now(), raf = 0, guard = 0;
  const me = {cancel() { cancelAnimationFrame(raf); clearTimeout(guard); if (springs.get(el) === me) springs.delete(el); }, get v() { return v; }};
  const end = () => { me.cancel(); apply(to); done && done(); };
  const step = now => {
    let dt = Math.min(0.064, (now - last) / 1000); last = now;
    for (; dt > 0; dt -= 0.004) { const h = Math.min(0.004, dt); v += (-K * (x - to) - C * v) * h; x += v * h; }   // small equal steps: the same curve at any frame rate
    if (Math.abs(x - to) < 0.5 && Math.abs(v) < 12) return end();
    apply(x);
    if (springs.get(el) === me) raf = requestAnimationFrame(step);   // apply may have handed the element on (a closing sheet near the end of its travel)
  };
  springs.set(el, me);
  raf = requestAnimationFrame(step);
  guard = setTimeout(end, 900);                                   // frames can stop (a hidden tab): the end state still arrives
}
function stop(el) { const s = springs.get(el); if (s) s.cancel(); for (const a of el.getAnimations()) a.cancel(); }
/** The speed a spring is moving the element at right now (px/s), or 0. */
const speedOf = el => { const s = springs.get(el); return s ? s.v : 0; };
/** Where a flick released at `v` px/s would come to rest, as far again (scroll deceleration; from Apple's fluid-interfaces sample). */
const project = (v, rate = 0.998) => (v / 1000) * rate / (1 - rate);
/** Past a boundary the element follows less and less: resistance instead of a hard stop. */
const rubber = (over, dim, c = 0.55) => (over * dim * c) / (dim + c * Math.abs(over));
/** A modal sheet's scrim clears as the sheet goes down. */
const shade = (sheet, y) => { const bg = sheet.closest(".modal-bg"); if (bg) bg.style.backgroundColor = `rgba(3,6,12,${(0.7 * (1 - Math.min(1, Math.max(0, y) / (sheet.offsetHeight || 1)) * 0.8)).toFixed(3)})`; };
const yOf = el => { const m = getComputedStyle(el).transform; return m && m !== "none" ? new DOMMatrixReadOnly(m).m42 : 0; };
const setY = (el, y) => { el.style.transform = y ? `translateY(${y.toFixed(1)}px)` : ""; };

// ------------------------------------------------------------------ arriving and leaving, one kind of surface at a time
// A phone sheet, a desktop side drawer and a centred dialog each arrive and leave in their own pair of functions.
// `el` is the root's top element (a modal's backdrop, or the drawer itself), `dlg` the dialog inside it (or the same element),
// `p` what park() returned: where the dialog was (`y`), how opaque (`o`), and `gone`, which removes it when its exit is over.

// -- a phone sheet: up from the bottom edge, and out by it
function sheetIn(dlg) {
  const h = dlg.getBoundingClientRect().height || innerHeight;
  setY(dlg, h); spring(dlg, h, 0, 0, y => setY(dlg, y));          // on the one spring, so it can be caught from its first frame
}
function sheetOut(el, dlg, p, v) {
  const h = dlg.getBoundingClientRect().height || innerHeight;
  if (dlg !== el) el.animate([{opacity: p.o}, {opacity: 0}], {duration: 220, easing: "ease-in", fill: "forwards"});
  setY(dlg, p.y);
  spring(dlg, p.y, h + 24, Math.max(v, p.moving), x => setY(dlg, x), p.gone);      // the same spring, from where it is at the speed it has
}

// -- a desktop side drawer: in from the right
function drawerIn(dlg) {
  dlg.animate([{transform: "translateX(28px)", opacity: 0}, {transform: "none", opacity: 1}], {duration: 220, easing: OUT});
}
// -- a desktop side drawer: out to the right
function drawerOut(el, dlg, p) {
  dlg.animate([{transform: "none", opacity: 1}, {transform: "translateX(28px)", opacity: 0}], {duration: 180, easing: IN, fill: "forwards"}).finished.then(p.gone, p.gone);   // by the side it came in, on the mirrored curve
}

// -- a centred dialog: arriving
function dialogIn(dlg) {
  grow(dlg);                                                       // out of the control that asked for it
}
// -- a centred dialog: leaving
function dialogOut(el, dlg, p) {
  const surface = dlg === el ? (el.querySelector(".box") || el) : dlg;   // what shrinks back: the dialog, or the command menu's box inside its scrim
  if (surface !== el) surface.animate([...GROW].reverse(), {duration: 150, easing: IN, fill: "forwards"});   // back toward where it came from (its origin was set when it arrived)
  el.animate([{opacity: p.o}, {opacity: 0}], {duration: 150, easing: IN, fill: "forwards"}).finished.then(p.gone, p.gone);
}

/** Call when a dialog has just been put in its root (`rootEl` is #modal-root or #drawer-root). */
export function enter(rootEl) {
  if (document.hidden) return;
  const bg = rootEl.querySelector(".modal-bg"), dlg = rootEl.querySelector('[role="dialog"]');
  if (!dlg) return;
  if (!motionOn()) { fadeIn(bg || dlg); return; }
  if (bg) bg.animate([{opacity: 0}, {opacity: 1}], {duration: 160, easing: "ease-out"});
  if (isSheet(dlg)) sheetIn(dlg);
  else if (dlg.matches(".drawer")) drawerIn(dlg);
  else dialogIn(dlg);
}

let layer = null;
/** What is leaving is taken out of the app and parked on a layer of its own, where it finishes its exit and is removed. */
function park(el, dlg) {
  const y = yOf(dlg), o = Number(getComputedStyle(el).opacity), moving = speedOf(dlg);   // read before the spring is stopped
  stop(dlg); if (dlg !== el) stop(el);
  if (!layer) { layer = document.createElement("div"); layer.id = "leaving"; layer.setAttribute("aria-hidden", "true"); layer.inert = true; document.body.appendChild(layer); }
  el.querySelectorAll("[id]").forEach(x => x.removeAttribute("id")); el.removeAttribute("id");   // nothing in the app can find it any more
  el.querySelectorAll('[role="dialog"]').forEach(x => x.removeAttribute("role")); el.removeAttribute("role");
  layer.appendChild(el);
  const gone = () => el.remove();
  setTimeout(gone, 1000);
  return {y, o, gone, moving};
}
/** Call with a root's top element (the backdrop for a modal, the aside for a drawer) just before the root is emptied. The element
 *  is moved to its own layer and leaves from wherever it is. `v` is its downward speed in px/s when a drag let it go. */
export function leave(el, v = 0) {
  if (!el || document.hidden) return;
  const dlg = el.matches('[role="dialog"]') ? el : el.querySelector('[role="dialog"]');
  if (!dlg) return;
  if (!motionOn()) { fadeOut(el, park(el, dlg)); return; }
  const p = park(el, dlg);
  if (isSheet(dlg)) sheetOut(el, dlg, p, v);
  else if (dlg.matches(".drawer")) drawerOut(el, dlg, p);
  else dialogOut(el, dlg, p);
}

// ------------------------------------------------------------------ the drag
// The grip is a sheet's header: the detail panel's sticky head, a drawer's head, the Filters sheet's handle and title row.
const GRIP = "#drawer-root .drawer > .head, #drawer-root .drawer .lens > .lhead, #modal-root .modal.sheet > .grab, #modal-root .modal.sheet > .flex";
let g = null;
document.addEventListener("pointerdown", e => {
  if (g || (e.pointerType === "mouse" && e.button !== 0) || !(e.target instanceof Element)) return;
  const grip = e.target.closest(GRIP); if (!grip) return;
  const sheet = grip.closest(".modal.sheet, .drawer"); if (!sheet || !isSheet(sheet)) return;
  g = {sheet, id: e.pointerId, x0: e.clientX, y0: e.clientY, drag: false, base: 0, y: 0, trail: [], held: springs.has(sheet)};
  if (g.held) { g.y = yOf(sheet); stop(sheet); setY(sheet, g.y); }                   // a finger on a moving sheet stops it there, at once: it is caught, not chased
}, {passive: true});
document.addEventListener("pointermove", e => {
  if (!g || e.pointerId !== g.id) return;
  const dx = e.clientX - g.x0, dy = e.clientY - g.y0;
  if (!g.drag) {
    if (Math.abs(dx) > 10 && Math.abs(dx) > Math.abs(dy)) { g = null; return; }      // a sideways move belongs to the tabs
    if (Math.abs(dy) < 8) return;
    g.drag = true; g.base = yOf(g.sheet); stop(g.sheet);                             // picked up where it is, even mid-flight
    g.y0 = e.clientY; g.sheet.classList.add("dragging");
    try { g.sheet.setPointerCapture(e.pointerId); } catch (err) {}
  }
  const raw = g.base + (e.clientY - g.y0);
  g.y = raw >= 0 ? raw : -rubber(-raw, g.sheet.offsetHeight || innerHeight);        // above its resting place it rubber-bands
  setY(g.sheet, g.y); shade(g.sheet, g.y);
  g.trail.push([e.timeStamp, g.y]); while (g.trail.length > 2 && e.timeStamp - g.trail[0][0] > 100) g.trail.shift();
}, {passive: true});
function release(e) {
  if (!g || e.pointerId !== g.id) return;
  const {sheet, drag, y, trail, held} = g; g = null;
  if (!drag && !held) return;
  sheet.classList.remove("dragging");
  const a = trail[0], b = trail[trail.length - 1];
  const rested = !b || e.timeStamp - b[0] > 80;                                     // the finger stopped before it lifted: a pull, not a flick
  const v = !rested && a && b[0] > a[0] ? (b[1] - a[1]) / (b[0] - a[0]) * 1000 : 0; // px/s over the last tenth of a second of travel
  if (drag) swallowClick();                                                         // a sheet that was only held (a tap while it moved) keeps its click
  const h = sheet.offsetHeight || innerHeight, which = sheet.matches(".drawer") ? "drawer" : "modal";
  const closes = e.type === "pointerup" && y + project(v) > h / 2;                  // open or closed, whichever is nearer where the flick is heading
  const clear = () => { const bg = sheet.closest(".modal-bg"); if (bg) bg.style.backgroundColor = ""; };
  if (!motionOn()) { if (closes) { sheet._v = v; dismiss(which, sheet); } else { setY(sheet, 0); clear(); } return; }
  // Closing: the sheet stays live while it travels, so it can be caught and brought back. Once it is nearly gone (85% of the way) it
  // is handed to the leaving layer, which carries on from there at the same speed, and the page behind it answers again.
  if (closes) spring(sheet, y, h + 24, v, x => { setY(sheet, x); shade(sheet, x); if (x > h * 0.85) dismiss(which, sheet); });
  else spring(sheet, y, 0, v, x => { setY(sheet, x); shade(sheet, x); }, clear, Math.abs(v) > 500 ? FLICK : SOFT);
}
document.addEventListener("pointerup", release, {passive: true});
document.addEventListener("pointercancel", release, {passive: true});
/** The click that follows a drag belongs to the drag, not to the button under the finger. */
function swallowClick() {
  const eat = ev => { ev.stopPropagation(); ev.preventDefault(); off(); };
  const off = () => { document.removeEventListener("click", eat, true); clearTimeout(t); };
  const t = setTimeout(off, 350);
  document.addEventListener("click", eat, true);
}

// ------------------------------------------------------------------ Motion reduced
// With Motion reduced nothing slides, springs or scales: a dialog, drawer or sheet cross-fades in and out over a fifth of a second
// where it stands (opacity only). enter() and leave() take this path before anything else.
function fadeIn(el) { el.animate([{opacity: 0}, {opacity: 1}], {duration: 200, easing: "ease"}); }
function fadeOut(el, p) { el.animate([{opacity: p.o}, {opacity: 0}], {duration: 200, easing: "ease", fill: "forwards"}).finished.then(p.gone, p.gone); }
