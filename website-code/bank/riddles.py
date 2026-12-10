"""The riddles of the website's Miscellaneous corner: one small problem a day, to be done in one's head.

They are those of a wall calendar, the Calendrier mathématique, of several years, in problem-bank/miscellaneous/
calendrier-mathematique/: riddles/, one file per riddle, named after its date (2020-01-06.yml; 2016-06-d4.yml for the 4th
weekly challenge of June 2016, whose day in the calendar is not known), and texts/, the text that opens each month
(2020-01.txt).  Each file starts with the same two-line header:

    date: 2020-01-06            the riddle's date in the calendar (a weekly challenge: 2016-06, week 26; a text: 2020-01)
    review: ai                  ai, or human once a person has checked it

then, in a riddle's file:

    fr: the statement as printed
    en: the statement in English, which is what the website shows
    answer: the answer, short
    why: a sentence or two that justify it        (optional)
    official: the answer as the calendar prints it (optional: kept for checking, not shown)
    figure: <svg ...>...</svg>                     (optional: the drawing the statement needs)
    figure-alt: what the drawing shows, in words   (optional: read out to a visitor who cannot see it)
    hold: why it is not shown yet                  (optional: a riddle on hold stays in its file, off the website)

and in a text's file the French (its title, then its paragraphs), a line "---", and the English in the same way.

Text may carry ^{...} for an exponent and _{...} for an index, nothing else: no HTML.  A figure is one <svg> element
of plain shapes, with no style of its own (the pages forbid inline styles): site.css gives it its colours.

The home page shows one a day, the same for every visitor: the build puts the riddles in an order mixed once and for
all (in_order) and writes each to site/static/riddles/<place>.json; the page takes the one whose place is the number of
the day, modulo how many there are (site/static/js/riddle.js), so none comes back before all have been shown.
riddles.html lists them all, month by month, the years of a month together.

    python3 -m bank.riddles          checks every file and says how many riddles are shown, how many on hold
"""
import datetime
import glob
import hashlib
import html
import json
import os
import re
import sys

import yaml

from . import paths

MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
# what a figure may be made of: shapes and text, their geometry, and the two classes site.css colours
FIGURE_TAGS = {"svg", "g", "line", "polyline", "polygon", "rect", "circle", "ellipse", "path", "text", "tspan"}
FIGURE_ATTRIBUTES = {"xmlns", "viewBox", "x", "y", "x1", "y1", "x2", "y2", "cx", "cy", "r", "rx", "ry", "width", "height", "points", "d",
                     "transform", "class", "fill", "stroke", "stroke-width", "stroke-dasharray", "stroke-linecap", "stroke-linejoin",
                     "font-size", "font-style", "font-weight", "text-anchor", "dominant-baseline", "dx", "dy", "opacity", "fill-opacity"}
FIGURE_CLASSES = {"shade", "shade2"}
PAINTS = {"none", "currentColor"}
REVIEWS = {"ai", "human"}                 # who has checked a file: an AI, or a person


def load(folder=None):
    """Every riddle in `folder`/riddles, in the calendars' order: [{id, year, month, day, n, date, review, fr, en, answer,
    why, figure, alt, hold}] (day None for a weekly challenge, n None for a day's riddle); and the months' texts in
    `folder`/texts: {(year, month): {date, review}}.  ValueError when a file is misnamed or cannot be read as above
    (what is wrong in a file that was read is said by errors())."""
    folder = folder or paths.RIDDLES_DIR
    riddles, texts = [], {}
    for path in sorted(glob.glob(os.path.join(folder, "riddles", "*"))):
        name = os.path.relpath(path, paths.REPO)
        got = re.fullmatch(r"(\d{4})-(\d\d)-(?:(\d\d)|d(\d))\.yml", os.path.basename(path))
        if not got:
            raise ValueError(f"{name}: a riddle's file is named after its date, YYYY-MM-DD.yml (YYYY-MM-dN.yml for the n-th weekly challenge of a month)")
        try:
            with open(path, encoding="utf-8") as f:
                # every value as the text it is written as: YAML would otherwise read the answer "No" as false, "9:57"
                # as 597 (minutes) and "7.50" as 7.5
                r = yaml.load(f, Loader=yaml.BaseLoader)
        except (OSError, yaml.YAMLError) as err:
            raise ValueError(f"{name}: {err}")
        if not isinstance(r, dict):
            raise ValueError(f"{name}: needs its header (date:, review:) and its keys (en:, answer:, ...)")
        text = lambda key: " ".join(str(r.get(key) or "").split()) if isinstance(r.get(key), (str, type(None))) else ""   # one paragraph, whatever the file's line breaks
        year, month = int(got[1]), int(got[2])
        day, n = (int(got[3]), None) if got[3] else (None, int(got[4]))
        riddles.append({"id": os.path.basename(path)[:-4], "year": year, "month": month, "day": day, "n": n, "date": text("date"),
                        "review": text("review"), "fr": text("fr"), "en": text("en"), "answer": text("answer"), "why": text("why"),
                        "figure": text("figure"), "alt": text("figure-alt"), "hold": text("hold")})
    riddles.sort(key=lambda r: (r["year"], r["month"], _rank(r)))
    for path in sorted(glob.glob(os.path.join(folder, "texts", "*"))):
        name = os.path.relpath(path, paths.REPO)
        got = re.fullmatch(r"(\d{4})-(\d\d)\.txt", os.path.basename(path))
        if not got:
            raise ValueError(f"{name}: a month's text is named after its month, YYYY-MM.txt")
        with open(path, encoding="utf-8") as f:
            head = dict(re.findall(r"^(date|review): *(.*)$", f.read().split("\n\n", 1)[0], re.M))
        texts[(int(got[1]), int(got[2]))] = {"date": head.get("date", "").strip(), "review": head.get("review", "").strip()}
    return riddles, texts


def figure_errors(svg):
    """[message] for whatever a figure holds that a page would refuse or that site.css does not colour."""
    errors = []
    if not re.fullmatch(r"<svg\b[^>]*>.*</svg>", svg, re.S) or svg.count("<svg") != 1:
        return ["the figure is not one <svg> element"]
    if 'viewBox="' not in svg.split(">", 1)[0]:
        errors.append("the figure's <svg> has no viewBox")
    for tag, attributes in re.findall(r"<([A-Za-z][\w:-]*)((?:\s+[\w:-]+=\"[^\"]*\")*)\s*/?>", svg):
        if tag not in FIGURE_TAGS:
            errors.append(f"<{tag}> in the figure (only shapes and text)")
        for name, value in re.findall(r"([\w:-]+)=\"([^\"]*)\"", attributes):
            if name not in FIGURE_ATTRIBUTES:
                errors.append(f"{name}=\"…\" in the figure" + (" (no inline style: site.css colours the figure)" if name == "style" else ""))
            elif name == "class" and not set(value.split()) <= FIGURE_CLASSES:
                errors.append(f"class=\"{value}\" in the figure (only shade and shade2)")
            elif name in ("fill", "stroke") and value not in PAINTS:
                errors.append(f"{name}=\"{value}\" in the figure (only none and currentColor: the two themes colour it)")
    if len(re.findall(r"<[A-Za-z]", svg)) != len(re.findall(r"<([A-Za-z][\w:-]*)((?:\s+[\w:-]+=\"[^\"]*\")*)\s*/?>", svg)):
        errors.append("a tag of the figure is not written as <name attribute=\"value\" …>")
    return errors


def errors(riddles, texts=None):
    """[message] for every riddle that cannot be shown as it is (one on hold is not checked for its answer), and every
    month's text whose header is wrong."""
    out, seen = [], set()
    for (year, month), t in sorted((texts or {}).items()):
        where = f"the text of {MONTHS[month - 1] if 1 <= month <= 12 else month} {year}"
        if t["date"] != f"{year}-{month:02d}":
            out.append(f"{where}: its header says date: {t['date']!r}, its file {year}-{month:02d}")
        if t["review"] not in REVIEWS:
            out.append(f"{where}: review: ai or human")
    for r in riddles:
        where = _date(r)
        if r["day"] is None:                                   # a week's challenge: a month and its rank in it
            if not 1 <= r["month"] <= 12 or not 1 <= r["n"] <= 5:
                out.append(f"{where}: no such challenge")
                continue
            if not re.fullmatch(rf"{r['year']}-{r['month']:02d}, week ([1-9]|[1-4]\d|5[0-3])", r["date"]):
                out.append(f"{where}: its header says date: {r['date']!r}, its file {r['id']} (a challenge: {r['year']}-{r['month']:02d}, week W)")
        else:
            try:
                weekday = datetime.date(r["year"], r["month"], r["day"]).weekday()
            except ValueError:
                out.append(f"{where}: no such day")
                continue
            if weekday > 4:
                out.append(f"{where}: a Saturday or a Sunday, which have no riddle")
            if r["date"] != r["id"]:
                out.append(f"{where}: its header says date: {r['date']!r}, its file {r['id']}")
        if r["review"] not in REVIEWS:
            out.append(f"{where}: review: ai or human")
        if r["id"] in seen:
            out.append(f"{where}: twice")
        seen.add(r["id"])
        if not r["en"]:
            out.append(f"{where}: no statement in English (en:)")
        if not r["answer"] and not r["hold"]:
            out.append(f"{where}: no answer (answer:), and not on hold (hold: why)")
        for key in ("en", "answer", "why"):
            if re.search(r"[\^_]", _raised(r[key])):             # what is left once every ^{…} and _{…} is taken (a set's braces may stay)
                out.append(f"{where}: in {key}, ^ and _ are written ^{{…}} and _{{…}}")
        if r["figure"]:
            out += [f"{where}: {e}" for e in figure_errors(r["figure"])]
    return out


def _rank(r):
    """Where a riddle comes in its month: the days first, then the weekly challenges."""
    return r["day"] if r["day"] is not None else 40 + r["n"]


def _date(r):
    """A riddle's day, as a message names it: 4 January 2020, or challenge 2 of March 2019."""
    if r["day"] is None:
        return f"challenge {r['n']} of {MONTHS[r['month'] - 1] if 1 <= r['month'] <= 12 else r['month']} {r['year']}"
    return f"{r['day']} {MONTHS[r['month'] - 1]} {r['year']}"


def _raised(text, high=r"<sup>\1</sup>", low=r"<sub>\1</sub>"):
    """`text` with every ^{…} and _{…} replaced, the innermost first (2^{2^{n}} is an exponent in an exponent)."""
    while True:
        new = re.sub(r"_\{([^{}]*)\}", low, re.sub(r"\^\{([^{}]*)\}", high, text))
        if new == text:
            return text
        text = new


def to_html(text):
    """A statement or an answer as the page shows it: its characters escaped, ^{…} and _{…} set high and low."""
    return _raised(html.escape(text, quote=False))


def shown(riddles):
    return [r for r in riddles if not r["hold"]]


def in_order(riddles):
    """The riddles mixed once and for all: by a number drawn from each one's date alone, so the order is the same at
    every build, and a riddle added later takes its place among the others without moving them about."""
    return sorted(riddles, key=lambda r: hashlib.sha256(r["id"].encode()).hexdigest())


def for_page(r):
    """What a page needs of a riddle, ready to show."""
    return {"id": r["id"], "text": to_html(r["en"]), "figure": r["figure"], "alt": r.get("alt", ""),      # alt: plain words, for an attribute
            "answer": to_html(r["answer"]), "why": to_html(r["why"])}


def write_site(riddles, out_dir=None):
    """site/static/riddles/<place>.json for each riddle shown, <place> its rank in the mixed order from 0; the files of
    an earlier build go first.  Returns how many were written."""
    out_dir = out_dir or paths.RIDDLES_DATA_DIR
    os.makedirs(out_dir, exist_ok=True)
    for name in os.listdir(out_dir):
        if re.fullmatch(r"\d+\.json", name):
            os.remove(os.path.join(out_dir, name))
    ordered = in_order(shown(riddles))
    for place, r in enumerate(ordered):
        page = for_page(r)
        with open(os.path.join(out_dir, f"{place}.json"), "w", encoding="utf-8") as f:
            json.dump({k: page[k] for k in ("id", "text", "figure", "alt", "answer", "why")}, f, ensure_ascii=False, separators=(",", ":"))
    return len(ordered)


def by_month(riddles):
    """The riddles shown, as riddles.html lists them: [{name, number, riddles: [for_page(r)]}], the months that have none left
    out; a month's riddles of every year together, the earlier year first."""
    out = []
    for month in range(1, 13):
        mine = [for_page(r) for r in sorted(shown(riddles), key=lambda r: (r["year"], _rank(r))) if r["month"] == month]
        if mine:
            out.append({"name": MONTHS[month - 1], "number": month, "riddles": mine})
    return out


def main():
    try:
        riddles, texts = load()
    except ValueError as err:
        print(err)
        return 1
    wrong = errors(riddles, texts)
    for e in wrong:
        print(e)
    held = [r for r in riddles if r["hold"]]
    print(f"{len(riddles)} riddles: {len(riddles) - len(held)} shown, {len(held)} on hold" + (f", {len(wrong)} to correct" if wrong else ""))
    for r in held:
        print(f"  on hold, {_date(r)}: {r['hold']}")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
