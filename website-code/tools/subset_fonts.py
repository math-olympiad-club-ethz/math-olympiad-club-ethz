#!/usr/bin/env python3
"""Cut the website's fonts, site/static/fonts/moc-{serif,typewriter}-*.woff2, from Computer Modern Unicode (CMU).

    npm pack computer-modern@0.1.3 && tar xzf computer-modern-0.1.3.tgz       # the CMU fonts, SIL OFL 1.1
    python3 -m venv /tmp/ft && /tmp/ft/bin/pip install fonttools brotli
    /tmp/ft/bin/python tools/subset_fonts.py package/fonts site/static/fonts

The site's text is set in CMU Serif and its labels in CMU Typewriter Text, the face LaTeX's \\texttt uses (the problem
PDFs use Latin Modern, the same design). The full files are about 200 KB each. Each weight is cut in two: the basic
Latin characters every page uses, with the few others the site's own text shows (the ě ă ț of competitions, the φ σ τ of
a topic), and the rest (Latin Extended-A, accents, Greek), which a browser downloads only for a page that shows one of
them, such as a proposal typed on the Propose page. fonts.css gives both files the same family with their
unicode-range, so the ranges below and the ones in fonts.css must stay the same (tests/python checks it). build.py says
when a tag or a title brings a character outside the basic files: add it to them here, then cut the fonts again. The
fonts have no glyph for symbols such as ≡ ≠ ✓ or emoji: the browser draws those in a fallback font, so the site avoids
them.

The SIL Open Font License reserves the name "Computer Modern Unicode" for unmodified fonts, and a subset is a modified
font: the subsets are renamed "MOC Serif" and "MOC Typewriter". The copyright (name 0) and licence records (13, 14) are kept, and OFL.txt
ships next to the fonts.

GitHub Pages caches the fonts for 10 minutes and their URLs carry no version: raise VERSION, in the file names, with
every change.
"""
import sys
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont

RANGES = {
    # Basic Latin, Latin-1, ı, Œ œ, general punctuation, euro, trademark, arrows, minus, f-ligatures, and what the site's
    # own text shows besides: ă ț (Romanian), ě (Jarník's competition), σ τ φ (a topic's name), α β γ π (the riddles)
    "": "U+0020-007E,U+00A0-00FF,U+0103,U+011B,U+0131,U+0152-0153,U+021B,U+03B1-03B3,U+03C0,U+03C3-03C4,U+03C6,U+2000-206F,"
        "U+20AC,U+2122,U+2190-2199,U+2212,U+FB00-FB06",
    # the rest of Latin Extended-A, the Romanian comma letters, spacing and combining accents, Greek
    "-ext": "U+0100-0102,U+0104-011A,U+011C-0130,U+0132-0151,U+0154-017F,U+0218-021A,U+02BC,U+02C6-02C7,U+02D8-02DD,"
            "U+0300-030C,U+0326-0328,U+0370-03B0,U+03B4-03BF,U+03C1-03C2,U+03C5,U+03C7-03FF",
}
VERSION = 3
FACES = [  # CMU file, family, style, output file stem
    ("cmu-serif-500-roman", "MOC Serif", "Regular", "moc-serif-400"),
    ("cmu-serif-700-roman", "MOC Serif", "Bold", "moc-serif-700"),
    ("cmu-typewriter-text-500-roman", "MOC Typewriter", "Regular", "moc-typewriter-400"),
]


def rename(font, family, style, source):
    ps = (family + "-" + style).replace(" ", "")
    names = font["name"]
    for nid in (1, 2, 3, 4, 6, 10):
        names.removeNames(nameID=nid)
    for nid, val in ((1, family), (2, style), (3, f"MOC:{ps}"), (4, family if style == "Regular" else f"{family} {style}"),
                     (6, ps), (10, f"Subset of {source} from the Computer Modern Unicode fonts, renamed because the SIL "
                                   "Open Font License 1.1 reserves that name for unmodified versions.")):
        names.setName(val, nid, 3, 1, 0x409)


def main(src, out):
    for name, family, style, stem in FACES:
        for suffix, unicodes in RANGES.items():
            font = TTFont(Path(src) / f"{name}.ttf", recalcTimestamp=False)   # the same sources give the same files
            source = font["name"].getDebugName(4)
            opts = subset.Options()
            opts.layout_features = ["kern", "liga", "clig", "ccmp", "mark", "mkmk"]
            opts.name_IDs = [0, 1, 2, 3, 4, 6, 10, 13, 14]
            opts.notdef_outline = True
            sub = subset.Subsetter(opts)
            sub.populate(unicodes=subset.parse_unicodes(unicodes))
            sub.subset(font)
            rename(font, family, style, source)
            path = Path(out) / f"{stem}{suffix}-v{VERSION}.woff2"
            font.flavor = "woff2"
            font.save(path)
            print(f"{path}: {path.stat().st_size} bytes, {len(font.getBestCmap())} characters, from {source}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
