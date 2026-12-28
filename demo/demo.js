// Iridium web demo: the real desk, answering from a recorded demo scan instead of the local Python server.
(function () {
  // 0. The intro plays on every open of the demo, a reload included: the desk's own once-per-tab mark is cleared before its intro script reads it.
  //    The intro switched off, or motion set to Reduced, is still respected.
  try { sessionStorage.removeItem("iridium.intro.session"); } catch (e) {}
  var CLOCK = 1798430413504;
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
  // These answers depend on what was asked (a sport, a batch, a contract), so only the recording of that exact request will do.
  // Anything else may fall back to the first recording of its path.
  var EXACT = ["/api/public-record", "/api/trades/card", "/api/autopsy", "/api/panel"];
  var exact = function (p) { return EXACT.indexOf(p) >= 0 || p.indexOf("/api/pricepath/") === 0; };

  // The Track Record's sport tabs, when that sport was not recorded: the recorded ledger's rows for the sport, and the same
  // summary the desk works out from them (summarize in iridium/engine/audit_ledger.py). Nothing is estimated.
  var sum = function (a) { return a.reduce(function (x, y) { return x + y; }, 0); };
  function summarize(shown) {
    var rows = shown.slice().reverse();                                  // oldest first, as the desk adds them up
    var clv = rows.filter(function (r) { return r.clv_points != null; }).map(function (r) { return r.clv_points; });
    var n = clv.length, beat = clv.filter(function (c) { return c > 0; }).length, mean = n ? sum(clv) / n : null;
    var is = function (res) { return rows.filter(function (r) { return r.result === res; }).length; };
    var decided = rows.filter(function (r) { return (r.result === "WIN" || r.result === "LOSS") && r.reference_fair != null && r.close_fair != null; });
    var brier = function (key) { return decided.length ? sum(decided.map(function (r) { return Math.pow(r[key] - (r.result === "WIN" ? 1 : 0), 2); })) / decided.length : null; };
    var interval = null, t = null;
    if (n) {
      var z = 1.96, p = beat / n, den = 1 + z * z / n, centre = (p + z * z / (2 * n)) / den, half = z * Math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den;
      interval = {lo: Math.max(0, centre - half), hi: Math.min(1, centre + half)};
    }
    if (n > 1) {
      var flat = clv.every(function (c) { return c === clv[0]; });       // values that do not vary have no t, whatever the rounding leaves
      var sd = flat ? 0 : Math.sqrt(sum(clv.map(function (c) { return Math.pow(c - mean, 2); })) / (n - 1)), se = sd / Math.sqrt(n), tv = se > 0 ? mean / se : null;
      t = {n: n, mean: mean, sd: sd, se: se, t: tv, threshold: 2.33, clears: tv == null ? null : tv >= 2.33};
    }
    var priced = rows.filter(function (r) { return (r.result === "WIN" || r.result === "LOSS") && r.entry_cost != null && r.entry_cost > 0 && r.entry_cost < 1; });
    var won = priced.filter(function (r) { return r.result === "WIN"; }).length, called = sum(priced.map(function (r) { return r.entry_cost; }));
    var stamps = rows.map(function (r) { return r.signal_at; }).sort();
    return {
      calls: rows.length, open: rows.filter(function (r) { return r.result == null && r.clv_points == null; }).length,
      settled: rows.filter(function (r) { return r.result != null; }).length, wins: is("WIN"), losses: is("LOSS"), pushes: is("PUSH"),
      graded_close: n, beat_close: beat, beat_rate: n ? beat / n : null, beat_interval: interval, avg_clv_points: mean, clv_t: t,
      price_wins: priced.length ? {n: priced.length, actual_wins: won, expected_wins: called, wins_above_expected: won - called,
        brier: sum(priced.map(function (r) { return Math.pow((r.result === "WIN" ? 1 : 0) - r.entry_cost, 2); })) / priced.length}
        : {n: 0, actual_wins: 0, expected_wins: null, wins_above_expected: null, brier: null},
      brier_n: decided.length, brier_entry: brier("reference_fair"), brier_close: brier("close_fair"),
      first: stamps.length ? stamps[0] : null, last: stamps.length ? stamps[stamps.length - 1] : null
    };
  }
  function recordFor(body, sport) {
    // The recording lists graded calls only. A ledger with a call still open cannot be counted from its rows, so it is not answered here.
    var whole = function (x) { return x.summary.calls === x.rows.length; };
    var cut = function (x) { var rows = x.rows.filter(function (r) { return r.sport === sport; }); return Object.assign({}, x, {sport: sport, rows: rows, summary: summarize(rows)}); };
    var d = JSON.parse(body);
    if (!whole(d) || (d.sample && !whole(d.sample))) return null;
    var out = cut(d);
    if (d.sample) out.sample = cut(d.sample);
    return JSON.stringify(out);
  }
  function sportRecord(D, u) {
    var sport = u.searchParams.get("sport");
    if (u.pathname !== "/api/public-record" || !sport) return null;
    var all = new URL(u.href); all.searchParams.delete("sport");
    var hit = D.idx[norm("GET", all.pathname + all.search)];
    var body = hit && hit.b ? recordFor(hit.b, sport) : null;
    return body ? {s: hit.s, t: hit.t, b: body} : null;
  }
  // "Load demo autopsy": the desk's own answer to that button, put together from the two recordings it is made of.
  function sample(D) {
    var list = D.idx["GET /api/autopsy"], card = D.idx["GET /api/trades/card?demo=1"];
    var batch = list && (JSON.parse(list.b).batches || []).filter(function (b) { return b.is_demo; })[0];
    var report = batch && D.idx["GET /api/autopsy?batch_id=" + batch.id];
    return report && card ? JSON.stringify({batch_id: batch.id, demo: true, autopsy: JSON.parse(report.b), card: JSON.parse(card.b)}) : null;
  }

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
        var hit = D.idx[norm("GET", u.pathname + u.search)] || sportRecord(D, u) || (exact(u.pathname) ? null : D.byPath[u.pathname]);
        if (!hit) return wait(80).then(function () { return reply(404, JSON.stringify({detail: "Not included in the web demo."})); });
        if (hit.f) return real(hit.f).then(function (r) { return r.text(); }).then(function (b) { return reply(hit.s, b, hit.t); });
        return wait(100).then(function () { return reply(hit.s, hit.b, hit.t); });
      }
      if (u.pathname === "/api/scan") return wait(1400).then(function () { return reply(200, JSON.stringify(D.scan)); });
      var made = u.pathname === "/api/autopsy/demo" ? sample(D) : null;
      if (made) return wait(300).then(function () { return reply(200, made); });
      return wait(150).then(function () { return reply(403, JSON.stringify({detail: MSG})); });
    });
  };
})();
