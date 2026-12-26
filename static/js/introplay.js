// The intro video (static/video/intro.mp4). A plain script, not a module, on purpose: it runs with the first paint, before
// the app's modules arrive, and it leaves by itself, so a module that never arrives cannot keep the video over the page.
// If this file itself never arrives, loadguard.js takes the plate off the page (it sees that window.irIntroDone is missing).
// Shown once per browser tab. Never shown with motion set to Reduced, with the intro switched off, or again in the same tab.
// Sound: the browser decides. Play is asked for with sound. A browser refuses that when the page was opened without a click
// (a typed address, a bookmark, a reload), and the video then plays muted. Reached by a click on a link of this site, it
// plays with sound. No click is ever faked. While the video plays muted, the person's first real click or key press anywhere
// (not Skip, not Escape) starts it again from the beginning with sound: that press is what the browser was waiting for.
(function () {
  var KEY = "iridium.intro.session";                      // set once the video has been offered in this tab: a refresh does not replay it
  var FADE = 300;                                         // matches #intro's opacity transition
  var SLOW = 2500;                                        // no first frame by then: the desk is not kept waiting for a video
  var HARD = 4500;                                        // the video is 2.95 s; if its end is never heard, the overlay still leaves
  var el = document.getElementById("intro"), v = document.getElementById("intro-video"), skip = document.getElementById("intro-skip");
  var done; window.irIntroDone = new Promise(function (r) { done = r; });
  var leaving; window.irIntroLeaving = new Promise(function (r) { leaving = r; });      // the plate has begun to fade: what must be on the desk when it shows (the first-run dialog) is put there now
  if (!el || !v || !skip) { if (el) el.remove(); leaving(); done(); return; }
  var forced = location.hash.indexOf("intro=1") !== -1;
  var prefs = {};
  try { prefs = JSON.parse(localStorage.getItem("iridium.prefs") || "{}"); } catch (e) {}
  var motion = prefs.motion === "auto" || prefs.motion === "full" || prefs.motion === "reduced" ? prefs.motion : "full";
  var reduced = motion === "reduced" || (motion === "auto" && matchMedia("(prefers-reduced-motion: reduce)").matches);
  var seen = false;
  try { seen = sessionStorage.getItem(KEY) === "1"; } catch (e) {}
  if (!forced && (prefs.intro === "off" || reduced || seen)) { el.remove(); leaving(); done(); return; }
  try { sessionStorage.setItem(KEY, "1"); } catch (e) {}
  var over = false, started = false, timers = [], quiet = false;      // quiet: the browser refused sound and the video is playing muted
  function under(inert) {                                 // the app under the video takes no focus while it plays
    ["app", "bottom-nav"].forEach(function (id) { var n = document.getElementById(id); if (n) { if (inert) n.setAttribute("inert", ""); else n.removeAttribute("inert"); } });
  }
  function end() {
    if (over) return;
    over = true;
    timers.forEach(clearTimeout);
    try { v.pause(); } catch (e) {}
    el.classList.add("out"); leaving();
    setTimeout(function () { document.removeEventListener("keydown", onKey, true); el.remove(); var m = document.getElementById("modal-root"); if (!m || !m.childElementCount) under(false); done(); }, FADE);      // a dialog opened as the plate left keeps the app inert
  }
  function onKey(e) {                                     // no key reaches the app under the video (Ctrl+K opened the command menu there); Tab and Enter still work on Skip
    e.stopImmediatePropagation();
    if (e.key === "Escape") { e.preventDefault(); end(); } else wake(e);
  }
  function wake(e) {                                      // a real press while the video is muted: play it again from the start, with sound
    if (over || !quiet || e.target === skip || !e.isTrusted) return;
    quiet = false;
    timers.forEach(clearTimeout);
    timers = [setTimeout(end, HARD)];
    v.muted = false;
    try { v.currentTime = 0; } catch (x) {}
    var r = v.play();
    if (r && r.catch) r.catch(function () { v.muted = true; var s = v.play(); if (s && s.catch) s.catch(end); });      // still refused: carry on muted
  }
  document.addEventListener("click", wake, true);
  v.addEventListener("ended", end);
  v.addEventListener("error", end);
  v.addEventListener("playing", function () { if (!started) { started = true; timers.push(setTimeout(end, HARD)); } });
  skip.addEventListener("click", end);
  document.addEventListener("keydown", onKey, true);
  document.addEventListener("DOMContentLoaded", function () { if (!over) under(true); });
  timers.push(setTimeout(function () { if (!started) end(); }, SLOW));
  v.src = "../static/video/intro.mp4";
  var p;
  try { p = v.play(); } catch (e) { end(); return; }
  if (p && p.catch) p.catch(function () {                 // sound refused: the same video, muted
    if (over) return;                                     // already left (Skip, Escape, the slow limit): nothing to play
    v.muted = true; quiet = true;
    var q = v.play();
    if (q && q.catch) q.catch(end);                       // muted play refused too (data saver, low power): no intro
  });
})();
