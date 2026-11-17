// Checks for the moving background's resolution (js/flow.js). It was drawn at a quarter of the window and stretched, which showed as
// stairs along a form's edge and blocky grain on a sharp display; it is now drawn at half, capped for very large windows, and
// drops to a quarter only on a machine that cannot keep up.
//   node docs/qa/flow/check.mjs <a private demo instance>
// The frame clock is replaced with a fixed one, so "slow" and "throttled" are exact and do not depend on this machine's speed.
import {createRequire} from "node:module";
const BASE = process.argv[2];
if (!BASE || /:(4173|8765)\b/.test(BASE)) { console.error("Give the address of a private demo instance (not 4173 or 8765)."); process.exit(2); }
const require = createRequire((process.env.PLAYWRIGHT || "C:/Users/aidan/AppData/Local/npm-cache/_npx/9833c18b2d85bc59/node_modules") + "/");
const {chromium} = require("playwright-core");
const browser = await chromium.launch({channel: "msedge", headless: true, args: ["--enable-unsafe-swiftshader"]});
let pass = 0, fail = 0;
const check = (name, ok, detail = "") => { ok ? pass++ : fail++; console.log((ok ? "PASS " : "FAIL ") + name + (ok || !detail ? "" : "  -> " + detail)); };

/** The canvas size after `frames` frames that arrive `gap` ms apart, in a window of the given size. */
async function size(width, height, gap, frames) {
  const ctx = await browser.newContext({viewport: {width, height}, deviceScaleFactor: 2, reducedMotion: "no-preference"});
  await ctx.addInitScript(gap => {
    try { localStorage.setItem("iridium.prefs", JSON.stringify({intro: "off"})); } catch (e) {}
    // one clock for the whole page: every callback asked for since the last frame runs in the next one, at the same time
    let now = performance.now(), id = 0, queue = new Map(); window.__frames = 0;
    window.requestAnimationFrame = cb => { queue.set(++id, cb); return id; };
    window.cancelAnimationFrame = n => { queue.delete(n); };
    setInterval(() => { const run = [...queue.values()]; queue.clear(); now += gap; window.__frames++; for (const cb of run) { try { cb(now); } catch (e) {} } }, 4);
  }, gap);
  const p = await ctx.newPage(); const errors = []; p.on("pageerror", e => errors.push(e.message.slice(0, 120)));
  await p.goto(BASE + "/#/home"); await p.waitForSelector("#flow", {state: "attached", timeout: 60000});
  const first = await p.evaluate(() => { const c = document.getElementById("flow"); window.__frames = 0; return [c.width, c.height]; });
  await p.waitForFunction(n => window.__frames >= n, frames, {timeout: 90000});
  const last = await p.evaluate(() => { const c = document.getElementById("flow"); return [c.width, c.height]; });
  await ctx.close();
  return {first, last, errors};
}

const steady = await size(1024, 768, 34, 150);
check("a 1024 x 768 window is drawn at half size: 512 x 384 (it was 256 x 192)", steady.first.join() === "512,384", steady.first.join(" x "));
check("and stays there at a normal 30 frames a second", steady.last.join() === "512,384", steady.last.join(" x "));
const big = await size(2560, 1440, 34, 20);
check("a very large window is capped near 600,000 drawn pixels, never below a quarter", big.first[0] * big.first[1] <= 610000 && big.first[0] >= 640 && big.first[1] >= 360, big.first.join(" x "));
const phone = await size(390, 844, 34, 20);
check("a phone-sized window is drawn at half size too", phone.first.join() === "195,422", phone.first.join(" x "));
const slow = await size(1024, 768, 100, 150);
check("a machine that keeps missing frames (10 a second) drops back to a quarter by itself", slow.first.join() === "512,384" && slow.last.join() === "256,192", slow.first.join(" x ") + " then " + slow.last.join(" x "));
const covered = await size(1024, 768, 400, 150);
check("a throttled window (a frame every 400 ms: covered or in the background) is not mistaken for a slow machine", covered.last.join() === "512,384", covered.last.join(" x "));
const errs = [...steady.errors, ...big.errors, ...phone.errors, ...slow.errors, ...covered.errors];
check("no script errors", !errs.length, errs.join(" | "));
await browser.close();
console.log(`\n${pass} of ${pass + fail} passed`);
process.exit(fail ? 1 : 0);
