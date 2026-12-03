// A plain script, not a module, on purpose. The app is one entry script (app.js) that imports about 56 others; if any one
// of them does not arrive, none of them runs, the intro stays up and nothing says why. This file imports nothing, so it
// still runs. It reloads the page once by itself; if that load fails too, it says so and offers a Reload button.
// It only hears a script that did not arrive. A script that arrived and then threw is a bug, and a reload would not help.
(function () {
  var KEY = "iridium.loadguard";                          // set while the one automatic reload is in flight; cleared by a good load
  var entry = document.querySelector('script[type="module"]');
  var failed = false;
  if (!entry) return;
  entry.addEventListener("error", function () {
    failed = true;
    try {
      if (!sessionStorage.getItem(KEY)) { sessionStorage.setItem(KEY, "1"); location.reload(); return; }
    } catch (e) {}                                        // no session storage: no automatic reload, so it can never loop
    var manual = function () { location.reload(); };   // the person's own retry, from either place the message can appear
    var intro = document.getElementById("intro");
    var line = document.getElementById("intro-telemetry");
    var button = document.getElementById("intro-skip");
    var sound = document.getElementById("intro-sound");
    if (!intro || !line || !button) {                     // the opening mark is already gone (seen this session, switched off, reduced motion): say it on the page itself
      var page = document.getElementById("page");
      if (!page) return;
      page.innerHTML = '<div class="errbox" role="alert">The desk did not finish loading. Reload to try again. <button type="button" class="btn ghost sm" id="loadguard-reload">Reload</button></div>';
      var again = document.getElementById("loadguard-reload");
      again.onclick = manual;
      again.focus();
      return;
    }
    intro.removeAttribute("aria-hidden");
    intro.classList.add("still");                         // the finished mark and its two lines, no motion
    line.textContent = "The desk did not finish loading. Reload to try again.";
    if (sound) sound.hidden = true;
    button.textContent = "Reload";
    button.setAttribute("aria-label", "Reload the page");
    button.onclick = manual;
    button.focus();
  });
  window.addEventListener("load", function () {
    if (!failed) { try { sessionStorage.removeItem(KEY); } catch (e) {} }
  });
})();
