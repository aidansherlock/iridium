// The notice pages rise into place the way the landing page does: same distance, timing and stagger, and the same Motion
// setting (on unless the desk's Motion is set to reduced, or to auto on a device that asks for less). Without this script
// every page reads as it is.
(function () {
  "use strict";
  var prefs = {};
  try { prefs = JSON.parse(localStorage.getItem("iridium.prefs") || "{}") || {}; } catch (e) {}
  var still = prefs.motion === "reduced" || (prefs.motion === "auto" && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  if (still || !("IntersectionObserver" in window)) return;
  function settle(e) { if (e.target === this && e.propertyName === "opacity") { this.classList.remove("rv", "in"); this.style.removeProperty("--d"); this.removeEventListener("transitionend", settle); } }
  var seen = new IntersectionObserver(function (entries) {
    entries.forEach(function (en) { if (en.isIntersecting) { en.target.classList.add("in"); seen.unobserve(en.target); en.target.addEventListener("transitionend", settle); } });
  }, { rootMargin: "0px 0px -8% 0px" });
  Array.prototype.forEach.call(document.querySelectorAll(".top > *, .card, .card > *"), function (n, i) {
    n.classList.add("rv");
    n.style.setProperty("--d", Math.min(i, 7) * 70 + "ms");
    seen.observe(n);
  });
})();
