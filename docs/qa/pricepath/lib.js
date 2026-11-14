const {chromium} = require("C:/Users/aidan/AppData/Local/npm-cache/_npx/9833c18b2d85bc59/node_modules/playwright-core");
const BASE = "http://127.0.0.1:8797";
exports.BASE = BASE;
exports.open = async (opts = {}) => {
  const browser = await chromium.launch({channel: "msedge", headless: true});
  const ctx = await browser.newContext({viewport: opts.viewport || {width: 1360, height: 900}, deviceScaleFactor: opts.dpr || 1, hasTouch: !!opts.touch, isMobile: !!opts.mobile, reducedMotion: "reduce", ...(opts.video ? {recordVideo: {dir: opts.video, size: opts.viewport || {width: 1360, height: 900}}} : {})});
  const page = await ctx.newPage();
  const errors = [];
  page.on("console", m => { if (m.type() === "error") errors.push(m.text()); });
  page.on("pageerror", e => errors.push("pageerror: " + e.message));
  page.on("requestfailed", r => errors.push("requestfailed: " + r.url()));
  const external = [];
  page.on("request", r => { if (!r.url().startsWith(BASE) && !r.url().startsWith("data:") && !r.url().startsWith("blob:")) external.push(r.url()); });
  return {browser, ctx, page, errors, external};
};
exports.settle = async page => { const skip = await page.$("#intro button, #intro-skip, button.skip"); if (skip) await skip.click().catch(() => {}); else { const b = page.getByRole("button", {name: "Skip"}); if (await b.count()) await b.first().click().catch(() => {}); } await page.waitForFunction(() => !document.getElementById("intro"), null, {timeout: 8000}).catch(() => {}); await page.waitForFunction(() => { const p = document.getElementById("page"); return p && p.getAnimations({subtree: true}).filter(a => a.playState === "running").length === 0; }, null, {timeout: 8000}).catch(() => {}); };
exports.token = page => page.evaluate(() => document.querySelector('meta[name="iridium-token"]').content);
