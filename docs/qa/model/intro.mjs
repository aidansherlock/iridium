// usage: node docs/qa/model/intro.mjs <port> <outdir>
// Checks the intro video on the demo desk in Edge: it plays, it can be skipped (button and Escape), it leaves by itself,
// it shows once per tab, it is not shown under reduced motion, a missing video does not hold the desk, and what the page
// asks other hosts for (nothing). Also the first-load numbers with the video in place.
import {createRequire} from "node:module";
import fs from "node:fs";
const require = createRequire("C:/Users/aidan/AppData/Local/npm-cache/_npx/9833c18b2d85bc59/node_modules/");
const {chromium} = require("playwright-core");
const [port, out] = process.argv.slice(2); const base = `http://127.0.0.1:${port}`;
const browser = await chromium.launch({channel: "msedge"});
const res = {when: new Date().toISOString(), checks: {}, load: {}};
const observe = () => { window.__lcp = 0; window.__cls = 0; window.__t = {};
  new PerformanceObserver(l => { for (const e of l.getEntries()) window.__lcp = e.startTime; }).observe({type: "largest-contentful-paint", buffered: true});
  new PerformanceObserver(l => { for (const e of l.getEntries()) if (!e.hadRecentInput) window.__cls += e.value; }).observe({type: "layout-shift", buffered: true});
  document.addEventListener("playing", () => { window.__t.playing ??= Math.round(performance.now()); }, true);
  new MutationObserver(() => { if (!document.getElementById("intro") && document.body) window.__t.gone ??= Math.round(performance.now()); }).observe(document, {childList: true, subtree: true}); };
const open = async (ctx, hash = "#/opportunities") => { const page = await ctx.newPage(); const other = []; page.on("request", r => { if (!r.url().startsWith(base) && !r.url().startsWith("data:")) other.push(r.url()); });
  const errs = []; page.on("pageerror", e => errs.push(String(e))); page.on("console", m => { if (m.type() === "error") errs.push(m.text()); });
  await page.goto(base + "/" + hash); return {page, other, errs}; };
for (const [w, h, name] of [[1440, 960, "1440"], [390, 844, "390"]]) {
  const ctx = await browser.newContext({viewport: {width: w, height: h}, hasTouch: w < 800, isMobile: w < 800}); await ctx.addInitScript(observe);
  const {page, other, errs} = await open(ctx);
  await page.waitForFunction(() => window.__t.playing, null, {timeout: 8000}).catch(() => {});
  await page.waitForFunction(() => { const v = document.getElementById("intro-video"); return v && v.currentTime > 1.7; }, null, {timeout: 8000}).catch(() => {});
  const mid = await page.evaluate(() => { const v = document.getElementById("intro-video"), s = document.getElementById("intro-skip"); if (!v) return null; const r = v.getBoundingClientRect(), b = s.getBoundingClientRect();
    return {muted: v.muted, paused: v.paused, t: +v.currentTime.toFixed(2), video: [Math.round(r.left), Math.round(r.top), Math.round(r.width), Math.round(r.height)], skip: [Math.round(b.width), Math.round(b.height)], skipText: s.textContent, appInert: document.getElementById("app").hasAttribute("inert"), appOpacity: getComputedStyle(document.getElementById("app")).opacity}; });
  await page.screenshot({path: `${out}/intro-${name}.png`});
  await page.waitForFunction(() => window.__t.gone, null, {timeout: 9000}).catch(() => {});
  await page.waitForSelector("#page [data-key]", {state: "attached"}); await page.waitForTimeout(2500);
  const end = await page.evaluate(() => ({playing_ms: window.__t.playing, gone_ms: window.__t.gone, lcp_ms: Math.round(window.__lcp), cls: +window.__cls.toFixed(4), appInert: document.getElementById("app").hasAttribute("inert"), intro: !!document.getElementById("intro"), session: sessionStorage.getItem("iridium.intro.session")}));
  await page.screenshot({path: `${out}/after-intro-${name}.png`});
  await page.reload(); await page.waitForTimeout(700);
  const again = await page.evaluate(() => !!document.getElementById("intro"));
  res.checks[`plays and leaves @${name}`] = {mid, end, shown_again_after_reload: again, requests_to_other_hosts: other, errors: errs};
  res.load[name] = {video_first_frame_ms: end.playing_ms, intro_gone_ms: end.gone_ms, lcp_ms: end.lcp_ms, cls: end.cls};
  await ctx.close();
}
{ // Skip button, then Escape
  for (const how of ["button", "Escape"]) { const ctx = await browser.newContext({viewport: {width: 1440, height: 960}}); await ctx.addInitScript(observe); const {page} = await open(ctx);
    await page.waitForFunction(() => window.__t.playing, null, {timeout: 8000}).catch(() => {});
    const t0 = Date.now(); if (how === "button") await page.click("#intro-skip"); else await page.keyboard.press("Escape");
    await page.waitForFunction(() => !document.getElementById("intro"), null, {timeout: 3000}); res.checks[`skip by ${how}`] = {left_after_ms: Date.now() - t0}; await ctx.close(); } }
{ // reduced motion (the app's own setting, and the system's with the setting on Auto), and the intro switched off
  for (const [label, prefs, media] of [["motion set to Reduced", {motion: "reduced"}, null], ["Auto with the system asking for less motion", {motion: "auto"}, "reduce"], ["intro off", {intro: "off"}, null]]) {
    const ctx = await browser.newContext({viewport: {width: 1440, height: 960}, reducedMotion: media || "no-preference"});
    await ctx.addInitScript(p => { try { localStorage.setItem("iridium.prefs", JSON.stringify(p)); } catch (e) {} }, prefs);
    const {page, other} = await open(ctx); const reqs = []; page.on("request", r => reqs.push(r.url())); await page.waitForTimeout(1200);
    res.checks[label] = {intro_shown: await page.evaluate(() => !!document.getElementById("intro")), video_requested: reqs.some(u => u.includes("intro.mp4"))}; await ctx.close(); } }
{ // the video file does not arrive, and then: it arrives very slowly
  for (const [label, handler] of [["video missing (404)", r => r.fulfill({status: 404, body: ""})], ["video stalls for 20 s", async r => { await new Promise(x => setTimeout(x, 20000)); await r.abort().catch(() => {}); }]]) {
    const ctx = await browser.newContext({viewport: {width: 1440, height: 960}}); await ctx.addInitScript(observe); await ctx.route("**/intro.mp4", handler);
    const {page} = await open(ctx); await page.waitForFunction(() => !document.getElementById("intro"), null, {timeout: 9000}).catch(() => {});
    res.checks[label] = await page.evaluate(() => ({intro_gone_ms: window.__t.gone ?? null, still_up: !!document.getElementById("intro")})); await ctx.close(); } }
{ // byte ranges, as Safari asks
  const ctx = await browser.newContext(); const r = await ctx.request.get(base + "/static/video/intro.mp4", {headers: {Range: "bytes=0-1"}}); const whole = await ctx.request.get(base + "/static/video/intro.mp4");
  res.checks["byte range"] = {status: r.status(), content_range: r.headers()["content-range"], length: (await r.body()).length, whole_status: whole.status(), whole_type: whole.headers()["content-type"], whole_length: (await whole.body()).length};
  const pageR = await ctx.request.get(base + "/"); res.checks["content policy"] = pageR.headers()["content-security-policy"]; await ctx.close(); }
await browser.close();
fs.writeFileSync(`${out}/intro-check.json`, JSON.stringify(res, null, 1));
console.log(JSON.stringify(res, null, 1));
