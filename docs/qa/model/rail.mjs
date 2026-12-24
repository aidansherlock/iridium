// usage: node docs/qa/model/rail.mjs <port> <outdir> <tag>   The rail closed and open at 1440x960, and the second reading of the brief (the filter dropdowns) as a mock.
import {createRequire} from "node:module";
import fs from "node:fs";
const require = createRequire("C:/Users/aidan/AppData/Local/npm-cache/_npx/9833c18b2d85bc59/node_modules/");
const {chromium} = require("playwright-core");
const [port, out, tag] = process.argv.slice(2);
fs.mkdirSync(out, {recursive: true});
const browser = await chromium.launch({channel: "msedge"});
const ctx = await browser.newContext({viewport: {width: 1440, height: 960}, reducedMotion: "reduce"});
await ctx.addInitScript(() => { try { localStorage.setItem("iridium.prefs", JSON.stringify({intro: "off", deskMode: "pro"})); } catch (e) {} });
const page = await ctx.newPage();
await page.goto(`http://127.0.0.1:${port}/`); await page.waitForSelector("#page *"); await page.waitForTimeout(800);
if (await page.locator("#modal-root form").count()) { await page.locator("#modal-root form").evaluate(f => f.requestSubmit()); await page.waitForTimeout(800); }
await page.goto(`http://127.0.0.1:${port}/#/opportunities?filter=all`); await page.waitForSelector("#page tr[data-key]"); await page.waitForTimeout(700);
await page.screenshot({path: `${out}/${tag}-rail-closed-1440.png`});
const tog = page.locator("nav.side .navtog"); if (await tog.count()) { await tog.click(); await page.waitForTimeout(600); await page.screenshot({path: `${out}/${tag}-rail-open-1440.png`}); await tog.click(); await page.waitForTimeout(500); }
const box = await page.evaluate(() => [...document.querySelectorAll("nav.side a.item")].map(a => { const r = a.getBoundingClientRect(); return [Math.round(r.top), Math.round(r.height), Math.round(a.querySelector("svg").getBoundingClientRect().width)]; }));
console.log(tag, "items [top, height, icon]:", JSON.stringify(box));
if (tag === "after") { await page.addStyleTag({content: ".toolbar .secondary{flex:1;justify-content:center} .toolbar .secondary select{min-height:44px;min-width:11rem;padding:8px 16px;font-size:var(--fs-14);text-align:center;text-align-last:center}"}); await page.waitForTimeout(300); await page.screenshot({path: `${out}/mock-filter-dropdowns-1440.png`}); }
await browser.close();
