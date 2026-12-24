// usage: node docs/qa/model/desk-colours.mjs <port> <outdir>
// The Desk table's sub-line in three colours (blue --acc3, purple --acc2, lime --volt) at 1440x960, with the contrast of each
// on the row and on the selected row, read from what the browser painted.
import {createRequire} from "node:module";
import fs from "node:fs";
const require = createRequire("C:/Users/aidan/AppData/Local/npm-cache/_npx/9833c18b2d85bc59/node_modules/");
const {chromium} = require("playwright-core");
const [port, out] = process.argv.slice(2);
fs.mkdirSync(out, {recursive: true});
const browser = await chromium.launch({channel: "msedge"});
const ctx = await browser.newContext({viewport: {width: 1440, height: 960}, reducedMotion: "reduce"});
await ctx.addInitScript(() => { try { localStorage.setItem("iridium.prefs", JSON.stringify({intro: "off"})); } catch (e) {} });
const page = await ctx.newPage();
await page.goto(`http://127.0.0.1:${port}/`); await page.waitForSelector("#page *"); await page.waitForTimeout(800);
if (await page.locator("#modal-root form").count()) { await page.locator("#modal-root form").evaluate(f => f.requestSubmit()); await page.waitForTimeout(800); }
const lum = ([r, g, b]) => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }; return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b); };
const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return +((x + 0.05) / (y + 0.05)).toFixed(2); };
const report = {};
for (const [name, token] of [["current", null], ["blue", "--acc3"], ["purple", "--acc2"], ["lime", "--volt"]]) {
  await page.goto(`http://127.0.0.1:${port}/#/opportunities?filter=all`); await page.waitForSelector("#page tr[data-key]"); await page.waitForTimeout(700);
  await page.evaluate(t => { if (t) document.documentElement.style.setProperty("--desk-sub", `var(${t})`); else document.documentElement.style.removeProperty("--desk-sub"); }, token);
  await page.waitForTimeout(200);
  await page.screenshot({path: `${out}/desk-sub-${name}-1440.png`});
  await page.locator("#page tr[data-key]").nth(1).click(); await page.waitForSelector("#lens *"); await page.waitForTimeout(1500);
  await page.screenshot({path: `${out}/desk-sub-${name}-selected-1440.png`});
  // what was painted: the sub-line's colour, and the pixels behind it on a plain row and on the selected row
  const px = async sel => { const box = await page.locator(sel).first().boundingBox(); const shot = await page.screenshot({clip: {x: Math.round(box.x + box.width + 6), y: Math.round(box.y + box.height / 2), width: 1, height: 1}}); return await page.evaluate(async b64 => { const img = new Image(); img.src = "data:image/png;base64," + b64; await img.decode(); const c = document.createElement("canvas"); c.width = c.height = 1; const g = c.getContext("2d"); g.drawImage(img, 0, 0); return [...g.getImageData(0, 0, 1, 1).data.slice(0, 3)]; }, shot.toString("base64")); };
  const fg = await page.evaluate(() => getComputedStyle(document.querySelector("#page tr[data-key] .sub")).color.match(/\d+/g).slice(0, 3).map(Number));
  const row = await px("#page tr[data-key]:not(.sel) .contract .sub"), sel = await px("#page tr.sel .contract .sub");
  report[name] = {token: token || "--text-context", text: fg, rowBg: row, selectedBg: sel, onRow: ratio(fg, row), onSelectedRow: ratio(fg, sel)};
  console.log(name.padEnd(8), JSON.stringify(report[name]));
  await page.keyboard.press("Escape");
}
fs.writeFileSync(`${out}/desk-sub-contrast.json`, JSON.stringify(report, null, 1));
await browser.close();
