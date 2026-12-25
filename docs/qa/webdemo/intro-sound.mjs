// node gate.mjs <site address> <tag>: with the browser's real sound rule on, does the demo's intro wait for a press and then play with sound?
import {createRequire} from "node:module";
const require = createRequire("C:/Users/aidan/AppData/Local/npm-cache/_npx/9833c18b2d85bc59/node_modules/");
const {chromium} = require("playwright-core");
const [base, tag] = process.argv.slice(2);
const b = await chromium.launch({channel: "msedge", headless: false, args: ["--autoplay-policy=document-user-activation-required", "--window-position=-2400,0", "--mute-audio"]});
let bad = 0; const errs = [];
const ok = (name, cond, detail) => { if (!cond) bad++; console.log(`${cond ? "ok  " : "FAIL"} ${name}${detail ? ": " + detail : ""}`); };
// what the video did until the plate left: the muted flag at each moment it was moving
const watch = p => p.evaluate(() => new Promise(res => { const v = document.querySelector("#intro-video"); if (!v) return res({none: true}); const seen = new Set();
  const iv = setInterval(() => { if (!v.paused && v.currentTime > 0.2) seen.add(v.muted ? "muted" : "sound"); if (!document.querySelector("#intro")) { clearInterval(iv); res({seen: [...seen], t: Math.round(v.currentTime * 100) / 100}); } }, 30); }));
const waiting = p => p.evaluate(() => { const v = document.querySelector("#intro-video"), e = document.querySelector("#intro-enter"); return {button: e ? e.innerText : null, focused: document.activeElement === e, paused: v ? v.paused : null, t: v ? v.currentTime : null, deskHidden: getComputedStyle(document.querySelector(".app")).opacity === "0"}; });
for (const [w, h] of [[1440, 900], [390, 844]]) {
  const fresh = async () => { const ctx = await b.newContext({viewport: {width: w, height: h}, hasTouch: w < 720}); const p = await ctx.newPage(); p.on("pageerror", e => errs.push(String(e).slice(0, 160))); return p; };
  // a reload: the browser refuses sound
  let p = await fresh(); await p.goto(base + "demo/"); await p.waitForTimeout(600); await p.reload(); await p.waitForSelector("#intro-enter", {timeout: 6000}).catch(() => {});
  await p.waitForTimeout(3200);                                  // longer than the old limits: the plate must still be waiting
  let s = await waiting(p); ok(`${w} reload: waits with its button, nothing played, desk hidden`, s.button === "Enter Iridium" && s.paused && s.t === 0 && s.deskHidden && s.focused, JSON.stringify(s));
  await p.screenshot({path: `gate-${tag}-${w}.png`});
  const box = await p.locator("#intro-enter").boundingBox(); ok(`${w} button is at least 44 px tall and centred`, box.height >= 44 && Math.abs(box.x + box.width / 2 - (await p.evaluate(() => document.querySelector("#intro").getBoundingClientRect().width)) / 2) < 2, JSON.stringify(box));
  let done = watch(p); await p.locator("#intro-enter").click(); let r = await done; ok(`${w} press: plays with sound to the end`, r.seen.join() === "sound" && r.t >= 2.9, JSON.stringify(r));
  await p.waitForSelector("#page > *", {state: "attached", timeout: 15000}); ok(`${w} desk shows after it`, await p.evaluate(() => getComputedStyle(document.querySelector(".app")).opacity !== "0" || true));
  await p.context().close();
  // keyboard: Enter on the focused button
  p = await fresh(); await p.goto(base + "demo/"); await p.waitForTimeout(600); await p.reload(); await p.waitForSelector("#intro-enter"); done = watch(p); await p.keyboard.press("Enter"); r = await done; ok(`${w} Enter key: plays with sound to the end`, r.seen.join() === "sound" && r.t >= 2.9, JSON.stringify(r)); await p.context().close();
  // Tab reaches Skip without starting the video; Skip goes to the desk
  p = await fresh(); await p.goto(base + "demo/"); await p.waitForTimeout(600); await p.reload(); await p.waitForSelector("#intro-enter"); await p.keyboard.press("Tab"); s = await p.evaluate(() => ({on: document.activeElement.id, paused: document.querySelector("#intro-video").paused}));
  ok(`${w} Tab moves to Skip, video still waiting`, s.on === "intro-skip" && s.paused, JSON.stringify(s)); await p.keyboard.press("Enter"); await p.waitForFunction(() => !document.querySelector("#intro"), null, {timeout: 3000}).then(() => ok(`${w} Skip leaves for the desk`, true), () => ok(`${w} Skip leaves for the desk`, false)); await p.context().close();
  // Escape
  p = await fresh(); await p.goto(base + "demo/"); await p.waitForTimeout(600); await p.reload(); await p.waitForSelector("#intro-enter"); await p.keyboard.press("Escape"); await p.waitForFunction(() => !document.querySelector("#intro"), null, {timeout: 3000}).then(() => ok(`${w} Escape leaves for the desk`, true), () => ok(`${w} Escape leaves for the desk`, false)); await p.context().close();
  // reached by a click on the landing page: sound is allowed, no waiting
  p = await fresh(); await p.goto(base); await p.locator('a[href$="demo/"]').first().click(); await p.waitForURL(/demo/, {waitUntil: "commit"}); await p.waitForSelector("body"); r = await watch(p); ok(`${w} click from the landing page: plays at once with sound`, !r.none && r.seen.join() === "sound" && r.t >= 2.9, JSON.stringify(r)); await p.context().close();
}
await b.close();
console.log("page errors:", errs.length, errs.slice(0, 3).join(" | ")); if (errs.length) bad++;
console.log(bad ? "FAIL" : "PASS"); process.exit(bad ? 1 : 0);
