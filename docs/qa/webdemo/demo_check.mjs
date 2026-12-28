// Checks the web demo's shim (demo.js) without a browser:  node demo_check.mjs FIXTURE.json
// FIXTURE is {core: the recording, expected: {sport: the desk's own answer for that sport}}, written by
// iridium/tests/test_demo_invariants.py from the desk's code, so the shim is held to the server's numbers.
import {readFileSync} from "node:fs";
import {fileURLToPath} from "node:url";
import vm from "node:vm";
import assert from "node:assert/strict";

const {core, expected} = JSON.parse(readFileSync(process.argv[2], "utf8"));
globalThis.window = globalThis;
globalThis.location = new URL("http://demo.test/demo/");
globalThis.sessionStorage = {removeItem() {}};
globalThis.fetch = async url => { assert.equal(url, "data/core.json", "only the recording is fetched"); return new Response(JSON.stringify(core)); };
vm.runInThisContext(readFileSync(fileURLToPath(new URL("demo.js", import.meta.url)), "utf8"));

const ask = async (path, method = "GET") => { const r = await window.fetch(path, {method}); return {status: r.status, body: await r.json()}; };
function close(a, b, at = "") {
  if (typeof a === "number" && typeof b === "number") return assert.ok(Math.abs(a - b) < 1e-9, `${at}: ${a} is not ${b}`);
  if (a && b && typeof a === "object") { assert.deepEqual(Object.keys(a).sort(), Object.keys(b).sort(), at); for (const k of Object.keys(a)) close(a[k], b[k], `${at}.${k}`); return; }
  assert.deepEqual(a, b, at);
}

// a sport tab that was not recorded: the recorded ledger's rows for that sport, with the desk's own summary of them
for (const [sport, want] of Object.entries(expected)) {
  const got = await ask(`/api/public-record?environment=demo&sport=${sport}`);
  assert.equal(got.status, 200);
  close(got.body, want, sport);
}
// a ledger with a call still open cannot be counted from its graded rows, so the shim does not answer for it
assert.equal((await ask("/api/public-record?environment=live&sport=nba")).status, 404);
// a request that depends on what was asked is never answered with another request's recording
for (const path of ["/api/trades/card?venue=kalshi", "/api/panel?selection_key=b", "/api/autopsy?batch_id=99", "/api/pricepath/e2?market=h2h&side=A"])
  assert.equal((await ask(path)).status, 404, path);
assert.equal((await ask("/api/panel?selection_key=a")).body.marker, "panel-a");
assert.equal((await ask("/api/status?anything=1")).body.marker, "status");                 // everything else may still fall back
// the sample button: the desk's own answer, from the two recordings it is made of
const made = await ask("/api/autopsy/demo", "POST");
assert.equal(made.status, 200);
assert.deepEqual(made.body, {batch_id: 7, demo: true, autopsy: {marker: "report"}, card: {marker: "card"}});
assert.equal((await ask("/api/settings", "POST")).status, 403);                           // nothing else is saved
console.log("demo shim ok");
