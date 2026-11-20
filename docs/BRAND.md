# Iridium: brand notes

## The name

Iridium is one of the rarest metals on Earth, and it was named after the Greek *iris* (rainbow) because its salts come in so many colours. The visual identity takes both ideas: a **hard, dense black** surface and one **iridescent** accent that shifts from cyan to violet.

## Logo

`iridium/dashboard/static/logo-mark.svg` (mark), `app-icon.svg` / `app-icon.png` (mark on a black rounded square), `wordmark.svg` (logotype), `logo.svg` (lockup) and `iridium.ico` (Windows icon; `Iridium.ico` in the project root is for a Desktop shortcut). All served by the dashboard under `/static/`.

The mark is two shapes: a **rising bar** (an "I" leaning into the move) in the iridescent gradient, and a **white point** above its top-right: the last price, the thing Iridium watches. No container, so it sits on black, on white (swap the point to black), or inside the black rounded square of `app-icon.svg`. It stays legible at 16 px (favicon).

Do: keep the gradient direction top-left → bottom-right; keep the lean. Don't: recolour the mark to a flat colour except pure white or pure black for one-colour print.

## Colours (0.10 tokens)

The surfaces are the original 0.9 dark canvas (restored 2026-10-31 at the owner's request); borders, text and accents are the brighter round-10 set. Everything is defined once, as CSS custom properties in `app.css` and the matching `C` object in `core.js`; no component carries its own hex value.

| Role | Token | Hex | Use |
|---|---|---|---|
| Canvas | `--bg0` | `#0A0D13` | page background |
| Panels | `--bg1` | `#11161F` | cards, table headers (panel gradient `#131A26` to `#10151F`) |
| Elevated / Selected | `--bg2` / `--bg3` | `#182030` / `#212B3D` | nested surfaces, the selected row |
| Borders | `--line` / `--line2` | `#395574` / `#4A6A8C` | dividers (decorative, not information-bearing) |
| Text | `--t1` / `--t2` | `#F5F9FF` / `#BBCADD` | primary / secondary |
| Muted | `--t3` | `#8FA7C4` | labels and column headings |
| Context | `--text-context` | `#A8C7E8` | retained supporting text: captions, table subs, legends, notes (`.muted`); 11.1:1 on canvas, 8.1:1 on the selected row |
| Cyan | `--acc` | `#38DDF8` | selection, primary navigation, the available quote |
| Blue | `--acc3` | `#5C9DFF` | gradient partner, model bars |
| Violet | `--acc2` | `#B29AFF` | secondary analytical series (break-even, book series) |
| Volt (the outlier) | `--volt` / `--volt-ink` | `#C6F432` / `#10160A` | the one colour outside the cool palette, added 2026-11-13. Its jobs and no others: the Scan action; the mark that says where you are (rail marker, selected tab and league underline, the phone bar's active mark); keyboard focus; what is yours (your books, a watch that fired). It is not in the page's light: a thread along the line where cyan meets violet was tried and removed the same day at the owner's request. It never colours a number, a result or a price age: mint, amber and rose keep those meanings. As a dim wash over graphite it reads as olive, so it is only ever used solid |
| Positive | `--good` | `#3CE1AF` | profit, +EV, a win |
| Warning | `--warn` | `#FFD166` | stale, demo, caution |
| Negative | `--bad` | `#FF7E97` | loss, negative EV |
| Text on bright buttons | `--on-bright` | `#07111F` | labels on cyan/green/red fills |
| Inks | `--good-ink` / `--bad-ink` / `--warn-ink` / `--acc-ink` / `--acc2-ink` | lighter tints | text on the tinted chip backgrounds |

Rules: cyan means selected or primary; violet means a secondary analytical series; green and red carry economic meaning only (never decoration); a blocked recommendation is never coloured as actionable. Composite contrast is checked in `docs/qa/round10/contrast.md`.

Tiers never rely on colour alone: A / B / C letters, ELITE / STRONG / NOTABLE text chips.

## Tagline

**Find the edge.** Three words, sentence case in prose, uppercase with wide tracking under the wordmark in the dashboard header.

## Logotype

IRIDIUM in **Overpass Black (900)**, uppercase, ~1.2 px tracking, white→lavender gradient on dark and solid black on white. `wordmark.svg` and `logo.svg` embed the font so they render the same everywhere.

## Type

**The pairing: Overpass Black with Inter.** Overpass is the display face: wide, heavy and a little industrial, used for the wordmark only. Inter is the working face: neutral, built for small sizes, with tabular figures so columns of prices line up. One loud face used once, one quiet face used everywhere, and numbers that never jump.

Overpass (900) for the wordmark and Inter (400–700) for the interface. Both are bundled in `iridium/dashboard/static/fonts/` under the SIL Open Font License, so the dashboard looks identical offline.

## Voice

**The archetype: the Sage.** The Sage earns trust by showing its work. It explains, it cites, it says what it does not know, and it would sooner say "no stake" than guess. It is not the Hero (no "crush the books"), not the Magician (no "secret edge"), and not the Jester. In practice:

* It says what a number means before it says what to do with it.
* It names what is unknown, stale or unverified, in the same sentence as the number.
* It never promises a result. "A good bet still loses often" is the house line.
* It teaches (Learn, the definitions, the pressure test) instead of hyping.

**One number per card.** A card has one primary figure, set larger and heavier; everything else on it supports that figure and is set quieter. Home's This Month leads with P&L. A board row and a phone card lead with Net EV. Colour is never the hierarchy: mint and rose keep their meaning.

Plain English, step by step. Every number has a sentence next to it that says what it means. No hype: "Iridium never places bets and never guarantees results."
