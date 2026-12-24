// A plain script, not a module, on purpose. The app is one entry script (app.js) that imports about 56 others; if any one
// of them does not arrive, none of them runs and nothing says why. This file imports nothing, so it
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
    var skip = document.getElementById("intro-skip");   // the intro video may still be up: it leaves now, so the message is not under it
    if (skip) skip.click();
    var page = document.getElementById("page");
    if (!page) return;
    page.innerHTML = '<div class="errbox" role="alert">The desk did not finish loading. Reload to try again. <button type="button" class="btn ghost sm" id="loadguard-reload">Reload</button></div>';
    var again = document.getElementById("loadguard-reload");
    again.onclick = manual;
    again.focus();
  });
  window.addEventListener("load", function () {
    if (!failed) { try { sessionStorage.removeItem(KEY); } catch (e) {} }
  });
})();
