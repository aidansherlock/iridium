// usage: node shots.mjs <port> <outdir> <tag>
import {createRequire} from "node:module";
import fs from "node:fs";
const require = createRequire("C:/Users/aidan/AppData/Local/npm-cache/_npx/9833c18b2d85bc59/node_modules/");
const {chromium} = require("playwright-core");
const [port, out, tag] = process.argv.slice(2);
const base = `http://127.0.0.1:${port}`;
fs.mkdirSync(out, {recursive: true});
const browser = await chromium.launch({channel: "msedge"});
const sizes = [[1440, 900, "1440"], [390, 844, "390"]];
const settle = async page => { await page.waitForTimeout(700); await page.evaluate(() => document.fonts.ready); };
for (const [w, h, name] of sizes) {
  const ctx = await browser.newContext({viewport: {width: w, height: h}, reducedMotion: "reduce"});
  await ctx.addInitScript(() => { try { localStorage.setItem("iridium.prefs", JSON.stringify({intro: "off"})); } catch (e) {} });
  const page = await ctx.newPage();
  const errs = []; page.on("pageerror", e => errs.push(String(e))); page.on("console", m => { if (m.type() === "error") errs.push(m.text()); });
  const shot = async n => { await settle(page); await page.screenshot({path: `${out}/${tag}-${n}-${name}.png`}); };
  await page.goto(base + "/"); await page.waitForSelector("#page *"); await shot("first");
  console.log(name, "first route:", await page.evaluate(() => location.hash), "dialog:", await page.evaluate(() => !!document.querySelector("#modal-root [role=dialog]")));
  if (await page.locator("#modal-root form").count()) { await page.locator("#modal-root form").evaluate(f => f.requestSubmit()); await page.waitForSelector("#modal-root [role=dialog]", {state: "detached"}).catch(() => console.log("dialog stayed")); await shot("home"); }
  await page.goto(base + "/#/opportunities?filter=all"); await page.waitForSelector("#page .toolbar"); await shot("table");
  // open the first row's detail
  const row = page.locator(w > 1023 ? "#page tr[data-key]" : "#page .opp-cards [data-key]").first();
  if (await row.count()) { await row.click(); await page.waitForSelector("#lens .lsum"); await shot("detail"); }
  await page.goto(base + "/overview"); await shot("overview");
  for (const r of ["journal", "performance", "home", "markets"]) { await page.goto(base + "/#/" + r); await page.waitForTimeout(300); await shot(r); }
  if (errs.length) console.log(name, "errors:", errs.slice(0, 5));
  await ctx.close();
}
await browser.close();
