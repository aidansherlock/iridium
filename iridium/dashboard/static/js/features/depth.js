// ============================================================================
// 5. Depth view for Kalshi and Polymarket. In the detail panel's Prices tab, under the venue ladder: the size on offer at
// each price near the ask, and the level where net EV after fees turns negative. The numbers are computed on the server
// from the asks stored with the scan, with the venue's own fee at that size (iridium/features/depth.py).
// A price that was only displayed (no order book read) has no depth and says so; an unknown fee shows no EV.
// The section appears only for a selection that a prediction market prices.
// ============================================================================
import {addSlot} from "../slots.js";
import {S, api, esc, signed, money, stamp} from "../core.js";

const cache = new Map(), loading = new Set();
const keyOf = p => p.selection_key + "|" + (S.status?.last_scan || "");
const n0 = x => Number(x).toLocaleString(undefined, {maximumFractionDigits: 0});
const evCell = x => x == null ? `<span class="miss">fee unknown</span>` : `<b class="${x > 0 ? "pos" : "neg"}">${signed(x, 2)}</b>`;

function venueHtml(v) {
  const how = v.verification === "book_read" ? `Book read ${esc(stamp(v.captured_ts))}` : "Displayed price, No book read";
  const head = `<div class="depth-h"><b>${esc(v.name)}</b><span class="muted small">${how}</span></div>`;
  if (!v.levels.length) return `<div class="depthv">${head}<div class="muted small">${esc(v.why_empty || "No asks on this side.")} Depth appears when the venue's order book is read on a live scan.</div></div>`;
  const rows = v.levels.map((r, i) => `${v.turn === i ? `<tr class="dturn"><td colspan="5">Net EV after fees turns negative from here</td></tr>` : ""}
    <tr class="${v.turn != null && i >= v.turn ? "past" : ""}"><td>$${Number(r.price).toFixed(2)}</td><td>${n0(r.size)}</td><td>${n0(r.cum_size)}</td><td>${evCell(r.ev)}</td><td>${evCell(r.ev_fill)}${r.debit_fill != null ? `<span class="sub">${money(r.debit_fill, 2)} all-in</span>` : ""}</td></tr>`).join("");
  const sum = !v.fee_known ? `The venue's fee for this market is unknown, so no EV is shown. Iridium never assumes a fee is zero.`
    : v.turn === 0 ? `No level is worth buying after fees: the best ask is already at or past the no-vig price.`
    : `Positive after fees: the first ${n0(v.positive_size)} contracts, about ${money(v.positive_debit, 2)} all-in.` + (v.more_below ? ` Every level shown is positive; the book has ${v.total_levels - v.levels.length} more.` : "");
  return `<div class="depthv">${head}<div class="tblwrap" tabindex="0" role="group" aria-label="Table"><table class="tbl compact depth"><thead><tr><th>Ask</th><th>Size</th><th>Total size</th><th>EV At this price</th><th>EV If filled to here</th></tr></thead><tbody>${rows}</tbody></table></div><div class="small depth-sum">${esc(sum)}</div></div>`;
}
const html = d => d.error ? `<div class="muted small">Depth could not be read: ${esc(d.error)}</div>`
  : (d.venues.map(venueHtml).join("") + `<div class="muted small" style="margin-top:6px">${esc(d.note)}</div>`);

async function load(p, k) {
  if (loading.has(k)) return; loading.add(k);
  try { cache.set(k, await api(`/api/depth?selection_key=${encodeURIComponent(p.selection_key)}`)); } catch (e) { cache.set(k, {error: e.message}); }
  loading.delete(k);
  for (const el of document.querySelectorAll("[data-depth]")) if (el.dataset.depth === k) el.innerHTML = html(cache.get(k));
}
addSlot("lens.depth", p => {
  if (p.best_venue?.raw_price == null) return "";      // an exchange section: shown only when the contract in the panel is an exchange contract
  const k = keyOf(p), d = cache.get(k);
  if (!d) load(p, k);
  return `<h3>Depth at the ask</h3><div data-depth="${esc(k)}">${d ? html(d) : `<div class="skeleton" style="min-height:40px"></div>`}</div>`;
});
