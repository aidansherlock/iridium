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

IRIDIUM in **Overpass Black (900)**, uppercase, ~1.2 px tracking, white→lavender gradient on dark and solid black on white. `wordmark.svg` and `logo.svg` embed the font so they render the same everywhere. The one place the word is live text is the opening reveal, which sets IRIDIUM in Geist at weight 800 from the interface's own font file.

## Type

**The pairing: Overpass Black, Geist, Geist Mono.** Overpass is the display face: wide, heavy and a little industrial, used for the wordmark only (it is embedded in the SVGs, not loaded as a font). Geist is the working face for every word. Geist Mono is the face for figures that are read against each other. One loud face used once, one quiet face used everywhere, and numbers that never jump. (This section named Inter until 2026-11-20, which the interface was not set in: it was Geist, then Source Sans 3 from 2026-11-13, and is Geist again.)

**Files.** Two variable fonts, Geist 1.9 (`geist` npm package 1.9.2, SIL OFL 1.1, no reserved font name), in `iridium/dashboard/static/fonts/`: `geist-variable.woff2` (37.6 KB) and `geist-mono-variable.woff2` (34.3 KB), weights 100 to 900 in each. Each is one `@font-face` with `font-display:block`; `index.html` preloads the Geist file. `docs/qa/type/build_fonts.py` rebuilds both from the upstream TTFs with pyftsubset (`--layout-features=*`; Latin, Latin-1 and Latin Extended-A for Geist, Latin-1 for Geist Mono, plus the interface's symbols: − ± ≤ ≥ ≈ ≠ ∞ × ÷ the eight arrows, ▲ ▼ ▶ ◀ ● and the dashes and quotes). Eight characters the interface uses are not in Geist at all (⌘ ─ ▸ ► ▾ ✎ ✕ ＋) and come from the system font, as they did before. fonttools is a build-time tool only; nothing is added to the runtime. Fallback stack: `Geist, "Segoe UI", -apple-system, Arial, sans-serif` (no `system-ui`, which is a different face on every machine).

**The minus sign is in the font.** The build adds one rule to both files: a hyphen that opens a figure (before a digit, `$` or `.`, and not after a letter or a digit) is drawn with the minus sign's glyph (U+2212). The text itself is unchanged, so `-110` is still `-110` when it is copied, parsed, exported or tested, while `2026-11-20`, `12-3` and `No-Vig` keep their hyphens. The rule sits in `ccmp`, which tracking and ligature settings cannot switch off. Do not write U+2212 into a value by hand; write the hyphen and let the font draw it.

**Sizes: eight, and no others.** 11 / 12 / 13 / 14 / 16 / 20 / 24 / 32 px, as the tokens `--fs-11` … `--fs-32` in `app.css` (in rem, so the browser's text-size setting still scales them). No half-pixel sizes, and no page uses more than seven of the eight.

| Size | Use |
|---|---|
| 11 | ALL CAPS labels and table headers, chips, chart axes |
| 12 | captions, supporting lines, form labels |
| 13 | buttons, figures in table cells, team names in the odds grid |
| 14 | body text and table text |
| 16 | card titles, the primary figure of a row, the page title on a phone |
| 20 | the page title, panel and summary values |
| 24 | tile values, the phone card's Net EV |
| 32 | the one display figure of a page (Home's P&L, the available price) |

**Weights: three.** 400 for text, 500 for labels and quiet emphasis (table headers, the ALL CAPS labels over a value, tile labels), 600 for headings, figures and controls. A label is quieter than the figure it heads; when labels were 600 too, more than half of a page's text was semibold and the weight stopped saying anything (changed 2026-11-28). Nothing is 700 or 800 except the IRIDIUM word in the opening reveal (Geist 800, a logotype). Weight never changes inside a number column; colour carries emphasis there (mint, rose, the cyan selection).

**Tracking: 0, with two exceptions.** ALL CAPS labels are opened to `.05em` (`--caps`) with `font-feature-settings:"case"`. Figures of 20 px and more are closed to `-.02em` (`--tight`). Everything else, headings included, is 0. All values are in em. The wordmark and its tagline keep their own wide tracking.

**ALL CAPS** is for table headers, the small labels that head a group or a value (the panel's AVAILABLE PRICE, a section's eyebrow) and book codes (BOV, PIN). Form labels, venue-class chips and sentences are never capitals. Short headings and labels stay Title Case, the house style; notes and help stay sentence case.

**Figures.** The body no longer sets tabular figures on everything. Number cells (`.num`), odds, price chips, the odds grid, the venue ladder's prices and every chart axis are Geist Mono with tabular figures, right-aligned in columns, one step smaller than the text beside them (13 beside 14), with the plain zero (`ss09`: a slashed zero is for telling 0 from O in code). Words that sit in a number cell (a note, a "Small Sample" chip, a book code, a column heading) stay in Geist. Display values that stand alone (tile values, Home's P&L, the panel's summary) are Geist with tabular figures, not mono: those slots also hold words ("9 Min Ago", "Fresh"), and a monospaced comma opens a hole in "$1,000" at 24 px. Decimals are the same down a column; an EV is always two (`−0.08%`, `−1.00%`).

**Line heights: four.** 1 for one-line display figures, 1.2 for headings, 1.4 for dense interface text, 1.5 for prose. Headings wrap balanced (`text-wrap:balance`). `font-synthesis:none`: a weight or style the files lack is never faked.

**The investor overview** (`overview.html`) uses the same Geist file and the same scale (12 / 13 / 16 / 20 / 32), with running text held to a 72-character measure.

**The websites** (the `aidansherlock/iridium` repository: the home page, `/beta`, `/prereg` and the built `/demo`) follow the same rules since 2026-11-30: Geist for every word on the same steps, weights 400 / 500 / 600, the same tracking, three of the four line heights (1 / 1.2 / 1.5), `font-synthesis:none`, and Geist Mono for figures read against each other (the worked example's prices, the published SHA-256 hashes). They load the same two subset files, from `fonts/` on the site (`/beta` no longer calls Google Fonts; the home page embeds its fonts so it still opens from disk). One difference is deliberate: a marketing page has display lines, which an interface does not, so there Overpass Black is the display face for the headline, section titles, pinned statements and big figures, 24 px and up, fluid between its steps. Nothing under 24 px is Overpass except the wordmark.

**Checked by** `docs/qa/type/shots.mjs`, which prints, per page and width: the distinct sizes and weights in use, horizontal overflow, clipped text, the font requests and their bytes, and whether signed figures in a column end at the same pixel and are equally wide.

## Voice

**The archetype: the Sage.** The Sage earns trust by showing its work. It explains, it cites, it says what it does not know, and it would sooner say "no stake" than guess. It is not the Hero (no "crush the books"), not the Magician (no "secret edge"), and not the Jester. In practice:

* It says what a number means before it says what to do with it.
* It names what is unknown, stale or unverified, in the same sentence as the number.
* It never promises a result. "A good bet still loses often" is the house line.
* It teaches (Learn, the definitions, the pressure test) instead of hyping.

**One number per card.** A card has one primary figure, set larger and heavier; everything else on it supports that figure and is set quieter. Home's This Month leads with P&L. A board row and a phone card lead with Net EV. Colour is never the hierarchy: mint and rose keep their meaning.

Plain English, step by step. Every number has a sentence next to it that says what it means. No hype: "Iridium never places bets and never guarantees results."
