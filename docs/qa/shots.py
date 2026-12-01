"""Screenshot every screen at four viewports against a running demo server (see docs/VALIDATION.md)."""
import asyncio, sys, os, json
from playwright.async_api import async_playwright
BASE = os.environ.get("IRIDIUM_QA_BASE", "http://127.0.0.1:8791")
OUT = os.environ.get("IRIDIUM_QA_OUT") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "shots")
os.makedirs(OUT, exist_ok=True)
VIEWPORTS = {"1920": {"width": 1920, "height": 1080}, "1440": {"width": 1440, "height": 960}, "1024": {"width": 1024, "height": 900}, "768": {"width": 768, "height": 1024}, "390": {"width": 390, "height": 844}, "360": {"width": 360, "height": 780},
             "zoom200": {"width": 1440, "height": 900, "zoom": 2}}   # zoom200: a 1440 window at 200% browser zoom (720 CSS px wide)
ONLY = sys.argv[1:] or list(VIEWPORTS)


async def shot(page, name, full=True):
    await page.wait_for_timeout(500)
    await page.screenshot(path=f"{OUT}/{name}.png", full_page=full)


async def main():
    errors = []
    async with async_playwright() as p:
        b = await p.chromium.launch()
        for vname in ONLY:
            vp = dict(VIEWPORTS[vname]); zoom = vp.pop("zoom", 1)
            ctx = await b.new_context(viewport={"width": vp["width"] // zoom, "height": vp["height"] // zoom}, device_scale_factor=zoom)
            page = await ctx.new_page()
            page.on("console", lambda m, v=vname: errors.append((v, m.type, m.text)) if m.type in ("error", "warning") else None)
            page.on("pageerror", lambda e, v=vname: errors.append((v, "pageerror", str(e))))
            await page.goto(BASE + "/")
            await page.wait_for_timeout(1900)
            await page.screenshot(path=f"{OUT}/{vname}_intro.png")
            await page.wait_for_timeout(2600)
            if await page.locator(".modal-bg").count():
                await shot(page, f"{vname}_setup", False)
                await page.fill("input[name=bankroll]", "2000")
                adv = page.locator(".setup-advanced > summary")          # the unit and the individual books are under one disclosure on a first run
                if await adv.count() and not await page.locator("input[name=unit_size]").is_visible():
                    await adv.click()
                await page.fill("input[name=unit_size]", "20")
                await page.check("input[data-arg='\"draftkings\"']")
                await page.check("input[data-arg='\"fanduel\"']")
                await page.click(".modal form button.btn:not(.ghost)")
                await page.wait_for_timeout(800)
            await shot(page, f"{vname}_home")
            await page.goto(BASE + "/#/opportunities"); await page.wait_for_timeout(1200)
            await shot(page, f"{vname}_opportunities")
            # watch list + the detail panel (beside the list on wide screens, a full-screen sheet on phones) and its four sections
            await page.click("button[data-act='opp.filter'][data-arg='\"all\"']")
            await page.wait_for_timeout(400)
            await shot(page, f"{vname}_opportunities_all")
            rows = page.locator("[data-act='opp.open']:visible")
            if await rows.count():
                await rows.first.click(); await page.wait_for_timeout(2000)
                await shot(page, f"{vname}_opportunity_panel", False)
                for t in ("Evidence", "Risk", "History"):
                    await page.locator(f"#lens .ltabs [role=tab]:has-text('{t}')").click(); await page.wait_for_timeout(800)
                    await shot(page, f"{vname}_panel_{t.lower()}", False)
                tl = page.locator("#lens [data-tl] input[type=range]")
                if await tl.count(): await tl.first.fill("0"); await page.wait_for_timeout(300); await shot(page, f"{vname}_panel_timeline", False)
                await page.locator("#lens .ltabs [role=tab]:has-text('Prices')").click(); await page.wait_for_timeout(500)
                lr = page.locator("#lens .ladder .lrow")
                if await lr.count(): await lr.first.click(); await page.wait_for_timeout(300); await shot(page, f"{vname}_panel_venue", False)
                pins = page.locator("#lens button[data-act='dock.pin']")
                if await pins.count() and vp["width"] // zoom >= 1024:
                    await pins.first.click(); await page.wait_for_timeout(200)
                    nxt = page.locator(".lens-list tr[data-key]").nth(1) if await page.locator(".lens-list tr[data-key]").count() > 1 else None
                    if nxt: await nxt.click(); await page.wait_for_timeout(1500); await page.locator("#lens button[data-act='dock.pin']").first.click(); await page.wait_for_timeout(200)
                    if await page.locator("#dock button[data-act='dock.compare']:enabled").count():
                        await page.click("#dock button[data-act='dock.compare']"); await page.wait_for_timeout(800)
                        await shot(page, f"{vname}_compare", False)
                        await page.keyboard.press("Escape"); await page.wait_for_timeout(300)
                    await page.click("#dock button[data-act='dock.clear']"); await page.wait_for_timeout(200)
                if await page.locator("#lens button[data-act='opp.lensOff']").count(): await page.click("#lens button[data-act='opp.lensOff']"); await page.wait_for_timeout(500)
                await page.keyboard.press("Escape"); await page.wait_for_timeout(300)
                await page.keyboard.press("Control+k"); await page.wait_for_timeout(400)
                await page.keyboard.type("nba"); await page.wait_for_timeout(300)
                await shot(page, f"{vname}_command_menu", False)
                await page.keyboard.press("Escape"); await page.wait_for_timeout(300)
                if vname == "390":
                    fb = page.locator(".filters-m:visible")
                    if await fb.count(): await fb.click(); await page.wait_for_timeout(500); await shot(page, f"{vname}_filter_sheet", False); await page.keyboard.press("Escape"); await page.wait_for_timeout(300)
            # markets
            await page.goto(BASE + "/#/markets"); await page.wait_for_timeout(1200)
            await shot(page, f"{vname}_markets")
            r = page.locator("[data-act='mk.open']:visible")
            if await r.count():
                await r.first.click(); await page.wait_for_timeout(700)
                await shot(page, f"{vname}_markets_open")
                await page.locator("[data-act='mk.enhance']:visible").first.click(); await page.wait_for_timeout(700)
                await shot(page, f"{vname}_markets_enhance", False)
                await page.keyboard.press("Escape"); await page.wait_for_timeout(300)
            # research
            await page.goto(BASE + "/#/research?league=nba"); await page.wait_for_timeout(1200)
            await shot(page, f"{vname}_research")
            g = page.locator("a.game:visible")
            if await g.count():
                await g.first.click(); await page.wait_for_timeout(1500)
                await shot(page, f"{vname}_game_overview")
                await page.locator("[data-act='rs.tab'][data-arg='\"markets\"']:visible").first.click(); await page.wait_for_timeout(1200)
                await shot(page, f"{vname}_game_markets")
                await page.locator("[data-act='rs.tab'][data-arg='\"stats\"']:visible").first.click(); await page.wait_for_timeout(1800)
                await shot(page, f"{vname}_game_stats")
                pl = page.locator("[data-act='rs.player']:visible")
                if await pl.count():
                    await pl.first.click(); await page.wait_for_timeout(1800)
                    await shot(page, f"{vname}_player")
                    await page.locator("[data-act='rs.sub'][data-arg='\"matchup\"']:visible").first.click(); await page.wait_for_timeout(1800)
                    await shot(page, f"{vname}_player_matchup")
                    await page.locator("[data-act='rs.sub'][data-arg='\"supporting\"']:visible").first.click(); await page.wait_for_timeout(1200)
                    await shot(page, f"{vname}_player_supporting")
                await page.locator("[data-act='rs.tab'][data-arg='\"lineups\"']:visible").first.click(); await page.wait_for_timeout(1800)
                await shot(page, f"{vname}_game_lineups")
                await page.locator("[data-act='rs.tab'][data-arg='\"history\"']:visible").first.click(); await page.wait_for_timeout(1200)
                await shot(page, f"{vname}_game_history")
            # performance / journal / settings
            await page.goto(BASE + "/#/performance"); await page.wait_for_timeout(1500)
            await shot(page, f"{vname}_performance")
            await page.locator("[data-act='pf.scope'][data-arg='\"recommendations\"']:visible").first.click(); await page.wait_for_timeout(600)
            await shot(page, f"{vname}_performance_recs")
            await page.goto(BASE + "/#/journal"); await page.wait_for_timeout(1500)
            await shot(page, f"{vname}_journal")
            jr = page.locator("tr.jrow")
            if await jr.count():
                await jr.first.click(); await page.wait_for_timeout(1200); await shot(page, f"{vname}_journal_context", False); await page.keyboard.press("Escape"); await page.wait_for_timeout(300)
            await page.locator("[data-act='log.open']:visible").first.click(); await page.wait_for_timeout(600)
            await shot(page, f"{vname}_logform", False)
            await page.keyboard.press("Escape")
            await page.goto(BASE + "/#/settings"); await page.wait_for_timeout(1500)
            await shot(page, f"{vname}_settings")
            await ctx.close()
        await b.close()
    errs=[e for e in errors if "ERR_TUNNEL" not in e[2] and "Failed to load resource" not in e[2]]; print(json.dumps(errs, indent=1)[:6000]); print("network-only errors:", len(errors)-len(errs))
    print("errors:", len(errors))

asyncio.run(main())
