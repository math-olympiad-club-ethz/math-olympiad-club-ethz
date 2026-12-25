"""The club's own competitions (bank/competitions.py): a competition's own file and its problems, checked like the
bank's; the documents the Events page compiles; a solution is shown once its problem is reviewed.
Run:  python3 -m unittest discover -s tests/python -v
"""
import json
import os
import re
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # website-code/
sys.path.insert(0, ROOT)
from bank import competitions as C  # noqa: E402
from bank import paths  # noqa: E402
from bank import problems as P  # noqa: E402
sys.path.insert(0, os.path.join(ROOT, "tests", "python"))
from check_public_build import competition_errors  # noqa: E402

# a small paper.tex: the bank's preamble goes in front of the documents, as in the website's engine
WRAPPER = r"""\documentclass[11pt]{article}
\input{preamble}
% ---- the page ----
\newenvironment{instructions}{\par\textbf{\papertitle, \paperdate.} }{\par}
\renewenvironment{problem}{\par Problem. }{\par}
\ifdefined\withsolutions\renewenvironment{solution}{\par\textit{Solution.} }{\par}\else\excludecomment{solution}\fi
\begin{document}
\end{document}
"""
OWN = r"""% title:          Algebra Cup
% line:           Three problems, one hour.
\begin{instructions}
    One number for each answer.
\end{instructions}
"""


def problem(folder, number, title, statement, solution=None, review="none", extra=""):
    name = f"{number:04d}-{P.kebab(title)}.tex"
    with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
        f.write(f"% title:          {title}\n% area:           enumeration\n% review:         {review}\n{extra}"
                f"\\begin{{problem}}\n    {statement}\n\\end{{problem}}\n"
                + (f"\\begin{{solution}}\n    {solution}\n\\end{{solution}}\n" if solution else ""))
    return name


def paper_of(folder):
    """The page of the papers of a test's competitions folder: paper.tex beside it, as in problem-bank/."""
    return os.path.join(os.path.dirname(folder), "paper.tex")


def load(folder):
    return C.load(folder, paper_of(folder))


def build(out, cache, folder, **kw):
    return C.build(out, cache, folder, paper=paper_of(folder), **kw)


def competition(root, slug="2027-03-10-algebra-cup", own=OWN, name=None, wrapper=WRAPPER, first="none", second="none", problems=True):
    """A competitions folder in root, the page of the papers beside it, and one competition of two problems; returns
    the folder."""
    folder = os.path.join(root, "competitions")
    d = os.path.join(folder, slug)
    os.makedirs(d)
    if wrapper is not None and not os.path.exists(paper_of(folder)):
        with open(paper_of(folder), "w", encoding="utf-8") as f:
            f.write(wrapper)
    if own is not None:
        with open(os.path.join(d, (name or slug[11:]) + ".tex"), "w", encoding="utf-8") as f:
            f.write(own)
    if problems:
        problem(d, 1, "Two and two", "How much is two and two?", "It is four.", review=first)
        problem(d, 2, "Three times three", "How much is three times three?", "It is nine.", review=second)
    return folder


def text_of(pdf):
    from pypdf import PdfReader
    return "\n".join(page.extract_text() for page in PdfReader(pdf).pages)


class Files(unittest.TestCase):
    def test_a_competition_is_its_own_file_and_its_problems(self):
        with tempfile.TemporaryDirectory() as root:
            folder = competition(root, second="human")
            competition(root, "2026-12-09-combinatorics-cup", own=OWN.replace("Algebra Cup", "Combinatorics Cup"))
            d = os.path.join(folder, "2027-03-10-algebra-cup")
            for leftover in ("algebra-cup.pdf", "algebra-cup.synctex.gz", "0001-two-and-two.pdf"):       # previews, from a save in the editor
                open(os.path.join(d, leftover), "w").close()
            open(os.path.join(folder, ".DS_Store"), "w").close()
            first, second = load(folder)
            self.assertEqual((first["slug"], first["name"], first["title"], first["line"], first["day"]),
                             ("2027-03-10-algebra-cup", "algebra-cup", "Algebra Cup", "Three problems, one hour.", "10 March 2027"))
            self.assertEqual(first["instructions"], "    One number for each answer.")
            # its problems are read as the bank's are, with every field of the header
            self.assertEqual([(p["id"], p["title"], p["review"], p["area"]) for p in first["problems"]],
                             [(1, "Two and two", "none", ["enumeration"]), (2, "Three times three", "human", ["enumeration"])])
            self.assertEqual((second["title"], second["day"]), ("Combinatorics Cup", "9 December 2026"))
            self.assertEqual([p["id"] for p in C.shown_solutions(first)], [2])
            self.assertEqual([p["id"] for p in C.shown_solutions(first, preview=True)], [1, 2])

    def test_no_folder_means_no_competition(self):
        with tempfile.TemporaryDirectory() as root:
            self.assertEqual(load(os.path.join(root, "absent")), [])
            os.makedirs(os.path.join(root, "competitions"))
            self.assertEqual(load(os.path.join(root, "competitions")), [])

    def test_what_is_refused(self):
        swap = lambda old, new: OWN.replace(old, new)
        cases = [
            (dict(slug="algebra-cup-2027"), "named after its day and its name"),
            (dict(slug="2027-13-40-algebra-cup"), "named after its day and its name"),
            (dict(own=None), "the competition's own file, algebra-cup.tex, is missing"),
            (dict(name="paper"), "the competition's own file, algebra-cup.tex, is missing"),
            (dict(wrapper=None), "paper.tex, the page of the papers, is missing"),
            (dict(wrapper=WRAPPER.replace("% ---- the page ----\n", "")), "then the line '% ---- the page ----'"),
            (dict(wrapper=WRAPPER.replace("\\withsolutions", "\\other")), "never asks whether \\withsolutions is defined"),
            (dict(problems=False), "the competition has no problem"),
            # its own file: the header, as a problem's
            (dict(own=swap("% title:          Algebra Cup\n", "")), "algebra-cup.tex:1: the header needs a title"),
            (dict(own=swap("Algebra Cup", "Analysis Cup")), "algebra-cup.tex:1: file name does not match the title; expected analysis-cup.tex"),
            (dict(own=swap("% line:           Three problems, one hour.\n", "")), "the header needs a line"),
            (dict(own=swap("Three problems, one hour.", "Three problems \u2014 one hour.")), "algebra-cup.tex:2: the line has an em dash or a tag"),
            (dict(own=swap("\\begin{instructions}", "% review:         human\n\\begin{instructions}")), "algebra-cup.tex:3: unknown header field 'review'"),
            # the bank's rules for the TeX of a file: no preamble, no dollar signs, no date
            (dict(own=swap("\\begin{instructions}", "\\documentclass{article}\n\\begin{instructions}")), "algebra-cup.tex:3: a competition's file must not contain \\documentclass: the preamble is added automatically"),
            (dict(own=swap("\\begin{instructions}", "\\input{preamble}\n\\begin{instructions}")), "must not contain \\input{preamble}: the preamble is added automatically"),
            (dict(own=swap("One number", "$1$ number")), "algebra-cup.tex:4: write mathematics as \\( ... \\) and \\[ ... \\]"),
            (dict(own=swap("One number for each answer.", "Given on \\today.")), "must not contain \\today"),
            # and only its instructions: a problem is a file of its own
            (dict(own=OWN + "\\begin{problem}\n    One more.\n\\end{problem}\n"), "algebra-cup.tex:6: \\begin{problem}: a problem of the paper is a file of its own"),
            (dict(own=OWN.split("\\begin{instructions}")[0]), "holds one \\begin{instructions}"),
            (dict(own=swap("    One number for each answer.\n", "")), "the instructions are empty"),
            (dict(own=OWN + "Good luck.\n"), "algebra-cup.tex:6: text outside the instructions"),
        ]
        for kwargs, said in cases:
            with self.subTest(said=said), tempfile.TemporaryDirectory() as root:
                folder = competition(root, **kwargs)
                with self.assertRaises(ValueError) as caught:
                    load(folder)
                self.assertIn(said, str(caught.exception))

    def test_competitions_holds_competitions_only(self):
        with tempfile.TemporaryDirectory() as root:
            folder = competition(root)
            for n in ("_paper.tex", "_template.tex", ".DS_Store"):         # the page and the template live in problem-bank/
                open(os.path.join(folder, n), "w").close()
            with self.assertRaises(ValueError) as caught:
                load(folder)
            said = str(caught.exception)
            self.assertIn("_paper.tex does not belong here: competitions/ holds one folder per competition", said)
            self.assertIn("_template.tex does not belong here", said)
            self.assertNotIn(".DS_Store", said)

    def test_its_problems_are_checked_like_the_banks(self):
        with tempfile.TemporaryDirectory() as root:
            folder = competition(root)
            d = os.path.join(folder, "2027-03-10-algebra-cup")
            problem(d, 4, "Five and five", "How much is $5 + 5$?", extra="% methods:        no-such-method\n")
            open(os.path.join(d, "event.yml"), "w").close()
            with self.assertRaises(ValueError) as caught:
                load(folder)
            said = str(caught.exception)
            self.assertIn("0004-five-and-five.tex:4: unknown methods tag 'no-such-method'", said)              # tags.yml
            self.assertIn("0004-five-and-five.tex:6: write mathematics as \\( ... \\) and \\[ ... \\]", said)
            self.assertIn("its problems are numbered 0001, 0002, 0004: a problem's number is its place in the paper, 0001 to 0003", said)
            self.assertIn("event.yml does not belong here", said)


class Documents(unittest.TestCase):
    def test_what_the_engine_is_given(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as data:
            c = load(competition(root, second="human"))[0]
            docs = C.documents(c, data, C.shown_solutions(c))
            paper, solutions = docs["paper"], docs["solutions"]
            # it starts where the preamble ends: the title and the day, then the page of paper.tex
            self.assertTrue(paper.startswith("\\def\\papertitle{Algebra Cup}\\def\\paperdate{10 March 2027}\n\\newenvironment{instructions}"))
            self.assertTrue(solutions.startswith("\\def\\papertitle{Algebra Cup}\\def\\paperdate{10 March 2027}\\def\\withsolutions{}\n"))
            self.assertNotIn("documentclass", paper)
            self.assertNotIn("\\input{preamble}", paper)
            self.assertLess(paper.index("\\begin{instructions}\n    One number for each answer."), paper.index("How much is two and two?"))
            self.assertLess(paper.index("How much is two and two?"), paper.index("How much is three times three?"))
            for word in ("It is four.", "It is nine.", "\\begin{solution}", "bankunderreview"):     # no solution near the paper as it is given
                self.assertNotIn(word, paper)
            self.assertIn("\\begin{solution}\n    It is nine.\n\\end{solution}", solutions)            # reviewed
            self.assertNotIn("It is four.", solutions)                                                 # not yet
            self.assertIn("\\begin{solution}\n\\bankunderreview\n\\end{solution}", solutions)
            self.assertIsNone(C.documents(c, data, [])["solutions"])
            # none of the problems' fields goes to the site: they are for the repository
            for word in ("enumeration", "Two and two", "review:", "% title"):
                self.assertNotIn(word, paper + solutions)

    def test_a_problem_without_a_solution_says_so_as_in_the_bank(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as data:
            folder = competition(root)
            problem(os.path.join(folder, "2027-03-10-algebra-cup"), 3, "Four squared", "How much is four squared?")
            c = load(folder)[0]
            solutions = C.documents(c, data, C.shown_solutions(c, preview=True))["solutions"]
            self.assertIn("How much is four squared?\n\\end{problem}\n\\banknosolution", solutions)


class PublicCheck(unittest.TestCase):
    """check_public_build.py::competition_errors: what must not be published of a paper."""

    def test_a_solution_or_a_note_that_leaks_is_seen(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as site, tempfile.TemporaryDirectory() as data:
            folder = competition(root, own=OWN.replace("    One number", "    % a note\n    One number"), problems=False)
            d = os.path.join(folder, "2027-03-10-algebra-cup")
            given = "Let \\( a \\) and \\( b \\) be positive integers whose sum is \\( 4 \\) and whose product is odd."
            # a solution that is not shown may begin like its statement, or like a solution that is shown
            problem(d, 1, "Two and two", given + " How much is \\( a b \\)?", "% a note\n    " + given + " Both are odd, so \\( a b = 3 \\).")
            problem(d, 2, "Three times three", "How much is three times three?", given + " It is nine.", review="human")
            c = load(folder)[0]
            os.makedirs(os.path.join(site, "static", "competitions"))
            address = "static/competitions/2027-03-10-algebra-cup.json"
            with open(os.path.join(site, "events.html"), "w", encoding="utf-8") as f:
                f.write(f'<article data-paper="{address}"><button data-variant="solutions">Solutions</button></article>')

            def errors(documents):
                with open(os.path.join(site, address), "w", encoding="utf-8") as f:
                    json.dump(documents, f)
                return competition_errors(site, [c])
            right = C.documents(c, data, C.shown_solutions(c))
            self.assertEqual(errors(right), [])
            self.assertEqual(errors(C.documents(c, data, c["problems"])), [f"{address} holds the solution of 0001-two-and-two.tex, which is not reviewed"])
            self.assertEqual(errors(dict(right, paper=right["solutions"])), [f"{address}: the paper holds more than the statement of {name}"
                                                                             for name in ("0001-two-and-two.tex", "0002-three-times-three.tex")])
            self.assertEqual(errors(dict(right, solutions=right["solutions"].replace("\\begin{problem}", "\\begin{lemma}", 1))),
                             [f"{address}: 1 statement(s) in the solutions, 2 problem(s) in the competition"])
            self.assertEqual(errors(dict(right, paper=right["paper"].replace("\\begin{problem}\n", "\\begin{problem}\n% a note\n", 1))),
                             [f"{address}: comment lines (working notes) must not be published"])


class TheClubs(unittest.TestCase):
    """The competitions of the repository itself."""

    def test_they_are_sound(self):
        comps = C.load()
        self.assertTrue(comps, "problem-bank/competitions/ holds no competition")
        self.assertEqual([c["date"] for c in comps], sorted((c["date"] for c in comps), reverse=True))
        self.assertIn("\\usepackage{fancyhdr}", C.page_of(paths.PAPER_FILE))
        self.assertTrue(os.path.isfile(os.path.join(paths.LOGO_DIR, "logo.pdf")), "the seal of the papers' masthead, association-documents/logo/logo.pdf")


@unittest.skipUnless(shutil.which("pdflatex"), "needs pdflatex")
class Papers(unittest.TestCase):
    def data(self, out, comp):
        with open(os.path.join(out, comp["data"]), encoding="utf-8") as f:
            return json.load(f)

    def test_the_site_gets_the_paper_and_the_solutions_that_are_shown(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as out, tempfile.TemporaryDirectory() as cache:
            folder = competition(root)
            os.makedirs(os.path.join(out, "old"))
            c = build(out, cache, folder)[0]
            self.assertEqual((c["data"], c["solutions"], c["shown"]), ("2027-03-10-algebra-cup.json", False, []))
            self.assertEqual(os.listdir(out), ["2027-03-10-algebra-cup.json"])       # and nothing else
            data = self.data(out, c)
            self.assertEqual((data["title"], data["day"], data["solutions"], data["files"]), ("Algebra Cup", "10 March 2027", None, {}))
            self.assertNotIn("It is four.", json.dumps(data))                         # no solution is on the site
            # both documents compile all the same, the one with every solution too: they must
            paper, everything = text_of(c["pdfs"]["paper"]), text_of(c["pdfs"]["all"])
            self.assertIn("Algebra Cup, 10 March 2027.", paper)
            self.assertNotIn("It is four", paper)
            self.assertIn("It is four", everything)
            self.assertIn("It is nine", everything)
            kept = sorted(os.listdir(cache))
            build(out, cache, folder)                                              # nothing changed: nothing is compiled again
            self.assertEqual(sorted(os.listdir(cache)), kept)
            # a preview shows every solution, as it shows everything
            c = build(out, cache, folder, preview=True)[0]
            self.assertIn("It is four.", self.data(out, c)["solutions"])

    def test_a_solution_is_shown_once_its_problem_is_reviewed(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as out, tempfile.TemporaryDirectory() as cache:
            c = build(out, cache, competition(root, second="human"))[0]
            self.assertEqual((c["solutions"], [p["id"] for p in c["shown"]]), (True, [2]))
            data = self.data(out, c)
            self.assertIn("It is nine.", data["solutions"])
            self.assertNotIn("It is four.", json.dumps(data))
            shown = text_of(c["pdfs"]["shown"])
            self.assertIn("It is nine", shown)
            self.assertIn("This solution is not published yet", shown)
            self.assertNotIn("It is four", shown)

    def test_a_paper_that_does_not_compile(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as out, tempfile.TemporaryDirectory() as cache:
            folder = competition(root, own=OWN.replace("One number for each answer.", "One \\nosuchmacro for each answer."))
            with self.assertRaises(ValueError) as caught:
                build(out, cache, folder)
            self.assertIn("2027-03-10-algebra-cup does not compile (the paper)", str(caught.exception))
            self.assertIn("Undefined control sequence", str(caught.exception))

    def test_the_templates_make_a_competition_that_compiles(self):
        """problem-bank/templates/competition.tex and problem.tex, copied as they are into a competition: it is sound
        and its paper compiles with the real page of the papers."""
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as out, tempfile.TemporaryDirectory() as cache:
            folder = os.path.join(root, "competitions")
            d = os.path.join(folder, "2027-01-01-competition-title")
            os.makedirs(d)
            shutil.copyfile(os.path.join(paths.BANK_TEMPLATES_DIR, "competition.tex"), os.path.join(d, "competition-title.tex"))
            shutil.copyfile(os.path.join(paths.BANK_TEMPLATES_DIR, "problem.tex"), os.path.join(d, "0001-example-problem-title.tex"))
            c = C.build(out, cache, folder, preview=True)[0]
            self.assertEqual((c["title"], [p["title"] for p in c["problems"]]), ("Competition title", ["Example problem title"]))
            self.assertIn("STATEMENT", text_of(c["pdfs"]["paper"]))
            self.assertIn("SOLUTION", text_of(c["pdfs"]["all"]))

    def test_the_clubs_own_papers(self):
        with tempfile.TemporaryDirectory() as out:
            for c in C.build(out):                                       # the build's cache: compiled once
                data = self.data(out, c)
                self.assertIn("logo.pdf", data["files"], c["slug"])
                for name, info in data["files"].items():             # the seal, and the drawings of the problems
                    self.assertTrue(name == "logo.pdf" or re.fullmatch(r"fig\d{4}-\d+\.pdf", name), f"{c['slug']}: {name}")
                    self.assertTrue(os.path.isfile(os.path.join(out, info["url"].split("static/competitions/", 1)[1])), name)
                self.assertNotIn("Solution.", text_of(c["pdfs"]["paper"]), c["slug"])
                with_one = [p for p in c["problems"] if p["has_solution"]]
                if with_one:                                             # shown or not, the solutions compile
                    self.assertEqual(text_of(c["pdfs"]["all"]).count("Solution."), len(with_one), c["slug"])
                self.assertEqual(c["solutions"], any(p["review"] == "human" for p in with_one))
                self.assertEqual(data["solutions"] is not None, c["solutions"])


if __name__ == "__main__":
    unittest.main()
