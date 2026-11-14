// A plain 30 s look at the background light on Home, pointer parked, at normal speed.
//   node docs/qa/signature/record-light.mjs <out.webm> <base of a private demo instance>
// The browser is told the system asks for reduced motion (as this machine does); Motion is Full by default, so the light moves.
import {createRequire} from "node:module";
import {mkdtempSync, readdirSync, copyFileSync, rmSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";
const require = createRequire("C:/Users/aidan/AppData/Local/npm-cache/_npx/9833c18b2d85bc59/node_modules/");
const {chromium} = require("playwright-core");
const out = process.argv[2], SITE = process.argv[3];
const W = 1440, H = 900, dir = mkdtempSync(join(tmpdir(), "iridium-rec-"));
const browser = await chromium.launch({channel: "msedge", headless: true});
const context = await browser.newContext({viewport: {width: W, height: H}, deviceScaleFactor: 1, reducedMotion: "reduce", colorScheme: "dark", recordVideo: {dir, size: {width: W, height: H}}});
await context.addInitScript(() => { try { document.documentElement.style.background = "#0A0D13"; localStorage.setItem("iridium.prefs", JSON.stringify({intro: "off"})); } catch (e) {} });
const page = await context.newPage();
await page.goto(SITE + "/?v=9#/home");
await page.mouse.move(1180, 640);
await page.waitForTimeout(30000);
await context.close();
await browser.close();
copyFileSync(join(dir, readdirSync(dir).find(f => f.endsWith(".webm"))), out);
rmSync(dir, {recursive: true, force: true});
console.log("saved " + out);
