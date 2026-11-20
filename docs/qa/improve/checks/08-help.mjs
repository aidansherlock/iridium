// 8. The help text matches the paste-your-key field: it no longer tells anyone to edit .env and restart to go live.
export default async function ({BASE, open, check, ready}) {
  const {ctx, p} = await open(); await p.goto(BASE + "/#/home"); await p.waitForSelector("#page > *"); await ready(p);
  await p.goto(BASE + "/?c=8#/settings"); await p.waitForSelector("#page .sdet");
  const t = await p.evaluate(() => [...document.querySelectorAll("#page details.sdet")].find(d => /Providers And Setup/i.test(d.querySelector("summary").textContent)).textContent);
  check("Providers And Setup says to paste the key in the field, with no restart", /paste it into/i.test(t) && /no restart/i.test(t), t.slice(-320));
  check("it no longer says to put the key in .env", !/put it in the \.env|as ODDS_API_KEY, and restart/i.test(t));
  check("it still says where alerts and automatic rescans are set (.env), which is true", /alert channel/i.test(t) && /AUTO_RESCAN_MIN/.test(t));
  check("the field it points to is on the same card", await p.locator("#page [data-nukey]").count() > 0);
  check("no script errors", !p.errors.length, p.errors.join(" | "));
  await ctx.close();
}
