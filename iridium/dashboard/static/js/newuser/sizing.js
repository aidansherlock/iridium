// ============================================================================
// 9. A safer starting size. A new desk starts at half of Iridium's standard sizing (one-eighth Kelly, no bet above 1.5% of
// bankroll) and the first-run dialog says so. The two numbers are now fields in that dialog and in Settings > Edit, so they
// can be changed without opening a file; once saved, the choice is the user's. A desk that already finished setup sees the
// numbers it has always used and nothing changes for it (iridium/newuser/sizing.py has the rules).
// ============================================================================
import {addSlot} from "../slots.js";
import {S, esc} from "../core.js";

const CHOICES = [[0.125, "One-eighth"], [0.25, "Quarter"], [0.5, "Half"]];
const pct = x => +(100 * x).toFixed(2);
addSlot("setup.sizing", u => {
  const k = Number(S.status?.kelly_fraction ?? 0.25), m = Number(S.status?.max_stake_pct ?? 0.03);
  const opts = CHOICES.some(([v]) => Math.abs(v - k) < 1e-9) ? CHOICES : [...CHOICES, [k, `${+k.toFixed(3)}×`]].sort((a, b) => a[0] - b[0]);   // a value set by hand stays selectable
  return `<label class="f" title="Kelly fraction">Kelly<select name="kelly_fraction">${opts.map(([v, l]) => `<option value="${v}" ${Math.abs(v - k) < 1e-9 ? "selected" : ""}>${esc(l)}</option>`).join("")}</select></label>
      <label class="f" title="Percent of bankroll">Max bet (%)<input name="max_stake_pct" type="number" min="0.1" max="25" step="0.1" value="${pct(m)}" required></label>
      <label class="f" data-cap-confirm hidden>Type RAISE to go above 5%<input name="cap_confirm" type="text" autocomplete="off" spellcheck="false"></label>`;
});
// a cap above 5% is asked for twice: the server refuses it without the typed word, and keeps a log of each raise
document.addEventListener("input", e => {
  if (e.target.name !== "max_stake_pct") return;
  const box = e.target.form?.querySelector("[data-cap-confirm]");
  if (box) box.hidden = !(Number(e.target.value) > Math.max(5, pct(Number(S.status?.max_stake_pct ?? 0.03))));
});
addSlot("setup.save", (d, body) => {
  const k = Number(d.kelly_fraction), m = Number(d.max_stake_pct) / 100;
  if (k > 0) body.kelly_fraction = k;
  if (m > 0) body.max_stake_pct = m;
  if (d.cap_confirm) body.cap_confirm = String(d.cap_confirm).trim();
});
