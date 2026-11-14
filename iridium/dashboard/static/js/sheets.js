// ============================================================================
// sheets: how dialogs, drawers and bottom sheets arrive and leave, and the drag that dismisses a sheet on a phone.
//
// Arriving is a short Web Animations move (transform and opacity only). Leaving never delays the app: the dialog is taken out of
// its root at once, exactly as before, and what the eye follows is that same element handed to a layer of its own, where it
// finishes moving and is removed. So every "is a dialog open?" check stays true to the moment, and anything opened in the middle
// simply appears over the one that is leaving.
//
// On a phone a drawer (the pick detail, a bet's context) and the Filters sheet follow the finger from their header: one pixel of
// travel per pixel of finger. Let go past a third of the height, or with a downward flick, and it leaves from where it is at the
// speed it was moving; otherwise it springs back. A sheet caught in the middle of arriving or springing back is picked up where
// it is. Release is a spring (position and velocity), not a fixed-length tween, so it never restarts from rest.
//
// Plays only with Settings > Motion on Full (html[data-motion="full"]); with Motion reduced a sheet is simply there, and gone.
// The drag still works with Motion reduced: it is the control, not decoration; only the release is instant.
// ============================================================================
const root = document.documentElement;
const motionOn = () => root.dataset.motion === "full";
const OUT = "cubic-bezier(.22,1,.36,1)";
const phone = () => matchMedia("(max-width: 1023px)").matches;
const isSheet = el => el.matches(".modal.sheet") || (el.matches(".drawer") && phone());   // moves vertically; a desktop drawer moves sideways
let dismiss = () => {};
/** core.js says how a dialog is closed ("modal" or "drawer"); this module never reaches into the app's state itself. */
export const onDismiss = fn => { dismiss = fn; };

// ------------------------------------------------------------------ a spring: position and velocity, so a release carries on from the finger
const springs = new WeakMap();
function spring(el, from, to, v0, apply, done) {
  stop(el);
  let x = from, v = v0, last = performance.now(), raf = 0;
  const K = 380, C = 34;                                         // a little under critical damping: quick, with no visible bounce
  const end = () => { springs.delete(el); apply(to); done && done(); };
  const step = now => {
    const dt = Math.min(0.032, (now - last) / 1000); last = now;
    v += (-K * (x - to) - C * v) * dt; x += v * dt;
    if (Math.abs(x - to) < 0.5 && Math.abs(v) < 12) return end();
    apply(x); raf = requestAnimationFrame(step);
  };
  raf = requestAnimationFrame(step);
  const guard = setTimeout(end, 900);                             // frames can stop (a hidden tab): the end state still arrives
  springs.set(el, {cancel: () => { cancelAnimationFrame(raf); clearTimeout(guard); springs.delete(el); }});
}
function stop(el) { const s = springs.get(el); if (s) s.cancel(); for (const a of el.getAnimations()) a.cancel(); }
const yOf = el => { const m = getComputedStyle(el).transform; return m && m !== "none" ? new DOMMatrixReadOnly(m).m42 : 0; };
const setY = (el, y) => { el.style.transform = y ? `translateY(${y.toFixed(1)}px)` : ""; };

// ------------------------------------------------------------------ arriving
/** Call when a dialog has just been put in its root (`rootEl` is #modal-root or #drawer-root). */
export function enter(rootEl) {
  if (!motionOn() || document.hidden) return;
  const bg = rootEl.querySelector(".modal-bg"), dlg = rootEl.querySelector('[role="dialog"]');
  if (!dlg) return;
  if (bg) bg.animate([{opacity: 0}, {opacity: 1}], {duration: 160, easing: "ease-out"});
  if (isSheet(dlg)) dlg.animate([{transform: "translateY(100%)"}, {transform: "none"}], {duration: 460, easing: "cubic-bezier(.32,.72,0,1)"});   // steep at the start, a long gentle settle: an edge-attached sheet
  else if (dlg.matches(".drawer")) dlg.animate([{transform: "translateX(28px)", opacity: 0}, {transform: "none", opacity: 1}], {duration: 220, easing: OUT});
  else dlg.animate([{transform: "translateY(8px)"}, {transform: "none"}], {duration: 180, easing: OUT});
}

// ------------------------------------------------------------------ leaving
let layer = null;
/** Call with a root's top element (the backdrop for a modal, the aside for a drawer) just before the root is emptied. The element
 *  is moved to its own layer and leaves from wherever it is. `v` is its downward speed in px/s when a drag let it go. */
export function leave(el, v = 0) {
  if (!el || !motionOn() || document.hidden) return;
  const dlg = el.matches('[role="dialog"]') ? el : el.querySelector('[role="dialog"]');
  if (!dlg) return;
  const y = yOf(dlg), o = Number(getComputedStyle(el).opacity);
  stop(dlg); if (dlg !== el) stop(el);
  if (!layer) { layer = document.createElement("div"); layer.id = "leaving"; layer.setAttribute("aria-hidden", "true"); layer.inert = true; document.body.appendChild(layer); }
  el.querySelectorAll("[id]").forEach(x => x.removeAttribute("id")); el.removeAttribute("id");   // nothing in the app can find it any more
  el.querySelectorAll('[role="dialog"]').forEach(x => x.removeAttribute("role")); el.removeAttribute("role");
  layer.appendChild(el);
  const gone = () => el.remove();
  if (isSheet(dlg)) {
    const h = dlg.getBoundingClientRect().height || innerHeight;
    if (dlg !== el) el.animate([{opacity: o}, {opacity: 0}], {duration: 220, easing: "ease-in", fill: "forwards"});
    setY(dlg, y);
    if (v > 0 || y > 0) spring(dlg, y, h + 24, Math.max(v, 900), x => setY(dlg, x), gone);      // carried on from the finger
    else dlg.animate([{transform: "none"}, {transform: "translateY(100%)"}], {duration: 220, easing: "cubic-bezier(.4,0,1,1)", fill: "forwards"}).finished.then(gone, gone);
  } else if (dlg.matches(".drawer")) dlg.animate([{transform: "none", opacity: 1}, {transform: "translateX(28px)", opacity: 0}], {duration: 150, easing: "ease-in", fill: "forwards"}).finished.then(gone, gone);
  else el.animate([{opacity: o}, {opacity: 0}], {duration: 120, easing: "ease-in", fill: "forwards"}).finished.then(gone, gone);
  setTimeout(gone, 1000);
}

// ------------------------------------------------------------------ the drag
// The grip is a sheet's header: the detail panel's sticky head, a drawer's head, the Filters sheet's handle and title row.
const GRIP = "#drawer-root .drawer > .head, #drawer-root .drawer .lens > .lhead, #modal-root .modal.sheet > .grab, #modal-root .modal.sheet > .flex";
let g = null;
document.addEventListener("pointerdown", e => {
  if (g || (e.pointerType === "mouse" && e.button !== 0) || !(e.target instanceof Element)) return;
  const grip = e.target.closest(GRIP); if (!grip) return;
  const sheet = grip.closest(".modal.sheet, .drawer"); if (!sheet || !isSheet(sheet)) return;
  g = {sheet, id: e.pointerId, x0: e.clientX, y0: e.clientY, drag: false, base: 0, y: 0, trail: []};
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
  g.y = raw >= 0 ? raw : -Math.pow(-raw, 0.7);                                       // above its resting place it resists
  setY(g.sheet, g.y);
  const bg = g.sheet.closest(".modal-bg"); if (bg) bg.style.backgroundColor = `rgba(3,6,12,${(0.7 * (1 - Math.min(1, Math.max(0, g.y) / (g.sheet.offsetHeight || 1)) * 0.8)).toFixed(3)})`;
  g.trail.push([e.timeStamp, g.y]); while (g.trail.length > 2 && e.timeStamp - g.trail[0][0] > 100) g.trail.shift();
}, {passive: true});
function release(e) {
  if (!g || e.pointerId !== g.id) return;
  const {sheet, drag, y, trail} = g; g = null;
  if (!drag) return;
  sheet.classList.remove("dragging");
  const a = trail[0], b = trail[trail.length - 1];
  const rested = !b || e.timeStamp - b[0] > 80;                                     // the finger stopped before it lifted: a pull, not a flick
  const v = !rested && a && b[0] > a[0] ? (b[1] - a[1]) / (b[0] - a[0]) * 1000 : 0; // px/s over the last tenth of a second of travel
  swallowClick();
  const h = sheet.offsetHeight || innerHeight;
  if (e.type === "pointerup" && (v > 500 || (y > h * 0.3 && v > -200))) { sheet._v = v; dismiss(sheet.matches(".drawer") ? "drawer" : "modal", sheet); return; }
  const bg = sheet.closest(".modal-bg"); if (bg) bg.style.backgroundColor = "";
  if (motionOn()) spring(sheet, y, 0, v, x => setY(sheet, x)); else setY(sheet, 0);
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
