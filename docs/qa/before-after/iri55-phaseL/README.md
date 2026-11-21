# IRI-55 Phase L interface hardening (ui-props-trust)

Captured 2026-11-21 against demo scan on `http://127.0.0.1:8791` with `IRIDIUM_DATA_DIR=D:\D\Downloads\Iridium\pilot\product-iri55`.

## What changed (Product review of commit 3d663e0)

- Crests and league marks never render as remote images: always the neutral monogram / plain league name.
- `/api/logos` returns monograms only (`url`/`urls` empty).
- Settings > Credits And Data Sources (existing) and the five notices remain; Providers copy no longer presents gated hosts as the commercial game-log path.
- Event trademark names (March Madness, Final Four, Sweet 16, Super Bowl) are absent from interface copy (pinned by test).

## Shots

| File | Page |
|---|---|
| `after-home-desktop.png` | Home, 1440×960, monograms in board rows |
| `after-home-phone.png` | Home, 390×844 |
| `after-settings-desktop.png` | Settings with Credits And Data Sources |
| `after-credits-modal-desktop.png` | Credits modal (notices + attribution lines) |

Browser check at capture: zero `img.crest` / `img.lgimg` / league-bar images; monograms present; zero console errors.
