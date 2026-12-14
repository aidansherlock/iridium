// The landing page (/landing): a plain script, no module, no dependency. Everything on the page reads without it except the
// two parts drawn from data below (the demo receipts and the plan cards). All figures here are synthetic.
(function () {
  "use strict";
  var root = document.documentElement;
  // Motion follows the app's own Motion setting, as the desk does: on unless it is set to reduced, or to auto on a device that asks for less.
  var prefs = {};
  try { prefs = JSON.parse(localStorage.getItem("iridium.prefs") || "{}") || {}; } catch (e) {}
  var still = prefs.motion === "reduced" || (prefs.motion === "auto" && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  root.classList.toggle("lp-still", still);
  function $(id) { return document.getElementById(id); }
  function el(tag, cls, text) { var n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; }

  // ---- Plans: the one place plan data lives. Prices are planned, nothing is charged. Each tier is a card with its own
  // button; the seat button goes to the seat action under the cards.
  var PLANS = [
    { name: "Hydrogen", price: "$0", per: "", tag: "Free Tier", note: "Signals arrive 15 minutes late.", cta: "Open Live Demo", href: "demo/",
      points: ["The Whole Desk In Demo Mode, On Synthetic Data", "The Sealed Call Record, Losses Included", "Live Signals Shown 15 Minutes After They Are Made"] },
    { name: "Iridium", price: "$25", per: "/Month", tag: "The Desk, In Real Time", note: "Planned price.", cta: "Join the Beta", href: "#beta",
      points: ["The Market Scanner With No Delay", "Price Receipts And The Settlement Mismatch Guard", "Trade History Autopsy And The Bankroll Tracker"] },
    { name: "Osmium", price: "$50", per: "/Month", tag: "Full Depth", note: "Founder beta: first 50 seats $35/mo for 12 months.", cta: "Claim Founder Seat", href: "#beta",
      points: ["Everything in Iridium", "Discord And ntfy Alerts When A Scan Finds A Signal", "Maker Target Receipts And Cancel-Guard Alerts", "Combos Against Straight Markets In The Autopsy"] }
  ];
  var plans = $("lp-plans");
  if (plans) PLANS.forEach(function (p) {
    var card = el("article", "lp-plan"); card.setAttribute("data-plan", p.name.toLowerCase());
    card.appendChild(el("h3", "", p.name));
    card.appendChild(el("p", "tag", p.tag));
    var price = el("p", "amt", p.price);
    if (p.per) price.appendChild(el("small", "", p.per));
    card.appendChild(price);
    card.appendChild(el("p", "note", p.note));
    var ul = el("ul");
    p.points.forEach(function (t) { ul.appendChild(el("li", "", t)); });
    card.appendChild(ul);
    var a = el("a", "btn lp-big", p.cta);
    a.href = p.href;
    a.setAttribute("aria-label", p.cta + ": " + p.name);
    card.appendChild(a);
    plans.appendChild(card);
  });

  // ---- Demo: three synthetic contracts on one game. The reference is Pinnacle -120 / +102 with the margin removed (52.57%).
  // The Kalshi fee is the venue's rule: 7% x contracts x price x (1 - price), rounded up to the cent, once per order.
  var REF = 52.57, SIZE = 100;
  function kalshiFee(cents, n) { var p = cents / 100; return Math.ceil(0.07 * n * p * (1 - p) * 100 - 1e-9) / 100; }
  var CONTRACTS = [
    { venue: "Kalshi", side: "Harbor City To Win", ask: 49, depth: 240, fee: "kalshi" },
    { venue: "Kalshi", side: "Harbor City To Win, Two Cents Later", ask: 51, depth: 410, fee: "kalshi" },
    { venue: "Polymarket", side: "Harbor City To Win", ask: 50, depth: 180, fee: null }
  ];
  function cents(x) { return x.toFixed(2) + "¢"; }
  function signed(x) { return (x < 0 ? "−" : "+") + Math.abs(x).toFixed(2) + "¢"; }
  var board = $("lp-board"), receipt = $("lp-receipt");
  function show(i) {
    var c = CONTRACTS[i];
    Array.prototype.forEach.call(board.children, function (b, j) { b.setAttribute("aria-pressed", j === i ? "true" : "false"); });
    receipt.textContent = "";
    receipt.appendChild(el("h3", "", c.side));
    receipt.appendChild(el("p", "v", c.venue + " · Yes · " + SIZE + " Contracts · Synthetic"));
    var dl = el("dl");
    function line(k, v, tot) { var w = el("div", tot ? "tot" : ""); w.style.display = "contents"; w.appendChild(el("dt", "", k)); w.appendChild(el("dd", "", v)); dl.appendChild(w); }
    line("Venue Price", cents(c.ask));
    line("Pinnacle No-Vig Reference", REF.toFixed(2) + "%");
    line("Depth At This Price", c.depth + " Contracts");
    var status = el("p", "lp-status"), verdict = el("b", "lp-verdict");
    if (c.fee === "kalshi") {
      var fee = kalshiFee(c.ask, SIZE), each = fee / SIZE * 100, cost = c.ask + each, gap = REF - cost;
      line("Fee On The Order", "$" + fee.toFixed(2) + " (" + cents(each) + " Each)");
      line("All-In Cost", cents(cost), true);
      line("Gap To Reference After Fees", signed(gap), true);
      verdict.setAttribute("data-s", gap > 0 ? "pass" : "fail");
      verdict.textContent = gap > 0 ? "Positive Net Edge" : "Negative net edge";
      status.appendChild(verdict);
      status.appendChild(document.createTextNode(gap > 0 ? "Reference sits " + signed(gap) + " above your fee-adjusted cost. That's a price comparison. It doesn't predict the game." : "Before the fee the gap was " + signed(REF - c.ask) + ". The fee takes it below zero."));
    } else {
      line("Fee On The Order", "Unknown");
      line("All-In Cost", "Unknown", true);
      line("Gap To Reference After Fees", "Not computed", true);
      verdict.setAttribute("data-s", "unknown");
      verdict.textContent = "Unverified fee";
      status.appendChild(verdict);
      status.appendChild(document.createTextNode("No fee rate is on record for this market, so the order is not sized. An unknown fee is never treated as zero."));
    }
    receipt.appendChild(dl);
    receipt.appendChild(status);
    // the new receipt rises in, part by part; reading the width between the two class changes restarts the animation
    receipt.classList.remove("swap"); void receipt.offsetWidth; receipt.classList.add("swap");
  }
  if (board && receipt) {
    CONTRACTS.forEach(function (c, i) {
      var b = el("button", "lp-row");
      b.type = "button";
      b.appendChild(el("b", "", c.side));
      b.appendChild(el("span", "p", c.ask + "¢"));
      b.appendChild(el("span", "v", c.venue));
      b.addEventListener("click", function () { show(i); });
      board.appendChild(b);
    });
    show(0);
  }

  // ---- The top bar is clear while the page is at its very top and turns to dark glass once it has scrolled.
  function atTop() { root.classList.toggle("lp-attop", window.scrollY < 8); }
  window.addEventListener("scroll", atTop, { passive: true });
  atTop();

  // ---- Mobile menu
  var menu = $("lp-menu"), drawer = $("lp-drawer");
  function setMenu(open) { drawer.hidden = !open; menu.setAttribute("aria-expanded", open ? "true" : "false"); }
  if (menu && drawer) {
    menu.addEventListener("click", function () { setMenu(drawer.hidden); });
    drawer.addEventListener("click", function (e) { if (e.target.closest("a")) setMenu(false); });
    document.addEventListener("click", function (e) { if (!drawer.hidden && !e.target.closest(".lp-top")) setMenu(false); });     // a tap on the page closes it
    document.addEventListener("keydown", function (e) { if (e.key === "Escape" && !drawer.hidden) { setMenu(false); menu.focus(); } });
    window.matchMedia("(min-width: 900px)").addEventListener("change", function (e) { if (e.matches) setMenu(false); });
  }

  // ---- Sign in glows as the pointer comes near. One pass per frame; off for touch and when motion is reduced.
  var signin = document.querySelector(".lp-signin"), RANGE = 165;
  if (signin && window.matchMedia("(hover: hover) and (pointer: fine)").matches) {
    var px = 0, py = 0, queued = false, last = 0;
    window.addEventListener("pointermove", function (e) {
      px = e.clientX; py = e.clientY;
      if (queued || still) return;
      queued = true;
      requestAnimationFrame(function () {
        queued = false;
        var r = signin.getBoundingClientRect();
        var dx = Math.max(r.left - px, 0, px - r.right), dy = Math.max(r.top - py, 0, py - r.bottom);
        var n = Math.max(0, 1 - Math.hypot(dx, dy) / RANGE);
        n = n * n * (3 - 2 * n);
        if (n === 0 && last === 0) return;
        last = n;
        signin.style.setProperty("--near", n.toFixed(3));
        signin.style.setProperty("--mx", ((px - r.left) / r.width * 100).toFixed(1) + "%");
        signin.style.setProperty("--my", ((py - r.top) / r.height * 100).toFixed(1) + "%");
      });
    }, { passive: true });
  }

  // ---- Sections rise into place as they come into view. From the FAQ down they also sink away as they leave and rise again
  // on the way back. Skipped when motion is reduced or the browser cannot watch for it.
  if (!still && "IntersectionObserver" in window) {
    // once an element has risen it drops both classes, so its own hover motion is not slowed by the reveal's timing
    function settle(e) { if (e.target === this && e.propertyName === "opacity") { this.classList.remove("lp-rv", "in"); this.style.removeProperty("--d"); this.removeEventListener("transitionend", settle); } }
    var seen = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) { if (en.isIntersecting) { en.target.classList.add("in"); seen.unobserve(en.target); en.target.addEventListener("transitionend", settle); } });
    }, { rootMargin: "0px 0px -8% 0px" });
    var both = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) { en.target.classList.toggle("in", en.isIntersecting); });
    });
    var groups = [".lp-hero > *", ".lp-sec:not(#faq) > h2, .lp-sec:not(#faq) > .lp-lede, .lp-demo, .lp-terms, #beta", ".lp-steps > li", ".lp-built > *", ".lp-plan", "#faq > h2, #faq .lp-faq > details", ".lp-foot > *"];      // the questions and the footer stay once shown
    var out = [];
    function arm(list, watcher) {
      list.forEach(function (sel) {
        Array.prototype.forEach.call(document.querySelectorAll(sel), function (n, i) {
          n.classList.add("lp-rv");
          n.style.setProperty("--d", Math.min(i, 7) * 70 + "ms");
          watcher.observe(n);
        });
      });
    }
    arm(groups, seen);
    arm(out, both);
  }

  // ---- A link to a section glides there. The glide is drawn here, frame by frame, because the browser's own smooth scroll is
  // switched off on a device that asks for less motion, and this page follows the app's Motion setting instead.
  var glide = 0;
  ["wheel", "touchstart", "keydown"].forEach(function (n) { window.addEventListener(n, function () { glide++; }, { passive: true }); });
  document.addEventListener("click", function (e) {
    var a = e.target.closest && e.target.closest('a[href^="#"]');
    var goal = a && document.getElementById(a.getAttribute("href").slice(1));
    if (!goal || still || e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    var from = window.scrollY, max = document.documentElement.scrollHeight - window.innerHeight;
    var to = Math.max(0, Math.min(max, goal.getBoundingClientRect().top + from - 84)), t0 = performance.now(), ms = Math.min(900, 350 + Math.abs(to - from) / 4);
    root.style.scrollBehavior = "auto";
    var mine = ++glide;                                    // a second link, a wheel or a touch ends this glide: two loops used to fight over the scroll position
    (function step(now) {
      if (mine !== glide) { root.style.scrollBehavior = ""; return; }
      var k = Math.min(1, (now - t0) / ms);
      k = k < .5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2;
      window.scrollTo(0, from + (to - from) * k);
      if (k < 1) requestAnimationFrame(step);
      else { root.style.scrollBehavior = ""; history.pushState(null, "", a.getAttribute("href")); if (goal.tabIndex < 0) goal.tabIndex = -1; goal.focus({ preventScroll: true }); }
    })(t0);
  });

  // ---- Leaving for the sign-in page: the page fades for 140 ms on the same dark base, so nothing flashes.
  document.addEventListener("click", function (e) {
    var a = e.target.closest && e.target.closest("a[data-leave]");
    if (!a || still || e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    root.classList.add("lp-leave");
    setTimeout(function () { location.href = a.href; }, 140);
  });
  window.addEventListener("pageshow", function () { root.classList.remove("lp-leave"); });
})();

// Coming back to this page, by the Back button or any other way, makes the next visit to the desk a first visit again: the
// desk plays its opening mark once per tab, and this forgets that it has. pageshow also fires when the browser restores the
// page from its back-forward cache, where no script would otherwise run again.
addEventListener("pageshow", () => { try { sessionStorage.removeItem("iridium.intro.session"); } catch (e) {} });
