// Iridium web demo: the real desk, answering from a recorded demo scan instead of the local Python server.
(function () {
  // 0. The intro plays on every open of the demo, a reload included: the desk's own once-per-tab mark is cleared before its intro script reads it.
  //    The intro switched off, or motion set to Reduced, is still respected.
  try { sessionStorage.removeItem("iridium.intro.session"); } catch (e) {}
  //    And it is never played without sound: when the browser refuses sound (a typed address, a reload), the intro waits for one press.
  window.irIntroWaitsForSound = true;
  var CLOCK = 1798178718613;
  // 1. Hold the clock at the moment the demo scan was taken, so quotes stay fresh however late someone opens the page.
  var RealDate = Date, offset = CLOCK - RealDate.now();
  function FakeDate(a, b, c, d, e, f, g) {
    if (!(this instanceof FakeDate)) return new RealDate(RealDate.now() + offset).toString();
    var n = arguments.length;
    return n === 0 ? new RealDate(RealDate.now() + offset) : n === 1 ? new RealDate(a) : new RealDate(a, b, c === undefined ? 1 : c, d || 0, e || 0, f || 0, g || 0);
  }
  FakeDate.prototype = RealDate.prototype;
  FakeDate.now = function () { return RealDate.now() + offset; };
  FakeDate.parse = RealDate.parse; FakeDate.UTC = RealDate.UTC;
  window.Date = FakeDate;

  // 2. Answer the desk's API calls from the recording. Everything else goes to the network as usual.
  var real = window.fetch.bind(window);
  var norm = function (method, url) {
    var u = new URL(url, "http://x"); var q = Array.from(u.searchParams.entries()).sort().map(function (p) { return p[0] + "=" + p[1]; }).join("&");
    return method + " " + u.pathname + (q ? "?" + q : "");
  };
  var data = real("data/core.json").then(function (r) { return r.json(); }).then(function (D) {
    var idx = {}, byPath = {};
    Object.keys(D.rec).forEach(function (k) { var rest = k.slice(4); idx[norm("GET", rest)] = D.rec[k]; var p = new URL(rest, "http://x").pathname; if (!byPath[p]) byPath[p] = D.rec[k]; });
    return {idx: idx, byPath: byPath, scan: D.scan};
  });
  var reply = function (status, body, type) { return new Response(body, {status: status, headers: {"Content-Type": type || "application/json"}}); };
  var wait = function (ms) { return new Promise(function (r) { setTimeout(r, ms); }); };
  var MSG = "This is the web demo, so nothing is saved. Ask for a beta invite to record bets and change settings.";
  window.fetch = function (input, opts) {
    var path = typeof input === "string" ? input : input.url;
    var u = new URL(path, location.href);
    if (u.origin !== location.origin || u.pathname.indexOf("/api/") !== 0) return real(input, opts);
    var method = ((opts && opts.method) || "GET").toUpperCase();
    return data.then(function (D) {
      if (method === "GET" || method === "HEAD") {
        var hit = D.idx[norm("GET", u.pathname + u.search)] || D.byPath[u.pathname];
        if (!hit) return wait(80).then(function () { return reply(404, JSON.stringify({detail: "Not included in the web demo."})); });
        if (hit.f) return real(hit.f).then(function (r) { return r.text(); }).then(function (b) { return reply(hit.s, b, hit.t); });
        return wait(100).then(function () { return reply(hit.s, hit.b, hit.t); });
      }
      if (u.pathname === "/api/scan") return wait(1400).then(function () { return reply(200, JSON.stringify(D.scan)); });
      return wait(150).then(function () { return reply(403, JSON.stringify({detail: MSG})); });
    });
  };
})();
