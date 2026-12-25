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

IRIDIUM in **Overpass Black (900)**, uppercase, ~1.2 px tracking, white→lavender gradient on dark and solid black on white. `wordmark.svg` and `logo.svg` embed the font so they render the same everywhere. The one place the word is live text is the opening reveal, which sets IRIDIUM in Outfit at weight 520, uppercase, 38 px (29 px under 1024 px wide) with .13em tracking (`outfit-variable.woff2`, kept for that word alone). Its letters arrive one at a time, 32 ms apart, each rising 10 px out of a soft blur; a screen reader hears the one name, Iridium.

## Type

**One family: IBM Plex Sans.** Every word and every figure in the interface is IBM Plex Sans (since the desk edit of 2026-11-30; it was Geist with Geist Mono for figures before that). Overpass Black stays the display face of the wordmark, embedded in the SVGs. Outfit has one job: the live IRIDIUM word in the opening reveal (since 1 December 2026; it was Geist 800). Since 25 December 2026, at Aidan's word, it has a second: the setup dialog ("Welcome to Iridium" on a first visit, Settings afterwards) is set in Outfit, with its title, its three step titles and its two disclosure titles at weight 700. Geist keeps one job: the rail's hidden wordmark, at weight 800 from `geist-variable.woff2`. Nothing is monospaced.

**Files.** Three static files, the official ones from IBM's `@ibm/plex-sans` 2.0.0 package (`fonts/complete/woff2/`), byte for byte as published: `IBMPlexSans-Regular.woff2` (65,080 bytes), `IBMPlexSans-Medium.woff2` (69,148) and `IBMPlexSans-SemiBold.woff2` (69,388), in `iridium/dashboard/static/fonts/` beside `LICENSE-ibm-plex-sans.txt` (SIL OFL 1.1, "Copyright © 2017 IBM Corp. with Reserved Font Name Plex"). The reserved name is why they are not subset, renamed or rebuilt. Each weight is one `@font-face` with `font-display:swap`, at the end of `app.css` under "D1"; `index.html` preloads the regular. `outfit-variable.woff2` (45,064 bytes) is the variable file from the Outfit authors' repository (`Outfitio/Outfit-Fonts`, `fonts/variable/Outfit[wght].woff2`), byte for byte and only renamed, beside `LICENSE-outfit.txt` (SIL OFL 1.1, "Copyright 2021 The Outfit Project Authors", no reserved name); it is one `@font-face` with `font-display:block` beside the word's rule in `app.css`, and `index.html` preloads it too. No font is fetched from another host. Fallback stack: `"IBM Plex Sans", "Segoe UI", Arial, sans-serif` (the token is `--font-ui`; `--font` and `--mono` both point at it). `geist-mono-variable.woff2` is still in the folder and is no longer loaded.

**The minus sign.** The Geist build drew a hyphen that opens a figure as a minus sign inside the font. An unmodified font cannot, so the scan table and the price receipt pass their figures through `minus()` in `core.js`, which swaps that hyphen for U+2212 at display time only. Text that is copied, exported or parsed never goes through it. Other screens still show the hyphen the data carries.

**Sizes.** The scale's tokens are unchanged, but the two smallest steps moved up one: `--fs-11` is 12 px and `--fs-12` is 13 px, so nothing in the interface is under 12 px. In use: 16 / 24 for text that explains, 14 / 20 for data and controls, 13 / 18 for metadata and column heads, 28 / 34 for the desk's page title (16 px on a phone, as before), and the existing 20 / 24 / 32 for the figures that head a card. All in rem.

**Weights: three.** 400 for text and values, 500 for controls and column heads, 600 for titles and the one figure that leads a card. In the Desk table every cell has one primary line at 600 (the contract's name and each primary value) and at most one sub-line at 400 under it (since 23 December 2026, at the owner's request; before that only Net EV was 500). The sub-line is a few tokens, such as a venue code and a quote age ("DK · 2m"), and it keeps the word when a quote is not fresh ("DK · 45m · stale"). Elsewhere weight does not change down a number column. `font-synthesis:none` still applies: a weight the files lack is never faked.

**Case and tracking.** Table column heads are set in the case they are written in, 13 px at weight 500, with no tracking. The small ALL CAPS labels over a value (the panel's AVAILABLE PRICE, a section's eyebrow) are kept, at 12 px with `.05em`. Sentences are never capitals.

**Figures.** Lining tabular figures everywhere a number is read against another (`.num`, `.numeric`, `.tnum`, prices, chart axes): `font-variant-numeric: lining-nums tabular-nums`. Number columns are right-aligned with their headings; names are not. A heading names its unit once, on a second line, so cells do not repeat it. Decimals are the same down a column; an EV is always two. A value that does not exist reads "Unavailable" or "Not published", never 0 and never a dash.

**Line heights.** 1.43 for data (14 / 20), 1.385 for metadata (13 / 18), 1.5 for prose, 1.2 for headings, 1 for one-line display figures.

**The overview** (`overview.html`) uses the same three files: a 40 px title (28 on a phone), 20 px lede, 16 px text, 13 px captions.

**The websites** (the `aidansherlock/iridium` repository) still follow the earlier rules (Geist, Geist Mono, Overpass Black for display lines). They were not part of the desk edit.

**Checked by** the acceptance script kept with the round's notes (`docs/qa/desk/verify.mjs`): the three files answer 200 from the local server and are loaded, the rendered width differs from the fallback faces, 11.11 and 88.88 are equally wide, as are −0.04 and +0.12, at 100% and at 200% zoom, and nothing is under 12 px.

## Voice

**The archetype: the Sage.** The Sage earns trust by showing its work. It explains, it cites, it says what it does not know, and it would sooner say "no stake" than guess. It is not the Hero (no "crush the books"), not the Magician (no "secret edge"), and not the Jester. In practice:

* It says what a number means before it says what to do with it.
* It names what is unknown, stale or unverified, in the same sentence as the number.
* It never promises a result. "A good bet still loses often" is the house line.
* It teaches (Learn, the definitions, the pressure test) instead of hyping.

**One number per card.** A card has one primary figure, set larger and heavier; everything else on it supports that figure and is set quieter. Home's This Month leads with P&L. A board row and a phone card lead with Net EV. Colour is never the hierarchy: mint and rose keep their meaning.

Plain English, step by step. Every number has a sentence next to it that says what it means. No hype: "Iridium never places bets and never guarantees results."
