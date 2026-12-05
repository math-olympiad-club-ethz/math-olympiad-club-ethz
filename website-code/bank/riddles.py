"""The riddles of the website's Miscellaneous corner: one small problem a day, to be done in one's head.

They are those of a wall calendar, the Calendrier mathématique, of several years: problem-bank/miscellaneous/calendar-YYYY/
MM.yml, one file per month that we have (the month's text, then a riddle for each weekday): all of 2020, and the months
of 2019 and 2021 that the publisher shows online.  And calendar-YYYY/defis.yml: the challenge of each week of that year's
calendar, as Images des Mathématiques published it with the authors' solution (one a week, no day of its own: a month and
its rank in the month, n), those not already in a month's file.  The home page shows one a day, the same for every visitor: the build puts the
riddles in an order mixed once and for all (in_order) and writes each to site/static/riddles/<place>.json; the page
takes the one whose place is the number of the day, modulo how many there are (site/static/js/riddle.js), so none comes
back before all have been shown.  riddles.html lists them all, month by month, the years of a month together.

A riddle in a month's file:

    - day: 7
      fr: the statement as printed
      en: the statement in English, which is what the website shows
      answer: the answer, short
      why: a sentence or two that justify it        (optional)
      official: the answer as the calendar prints it (optional: kept for checking, not shown)
      note: where "en" departs from the print, and why (optional, not shown: a misprint put right, a word the answer needs)
      figure: <svg ...>...</svg>                     (optional: the drawing the statement needs)
      figure-alt: what the drawing shows, in words   (optional: read out to a visitor who cannot see it)
      hold: why it is not shown yet                  (optional: a riddle on hold stays in its file, off the website)

Text may carry ^{...} for an exponent and _{...} for an index, nothing else: no HTML.  A figure is one <svg> element
of plain shapes, with no style of its own (the pages forbid inline styles): site.css gives it its colours.

    python3 -m bank.riddles          checks every month's file and says how many riddles are shown, how many on hold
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


def load(folder=None):
    """Every riddle of the calendars in `folder` (calendar-YYYY/MM.yml), year after year and in the order of each year:
    [{id, year, month, day, fr, en, answer, why, figure, alt, hold}], and the months' texts: {(year, month): {title: {fr,
    en}, text: {fr, en}}}.  ValueError when a file cannot be read as the shape above (what is wrong in a riddle that was
    read is said by errors())."""
    folder = folder or paths.RIDDLES_DIR
    riddles, months = [], {}
    for path in sorted(glob.glob(os.path.join(folder, "calendar-[0-9][0-9][0-9][0-9]", "[0-9][0-9].yml"))):
        name = os.path.relpath(path, paths.REPO)
        year, month = int(os.path.basename(os.path.dirname(path))[-4:]), int(os.path.basename(path)[:2])
        try:
            with open(path, encoding="utf-8") as f:
                # every value as the text it is written as: YAML would otherwise read the answer "No" as false, "9:57"
                # as 597 (minutes) and "7.50" as 7.5
                data = yaml.load(f, Loader=yaml.BaseLoader)
        except (OSError, yaml.YAMLError) as err:
            raise ValueError(f"{name}: {err}")
        if not isinstance(data, dict) or not isinstance(data.get("riddles"), list) or data.get("month") != str(month):
            raise ValueError(f"{name}: needs \"month: {month}\" and a list \"riddles:\"")
        paragraphs = lambda value: "\n".join(" ".join(p.split()) for p in str(value or "").split("\n") if p.strip())
        both = lambda value: {k: paragraphs(v) for k, v in value.items()} if isinstance(value, dict) else {}
        months[(year, month)] = {"title": both(data.get("title")), "text": both(data.get("text"))}
        for r in data["riddles"]:
            if not isinstance(r, dict) or not str(r.get("day", "")).isdigit():
                raise ValueError(f"{name}: every riddle needs its \"day:\", a number")
            day = int(r["day"])
            text = lambda key: " ".join(str(r.get(key) or "").split()) if isinstance(r.get(key), (str, type(None))) else ""   # one paragraph, whatever the file's line breaks
            riddles.append({"id": f"{year}-{month:02d}-{day:02d}", "year": year, "month": month, "day": day, "fr": text("fr"), "en": text("en"),
                            "answer": text("answer"), "why": text("why"), "figure": text("figure"), "alt": text("figure-alt"), "hold": text("hold")})
    for path in sorted(glob.glob(os.path.join(folder, "calendar-[0-9][0-9][0-9][0-9]", "defis.yml"))):
        name = os.path.relpath(path, paths.REPO)
        year = int(os.path.basename(os.path.dirname(path))[-4:])
        try:
            with open(path, encoding="utf-8") as f:
                data = yaml.load(f, Loader=yaml.BaseLoader)
        except (OSError, yaml.YAMLError) as err:
            raise ValueError(f"{name}: {err}")
        if not isinstance(data, dict) or not isinstance(data.get("defis"), list):
            raise ValueError(f"{name}: needs a list \"defis:\"")
        for r in data["defis"]:
            if not isinstance(r, dict) or not str(r.get("month", "")).isdigit() or not str(r.get("n", "")).isdigit():
                raise ValueError(f"{name}: every challenge needs its \"month:\" and its rank \"n:\", numbers")
            month, n = int(r["month"]), int(r["n"])
            text = lambda key: " ".join(str(r.get(key) or "").split()) if isinstance(r.get(key), (str, type(None))) else ""
            riddles.append({"id": f"{year}-{month:02d}-d{n}", "year": year, "month": month, "day": None, "n": n, "fr": text("fr"), "en": text("en"),
                            "answer": text("answer"), "why": text("why"), "figure": text("figure"), "alt": text("figure-alt"), "hold": text("hold")})
    return riddles, months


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


def errors(riddles):
    """[message] for every riddle that cannot be shown as it is (one on hold is not checked for its answer)."""
    out, seen = [], set()
    for r in riddles:
        where = _date(r)
        if r["day"] is None:                                   # a week's challenge: a month and its rank in it
            if not 1 <= r["month"] <= 12 or not 1 <= r["n"] <= 5:
                out.append(f"{where}: no such challenge")
                continue
        else:
            try:
                weekday = datetime.date(r["year"], r["month"], r["day"]).weekday()
            except ValueError:
                out.append(f"{where}: no such day")
                continue
            if weekday > 4:
                out.append(f"{where}: a Saturday or a Sunday, which have no riddle")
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
        mine = [for_page(r) for r in sorted(shown(riddles), key=lambda r: (r["year"], r["day"] or 40 + r["n"])) if r["month"] == month]
        if mine:
            out.append({"name": MONTHS[month - 1], "number": month, "riddles": mine})
    return out


def main():
    try:
        riddles, _ = load()
    except ValueError as err:
        print(err)
        return 1
    wrong = errors(riddles)
    for e in wrong:
        print(e)
    held = [r for r in riddles if r["hold"]]
    print(f"{len(riddles)} riddles: {len(riddles) - len(held)} shown, {len(held)} on hold" + (f", {len(wrong)} to correct" if wrong else ""))
    for r in held:
        print(f"  on hold, {_date(r)}: {r['hold']}")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
