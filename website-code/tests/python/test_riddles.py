"""The riddles of the Miscellaneous corner (bank/riddles.py): reading a month's file, what is refused, the mixed order,
what the build writes for the pages.
Run:  python3 -m unittest discover -s tests/python -v
"""
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # website-code/
sys.path.insert(0, ROOT)
from bank import riddles as R  # noqa: E402

JANUARY = """month: 1
title: {fr: Un titre, en: A title}
text:
  fr: >-
    Premier paragraphe,
    sur deux lignes.

    Second paragraphe.
riddles:
  - day: 1
    fr: >-
      Combien font
      deux et deux ?
    en: >-
      How much is
      two and two?
    answer: "4"
    why: Because 2 + 2 = 4.
  - day: 2
    en: Is 2^{10} < 10^{3}, with x_{1} = 2?
    answer: No
    why: 9:57 is not 597, and 7.50 keeps its zero
  - day: 3
    en: A riddle nobody has checked.
    hold: the statement was hard to read
"""
FIGURE = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100"><rect x="10" y="10" width="80" height="60" stroke="currentColor" fill="none"/><polygon class="shade" points="10,10 90,10 90,70"/><text x="5" y="8" font-size="12" fill="currentColor" stroke="none">A</text></svg>'


def month(folder, number, text, year=2020):
    os.makedirs(os.path.join(folder, f"calendar-{year}"), exist_ok=True)
    with open(os.path.join(folder, f"calendar-{year}", f"{number:02d}.yml"), "w", encoding="utf-8") as f:
        f.write(text)


class Reading(unittest.TestCase):
    def test_a_month(self):
        with tempfile.TemporaryDirectory() as d:
            month(d, 1, JANUARY)
            riddles, months = R.load(d)
        self.assertEqual([r["id"] for r in riddles], ["2020-01-01", "2020-01-02", "2020-01-03"])
        self.assertEqual(riddles[0]["en"], "How much is two and two?")           # one paragraph, whatever the file's lines
        self.assertEqual(riddles[0]["fr"], "Combien font deux et deux ?")
        self.assertEqual((riddles[0]["answer"], riddles[0]["why"]), ("4", "Because 2 + 2 = 4."))
        # what YAML would read as false, as a number of minutes and as 7.5 stays the text that was written
        self.assertEqual((riddles[1]["answer"], riddles[1]["why"]), ("No", "9:57 is not 597, and 7.50 keeps its zero"))
        self.assertEqual(months[(2020, 1)]["title"], {"fr": "Un titre", "en": "A title"})
        self.assertEqual(months[(2020, 1)]["text"]["fr"], "Premier paragraphe, sur deux lignes.\nSecond paragraphe.")
        self.assertEqual(R.errors(riddles), [])
        self.assertEqual([r["id"] for r in R.shown(riddles)], ["2020-01-01", "2020-01-02"])      # the one on hold stays off the site

    def test_several_years(self):
        with tempfile.TemporaryDirectory() as d:
            month(d, 1, JANUARY)
            month(d, 3, "month: 3\nriddles:\n  - {day: 1, en: a Friday in 2019, answer: x}\n", year=2019)
            riddles, months = R.load(d)
        self.assertEqual([r["id"] for r in riddles], ["2019-03-01", "2020-01-01", "2020-01-02", "2020-01-03"])
        self.assertEqual(sorted(months), [(2019, 3), (2020, 1)])
        self.assertEqual(R.errors(riddles), [])                     # 1 March 2019 was a Friday (a Sunday in 2020)

    def test_the_weeks_challenges(self):
        with tempfile.TemporaryDirectory() as d:
            month(d, 1, JANUARY)
            with open(os.path.join(d, "calendar-2020", "defis.yml"), "w", encoding="utf-8") as f:
                f.write("defis:\n  - {month: 3, n: 2, week: 10, en: a challenge, answer: x}\n  - {month: 13, n: 1, en: no such month, answer: x}\n")
            riddles, _ = R.load(d)
        ids = [r["id"] for r in riddles]
        self.assertEqual(ids[-2:], ["2020-03-d2", "2020-13-d1"])                 # a month and a rank: no day of its own
        wrong = R.errors(riddles)
        self.assertEqual(wrong, ["challenge 1 of 13 2020: no such challenge"])   # and no weekday to check
        by = R.by_month(riddles[:-1])
        self.assertEqual([(m["name"], [r["id"] for r in m["riddles"]]) for m in by], [("January", ["2020-01-01", "2020-01-02"]), ("March", ["2020-03-d2"])])

    def test_a_file_that_is_not_a_month(self):
        with tempfile.TemporaryDirectory() as d:
            month(d, 2, "month: 3\nriddles: []\n")
            with self.assertRaisesRegex(ValueError, "month: 2"):
                R.load(d)
            month(d, 2, "month: 2\nriddles:\n  - en: no day\n")
            with self.assertRaisesRegex(ValueError, "day"):
                R.load(d)

    def test_what_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            month(d, 1, "month: 1\nriddles:\n"
                        "  - {day: 4, en: A Saturday, answer: x}\n"
                        "  - {day: 6, en: once, answer: x}\n"
                        "  - {day: 6, en: twice, answer: x}\n"
                        "  - {day: 7, answer: no statement}\n"
                        "  - {day: 8, en: no answer and not on hold}\n"
                        "  - {day: 9, en: 'n^2 + 1', answer: x}\n"
                        "  - {day: 10, en: '2^{2^{n}} is fine', answer: 'x_{1}'}\n"
                        "  - {day: 32, en: no such day, answer: x}\n")
            wrong = R.errors(R.load(d)[0])
        for part in ("4 January 2020: a Saturday", "6 January 2020: twice", "7 January 2020: no statement", "8 January 2020: no answer", "9 January 2020: in en, ^ and _", "32 January 2020: no such day"):
            self.assertTrue(any(part in w for w in wrong), f"{part!r} not in {wrong}")
        self.assertEqual(len(wrong), 6)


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
    def test_every_month_file_is_sound(self):
        riddles, months = R.load()
        self.assertEqual(R.errors(riddles), [])
        self.assertTrue(R.shown(riddles), "no riddle to show")
        self.assertEqual(sorted(months), sorted({(r["year"], r["month"]) for r in riddles if r["day"] is not None}))   # a month's file has its text; the weeks' challenges have none
        # a figure the statement needs is also said in words, for a visitor who cannot see it
        self.assertEqual([r["id"] for r in riddles if r["figure"] and not r["alt"]], [])


if __name__ == "__main__":
    unittest.main()
