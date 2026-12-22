// ============================================================================
// Overlapping totals. In the detail panel's Prices tab, for a total: an Over at one book that sits under an Under at
// another, so a final score between the two lines pays both. Worked out on the server from the prices the last scan
// stored (iridium/engine/middles.py, GET /api/middles); no request leaves this computer. The section appears only when
// a game has one. It is never a sure return: both orders must fill, at these prices, at the same time.
// ============================================================================
import {addSlot} from "../slots.js";
import {S, api, esc, pct, money, minus, amer} from "../core.js";

const cache = new Map(), loading = new Set();
const keyOf = p => p.event.id + "|" + (S.status?.last_scan || "");
const leg = (side, q) => `${side} ${q.point} · ${esc(q.name || q.book)} ${minus(amer(q.decimal))}`;
const row = m => `<tr><td>${leg("Over", m.over)}<div class="sub">${leg("Under", m.under)}</div></td>
  <td class="num">${m.window.length ? `${m.window[0]} to ${m.window[m.window.length - 1]}` : "None"}</td>
  <td class="num">${minus(money(100 * m.outside_net, 2))}</td><td class="num">${minus(money(100 * m.middle_net, 2))}</td>
  <td class="num">${pct(m.breakeven_zone_prob, 2)}</td><td class="num">${m.zone_prob_fair == null ? "Unknown" : pct(m.zone_prob_fair, 2)}</td></tr>`;
const html = list => `<h3>Overlapping totals</h3><div class="tblwrap" tabindex="0" role="group" aria-label="Overlapping totals"><table class="tbl compact"><thead><tr><th>Legs</th><th class="num">Both pay on</th><th class="num">Outside<br><small>Per $100</small></th><th class="num">Inside<br><small>Per $100</small></th><th class="num">Needed<br><small>To break even</small></th><th class="num">Reference chance</th></tr></thead><tbody>${list.map(row).join("")}</tbody></table></div>
  <p class="muted small" style="margin-top:6px">Per $100 across both legs, split so either leg paying alone returns the same. Needed is how often the total must land inside the window for the pair to pay for itself; the chance it does is not priced here. ${esc(list[0].note)}</p>`;

async function load(p, k) {
  loading.add(k);
  try { cache.set(k, (await api(`/api/middles?event_id=${encodeURIComponent(p.event.id)}`)).middles); } catch (e) { cache.set(k, []); }
  loading.delete(k);
  for (const el of document.querySelectorAll("[data-middles]")) if (el.dataset.middles === k) el.innerHTML = cache.get(k).length ? html(cache.get(k)) : "";
}
addSlot("lens.depth", p => {
  if (p.market !== "totals") return "";
  const k = keyOf(p);
  if (!cache.has(k) && !loading.has(k)) load(p, k);
  return `<div data-middles="${esc(k)}">${cache.get(k)?.length ? html(cache.get(k)) : ""}</div>`;
});
