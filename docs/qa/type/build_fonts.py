"""Build the two font files the dashboard ships, from the upstream Geist variable fonts (SIL OFL 1.1).

    pip install fonttools brotli            (build-time only; Iridium's runtime stays standard-library)
    python docs/qa/type/build_fonts.py <Geist-Variable.ttf> <GeistMono-Variable.ttf>

Sources: the `geist` npm package (1.9.2: dist/fonts/geist-sans/Geist-Variable.ttf, dist/fonts/geist-mono/GeistMono-Variable.ttf)
or the vercel/geist-font releases. Two things happen to each file:

1. One rule is added to the font: a hyphen that opens a figure (before a digit, "$" or "."; not after a letter or a digit)
   is drawn with the minus sign's glyph. The text is untouched, so "-110" is still "-110" to a copy, a parse or a test,
   while "2026-11-20", "12-3" and "No-Vig" keep their hyphens. It lives in `ccmp`, which no CSS setting switches off
   (letter-spacing turns `liga` and friends off; a figure must not change its sign with its tracking).
2. pyftsubset keeps Latin and the interface's symbols, with every layout feature (--layout-features=*), as WOFF2.
"""
import copy, sys
from pathlib import Path
from fontTools import subset
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.ttLib import TTFont

OUT = Path(__file__).resolve().parents[3] / "iridium" / "dashboard" / "static" / "fonts"
# The interface's symbols: every non-ASCII character the app's own files use that Geist draws, and the set the brief names
# (minus, plus-minus, less/greater-or-equal, arrows, triangles).
UI = "2010-2015,2018-201E,2020-2022,2026,2030,2032,2033,2039,203A,2044,20AC,2122,2190-2199,2212,2215,221E,2248,2260,2264,2265,25B2,25B6,25B8,25BA,25BC,25BE,25C0,25CF,2713,2715"
SETS = {"geist-variable.woff2": "0020-007E,00A0-017F,0218-021B,02C6,02DA,02DC," + UI,   # Latin, Latin-1, Latin Extended-A (team and player names)
        "geist-mono-variable.woff2": "0020-007E,00A0-00FF," + UI}                          # figures and codes: Latin-1 is enough


def add_minus(font: TTFont) -> None:
    cmap, order = font.getBestCmap(), font.getGlyphOrder()
    family = lambda chars: sorted(g for g in order if g.split(".")[0] in {cmap[ord(c)] for c in chars if ord(c) in cmap})   # a glyph and its alternates
    digits = family("0123456789")
    alnum = sorted({g for g in order if g.split(".")[0] in {n for c, n in cmap.items() if chr(c).isalnum()}})
    fea = f"""@D = [{' '.join(digits)}]; @A = [{' '.join(alnum)}]; @N = [@D {' '.join(family('$.€£'))}];
lookup MINUS {{ sub hyphen by minus; }} MINUS;
feature ccmp {{ ignore sub @A hyphen' @N; sub hyphen' lookup MINUS @N; }} ccmp;"""
    built = copy.deepcopy(font); addOpenTypeFeaturesFromString(built, fea, tables=["GSUB"])   # compiled apart, then grafted: feaLib replaces a table, it does not add to one
    gsub, new = font["GSUB"].table, built["GSUB"].table.LookupList.Lookup
    base = len(gsub.LookupList.Lookup)
    for lk in new:
        for st in lk.SubTable:
            for rec in getattr(st, "SubstLookupRecord", None) or []: rec.LookupListIndex += base
    chain = [base + i for i, lk in enumerate(new) if lk.LookupType == 6]
    assert len(new) == 2 and len(chain) == 1, "expected one substitution and one contextual lookup"
    gsub.LookupList.Lookup.extend(new); gsub.LookupList.LookupCount = len(gsub.LookupList.Lookup)
    feats = [r.Feature for r in gsub.FeatureList.FeatureRecord if r.FeatureTag == "ccmp"]
    assert feats, "the font has no ccmp feature to carry the rule"
    for f in feats: f.LookupListIndex = sorted(set(f.LookupListIndex) | set(chain)); f.LookupCount = len(f.LookupListIndex)


def main(sans: str, mono: str) -> None:
    for src, (name, unicodes) in zip((sans, mono), SETS.items()):
        font = TTFont(src); add_minus(font)
        tmp = OUT / (name + ".tmp.ttf"); font.save(tmp)
        subset.main([str(tmp), f"--unicodes={unicodes}", "--layout-features=*", "--flavor=woff2", f"--output-file={OUT / name}"])
        tmp.unlink()
        out = TTFont(OUT / name)
        print(f"{name}: {(OUT / name).stat().st_size:,} bytes, {out['maxp'].numGlyphs} glyphs, {out['name'].getDebugName(5)}, wght {out['fvar'].axes[0].minValue:.0f}-{out['fvar'].axes[0].maxValue:.0f}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
