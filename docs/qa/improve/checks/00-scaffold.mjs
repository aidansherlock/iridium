// The scaffolding alone changes nothing a user can see: every page still draws, with no script errors.
export default async function ({BASE, open, check, ready, sleep}) {
  const {ctx, p} = await open(); await p.goto(BASE + "/#/home"); await p.waitForSelector("#page > *"); await ready(p);
  for (const pg of ["home", "opportunities", "markets", "research", "performance", "journal", "settings"]) {
    await p.goto(BASE + "/?c=" + pg + "#/" + pg); await sleep(1500);
    check(pg + " draws", await p.evaluate(() => document.getElementById("page").innerText.trim().length > 15 && !document.querySelector("#page .errbox")));
  }
  check("no script errors", !p.errors.length, p.errors.join(" | "));
  await ctx.close();
}
