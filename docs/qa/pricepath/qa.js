// Full check of the Research price-and-value chart against a private demo instance. node qa.js <width> <height>
const {open, BASE, settle} = require("./lib.js");
const W = Number(process.argv[2] || 1360), H = Number(process.argv[3] || 900);
const mobile = W < 600;
let fails = 0, passes = 0;
const ok = (cond, name, detail = "") => { if (cond) passes++; else { fails++; console.log("FAIL", name, detail); } };
const norm = s => s.replace(/−/g, "-").replace(/\s+/g, " ").trim();
const GAME = "demo-mlb-ab-slc-2026-11-13";
const arg = v => `[data-arg='${JSON.stringify(v)}']`;
(async () => {
  const {browser, page, errors, ctx} = await open({viewport: {width: W, height: H}, touch: mobile, mobile});
  // offline: nothing outside this machine may be reached (team crests from a CDN are the app's own, pre-existing, and are blocked here)
  const outside = [];
  await ctx.route(u => !u.href.startsWith(BASE), r => { outside.push(r.request().url()); r.abort(); });
  const chart = (root = "") => page.evaluate(root => { const c = echarts.getInstanceByDom(document.querySelector(root + " .pp-canvas")); const o = c.getOption(); const S = id => o.series.find(s => s.id === id).data.map(d => d.value); return {book: S("book"), model: S("model"), bench: S("bench"), ev: S("ev"), marks: S("marks"), x: [o.xAxis[0].min, o.xAxis[0].max], y: [o.yAxis[0].min, o.yAxis[0].max], evY: [o.yAxis[1].min, o.yAxis[1].max], zoom: [o.dataZoom[0].start, o.dataZoom[0].end], step: o.series.map(s => s.step), areas: (o.series[0].markArea.data || []).map(a => a[0].name), endLabel: o.series[0].endLabel.show}; }, root);
  const rows = () => page.evaluate(() => { const d = document.querySelector(".pp-obs"); d.open = true; return [...d.querySelectorAll("tbody tr")].map(tr => [...tr.cells].map(c => c.innerText.trim())); });
  const tip = async () => norm(await page.locator(".pp-tip").innerText());
  const head = async () => norm(await page.locator("#page .pp-head").innerText());
  const kase = async k => { await page.click(".pp-ex " + arg(k)); await page.waitForFunction(k => document.querySelector(".pp-ex [aria-pressed=true]")?.dataset.arg === JSON.stringify(k) && document.querySelector(".pp-canvas canvas"), k); await page.waitForTimeout(150); };
  const key = async k => { await page.locator(".pp-plot").focus(); await page.keyboard.press(k); await page.waitForTimeout(60); };
  const hoverAt = async iso => {
    await page.evaluate(() => { document.activeElement && document.activeElement.blur(); document.querySelector(".pp-plot").scrollIntoView({block: "center"}); });
    const pt = await page.evaluate(iso => { const c = echarts.getInstanceByDom(document.querySelector(".pp-canvas")); const r = document.querySelector(".pp-canvas").getBoundingClientRect(); return [r.x + c.convertToPixel({xAxisIndex: 0}, new Date(iso).getTime()), r.y + 60]; }, iso);
    if (mobile) await page.touchscreen.tap(pt[0], pt[1]); else { await page.mouse.move(pt[0] - 3, pt[1] + 2); await page.mouse.move(pt[0], pt[1]); }
    await page.waitForTimeout(140);
  };
  const r2 = x => Math.round(x * 100) / 100;

  // ---- Research: layout and neighbours preserved
  await page.goto(`${BASE}/#/research/game/${GAME}?tab=markets`);
  await page.waitForSelector(".pp-canvas canvas"); await settle(page);
  ok(await page.locator('h2:has-text("Price History")').count() === 1, "Price History card kept");
  ok(await page.locator('[data-act="mk.enhance"]').count() >= 1 && await page.locator('[data-act="log.pick"]').count() >= 1, "Enhance Chart and Record Bet kept");
  ok(await page.locator('[data-act="rs.mkt"]').count() === 3 && await page.locator('[data-act="rs.mside"]').count() === 2, "market and side selectors kept");
  let h = await head();
  ok(/Atlanta Braves/.test(h) && /Moneyline/.test(h) && /Full game/.test(h) && /times in .+\(/.test(h) && /DEMO/i.test(h), "header names book, selection, line, period, timezone, label", h);
  let c = await chart();
  ok(c.step.slice(0, 4).every(s => s === "end"), "series are steps (end)");
  ok(c.model.length >= 1 && c.ev.length >= 1, "real demo game: scan forecast recorded and EV drawn", JSON.stringify([c.model.length, c.ev.length]));
  ok(c.ev.every(p => p[0] >= c.model[0][0]), "EV never drawn before the first forecast existed");
  const notes = norm(await page.locator(".pp-notes").innerText());
  ok(/Model history\. \d+ forecast/.test(notes) && /Before that no forecast was recorded/.test(notes), "missing model history is labelled", notes);
  // book switch keeps window and scale
  await page.click('[data-act="pp.zoom"]' + arg("in")); await page.waitForTimeout(100);
  const before = await chart(); const books = await page.locator(".pp-books .chipbtn").count();
  await page.locator(".pp-books .chipbtn").nth(2).click(); await page.waitForTimeout(150);
  const after = await chart();
  ok(books >= 5, "book selector lists the books", String(books));
  ok(JSON.stringify(before.x) === JSON.stringify(after.x) && JSON.stringify(before.y) === JSON.stringify(after.y) && JSON.stringify(before.zoom) === JSON.stringify(after.zoom) && before.zoom[1] - before.zoom[0] < 99, "book switch keeps time window and probability scale", JSON.stringify([before.zoom, after.zoom, before.y, after.y]));
  ok(JSON.stringify(before.book) !== JSON.stringify(after.book), "book switch changes the cyan series");
  ok(/DraftKings|FanDuel|BetMGM/.test(await head()), "header follows the selected book", await head());
  await page.click('[data-act="pp.zoom"]' + arg("reset")); await page.waitForTimeout(80);
  ok((await chart()).zoom.join() === "0,100", "reset zoom");
  // other markets of the same game
  await page.locator('[data-act="rs.mkt"]').nth(2).click(); await page.waitForSelector(".pp-canvas canvas"); await page.waitForTimeout(300);
  ok(/Over|Under/.test(await head()), "totals selection renders", await head());
  await page.locator('[data-act="rs.mkt"]').nth(0).click(); await page.waitForSelector(".pp-canvas canvas"); await page.waitForTimeout(300);

  // ---- worked example: fixed 51% forecast
  await page.click('[data-act="pp.example"]'); await page.waitForSelector(".pp-ex"); await page.waitForTimeout(200);
  ok(/FIXTURE/i.test(await head()) && /Never live/.test(norm(await page.locator(".pp-ex").innerText())), "example is labelled Fixture");
  const want = [["-110", "52.38%", "-1.38 pp", "-$2.64", 52.38, -2.64], ["+100", "50.00%", "+1.00 pp", "+$2.00", 50, 2], ["+105", "48.78%", "+2.22 pp", "+$4.55", 48.78, 4.55]];
  let t = (await rows()).filter(r => r[1].includes("quote"));
  c = await chart();
  const pts = c.book.filter(p => p[1] != null); const evp = c.ev.filter(p => p[1] != null);
  for (let i = 0; i < 3; i++) {
    const w = want[i];
    ok(norm(t[i][3]) === w[0] && t[i][4] === w[1] && t[i][5] === "51.00%" && norm(t[i][6]) === w[2] && norm(t[i][7]) === w[3], `table row ${w[0]}`, JSON.stringify(t[i]));
    ok(r2(100 * pts[i][1]) === w[4] && r2(evp[i][1]) === w[5], `chart point ${w[0]}`, JSON.stringify([pts[i], evp[i]]));
    await key("Home"); for (let k = 0; k <= i; k++) await key("ArrowRight");          // row 0 is the forecast becoming available
    let tp = await tip();
    ok(tp.includes(`Odds ${w[0]} `) && tp.includes(`Break-Even ${w[1]}`) && tp.includes("Forecast 51.00%") && tp.includes(`Edge ${w[2]}`) && tp.includes(`EV Per $100 ${w[3]}`), `tooltip (keyboard) ${w[0]}`, tp);
    await hoverAt(new Date(Date.UTC(2026, 10, 10, 17, 30 * i + (i === 2 ? 1 : 7))).toISOString());      // the last capture is the end of the record
    tp = await tip();
    ok(tp.includes(`Odds ${w[0]} `) && tp.includes(`Break-Even ${w[1]}`) && tp.includes(`Edge ${w[2]}`) && tp.includes(`EV Per $100 ${w[3]}`) && (i === 2 || /Quote last seen [67] min before the cursor/.test(tp)), `tooltip (${mobile ? "tap" : "hover"} between observations) ${w[0]}`, tp);
  }
  ok(c.endLabel === true, "endpoint label shown");
  ok(c.model.filter(p => p[1] != null).every(p => p[1] === 0.51), "quote-only change: forecast stays 51% while EV moves");
  const all = await rows();
  ok(all[0][1] === "forecast" && all[0][7] === "Unavailable", "before any quote EV is unavailable", JSON.stringify(all[0]));
  await key("End"); ok(norm(await page.locator(".pp-live").evaluate(e => e.textContent)).includes("EV per $100 +$4.55"), "screen-reader live text follows keyboard inspection");
  await key("+"); const z = (await chart()).zoom; ok(z[1] - z[0] < 99, "keyboard + zooms", JSON.stringify(z)); await key("0"); ok((await chart()).zoom.join() === "0,100", "keyboard 0 resets");
  await key("End"); await key("Escape"); if (!mobile) ok(await page.locator(".pp-tip").isHidden(), "Escape hides the cursor reading");
  await page.evaluate(() => document.querySelector(".pp").scrollIntoView({block: "start"})); await hoverAt("2026-11-10T17:37:00Z"); await page.screenshot({path: `shot-fixed51-${W}.png`});

  // ---- forecast-only update
  await kase("forecast_only"); t = await rows(); c = await chart();
  const fr = t.find(r => r[1] === "forecast" && r[5] === "53.50%");
  ok(!!fr && norm(fr[3]) === "+100" && norm(fr[6]) === "+3.50 pp" && norm(fr[7]) === "+$7.00", "forecast-only update re-prices the unchanged quote", JSON.stringify(fr));
  ok(c.book.filter(p => p[1] != null).every(p => p[1] === 0.5) && c.ev.some(p => r2(p[1]) === 2) && c.ev.some(p => r2(p[1]) === 7), "forecast-only: cyan flat, EV steps +2.00 to +7.00");
  ok(t.some(r => /stale quote/.test(r[10])) && t.some(r => /expired quote/.test(r[10])) && /stale quote/.test(await page.locator(".pp-legend").innerText()), "an unchanged quote is marked stale as it ages");
  await hoverAt("2026-11-10T17:40:00Z"); ok((await tip()).includes("EV Per $100 +$2.00"), "before the forecast update the old forecast applies", await tip());
  await hoverAt("2026-11-10T17:50:00Z"); ok((await tip()).includes("EV Per $100 +$7.00") && (await tip()).includes("Forecast 53.50%"), "after it, the new one", await tip());

  // ---- late-arriving quote
  await kase("late_quote"); t = await rows();
  await hoverAt("2026-11-10T17:45:00Z"); let tp = await tip();
  ok(tp.includes("Odds -105 ") && !tp.includes("+110"), "late quote is invisible before Iridium first saw it", tp);
  await hoverAt("2026-11-10T18:02:00Z"); tp = await tip();
  ok(tp.includes("Odds +110 ") && /late quote: book time Nov 10, .*first seen Nov 10/.test(tp), "late quote enters at first-seen time and says so", tp);
  ok(/late quote/.test(t[t.length - 1][10]), "table notes the late quote", JSON.stringify(t[t.length - 1]));

  // ---- suspended market
  await kase("suspended"); t = await rows(); c = await chart();
  ok(c.book.some(p => p[1] == null) && c.ev.some(p => p[1] == null) && c.areas.includes("Suspended"), "suspension breaks both series and is shaded", JSON.stringify(c.areas));
  const sr = t.find(r => /market suspended/.test(r[10]));
  ok(!!sr && sr[3] === "N/A" && sr[7] === "Unavailable", "suspended row has no price and no EV", JSON.stringify(sr));
  await hoverAt("2026-11-10T17:45:00Z"); ok((await tip()).includes("EV Per $100 Unavailable") && (await tip()).includes("market suspended"), "cursor inside the suspension shows EV unavailable", await tip());
  await hoverAt("2026-11-10T18:10:00Z"); ok((await tip()).includes("EV Per $100 +$2.00"), "EV returns when the market reopens", await tip());

  // ---- exact-line change
  await kase("line_change"); c = await chart();
  ok(await page.locator(".pp-lines button").count() === 2, "line selector offers both lines");
  ok(/Over 9/.test(await head()), "defaults to the current line", await head());
  ok(c.book.filter(p => p[1] != null).every(p => p[0] >= Date.UTC(2026, 10, 10, 18, 0)) && c.model.every(p => p[1] === 0.47) && c.areas.some(a => /Line 8.5/.test(a)), "Over 9 has only its own quotes and its own forecast", JSON.stringify([c.model, c.areas]));
  t = await rows(); const lr = t[t.length - 1];
  ok(norm(lr[3]) === "+100" && lr[5] === "47.00%" && norm(lr[7]) === "-$5.34", "integer total: EV carries the push refund", JSON.stringify(lr));
  ok(/push refunds the stake/.test(norm(await page.locator(".pp-notes").innerText())), "push treatment is stated");
  await page.locator(".pp-lines button").first().click(); await page.waitForTimeout(150); c = await chart(); t = await rows();
  ok(/Over 8.5/.test(await head()) && c.model.every(p => p[1] === 0.51) && c.areas.some(a => /Line 9/.test(a)), "Over 8.5 keeps its own forecast and ends when the book moves", JSON.stringify([c.model, c.areas]));
  ok(t.some(r => /quoted 9 here, a different bet/.test(r[10]) && r[7] === "Unavailable") && t.filter(r => r[7] !== "Unavailable").every(r => r[5] === "51.00%"), "after the move the 8.5 bet has no price; the 9 forecast never leaks in", JSON.stringify(t.map(r => [r[3], r[5], r[7], r[10]])));

  // ---- no-vig benchmark without a forecast
  await kase("novig_only"); c = await chart(); t = await rows();
  ok(c.bench.filter(p => p[1] != null).length === 3 && c.model.length === 0 && c.ev.length === 0, "benchmark drawn, no model line, no EV", JSON.stringify([c.bench.length, c.model.length, c.ev.length]));
  ok(t.every(r => r[7] === "Unavailable" && r[5] === "N/A"), "every row: forecast N/A, EV unavailable");
  const lg = norm(await page.locator(".pp-legend").innerText()); let nn = norm(await page.locator(".pp-notes").innerText());
  ok(/Pinnacle No-Vig/.test(lg) && /none recorded/.test(lg) && /No Iridium forecast is recorded/.test(nn) && /not an Iridium forecast/.test(nn) && /power de-vig/.test(nn), "benchmark is labelled with source and method, apart from the model", lg + " || " + nn);
  await hoverAt("2026-11-10T17:35:00Z"); tp = await tip(); ok(/Pinnacle No-Vig \d\d\.\d\d%/.test(tp) && tp.includes("EV Per $100 Unavailable"), "tooltip shows the benchmark and no EV", tp);
  await page.locator(".pp-books .chipbtn").first().click(); await page.waitForTimeout(120); ok(/Pinnacle/.test(await head()), "switch to Pinnacle in the example");

  // ---- single snapshot, undated forecast
  await kase("single"); c = await chart(); nn = norm(await page.locator(".pp-notes").innerText());
  ok(c.book.filter(p => p[1] != null).length === 1 && c.model.length === 0 && c.ev.length === 0, "single snapshot is one timestamped point; undated forecast is not on the timeline", JSON.stringify(c.book));
  ok(/Current forecast 51.00%\. Its issue time is unknown/.test(nn), "undated forecast shown as a summary outside the timeline", nn);

  // ---- back to the game, Enhance Chart, Record Bet, navigation, other charts
  await page.click('[data-act="pp.example"]'); await page.waitForFunction(() => !document.querySelector(".pp-ex") && document.querySelector(".pp-canvas canvas"));
  ok(/DEMO/i.test(await head()), "Back To This Game restores the real selection");
  await page.evaluate(() => document.querySelector(".pp").scrollIntoView({block: "start"})); await page.waitForTimeout(150); await page.screenshot({path: `shot-research-${W}.png`});
  await page.locator('#page [data-act="mk.enhance"]').first().click(); await page.waitForSelector("#modal-root .pp-canvas canvas"); await page.waitForTimeout(400);
  ok(await page.locator("#modal-root .pp.big").count() === 1 && await page.locator("#modal-root .pp-books .chipbtn").count() >= 5, "Enhance Chart opens the chart at large size");
  const mh = await page.evaluate(() => { const m = document.querySelector("#modal-root .modal"); const c = document.querySelector("#modal-root .pp-canvas"); return [m.scrollWidth <= m.clientWidth + 1, c.clientWidth, c.clientHeight]; });
  ok(mh[0] && mh[1] > 250 && mh[2] > 300, "modal chart fits without sideways scroll", JSON.stringify(mh));
  await page.screenshot({path: `shot-enhance-${W}.png`});
  await page.keyboard.press("Escape"); await page.waitForTimeout(250);
  ok(await page.locator("#modal-root [role=dialog]").count() === 0 && await page.locator("#page .pp-canvas canvas").count() === 1, "closing Enhance leaves the Research chart intact");
  await page.locator('#page [data-act="log.pick"]').first().click(); await page.waitForSelector("#modal-root [role=dialog]");
  ok(/Record Bet/.test(await page.locator("#modal-root").innerText()), "Record Bet opens"); await page.keyboard.press("Escape"); await page.waitForTimeout(250);
  const over = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  ok(over <= 1, "no sideways page scroll", String(over));
  // Markets page: its own charts and the Enhance route from a signal row (with saved decisions marked)
  await page.goto(`${BASE}/#/markets`); await settle(page); await page.waitForTimeout(500);
  const rowSel = W < 1024 ? ".ocard .clickable" : "#page tr.clickable";
  if (await page.locator(rowSel).count()) {
    await page.locator(rowSel).first().click(); await page.waitForTimeout(500);
    ok(await page.locator(".oc svg").count() >= 1, "Markets evidence keeps its original chart");
    await page.locator('[data-act="mk.enhance"]:visible').first().click(); await page.waitForSelector("#modal-root .pp-canvas canvas"); await page.waitForTimeout(700);
    ok(await page.locator("#modal-root .pp.big").count() === 1, "Enhance Chart from Markets opens the new chart");
    console.log("   decision / journal markers in the Markets Enhance chart:", (await chart("#modal-root")).marks.length);
    await page.keyboard.press("Escape"); await page.waitForTimeout(250);
  } else ok(false, "no Pinnacle move rows to test Markets with");
  await page.goto(`${BASE}/#/performance`); await settle(page); ok(/Performance/.test(await page.locator("#page-title").innerText()), "navigation still works");
  await page.goto(`${BASE}/#/research/game/${GAME}?tab=stats`); await settle(page); await page.waitForSelector(".bars svg", {timeout: 8000}).catch(() => {}); ok(await page.locator(".bars svg").count() >= 1, "Research bar charts still render");
  const real = errors.filter(e => !/404|ERR_FAILED|requestfailed|net::/.test(e));
  ok(real.length === 0, "no script errors", JSON.stringify(real));
  ok(outside.every(u => /espncdn/.test(u)), "offline: the chart reaches nothing outside this machine", JSON.stringify([...new Set(outside)].slice(0, 5)));
  console.log(`${W}x${H}: ${passes} passed, ${fails} failed · outside requests blocked: ${[...new Set(outside.map(u => new URL(u).host))].join(", ") || "none"}`);
  await browser.close(); process.exit(fails ? 1 : 0);
})().catch(e => { console.error("CRASH", e); process.exit(2); });
