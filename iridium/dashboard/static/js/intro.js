// ============================================================================
// The Iridium Reveal: the loading screen, played once per fresh launch of the app (a new tab or window), never on
// reloads, navigation, filtering or scans. About 3.7 s: a concentrated glow forms where the mark will be; a point of
// light traces the bar from foot to head, revealing the mark behind it; the light settles into the detached white point;
// one highlight sweeps the completed mark; IRIDIUM rises in beneath it; the composition holds, then dissolves into the
// application, which has been loading underneath the whole time.
//
// Playback: the sequence starts only once the overlay is visible and painted (two animation frames, after the wordmark's
// font is ready); every animated element is reset and the CSS keyframes and the SVG light start on one clock, on the first
// play and on every replay; the dissolve is triggered by the end of the last keyframe (the glow), with a timeout only as a
// recovery; a hidden tab pauses the reveal and resumes when it is shown again; the app underneath is inert until the end;
// Skip is focused, so Enter, Space or Escape skips. Reduced motion (the system preference by default, or Motion set to Reduced
// in Settings; Full overrides the system) shows the finished composition with a gentle fade instead. The recovery timer only
// counts while the tab is visible: hiding the tab pauses the reveal AND its timers, so a long absence resumes where it left off.
// Settings has Play On Launch and Replay.
// ============================================================================
import {prefs, reducedMotion} from "./core.js";
const FADE = 400;                 // the dissolve into the application (matches #intro's opacity transition)
const RECOVERY = 5200;            // if the end-of-animation event never arrives (an unusual browser), the overlay still leaves
const STILL_HOLD = 1100;          // reduced motion: how long the finished composition stays after its fade-in
const PLAYED = "iridium.intro.played";   // per tab/window: a fresh launch plays, a reload does not

let markup = null;                // the intro's own HTML, kept so it can be replayed
let state = null;                 // the running playback: timers and listeners to clean up
let doneResolve = null; const donePromise = new Promise(r => { doneResolve = r; });
/** Resolves once the intro has left (or at once when there is none): dialogs and focus changes wait for it. */
export const introDone = () => donePromise;

function cleanup() {
  if (!state) return;
  clearTimeout(state.timer); clearTimeout(state.hold); cancelAnimationFrame(state.raf); clearTimeout(state.recovery);
  document.removeEventListener("visibilitychange", state.onVis);
  document.removeEventListener("keydown", state.onKey, true);
  state = null;
}
function end(el) {
  if (!el || !el.isConnected) return;
  cleanup();
  el.classList.add("out"); el.setAttribute("aria-hidden", "true");
  setTimeout(() => { el.remove(); for (const id of ["app", "bottom-nav"]) document.getElementById(id)?.removeAttribute("inert"); doneResolve(); }, FADE + 50);   // the dissolve, then the app is live
}
function pause(el, svg) {
  el.classList.add("paused"); try { svg && svg.pauseAnimations(); } catch (e) {}
  if (state && state.recovery) { clearTimeout(state.recovery); state.recoveryLeft = Math.max(0, state.recoveryLeft - (performance.now() - state.recoveryStarted)); state.recovery = null; }
}
function resume(el, svg) {
  el.classList.remove("paused"); try { svg && svg.unpauseAnimations(); } catch (e) {}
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
  const reduced = reducedMotion();                   // system preference unless Settings says Full or Reduced
  const svg = el.querySelector("svg.mark");
  const glow = el.querySelector(".glow"), stage = el.querySelector(".stage");
  el.classList.remove("run", "out", "paused", "still"); el.removeAttribute("aria-hidden");
  for (const id of ["app", "bottom-nav"]) document.getElementById(id)?.setAttribute("inert", "");
  let skip = el.querySelector(".skip");
  if (!skip) { skip = document.createElement("button"); skip.type = "button"; skip.className = "skip"; skip.textContent = "Skip"; skip.setAttribute("aria-label", "Skip the intro"); el.appendChild(skip); }
  skip.onclick = () => end(el);
  state = {timer: null, hold: null, raf: null, recovery: null, recoveryLeft: null, recoveryStarted: 0};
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
    glow.addEventListener("animationend", () => end(el), {once: true});   // the glow is the last keyframe to finish: it includes the hold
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
  const forced = location.hash.includes("intro=1");
  let played = false; try { played = sessionStorage.getItem(PLAYED) === "1"; sessionStorage.setItem(PLAYED, "1"); } catch (e) {}
  if (!forced && (played || prefs().intro === "off")) { el.remove(); doneResolve(); return; }
  play(el);
}
export function replayIntro() {
  if (!markup) return;
  const old = document.getElementById("intro"); if (old) { cleanup(); old.remove(); }
  document.body.insertAdjacentHTML("afterbegin", markup);
  play(document.getElementById("intro"));
}
