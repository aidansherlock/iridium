// ============================================================================
// The Iridium Reveal: the loading screen, played once per tab session (the first load in a tab or window; a refresh after that
// goes straight to the desk), never on navigation inside the app, filtering or scans. Replay in Settings and #intro=1 always play it. About 4.2 s: from darkness a low, concentrated glow forms where the mark will be; a
// point of light traces the bar from foot to head, revealing the mark behind it; the light settles into the detached white
// point; IRIDIUM appears in its final place, centred beneath the mark, through a mask that opens from the mark's centreline
// with its right edge leading; once everything is still, slash, dot and wordmark light up together, once; the finished logo
// holds for half a second and dissolves into the application, which has been loading underneath the whole time. The startup
// cue (static/audio/intro-cue.m4a, 4.1 s audible) starts with the picture at its recorded level and is left to finish when
// the reveal ends on its own, so its tail rings out over the first moment of the app; Skip, Replay, hiding the tab and the
// recovery timeout stop it. A browser that does not allow sound before the first click plays the reveal silently.
//
// Playback: the sequence starts only once the overlay is visible and painted (two animation frames, after the wordmark's
// font is ready); every animated element is reset and everything, the point of light included, runs on the CSS keyframes' one
// clock, on the first play and on every replay; the dissolve is triggered by the end of the last keyframe (the glow), with a timeout only as a
// recovery; a hidden tab pauses the reveal and resumes when it is shown again; the app underneath is inert until the end;
// Skip is focused, so Enter, Space or Escape skips. Reduced motion (Motion set to Reduced in Settings, or set to System on a
// machine that asks for less motion; Full, the default, plays the reveal) skips the intro entirely: the app is simply there. The recovery timer only
// counts while the tab is visible: hiding the tab pauses the reveal AND its timers, so a long absence resumes where it left off.
// Settings has Play On Launch and Replay.
// ============================================================================
import {prefs, setPref, reducedMotion, toast} from "./core.js";
const SESSION = "iridium.intro.session";   // set once the reveal has been offered in this tab: a refresh does not replay it
const soundOn = () => prefs().introSound === true;   // the cue is a choice, off until the reader turns it on (WCAG 1.4.2: no sound that starts by itself without a control)
let telemetry = "";               // the readiness line under the wordmark, once the desk's state is known
/** One line under the wordmark that says the desk is ready (app.js calls it when status and board have loaded). */
export function updateIntroTelemetry(text) { telemetry = String(text || ""); const t = document.getElementById("intro-telemetry"); if (t && telemetry) t.textContent = telemetry; }
const FADE = 300;                 // the dissolve into the application (matches #intro's opacity transition)
const RECOVERY = 6800;            // failure only: if the end-of-animation event never arrives (an unusual browser), the overlay still leaves
const CUE = "/static/audio/intro-cue.m4a", CUE_LEAD = 0.23;   // the cue as recorded opens with 0.23 s of silence; starting past it keeps the sound on the picture's clock
const STILL_HOLD = 1100;          // reduced motion: how long the finished composition stays after its fade-in

let markup = null;                // the intro's own HTML, kept so it can be replayed
let state = null;                 // the running playback: timers and listeners to clean up
let cue = null;                   // the startup sound; null until a reveal with motion is about to play
function cueMake() { if (cue) return; try { cue = new Audio(CUE + "#t=" + CUE_LEAD); cue.preload = "auto"; cue.volume = 1; } catch (e) { cue = null; } }
function cuePlay() { if (!cue || !soundOn()) return; try { const p = cue.play(); if (p && p.catch) p.catch(() => {}); } catch (e) {} }   // blocked before the first click in some browsers: the reveal then runs silent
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
function pause(el) {
  el.classList.add("paused"); cueStop();
  if (state && state.recovery) { clearTimeout(state.recovery); state.recoveryLeft = Math.max(0, state.recoveryLeft - (performance.now() - state.recoveryStarted)); state.recovery = null; }
}
function resume(el) {
  el.classList.remove("paused"); if (el.classList.contains("run") && cue && !cue.ended) cuePlay();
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
  const glow = el.querySelector(".glow"), stage = el.querySelector(".stage");
  // The mark is already running from the inline start (first paint, before this module arrives). Taking .run off and putting it back restarts the clock, which is the hitch on a slow open. Replay does not set the flag, so it still starts clean.
  const live = window.__irIntroGo === true;
  window.__irIntroGo = false;
  if (!live) el.classList.remove("run", "out", "paused", "still");
  el.removeAttribute("aria-hidden");
  for (const id of ["app", "bottom-nav"]) document.getElementById(id)?.setAttribute("inert", "");
  let skip = el.querySelector("#intro-skip") || el.querySelector(".skip:not(#intro-sound)");
  if (!skip) { skip = document.createElement("button"); skip.type = "button"; skip.className = "skip"; skip.textContent = "Skip"; skip.setAttribute("aria-label", "Skip the intro"); el.appendChild(skip); }
  skip.onclick = () => end(el);
  const tl = el.querySelector("#intro-telemetry"); if (tl && telemetry) tl.textContent = telemetry;
  const snd = el.querySelector("#intro-sound");
  const paint = () => { if (snd) { snd.setAttribute("aria-pressed", String(soundOn())); snd.textContent = soundOn() ? "Sound On" : "Sound Off"; } };
  paint();
  if (snd) snd.onclick = () => {
    setPref("introSound", !soundOn()); paint();
    if (soundOn()) { cueMake(); if (cue && el.classList.contains("run")) { try { cue.currentTime = CUE_LEAD; } catch (e) {} cuePlay(); } }
    else if (cue) { try { cue.pause(); cue.currentTime = 0; } catch (e) {} }
  };
  state = {timer: null, hold: null, raf: null, recovery: null, recoveryLeft: null, recoveryStarted: 0};
  if (!reduced && soundOn()) cueMake();   // fetched while the fonts settle, so it can start with the picture; never fetched while sound is off
  state.onKey = e => { if (!el.isConnected) return;
    if (e.target === snd && (e.key === "Enter" || e.key === " ")) { e.stopPropagation(); return; }   // on the sound control those keys press it; Escape still leaves
    if (["Escape", "Enter", " "].includes(e.key)) { e.preventDefault(); end(el); } e.stopPropagation(); };   // the app underneath gets no keys while the reveal is up
  document.addEventListener("keydown", state.onKey, true);
  state.onVis = () => { if (document.hidden) pause(el); else resume(el); };
  document.addEventListener("visibilitychange", state.onVis);

  const start = () => {
    if (!state || !el.isConnected) return;
    if (document.hidden) { state.timer = setTimeout(start, 250); return; }   // a background tab: wait until it is shown, then play from the beginning
    if (reduced) {
      el.classList.add("still");
      stage.addEventListener("animationend", () => { if (state) state.hold = setTimeout(() => end(el), STILL_HOLD); }, {once: true});
      state.recoveryLeft = RECOVERY; armRecovery(el);
      skip.focus({preventScroll: true});
      return;
    }
    // reset: every keyframe, the point of light's included, restarts when .run is applied. A reveal that began at first paint keeps the clock it already has.
    if (!live) { void el.offsetWidth; el.classList.add("run"); }
    if (cue) { try { cue.currentTime = CUE_LEAD; } catch (e) {} cuePlay(); }                 // the cue and the keyframes start together
    const finish = () => end(el, true);
    glow.addEventListener("animationend", finish, {once: true});   // the glow is the last keyframe to finish: it includes the hold
    if (live && typeof glow.getAnimations === "function") { const anims = glow.getAnimations(); if (anims.length && anims.every(a => a.playState === "finished")) finish(); }   // the modules arrived after the reveal had already ended
    state.recoveryLeft = RECOVERY; armRecovery(el);
    skip.focus({preventScroll: true});
  };
  if (live && !reduced) { start(); return; }   // the clock is already running; attaching the end must not wait out the font timeout
  const ready = document.fonts && document.fonts.ready ? Promise.race([document.fonts.ready, new Promise(r => setTimeout(r, 300))]) : Promise.resolve();
  ready.then(() => { if (!state) return; state.raf = requestAnimationFrame(() => { state.raf = requestAnimationFrame(start); }); });
}
export function maybeIntro() {
  const el = document.getElementById("intro");
  if (!el) { doneResolve(); return; }
  markup = el.outerHTML;
  // One reveal per tab session: this runs once at boot, so a route change can never replay it, and a refresh in a tab that
  // has already been offered the reveal goes straight to the desk (the app is never made inert for it). #intro=1 and Replay play it on demand.
  const forced = location.hash.includes("intro=1");
  let seen = false; try { seen = sessionStorage.getItem(SESSION) === "1"; sessionStorage.setItem(SESSION, "1"); } catch (e) {}
  if (!forced && (prefs().intro === "off" || reducedMotion() || seen)) { el.remove(); doneResolve(); return; }   // off, Motion reduced, or already seen in this tab: straight to the app
  play(el);
}
export function replayIntro() {
  if (!markup) return;
  if (reducedMotion()) { toast("Motion is set to Reduced, so the intro is skipped. Set Motion to Full to play it."); return; }
  const old = document.getElementById("intro"); if (old) { cleanup(); old.remove(); }
  document.body.insertAdjacentHTML("afterbegin", markup);
  play(document.getElementById("intro"));
}
