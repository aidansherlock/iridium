// ============================================================================
// The Iridium Reveal: the loading screen, played once on every fresh load of the page (a new tab or window, and a refresh),
// never on navigation inside the app, filtering or scans. About 4.2 s: from darkness a low, concentrated glow forms where the mark will be; a
// point of light traces the bar from foot to head, revealing the mark behind it; the light settles into the detached white
// point; IRIDIUM appears in its final place, centred beneath the mark, through a mask that opens from the mark's centreline
// with its right edge leading; once everything is still, slash, dot and wordmark light up together, once; the finished logo
// holds for half a second and dissolves into the application, which has been loading underneath the whole time. The startup
// cue (static/audio/intro-cue.m4a, 4.1 s audible) starts with the picture at its recorded level and is left to finish when
// the reveal ends on its own, so its tail rings out over the first moment of the app; Skip, Replay, hiding the tab and the
// recovery timeout stop it. A browser that does not allow sound before the first click plays the reveal silently.
//
// Playback: the sequence starts only once the overlay is visible and painted (two animation frames, after the wordmark's
// font is ready); every animated element is reset and the CSS keyframes and the SVG light start on one clock, on the first
// play and on every replay; the dissolve is triggered by the end of the last keyframe (the glow), with a timeout only as a
// recovery; a hidden tab pauses the reveal and resumes when it is shown again; the app underneath is inert until the end;
// Skip is focused, so Enter, Space or Escape skips. Reduced motion (Motion set to Reduced in Settings, or set to System on a
// machine that asks for less motion; Full, the default, plays the reveal) shows the finished composition with a gentle fade instead. The recovery timer only
// counts while the tab is visible: hiding the tab pauses the reveal AND its timers, so a long absence resumes where it left off.
// Settings has Play On Launch and Replay.
// ============================================================================
import {prefs, reducedMotion} from "./core.js";
const FADE = 300;                 // the dissolve into the application (matches #intro's opacity transition)
const RECOVERY = 6800;            // failure only: if the end-of-animation event never arrives (an unusual browser), the overlay still leaves
const CUE = "/static/audio/intro-cue.m4a", CUE_LEAD = 0.23;   // the cue as recorded opens with 0.23 s of silence; starting past it keeps the sound on the picture's clock
const STILL_HOLD = 1100;          // reduced motion: how long the finished composition stays after its fade-in

let markup = null;                // the intro's own HTML, kept so it can be replayed
let state = null;                 // the running playback: timers and listeners to clean up
let cue = null;                   // the startup sound; null until a reveal with motion is about to play
function cuePlay() { if (!cue) return; try { const p = cue.play(); if (p && p.catch) p.catch(() => {}); } catch (e) {} }   // blocked before the first click in some browsers: the reveal then runs silent
function cueStop() { if (cue) { try { cue.pause(); } catch (e) {} } }
let doneResolve = null; const donePromise = new Promise(r => { doneResolve = r; });
/** Resolves once the intro has left (or at once when there is none): dialogs and focus changes wait for it. */
export const introDone = () => donePromise;

function cleanup(keepCue = false) {
  if (!state) return;
  clearTimeout(state.timer); clearTimeout(state.hold); cancelAnimationFrame(state.raf); clearTimeout(state.recovery); if (!keepCue) cueStop();
  document.removeEventListener("visibilitychange", state.onVis);
  document.removeEventListener("keydown", state.onKey, true);
  state = null;
}
/** Dismiss the overlay. `natural` is the reveal finishing by itself: the cue is then left to play out its last fraction of a second. */
function end(el, natural = false) {
  if (!el || !el.isConnected) return;
  cleanup(natural === true);
  el.classList.add("out"); el.setAttribute("aria-hidden", "true");
  setTimeout(() => { el.remove(); for (const id of ["app", "bottom-nav"]) document.getElementById(id)?.removeAttribute("inert"); doneResolve(); }, FADE + 50);   // the dissolve, then the app is live
}
function pause(el, svg) {
  el.classList.add("paused"); try { svg && svg.pauseAnimations(); } catch (e) {} cueStop();
  if (state && state.recovery) { clearTimeout(state.recovery); state.recoveryLeft = Math.max(0, state.recoveryLeft - (performance.now() - state.recoveryStarted)); state.recovery = null; }
}
function resume(el, svg) {
  el.classList.remove("paused"); try { svg && svg.unpauseAnimations(); } catch (e) {} if (el.classList.contains("run") && cue && !cue.ended) cuePlay();
  if (state && state.recoveryLeft != null && !state.recovery) armRecovery(el);
}
/** The recovery timeout is measured in VISIBLE time: it is armed when the reveal starts, suspended while the tab is hidden and resumed on return. */
function armRecovery(el) {
  if (!state) return;
  state.recoveryStarted = performance.now();
  state.recovery = setTimeout(() => end(el), state.recoveryLeft);
}

function play(el) {
  cleanup();
  const reduced = reducedMotion();                   // Settings > Motion: Full (the default) plays it; Reduced, or System on a reduced-motion machine, shows the still
  const svg = el.querySelector("svg.mark");
  const glow = el.querySelector(".glow"), stage = el.querySelector(".stage");
  el.classList.remove("run", "out", "paused", "still"); el.removeAttribute("aria-hidden");
  for (const id of ["app", "bottom-nav"]) document.getElementById(id)?.setAttribute("inert", "");
  let skip = el.querySelector(".skip");
  if (!skip) { skip = document.createElement("button"); skip.type = "button"; skip.className = "skip"; skip.textContent = "Skip"; skip.setAttribute("aria-label", "Skip the intro"); el.appendChild(skip); }
  skip.onclick = () => end(el);
  state = {timer: null, hold: null, raf: null, recovery: null, recoveryLeft: null, recoveryStarted: 0};
  if (!reduced) { try { cue = cue || new Audio(CUE + "#t=" + CUE_LEAD); cue.preload = "auto"; cue.volume = 1; } catch (e) { cue = null; } }   // fetched while the fonts settle, so it can start with the picture
  state.onKey = e => { if (!el.isConnected) return; if (["Escape", "Enter", " "].includes(e.key)) { e.preventDefault(); end(el); } e.stopPropagation(); };   // the app underneath gets no keys while the reveal is up
  document.addEventListener("keydown", state.onKey, true);
  state.onVis = () => { if (document.hidden) pause(el, svg); else resume(el, svg); };
  document.addEventListener("visibilitychange", state.onVis);

  const start = () => {
    if (!state || !el.isConnected) return;
    if (document.hidden) { state.timer = setTimeout(start, 250); return; }   // a background tab: wait until it is shown, then play from the beginning
    if (reduced) {
      el.classList.add("still");
      if (svg && svg.pauseAnimations) try { svg.pauseAnimations(); } catch (e) {}
      stage.addEventListener("animationend", () => { if (state) state.hold = setTimeout(() => end(el), STILL_HOLD); }, {once: true});
      state.recoveryLeft = RECOVERY; armRecovery(el);
      skip.focus({preventScroll: true});
      return;
    }
    // reset and synchronise: CSS keyframes restart when .run is applied, the SVG light restarts on the same clock
    void el.offsetWidth;
    if (svg && svg.setCurrentTime) { try { svg.unpauseAnimations(); svg.setCurrentTime(0); } catch (e) {} }
    el.classList.add("run");
    if (cue) { try { cue.currentTime = CUE_LEAD; } catch (e) {} cuePlay(); }                 // the cue and the keyframes start together
    glow.addEventListener("animationend", () => end(el, true), {once: true});   // the glow is the last keyframe to finish: it includes the hold
    state.recoveryLeft = RECOVERY; armRecovery(el);
    skip.focus({preventScroll: true});
  };
  const ready = document.fonts && document.fonts.ready ? Promise.race([document.fonts.ready, new Promise(r => setTimeout(r, 300))]) : Promise.resolve();
  ready.then(() => { if (!state) return; state.raf = requestAnimationFrame(() => { state.raf = requestAnimationFrame(start); }); });
}
export function maybeIntro() {
  const el = document.getElementById("intro");
  if (!el) { doneResolve(); return; }
  markup = el.outerHTML;
  // One reveal per page load: this runs once at boot, so a route change can never replay it. Earlier builds kept a per-tab
  // "played" flag (sessionStorage iridium.intro.played) that silenced every refresh; it is no longer read.
  const forced = location.hash.includes("intro=1");
  if (!forced && prefs().intro === "off") { el.remove(); doneResolve(); return; }
  play(el);
}
export function replayIntro() {
  if (!markup) return;
  const old = document.getElementById("intro"); if (old) { cleanup(); old.remove(); }
  document.body.insertAdjacentHTML("afterbegin", markup);
  play(document.getElementById("intro"));
}
