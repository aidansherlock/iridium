# Apple-style polish pass: audit

Written 2026-11-14, before any change. Baseline is commit `d7530f6` on `master`. Nothing in this pass has been changed yet.

Scope is the web UI only: `iridium/dashboard/static/` (`index.html`, `css/app.css`, `js/*.js`, `js/pages/*.js`). No Python, no engine, no API route, no stored record is touched by any section below.

The frontend has no build step and no framework (plain ES modules, one stylesheet, 5,500 lines in total), so no spring library will be added. The sheet spring is already hand-written in `js/sheets.js` and will be tuned there.

## Six decisions I need from you before Step 2

Each one is a place where the brief and the app as it stands disagree, or where the literal instruction would undo something you asked for earlier. My recommendation is first in each.

1. **How often the intro plays.** The brief lists "plays on first launch only" as an existing choice to keep. It is not what the app does: the intro plays on every fresh load, including a refresh (you asked for that earlier, and `docs/qa/restore/check.mjs` checks it). *Recommended: leave it playing on every load, as now.* Alternative: change it to once per browser, with Replay in Settings.

2. **What switches motion off.** Section H says to follow the system's reduced-motion setting and skip the intro entirely. Your own PC has Windows "Animation effects" off, so the literal version would remove the intro and every spring on your machine. The app already has Settings > Motion (Full, the default; System; Reduced). *Recommended: keep that setting as the switch, and apply section H's behaviour whenever it resolves to reduced (cross-fades of about 200 ms, no intro).* Alternative: follow the system setting directly.

3. **The top bar at rest.** Section B asks for a black 60% layer with a 180% saturation boost. Applied all the time, that dims and recolours the light along the whole top of the page, which is the opposite of the "fluid background" fix from this morning. *Recommended: at rest the bar stays clear (blur only), and the 60% tint, 20 px blur and saturation fade in only when content is actually under it; the tint uses the app's graphite (`10,13,19`), not pure black.* Alternative: the literal always-on black layer.

4. **The pause between pages.** Section A says to remove waits before content appears. The biggest one is deliberate: choosing a sidebar page fades the old page out for 350 ms, holds 250 ms on the light alone, then fades the new one in over 300 ms, so the destination is not drawn until 600 ms after the click. Cards then lift in with a stagger of up to 550 ms. *Recommended: cut it to 120 ms out, no hold, 200 ms in, and a stagger of at most 210 ms.* Alternative: keep the current pacing and exempt it from section A.

5. **Spacing and text in rem.** The stylesheet has 1,544 px values and no rem at all, and the body font is a constant 14 px, so the browser's text-size setting currently changes nothing. Converting is mechanical but touches almost every rule, which sits badly with "low-risk before a beta". *Recommended: convert font sizes and the nine spacing tokens to rem (identical pixels at the default size), check the layout at 125% and 150% text size, and keep it as its own commit so it can be reverted alone.* Alternative: defer this item until after the beta.

6. **The Journal's side drawer.** Section F wants side panels you can keep working next to. On desktop the pick detail already is one (an inline split panel, no scrim). The exception is the Journal's bet-context drawer: it has no scrim, but the page behind it is switched off while it is open. Making it non-blocking changes focus handling and the Back button for that drawer, and six existing QA checks assert the page behind a dialog is inert. *Recommended: make that one drawer non-blocking on desktop (translucent, offset, page stays usable, Escape closes it), and keep it a blocking full-height sheet on phones.* Alternative: leave it blocking for the beta.

Two smaller points that need no decision unless you object:

- The wordmark is Geist 800, not Overpass Bold, and the background is graphite `#0A0D13`, not pure black. I will keep both as they are.
- Step 3 says to run `python -m iridium serve --open`. That would start the app on your real data folder and Odds API key. I will verify on a private demo instance instead, as in every earlier round.

## Hard rules: where they stand today

| Rule | Today | Note |
|---|---|---|
| No betting logic, data, scoring or API calls touched | Holds | This pass edits only `static/` and `docs/` |
| Brand kept | Holds | Cyan-to-violet gradient, two-shape mark, tagline in the markup. Wordmark is Geist 800; volt `#C6F432` is the one accent outside the gradient |
| Icon rail holds only the tabs, no blank column | Holds | `nav.side` has no background; nothing is drawn below the last tab |
| No visible line under the top bar | Holds | The bar's lower edge is a mask fade, no border |
| Metric tiles stay still | Holds | No `:hover` rule on `.tile` or `.hcard`. The pointer tilt in `js/motion.js` applies to Research game cards only, which are not metric tiles and are left alone |
| Intro on first launch only | **Differs** | Plays on every fresh load (decision 1) |
| All page text selectable | Holds | `user-select:none` is on controls only (`app.css:43`) |
| Home is the opening screen | Holds | Default route in `js/core.js:433` |

## Section by section

### A. Instant response

**Now**
- Press feedback exists for `.btn` only, and only with Motion on Full: `transform:scale(.97)` on `:active` (`app.css:95`), with a `.pressed` class added on pointer-down for touch (`motion.js:245`). There is no transition on the transform, so it snaps in both directions.
- No press feedback on rail icons, the phone's bottom bar, segmented controls, tabs, league chips, chip buttons or the search button.
- `touch-action:manipulation` is not set anywhere.
- Waits on the input path: the page handoff (`motion.js:17`, 350 + 250 ms before the destination is drawn); the arrival stagger (`motion.js:194`, 60 ms + 70 ms per card, eight steps); `journal.js:224` waits a set 300 ms before opening a pick after navigating; `opportunities.js:168` defers opening a pick named in the address.
- Not on the input path, and kept: the 90 ms hover prefetch (`app.js:222`), the Scan button's own guard (it disables itself and ignores a second press, which is what protects credits), the 140 ms the pressed look lingers after a quick tap.
- Search in the command menu filters locally with no debounce. Nothing to remove.

**Will change**
- One press rule for buttons, tabs, segmented controls, chips, league chips, rail icons, bottom-bar items and the search button: `scale(.97)` on `:active`, 100 ms ease-out, in every Motion mode (it is feedback, not decoration). Metric tiles are excluded by construction: the rule names controls, not surfaces. Game cards keep their own lighter press.
- `touch-action:manipulation` on links, buttons, form controls and summaries. The sheet grips keep their own `touch-action` (they need it for the drag).
- Handoff and stagger shortened per decision 4. The set 300 ms in `journal.js` is replaced by waiting for the page to land, so it is never longer than the handoff.

**Files:** `css/app.css`, `js/motion.js`, `js/pages/journal.js`, `js/pages/opportunities.js`. Checks to update: the handoff timings in `docs/qa/motion/check.mjs` and `docs/qa/signature/check.mjs`.

### B. Top bar as a translucent layer

**Now**
- `header.top::before` (`app.css:130`) is the bar's glass: `blur(14px) saturate(1.2)` at all times, no tint at rest, a graphite tint of 0.74 once the page has scrolled 6 px (`html.scrolled`, set in `app.js:142`). Its lower edge is a mask fade, so there is no line. Since this morning it spans the full window width, behind the logo.
- Content already scrolls underneath it (the bar is sticky and the page is not clipped).
- The search button on the bar is itself translucent (`rgba(24,32,48,.6)`, `app.css:748`): a light translucent surface on a translucent surface.

**Will change**
- Per decision 3: at rest, blur only. Scrolled: tint 0.6, `blur(20px) saturate(180%)`, faded in. Done with a second layer whose opacity changes, so only opacity animates.
- The scroll-edge fade stays a mask, slightly longer, and only shows while scrolled.
- The search button and status pills become solid surfaces so nothing translucent is stacked on the bar. The page title and pills over the bar go up one weight step while scrolled.

**Files:** `css/app.css` only. (`app.js:142` already provides the scrolled state.)

### C. Typography and numbers

**Now**
- `font-variant-numeric:tabular-nums` is set on `body` (`app.css:37`), so every figure in the app is already tabular. Nothing to add.
- Tracking is already size-specific in spirit but written in px: large figures are -0.5 to -0.8 px at 27 to 34 px (about -0.02 em), body is 0, small capital labels are +0.5 to +0.9 px. The page title is -0.3 px at 22 px (about -0.014 em), a little loose.
- Leading: large figures are 1.0 to 1.1. Body is 1.5. Headings `h1` and `h2` inherit 1.5, which is loose for a heading.
- Hierarchy already uses weight with size (800 for figures, 700 titles, 600 labels).
- Units: all px (decision 5).

**Will change**
- Tracking moved to em so it follows the size: -0.02 em on figures of 24 px and up and on the page title, 0 on body, +0.01 em on small sentence-case labels. Capital-letter eyebrow labels keep their wider tracking (capitals need it).
- `h1` 1.15, `h2` 1.25 line-height. Figures and body unchanged.
- rem conversion per decision 5.

**Files:** `css/app.css`. Inline `style="..."` px values inside the page templates are left alone.

### D. Phone sheets and drawers

**Now** (`js/sheets.js`, 133 lines, built in round 12)
- Follows the finger 1:1 from the sheet's header, by delta, so it respects where it was grabbed. Pointer capture is taken once the drag is recognised (8 px).
- Release velocity is measured over the last 100 ms of travel and handed to a hand-written spring, which starts from the on-screen position.
- The spring is one preset for every case: stiffness 380, damping 34, which works out to a damping ratio of 0.87 and a response of 0.32 s.
- Open or close is decided by thresholds: a flick faster than 500 px/s, or past 30% of the height. It is not a projection.
- Arriving is a corrected 460 ms tween, not a spring. It can be caught mid-way (the drag reads the live position).
- Above its resting place the sheet resists (a power curve).
- A dismissed sheet is removed from the app at once and a copy finishes the exit on an inert layer. So a closing sheet cannot be caught and reversed.
- It leaves downward, the way it came. `will-change:transform` is applied only while dragging (`.dragging`) and removed on release.

**Will change**
- Decision by projection, with the brief's formula: `projected = y + (v / 1000) * 0.998 / (1 - 0.998)`, then snap to whichever of open or closed is nearer the projected point.
- Two spring presets: critically damped (ratio 1.0, response 0.3 s) for a normal open, close or settle; ratio 0.8, response 0.3 s only when the release was a real flick.
- Arriving becomes the same spring, so there is one mechanism and it is interruptible from the first frame.
- A sheet released toward closed stays live while it springs down and is only dismissed when it lands, so it can be caught mid-close and reversed. Closing by button, Escape or Back keeps the current instant hand-off.
- Rubber-banding above the resting place switches to Apple's function (constant 0.55).

**Files:** `js/sheets.js`. Checks to update: the sheet thresholds in `docs/qa/signature/features.mjs`.

### E. Spatial consistency

**Now**
- There are no custom menus or popovers: every dropdown is a native `<select>`, every disclosure a native `<details>`.
- Dialogs (log a bet, edit, filters on desktop, a term's definition, first-run setup) rise 8 px from the centre on arrival and fade in place on exit: not the same path, and not tied to what opened them.
- The command menu appears centred near the top, with no link to the Search button.
- The desktop drawer enters from the right (28 px, 220 ms) and leaves to the right (150 ms): same side, but the two easings are unrelated.
- Phone sheets enter and leave by the bottom.

**Will change**
- A dialog grows from the control that opened it: `transform-origin` set to that control's position, scale 0.96 to 1 with the fade, and it leaves toward the same point.
- The command menu originates from the Search button.
- Drawer and dialog exits use the mirror of their entry curve.

**Files:** `js/sheets.js` (enter and leave), `js/core.js` (pass the opener to `enter`), `js/cmdk.js`.

### F. Modal and non-modal

**Now**
- Blocking dialogs have a scrim: `rgba(3,6,12,.7)` with a 6 px blur (`app.css:326`). The command menu has its own (`app.css:736`). Both correct.
- The pick detail on desktop is an inline split panel with no scrim, and the board stays usable. Correct.
- The Journal's bet-context drawer has no scrim but is opened through the same path as a blocking dialog, so the page behind is inert (`core.js:368`), focus is trapped, and it is opaque.

**Will change** (decision 6)
- The desktop Journal drawer becomes non-blocking: page stays usable, no focus trap, `aria-modal` off, Escape and its close button dismiss it, surface at 86% with a blur. On a phone it stays a blocking sheet.

**Files:** `js/core.js` (`drawer`, `openDialog`), `css/app.css`. Checks to update: the inert-background assertions in `docs/qa/interaction_qa.py` for this drawer.

### G. Feedback

**Now**
- Status: the Scan button reads "Scanning…", disables and sets `aria-busy`; pages show shaped placeholders while loading; the top bar shows a syncing dot and "Synced Ns ago".
- Completion: "Scan complete: N games, N signals, N eligible"; saved, settled and deleted bets confirm with a message, deletes with Undo.
- Error: failed saves roll back and say why; a failed refresh marks the data as unverified.
- Warning: **none for API credits.** The credits pill in the top bar looks the same at 19,000 and at 3. Settings marks a scan estimate only when a scan is already not allowed.
- Validation: the log and edit forms rely on the browser's own `required` checks at submit, plus the server's refusal. Nothing is checked inline.
- Live numbers: a changed cell flashes for 1.8 s with a background and an outline (`app.css:538`). The busy Scan button pulses its shadow in a loop (`app.css:702`).

**Will change**
- Credits pill turns to the warning style when the credits left would not cover two more scans at the current settings (using the estimate the app already fetches for Settings), with the reason in its tooltip. No new API call beyond that existing estimate.
- Inline validation on the log and edit forms: American odds must be a whole number of 100 or more either side of zero, stake must be above zero, checked as you type and leave the field, message under the field, `aria-invalid` set. The server's own checks are unchanged and still final.
- The changed-value flash becomes a 500 ms tint drawn as an overlay (opacity only), no outline.
- A third message kind (warning) next to plain and error.

**Files:** `js/app.js`, `js/logform.js`, `js/pages/journal.js`, `js/core.js` (message kinds), `css/app.css`.

### H. Accessibility

**Now**
- Motion follows Settings > Motion (`core.js:482`). With it reduced, sheets and dialogs appear and vanish instantly and the intro shows a still composition for about 1.7 s.
- `prefers-reduced-transparency`: not handled.
- `prefers-contrast`: not handled.
- Animated properties other than transform and opacity: the changed-value flash (background, outline), the Scan button's pulse (shadow), the goal bar (`width`, `app.css:806`), the page-dot indicator (`width`), the title sweep (mask position), and colour changes on hover. The intro uses stroke, filter and clip-path.
- `will-change` appears once, only while dragging. Correct.

**Will change**
- Reduced motion (decision 2): slides and springs become 200 ms opacity cross-fades; the intro is skipped.
- `prefers-reduced-transparency:reduce`: solid top bar, no blur anywhere (bar, scrims, drawer).
- `prefers-contrast:more`: solid surfaces with a visible border on the bar, cards, dialogs and the drawer.
- The goal bar animates `transform:scaleX`, the Scan pulse becomes an opacity pulse on a glow layer, the flash becomes an overlay (section G).
- Left as they are, on purpose: colour changes on hover (a state change on a small element, not motion), the title sweep, and the intro, which was rebuilt this morning and is a hard-rule item.

**Files:** `css/app.css`, `js/sheets.js`, `js/intro.js`, `js/pages/home.js` (goal bar markup, if needed).

## How Step 2 will be carried out

- On a branch, `apple-polish`, one commit per section A to H, so any one can be reverted with `git revert <commit>`. Merged to `master` only when you say so.
- After each section: the 26 unit tests, and the browser suites that cover it, on a private demo instance.
- Order as in the brief. Sections C (rem) and F (the drawer) carry the most risk and are each a single self-contained commit.

## Changelog

Step 2 and Step 3 were run on 2026-11-14 with the six recommendations above, on the branch `apple-polish`. That branch was merged into `master` the same day (a fast-forward, at your request); before the pass `master` was at `d7530f6`. Nothing is pushed.

### What changed, and how to undo each part

Each section is one commit and reverts by itself. This was tested, not assumed: every section was trial-reverted alone on top of the finished branch (clean, no conflict), and with each one removed the app still loaded all seven pages with no script error, opened and closed a dialog, the command menu and the Journal drawer, and dismissed a phone sheet.

| Section | Commit | What changed | Files | Undo |
|---|---|---|---|---|
| Preparation | `55bb767` | Nothing a person can see. One heading per section at the end of the stylesheet; in `sheets.js` a sheet, a drawer and a dialog each got their own enter and leave function. This is what lets the sections below revert independently | `css/app.css`, `js/sheets.js` | Leave in place |
| A. Instant response | `4c502dd` | Every control gives by 3% on the press itself, in every Motion mode; `touch-action: manipulation`; a sidebar page change draws the destination after about 120 ms instead of 600; card stagger 210 ms at most instead of 550; Journal's "open the pick" no longer waits a set 300 ms | `css/app.css`, `js/motion.js`, `js/pages/journal.js`, `docs/qa/motion/check.mjs` | `git revert 4c502dd` |
| B. Top bar | `3218ca8` | Clear glass at rest; a 60% graphite tint, 20 px blur and 180% saturation fade in only when content is under it; a longer soft scroll edge; the search button made solid | `css/app.css` | `git revert 3218ca8` |
| C. Typography | `24405da` | Font sizes and spacing tokens in rem, tracking in em, tighter headings; no page scrolls sideways at 125% or 150% text | `css/app.css`, `css/pricepath.css`, inline styles in seven `js` files | `git revert 24405da` |
| D. Phone sheets | `edf764d` | Open or closed decided by projecting the flick; one spring for arriving, settling and closing (damping 1.0, response 0.3 s; 0.8 after a flick); a finger on a moving sheet stops it; rubber-banding | `js/sheets.js`, `css/app.css`, `docs/qa/signature/features.mjs` | `git revert edf764d` |
| E. Spatial consistency | `6516bc9` | Dialogs grow from the control that opened them and shrink back to it; the command menu does the same from the Search button; exits mirror entries | `js/sheets.js`, `js/cmdk.js` | `git revert 6516bc9` |
| F. Modal and non-modal | `c241c79` | On a desktop the Journal's bet drawer is a translucent side panel and the page beside it stays usable | `js/core.js`, `js/app.js`, `css/app.css` | `git revert c241c79` |
| G. Feedback | `5a3851e` | Amber credits pill when credits run low; a warning message kind; inline validation on Record Bet and Edit Entry; a half-second tint on a changed value | `js/app.js`, `js/core.js`, `js/logform.js`, `css/app.css` | `git revert 5a3851e` |
| H. Accessibility | `11d865d` | With Motion reduced: 200 ms cross-fades and no intro. Reduce-transparency and increase-contrast modes. Only opacity and transform animate outside the intro | `js/sheets.js`, `js/cmdk.js`, `js/intro.js`, `css/app.css`, three QA files | `git revert 11d865d` |
| Checks | `3bdff38` | `docs/qa/signature/apple.mjs`: every page at both sizes, and the hard rules | `docs/qa/signature/apple.mjs` | Leave in place |

To undo the whole pass now that it is merged: `git revert --no-commit d7530f6..c69495a`, then `git commit`. That was tried and applies cleanly, leaving the app's files exactly as they were at `d7530f6`.

After reverting a section, the QA checks written for that section will fail, which is expected. The branch was built twice: the first build's commits conflicted with each other on revert (they edited neighbouring lines of the stylesheet), so it was rebuilt with each section in its own block. The two builds were compared: all 7,444 measured elements across the seven pages at both sizes are in the same place.

### Hard rules, after the pass

| Rule | Result | How it was checked |
|---|---|---|
| 1. No betting logic, data, scoring, sizing, scanning, records or API calls touched | Pass | `git diff d7530f6 apple-polish -- '*.py'` shows one file, `docs/qa/interaction_qa.py` (a test script). No file under `iridium/engine`, `iridium/data`, `iridium/core` or the server changed. The credits warning reads the server's existing estimate, which is arithmetic over saved settings and makes no request to the odds provider |
| 2. Brand kept | Pass | Graphite ground, cyan-to-violet gradient, two-shape mark, tagline, Geist wordmark (`apple.mjs`) |
| 3a. Icon rail holds only the tabs, no blank column | Pass | `apple.mjs` |
| 3b. No visible line under the top bar | Pass | Checked at rest and scrolled, at both sizes, and under increased contrast |
| 3c. Metric tiles stay still | Pass | Hover and press on a Home tile and a Performance tile change nothing (`apple.mjs`) |
| 3d. Intro | Pass, as decided | Plays on every fresh load with Motion on Full (decision 1). With Motion reduced it is skipped (decision 2) |
| 3e. Page text selectable | Pass | `apple.mjs` |
| 3f. Home is the opening screen | Pass | `apple.mjs` |
| 4. No new framework or build step | Pass | No dependency added. The spring is 20 lines in `js/sheets.js` |
| 5. One commit per section, each revertible | Pass | Trial reverts above |

### Verification

Run on private demo instances (own port, own copy of demo data, no API key), never on the real data folder.

| Suite | Result |
|---|---|
| Unit tests (`python -m pytest`) | 26 passed. One run out of thirteen reported a single failure that did not repeat and could not be identified; no Python file in the app changed in this pass |
| `docs/qa/signature/features.mjs` | 49 of 49 (four sheet checks added) |
| `docs/qa/signature/apple.mjs` (new) | 13 of 13 |
| `docs/qa/signature/check.mjs` | 66 of 66 |
| `docs/qa/signature/polish.mjs` | 21 of 21 |
| `docs/qa/signature/stress.mjs` | 0 findings in 45 page states |
| `docs/qa/interaction_qa.py` | 100 of 100 |
| `docs/qa/pricepath/qa.js` | 72 of 72 |
| `docs/qa/motion/check.mjs` | 22 of 23. The one failure is the same before this pass: it expects eight Home cards and the demo data's games are now in the past, so Up Next is empty |
| `docs/qa/restore/check.mjs` | 29 of 32. The three failures are the same before this pass, for the same reason (Up Next) |

Not verified: anything on a physical phone (touch was simulated in desktop Edge); reduce-transparency and increase-contrast were emulated, not set on a real device; larger text was emulated by raising the root font size, which is what the browser setting does.

### Where the result differs from the plan above

- **B.** The page title does not change weight when the bar's material arrives: that would have moved the pills beside it on every scroll. The pills and the search label go to full-strength text instead.
- **D.** A slow pull now has to pass the middle of the sheet to dismiss it (it was a third). That is what "nearest to the projected point" means with two resting places; a real flick still closes it from near the top. A closing sheet can be caught, but it is gone in about 300 ms, so in practice this matters for a sheet that is arriving or settling back.
- **G.** The inline rules are exactly the server's, so nothing that used to save is now refused. Odds between -100 and +100, which the server accepts, get a note rather than an error.
- **H.** Under increased contrast the top bar goes solid but gets no border, because of the no-line rule. Two unused keyframes (`pulse`, `voltpulse`) are left in the stylesheet so that H can be reverted on its own.
- **C.** At 150% text on a 375 px phone the page title is cut to "H…" by the pills beside it. Nothing overflows, but that combination is tight.
- **A.** Found and corrected on the way: after Back from a game, keyboard focus was lost when the page redrew a moment later. The fix is in A's commit.
