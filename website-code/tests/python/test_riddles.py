"""The riddles of the Miscellaneous corner (bank/riddles.py): reading a riddle's file, what is refused, the mixed order,
what the build writes for the pages.
Run:  python3 -m unittest discover -s tests/python -v
"""
import collections
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # website-code/
sys.path.insert(0, ROOT)
from bank import riddles as R  # noqa: E402

FIRST = """date: 2020-01-01
review: ai

fr: >-
  Combien font
  deux et deux ?
en: >-
  How much is
  two and two?
answer: "4"
why: Because 2 + 2 = 4.
"""
SECOND = """date: 2020-01-02
review: human

en: Is 2^{10} < 10^{3}, with x_{1} = 2?
answer: No
why: 9:57 is not 597, and 7.50 keeps its zero
"""
THIRD = """date: 2020-01-03
review: ai

en: A riddle nobody has checked.
hold: the statement was hard to read
"""
TEXT = """date: 2020-01
review: ai

UN TITRE

Premier paragraphe,
sur deux lignes.

---

A title

First paragraph.
"""
FIGURE = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100"><rect x="10" y="10" width="80" height="60" stroke="currentColor" fill="none"/><polygon class="shade" points="10,10 90,10 90,70"/><text x="5" y="8" font-size="12" fill="currentColor" stroke="none">A</text></svg>'


def month(folder, number, text, year=2020):
    os.makedirs(os.path.join(folder, f"calendar-{year}"), exist_ok=True)
    with open(os.path.join(folder, f"calendar-{year}", f"{number:02d}.yml"), "w", encoding="utf-8") as f:
        f.write(text)


def riddle(folder, name, text):
    os.makedirs(os.path.join(folder, "riddles"), exist_ok=True)
    with open(os.path.join(folder, "riddles", name), "w", encoding="utf-8") as f:
        f.write(text)


def month_text(folder, name, text):
    os.makedirs(os.path.join(folder, "texts"), exist_ok=True)
    with open(os.path.join(folder, "texts", name), "w", encoding="utf-8") as f:
        f.write(text)


def plain(date, more="en: a riddle\nanswer: x\n", review="ai"):
    return f"date: {date}\nreview: {review}\n\n{more}"


class Reading(unittest.TestCase):
    def test_a_riddle_per_file(self):
        with tempfile.TemporaryDirectory() as d:
            for name, text in (("2020-01-03.yml", THIRD), ("2020-01-01.yml", FIRST), ("2020-01-02.yml", SECOND)):
                riddle(d, name, text)
            month_text(d, "2020-01.txt", TEXT)
            riddles, texts = R.load(d)
        self.assertEqual([r["id"] for r in riddles], ["2020-01-01", "2020-01-02", "2020-01-03"])
        self.assertEqual(riddles[0]["en"], "How much is two and two?")           # one paragraph, whatever the file's lines
        self.assertEqual(riddles[0]["fr"], "Combien font deux et deux ?")
        self.assertEqual((riddles[0]["answer"], riddles[0]["why"]), ("4", "Because 2 + 2 = 4."))
        # what YAML would read as false, as a number of minutes and as 7.5 stays the text that was written
        self.assertEqual((riddles[1]["answer"], riddles[1]["why"]), ("No", "9:57 is not 597, and 7.50 keeps its zero"))
        self.assertEqual([(r["date"], r["review"]) for r in riddles[:2]], [("2020-01-01", "ai"), ("2020-01-02", "human")])
        self.assertEqual(texts, {(2020, 1): {"date": "2020-01", "review": "ai"}})
        self.assertEqual(R.errors(riddles, texts), [])
        self.assertEqual([r["id"] for r in R.shown(riddles)], ["2020-01-01", "2020-01-02"])      # the one on hold stays off the site

    def test_several_years(self):
        with tempfile.TemporaryDirectory() as d:
            riddle(d, "2020-01-01.yml", FIRST)
            riddle(d, "2019-03-01.yml", plain("2019-03-01"))
            riddles, _ = R.load(d)
        self.assertEqual([r["id"] for r in riddles], ["2019-03-01", "2020-01-01"])
        self.assertEqual(R.errors(riddles), [])                     # 1 March 2019 was a Friday (a Sunday in 2020)

    def test_the_weeks_challenges(self):
        with tempfile.TemporaryDirectory() as d:
            riddle(d, "2020-01-01.yml", FIRST)
            riddle(d, "2020-03-d2.yml", plain("2020-03, week 10"))
            riddle(d, "2020-01-d1.yml", plain("2020-01, week 2"))
            riddle(d, "2020-13-d1.yml", plain("2020-13, week 60"))
            riddles, _ = R.load(d)
        self.assertEqual([r["id"] for r in riddles], ["2020-01-01", "2020-01-d1", "2020-03-d2", "2020-13-d1"])   # a month and a rank: no day of its own
        self.assertEqual([(r["day"], r["n"], r["date"]) for r in riddles[1:3]], [(None, 1, "2020-01, week 2"), (None, 2, "2020-03, week 10")])
        self.assertEqual(R.errors(riddles), ["challenge 1 of 13 2020: no such challenge"])   # and no weekday to check
        by = R.by_month(riddles[:-1])
        self.assertEqual([(m["name"], [r["id"] for r in m["riddles"]]) for m in by], [("January", ["2020-01-01", "2020-01-d1"]), ("March", ["2020-03-d2"])])

    def test_a_file_that_is_not_a_riddle(self):
        for name, text, why in (("2020-1-6.yml", FIRST, "named after its date"), ("2020-01-06.yaml", FIRST, "named after its date"),
                                ("2020-01-06.yml", "just words", "header")):
            with tempfile.TemporaryDirectory() as d:
                riddle(d, name, text)
                with self.assertRaisesRegex(ValueError, why):
                    R.load(d)
        with tempfile.TemporaryDirectory() as d:
            month_text(d, "January-2020.txt", TEXT)
            with self.assertRaisesRegex(ValueError, "YYYY-MM.txt"):
                R.load(d)

    def test_what_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            for name, text in (("2020-01-04.yml", plain("2020-01-04")),
                               ("2020-01-07.yml", plain("2020-01-07", "answer: no statement\n")),
                               ("2020-01-08.yml", plain("2020-01-08", "en: no answer and not on hold\n")),
                               ("2020-01-09.yml", plain("2020-01-09", "en: 'n^2 + 1'\nanswer: x\n")),
                               ("2020-01-10.yml", plain("2020-01-10", "en: '2^{2^{n}} is fine'\nanswer: 'x_{1}'\n")),
                               ("2020-01-13.yml", plain("2020-01-14")),
                               ("2020-01-14.yml", plain("2020-01-14", review="nobody")),
                               ("2020-01-32.yml", plain("2020-01-32")),
                               ("2020-02-d1.yml", plain("2020-03, week 9"))):
                riddle(d, name, text)
            month_text(d, "2020-01.txt", TEXT.replace("date: 2020-01", "date: 2020-02").replace("review: ai", "review: ok"))
            wrong = R.errors(*R.load(d))
        for part in ("4 January 2020: a Saturday", "7 January 2020: no statement", "8 January 2020: no answer", "9 January 2020: in en, ^ and _",
                     "13 January 2020: its header says date: '2020-01-14'", "14 January 2020: review: ai or human", "32 January 2020: no such day",
                     "challenge 1 of February 2020: its header says date", "the text of January 2020: its header says date", "the text of January 2020: review"):
            self.assertTrue(any(part in w for w in wrong), f"{part!r} not in {wrong}")
        self.assertEqual(len(wrong), 10)


class Figures(unittest.TestCase):
    def test_plain_shapes_pass(self):
        self.assertEqual(R.figure_errors(FIGURE), [])

    def test_what_a_page_would_refuse(self):
        for bad, why in ((FIGURE.replace('<rect ', '<rect style="fill:red" '), "style"),
                         (FIGURE.replace('fill="none"', 'fill="#f00"'), "only none and currentColor"),
                         (FIGURE.replace('class="shade"', 'class="mine"'), "only shade and shade2"),
                         (FIGURE.replace('<text', '<script>x</script><text'), "<script>"),
                         (FIGURE.replace('<rect ', '<rect onclick="x()" '), "onclick"),
                         (FIGURE.replace(' viewBox="0 0 200 100"', ''), "viewBox"),
                         (FIGURE + FIGURE, "not one <svg>"),
                         ("a drawing in words", "not one <svg>")):
            wrong = R.figure_errors(bad)
            self.assertTrue(any(why in w for w in wrong), f"{why!r} not in {wrong}")


class ForThePages(unittest.TestCase):
    def test_text_as_the_page_shows_it(self):
        self.assertEqual(R.to_html("Is 2^{10} < 10^{3} & x_{1} > 0?"), "Is 2<sup>10</sup> &lt; 10<sup>3</sup> &amp; x<sub>1</sub> &gt; 0?")
        self.assertEqual(R.to_html("<b>no HTML</b>"), "&lt;b&gt;no HTML&lt;/b&gt;")
        self.assertEqual(R.to_html("2^{2^{n}} + a_{n_{1}}"), "2<sup>2<sup>n</sup></sup> + a<sub>n<sub>1</sub></sub>")      # one inside the other

    def riddles(self, days):
        return [{"id": f"2020-01-{d:02d}", "year": 2020, "month": 1, "day": d, "fr": "", "en": f"riddle {d}", "answer": "x", "why": "", "figure": "", "alt": "", "hold": ""} for d in days]

    def test_mixed_once_and_for_all(self):
        some = self.riddles([1, 2, 3, 6, 7, 8, 9, 10, 13, 14])
        order = [r["day"] for r in R.in_order(some)]
        self.assertEqual(order, [r["day"] for r in R.in_order(list(reversed(some)))])     # the same whatever order they come in
        self.assertEqual(sorted(order), [1, 2, 3, 6, 7, 8, 9, 10, 13, 14])
        self.assertNotEqual(order, sorted(order))                                           # and not the calendar's
        more = [r["day"] for r in R.in_order(self.riddles([1, 2, 3, 6, 7, 8, 9, 10, 13, 14, 15]))]
        self.assertEqual([d for d in more if d != 15], order)                               # one more riddle moves none of the others

    def test_what_the_build_writes(self):
        some = self.riddles([1, 2, 3, 6])
        some[1]["hold"] = "not checked"
        some[2].update(en="2^{3} < 9", figure=FIGURE, alt='A rectangle "ABCD" & a triangle', why="8 < 9")
        with tempfile.TemporaryDirectory() as d:
            for stale in ("7.json", "notes.txt"):
                open(os.path.join(d, stale), "w").close()
            count = R.write_site(some, d)
            names = sorted(os.listdir(d))
            got = []
            for k in range(count):
                with open(os.path.join(d, f"{k}.json"), encoding="utf-8") as f:
                    got.append(json.load(f))
        self.assertEqual(count, 3)
        self.assertEqual(names, ["0.json", "1.json", "2.json", "notes.txt"])               # an earlier build's riddles go, nothing else
        self.assertEqual([g["id"] for g in got], [r["id"] for r in R.in_order(R.shown(some))])
        third = next(g for g in got if g["id"] == "2020-01-03")
        self.assertEqual(third, {"id": "2020-01-03", "text": "2<sup>3</sup> &lt; 9", "figure": FIGURE, "alt": 'A rectangle "ABCD" & a triangle',
                                 "answer": "x", "why": "8 &lt; 9"})

    def test_month_by_month(self):
        some = self.riddles([1, 2]) + [dict(self.riddles([3])[0], id="2020-03-03", month=3), dict(self.riddles([1])[0], id="2019-03-01", year=2019, month=3)]
        some[0]["hold"] = "not checked"
        months = R.by_month(some)
        self.assertEqual([(m["name"], [r["id"] for r in m["riddles"]]) for m in months], [("January", ["2020-01-02"]), ("March", ["2019-03-01", "2020-03-03"])])


class TheClubsOwn(unittest.TestCase):
    def test_every_file_is_sound(self):
        riddles, texts = R.load()
        self.assertEqual(R.errors(riddles, texts), [])
        self.assertTrue(R.shown(riddles), "no riddle to show")
        whole = {k for k, n in collections.Counter((r["year"], r["month"]) for r in riddles if r["day"] is not None).items() if n >= 15}
        self.assertEqual(sorted(texts), sorted(whole))       # a month we have whole has its text, and a text goes with such a month
        # a figure the statement needs is also said in words, for a visitor who cannot see it
        self.assertEqual([r["id"] for r in riddles if r["figure"] and not r["alt"]], [])


if __name__ == "__main__":
    unittest.main()
