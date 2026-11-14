// Records one continuous take of the running dashboard with Playwright's video recorder (the installed Edge, headless):
// the uninterrupted intro from a fresh launch, ten seconds of idle Home, then a Phillies research open-and-back.
//   node docs/qa/motion/record.mjs http://127.0.0.1:8799 out.webm [node_modules folder with playwright-core]
// A headless browser has no sound device, so the video file is silent. The script prints when the intro started inside the video;
// mux.cmd (printed at the end) lays static/audio/intro-cue.m4a onto the picture at exactly that moment, the way the page plays it.
// The ring that follows the pointer is drawn by this script so the pointer shows in the video. It is not part of the app.
import {createRequire} from "node:module";
import {mkdtempSync, readdirSync, copyFileSync, rmSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";
const base = process.argv[2] || "http://127.0.0.1:8765", out = process.argv[3] || "iridium-dashboard-motion.webm";
const require = createRequire((process.argv[4] || process.env.PLAYWRIGHT || "C:/Users/aidan/AppData/Local/npm-cache/_npx/9833c18b2d85bc59/node_modules") + "/");
const {chromium} = require("playwright-core");
const W = 1440, H = 900, dir = mkdtempSync(join(tmpdir(), "iridium-rec-"));
const sleep = ms => new Promise(r => setTimeout(r, ms));

const browser = await chromium.launch({channel: "msedge", headless: true, args: ["--autoplay-policy=no-user-gesture-required"]});
const context = await browser.newContext({viewport: {width: W, height: H}, deviceScaleFactor: 1, reducedMotion: "no-preference", colorScheme: "dark", recordVideo: {dir, size: {width: W, height: H}}});
await context.addInitScript(() => {
  window.__runAt = 0;
  try { document.documentElement.style.background = "#0A0D13"; } catch (e) { /* the document element is not there yet on some navigations */ }
  const watch = () => { const el = document.getElementById("intro"); if (!el) return; new MutationObserver(() => { if (!window.__runAt && el.classList.contains("run")) window.__runAt = Date.now(); }).observe(el, {attributes: true, attributeFilter: ["class"]}); };
  addEventListener("DOMContentLoaded", () => {
    watch();
    const ring = document.createElement("div");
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
const box = sel => page.evaluate(s => { const e = document.querySelector(s); if (!e) return null; const r = e.getBoundingClientRect(); return {x: r.left, y: r.top, w: r.width, h: r.height}; }, sel);
const glide = (x, y, ms) => page.mouse.move(x, y, {steps: Math.max(2, Math.round(ms / 16))});
const click = async () => { await page.mouse.down(); await sleep(70); await page.mouse.up(); };

await page.goto(base + "/#/home");
await page.mouse.move(1180, 640);
log("fresh launch: the intro plays through");
for (let i = 0; i < 100 && (await page.evaluate(() => !!document.getElementById("intro"))); i++) await sleep(100);
const runAt = await page.evaluate(() => window.__runAt);
log("intro gone; Home idle for ten seconds, pointer parked");
await sleep(10200);
log("to Research");
let b = await box('nav.side a[href^="#/research"]'); await glide(b.x + b.w / 2, b.y + b.h / 2, 500); await sleep(150); await click();
await sleep(1900);
b = await box('a.game[aria-label*="Phillies"]');
await glide(b.x + b.w * 0.3, b.y + b.h * 0.5, 600); await sleep(250);
await glide(b.x + b.w * 0.7, b.y + b.h * 0.55, 500); await sleep(300);
log("open the Phillies game");
await click();
await sleep(2300);
log("back");
await page.goBack();
await sleep(2200);
log("done");
await context.close();
await browser.close();
const file = readdirSync(dir).find(f => f.endsWith(".webm"));
copyFileSync(join(dir, file), out);
rmSync(dir, {recursive: true, force: true});
const offset = runAt - created;
console.log(`saved ${out}`);
console.log(`intro started ${offset} ms into the video (measured from the page being created, which is when recording starts)`);
console.log(`INTRO_OFFSET_MS=${offset}`);
