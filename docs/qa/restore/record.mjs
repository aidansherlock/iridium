// One continuous take through the website address: fresh tab -> intro -> Home -> Research -> Home -> refresh -> intro once more -> Home.
//   node siterec.mjs <out.webm> [http://localhost:4173]
// The browser is told the system asks for reduced motion (Windows "Animation effects" off, as on this machine): nothing has been
// chosen in Settings, so Motion is Full and everything plays.
// Prints INTRO_OFFSETS_MS: when each intro started inside the video, so the startup cue can be laid on exactly there.
import {createRequire} from "node:module";
import {mkdtempSync, readdirSync, copyFileSync, rmSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";
const require = createRequire("C:/Users/aidan/AppData/Local/npm-cache/_npx/9833c18b2d85bc59/node_modules/");
const {chromium} = require("playwright-core");
const out = process.argv[2], SITE = process.argv[3] || "http://localhost:4173";
const W = 1440, H = 900, dir = mkdtempSync(join(tmpdir(), "iridium-rec-"));
const sleep = ms => new Promise(r => setTimeout(r, ms));
const browser = await chromium.launch({channel: "msedge", headless: true, args: ["--autoplay-policy=no-user-gesture-required"]});
const context = await browser.newContext({viewport: {width: W, height: H}, deviceScaleFactor: 1, reducedMotion: "reduce", colorScheme: "dark", recordVideo: {dir, size: {width: W, height: H}}});
const runs = [];
await context.exposeBinding("__ran", () => { runs.push(Date.now()); });
await context.addInitScript(() => {
  try { document.documentElement.style.background = "#0A0D13"; } catch (e) {}
  let told = false;
  addEventListener("DOMContentLoaded", () => {
    const el = document.getElementById("intro");
    if (el) new MutationObserver(() => { if (!told && el.classList.contains("run")) { told = true; window.__ran(); } }).observe(el, {attributes: true, attributeFilter: ["class"]});
    const ring = document.createElement("div");      // shows the pointer in the video; not part of the app
    ring.style.cssText = "position:fixed;left:0;top:0;z-index:2147483647;width:22px;height:22px;margin:-11px 0 0 -11px;border:2px solid rgba(255,255,255,.85);border-radius:50%;box-shadow:0 0 0 1px rgba(0,0,0,.5);pointer-events:none;transform:translate(-100px,-100px)";
    document.body.appendChild(ring);
    addEventListener("pointermove", e => { ring.style.transform = `translate(${e.clientX}px,${e.clientY}px)`; }, {passive: true});
    addEventListener("pointerdown", () => { ring.style.borderColor = "#BFE4FF"; ring.style.scale = "0.8"; });
    addEventListener("pointerup", () => { ring.style.borderColor = "rgba(255,255,255,.85)"; ring.style.scale = "1"; });
  });
});
const created = Date.now();
const page = await context.newPage();
const t0 = Date.now(), log = (...a) => console.log(((Date.now() - t0) / 1000).toFixed(1).padStart(5) + "s", ...a);
const box = sel => page.evaluate(s => { const e = document.querySelector(s); const r = e.getBoundingClientRect(); return {x: r.left, y: r.top, w: r.width, h: r.height}; }, sel);
const glide = (x, y, ms) => page.mouse.move(x, y, {steps: Math.max(2, Math.round(ms / 16))});
const click = async () => { await page.mouse.down(); await sleep(70); await page.mouse.up(); };
const introGone = async () => { await sleep(600); for (let i = 0; i < 120 && (await page.evaluate(() => !!document.getElementById("intro"))); i++) await sleep(100); };
const to = async sel => { const b = await box(sel); await glide(b.x + b.w / 2, b.y + b.h / 2, 550); await sleep(180); await click(); };

await page.goto(SITE + "/?v=9#/home");
await page.mouse.move(1160, 620);
log("fresh tab at " + SITE + "/?v=9#/home -> " + page.url());
await introGone();
log("intro gone; Home");
await sleep(9000);     // Home idle, pointer parked: the gradient moving on its own
log("to Research");
await to('nav.side a[href^="#/research"]');
await sleep(1800);
{ const b = await box("a.game:nth-of-type(2)"); await glide(b.x + b.w * 0.25, b.y + b.h * 0.4, 600); await sleep(300); await glide(b.x + b.w * 0.75, b.y + b.h * 0.6, 700); await sleep(500); }   // a game card tilting under the pointer
log("back to Home");
await to('nav.side a[href^="#/home"]');
await sleep(2600);
log("refresh in the same tab");
await page.reload();
await page.mouse.move(1160, 620);
await introGone();
log("intro gone again; Home");
await sleep(2600);
log("done");
await context.close();
await browser.close();
copyFileSync(join(dir, readdirSync(dir).find(f => f.endsWith(".webm"))), out);
rmSync(dir, {recursive: true, force: true});
console.log("saved " + out);
console.log("INTRO_OFFSETS_MS=" + runs.map(t => t - created).join(","));
