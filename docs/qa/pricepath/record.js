// Records a short walkthrough: book switch and historical inspection on a demo game, then the worked example.
const {open, BASE, settle, token} = require("./lib.js");
const fs = require("fs"), path = require("path");
const OUT = process.argv[2];
const GAME = "demo-mlb-ab-slc-2026-11-13";
const arg = v => `[data-arg='${JSON.stringify(v)}']`;
(async () => {
  const dir = path.join(__dirname, "video"); fs.rmSync(dir, {recursive: true, force: true});
  const {browser, page, ctx} = await open({viewport: {width: 1280, height: 860}, video: dir});
  const wait = ms => page.waitForTimeout(ms);
  await page.goto(`${BASE}/#/research/game/${GAME}?tab=markets`);
  await page.waitForSelector(".pp-canvas canvas"); await settle(page);
  // a visible pointer: the recording has no mouse cursor of its own
  await page.addStyleTag({content: "#qa-ptr{position:fixed;z-index:9999;width:14px;height:14px;margin:-7px 0 0 -7px;border-radius:50%;background:rgba(255,255,255,.9);box-shadow:0 0 0 3px rgba(56,221,248,.45);pointer-events:none}"});
  await page.evaluate(() => { const d = document.createElement("div"); d.id = "qa-ptr"; document.body.append(d); document.addEventListener("mousemove", e => { d.style.left = e.clientX + "px"; d.style.top = e.clientY + "px"; }, true); });
  await page.evaluate(() => document.querySelector(".pp").scrollIntoView({block: "start"})); await page.evaluate(() => window.scrollBy(0, -70));
  const box = async () => page.locator(".pp-canvas").boundingBox();
  const glide = async (x0, x1, y, ms = 1800) => { const n = Math.round(ms / 30); for (let i = 0; i <= n; i++) { await page.mouse.move(x0 + (x1 - x0) * i / n, y); await wait(30); } };
  const clickEl = async loc => { const b = await loc.boundingBox(); await glide((await page.evaluate(() => parseFloat(document.getElementById("qa-ptr").style.left) || 300)), b.x + b.width / 2, b.y + b.height / 2, 450); await wait(150); await loc.click(); await wait(250); };
  let b = await box();
  await wait(900);
  // 1. historical inspection on the demo game
  await glide(b.x + b.width * 0.10, b.x + b.width * 0.93, b.y + 120, 3200); await wait(700);
  // 2. book switch: the window and the scale stay, only recorded prices move
  for (const i of [1, 2, 4, 7]) { await clickEl(page.locator(".pp-books .chipbtn").nth(i)); b = await box(); await glide(b.x + b.width * 0.55, b.x + b.width * 0.92, b.y + 120, 1100); await wait(450); }
  // 3. zoom into the latest scans and inspect them
  await clickEl(page.locator('[data-act="pp.zoom"]' + arg("in"))); await clickEl(page.locator('[data-act="pp.zoom"]' + arg("in")));
  b = await box(); await page.mouse.move(b.x + b.width * 0.5, b.y + 120); await page.mouse.down(); await glide(b.x + b.width * 0.5, b.x + b.width * 0.12, b.y + 120, 700); await page.mouse.up();
  await page.mouse.move(b.x + b.width * 0.5, b.y + 120); await page.mouse.down(); await glide(b.x + b.width * 0.5, b.x + b.width * 0.12, b.y + 120, 700); await page.mouse.up();
  await glide(b.x + b.width * 0.3, b.x + b.width * 0.93, b.y + 120, 2200); await wait(600);
  await clickEl(page.locator(".pp-books .chipbtn").nth(0)); b = await box(); await glide(b.x + b.width * 0.6, b.x + b.width * 0.93, b.y + 120, 1200); await wait(500);
  await clickEl(page.locator('[data-act="pp.zoom"]' + arg("reset"))); await wait(500);
  // 4. the worked example: fixed 51% forecast, -110 / +100 / +105
  await page.evaluate(() => document.querySelector('[data-act="pp.example"]').scrollIntoView({block: "center"})); await wait(300);
  await clickEl(page.locator('[data-act="pp.example"]')); await page.waitForSelector(".pp-ex"); await wait(500);
  await page.evaluate(() => document.querySelector(".pp").scrollIntoView({block: "start"})); await page.evaluate(() => window.scrollBy(0, -70)); await wait(400);
  b = await box();
  for (const f of [0.22, 0.52, 0.86]) { await glide(b.x + b.width * (f - 0.12), b.x + b.width * f, b.y + 110, 900); await wait(1300); }
  await clickEl(page.locator(".pp-books .chipbtn").nth(0)); b = await box(); await glide(b.x + b.width * 0.3, b.x + b.width * 0.8, b.y + 110, 1400); await wait(500);
  await clickEl(page.locator(".pp-books .chipbtn").nth(1)); await wait(500);
  await page.mouse.move(b.x + b.width * 0.5, b.y + b.height + 200);
  await page.evaluate(() => { const d = document.querySelector(".pp-obs"); d.open = true; d.scrollIntoView({block: "center"}); }); await wait(2600);
  await ctx.close(); await browser.close();
  const f = fs.readdirSync(dir).find(x => x.endsWith(".webm")); fs.copyFileSync(path.join(dir, f), OUT); console.log("saved", OUT, fs.statSync(OUT).size);
})().catch(e => { console.error("CRASH", e); process.exit(2); });
