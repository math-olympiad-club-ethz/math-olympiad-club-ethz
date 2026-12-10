"""The club's own competitions (bank/competitions.py): what a competition's folder must hold, and the PDFs the build
makes of its paper: as it was given, and with its solutions once its event.yml shows them.
Run:  python3 -m unittest discover -s tests/python -v
"""
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # website-code/
sys.path.insert(0, ROOT)
from bank import competitions as C  # noqa: E402
from bank import paths  # noqa: E402

PAPER = r"""\documentclass{article}
\usepackage{comment}
\newif\ifsolutions
\ifdefined\withsolutions\solutionstrue\fi
\ifsolutions\newenvironment{solution}{\par\textit{Solution.} }{\par}\else\excludecomment{solution}\fi
\begin{document}
Problem 1. How much is two and two?

\begin{solution}
    Four.
\end{solution}
\end{document}
"""
ABOUT = 'title: Algebra Cup\nline: "Three problems, one hour."\n'


def competition(root, slug="2027-03-10-algebra-cup", paper=PAPER, about=ABOUT, name=None):
    d = os.path.join(root, slug)
    os.makedirs(d)
    if paper is not None:
        with open(os.path.join(d, (name or slug[11:]) + ".tex"), "w", encoding="utf-8") as f:
            f.write(paper)
    if about is not None:
        with open(os.path.join(d, "event.yml"), "w", encoding="utf-8") as f:
            f.write(about)
    return d


def text_of(pdf):
    from pypdf import PdfReader
    return "\n".join(page.extract_text() for page in PdfReader(pdf).pages)


class Folders(unittest.TestCase):
    def test_a_folder_is_read_and_the_latest_comes_first(self):
        with tempfile.TemporaryDirectory() as root:
            d = competition(root)
            competition(root, "2026-12-09-combinatorics-cup", about='title: Combinatorics Cup\nline: "Five problems."\nsolutions: yes\n')
            open(os.path.join(d, "algebra-cup.pdf"), "w").close()        # compiled by hand next to the paper
            open(os.path.join(d, "algebra-cup.aux"), "w").close()
            open(os.path.join(d, "figure.pdf"), "w").close()             # a figure of the paper
            open(os.path.join(root, ".DS_Store"), "w").close()
            first, second = C.load(root)
            self.assertEqual((first["slug"], first["name"], first["title"], first["line"], first["day"]),
                             ("2027-03-10-algebra-cup", "algebra-cup", "Algebra Cup", "Three problems, one hour.", "10 March 2027"))
            self.assertEqual(first["files"], ["algebra-cup.tex", "figure.pdf"])
            self.assertIs(first["show_solutions"], False)               # not shown unless event.yml says so
            self.assertEqual((second["title"], second["day"], second["show_solutions"]), ("Combinatorics Cup", "9 December 2026", True))

    def test_no_folder_means_no_competition(self):
        with tempfile.TemporaryDirectory() as root:
            self.assertEqual(C.load(os.path.join(root, "absent")), [])
            self.assertEqual(C.load(root), [])

    def test_what_is_refused(self):
        cases = [
            (dict(slug="algebra-cup-2027"), "named after its day and its name"),
            (dict(slug="2027-13-40-algebra-cup"), "named after its day and its name"),
            (dict(paper=None), "the paper, algebra-cup.tex, is missing"),
            (dict(name="paper"), "the paper, algebra-cup.tex, is missing"),
            (dict(paper=PAPER.replace("\\withsolutions", "\\other")), "never asks whether \\withsolutions is defined"),
            (dict(paper=PAPER.replace("Problem 1.", "\\today. Problem 1.")), "says \\today"),
            (dict(about=None), "event.yml is missing"),
            (dict(about="title: Algebra Cup\n"), "and nothing else"),
            (dict(about=ABOUT + "place: HG F 26.5\n"), "and nothing else"),
            (dict(about=ABOUT + "solutions: maybe\n"), "solutions is yes or no"),
            (dict(about='title: Algebra Cup\nline: ""\n'), "line is one line of text"),
            (dict(about='title: Algebra Cup\nline: "Three problems — one hour."\n'), "an em dash or a tag"),
            (dict(about='title: "<b>Algebra Cup</b>"\nline: "Three problems."\n'), "an em dash or a tag"),
        ]
        for kwargs, said in cases:
            with self.subTest(said=said, **{k: str(v)[:30] for k, v in kwargs.items()}), tempfile.TemporaryDirectory() as root:
                competition(root, **kwargs)
                with self.assertRaises(ValueError) as caught:
                    C.load(root)
                self.assertIn(said, str(caught.exception))


class TheClubs(unittest.TestCase):
    """The competitions of the repository itself."""

    def test_they_are_sound(self):
        comps = C.load()
        self.assertTrue(comps, "problem-bank/competitions/ holds no competition")
        self.assertEqual([c["date"] for c in comps], sorted((c["date"] for c in comps), reverse=True))
        self.assertTrue(os.path.isfile(os.path.join(paths.LOGO_DIR, "logo.pdf")), "the seal of the papers' mastheads, association-documents/logo/logo.pdf")


@unittest.skipUnless(shutil.which("pdflatex"), "needs pdflatex")
class Papers(unittest.TestCase):
    def test_the_paper_alone_until_the_solutions_are_shown(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as out, tempfile.TemporaryDirectory() as cache:
            d = competition(root)
            open(os.path.join(out, "old.pdf"), "w").close()
            comps = C.build(out, cache, root)
            self.assertEqual((comps[0]["paper"], comps[0]["solutions"]), ("2027-03-10-algebra-cup.pdf", None))
            self.assertEqual(os.listdir(out), ["2027-03-10-algebra-cup.pdf"])        # the solutions are not on the site
            paper = text_of(os.path.join(out, comps[0]["paper"]))
            self.assertIn("two and two", paper)
            self.assertNotIn("Four", paper)
            kept = sorted(os.listdir(cache))
            self.assertEqual(len(kept), 2)                               # compiled all the same: they must compile
            C.build(out, cache, root)                                    # nothing changed: nothing is compiled again
            self.assertEqual(sorted(os.listdir(cache)), kept)
            with open(os.path.join(d, "event.yml"), "a", encoding="utf-8") as f:
                f.write("solutions: yes\n")
            comps = C.build(out, cache, root)
            self.assertEqual(comps[0]["solutions"], "2027-03-10-algebra-cup-solutions.pdf")
            self.assertEqual(sorted(os.listdir(out)), ["2027-03-10-algebra-cup-solutions.pdf", "2027-03-10-algebra-cup.pdf"])
            self.assertIn("Four", text_of(os.path.join(out, comps[0]["solutions"])))
            self.assertEqual(sorted(os.listdir(cache)), kept)            # event.yml is no part of a paper

    def test_a_paper_that_does_not_compile_or_ignores_the_switch(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as out, tempfile.TemporaryDirectory() as cache:
            competition(root, paper=PAPER.replace("How much", "\\nosuchmacro How much"))
            with self.assertRaises(ValueError) as caught:
                C.build(out, cache, root)
            self.assertIn("does not compile (the paper)", str(caught.exception))
            self.assertIn("nosuchmacro", str(caught.exception))
            self.assertEqual(os.listdir(out), [])
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as out, tempfile.TemporaryDirectory() as cache:
            competition(root, paper=PAPER.replace("\\ifdefined\\withsolutions\\solutionstrue\\fi", "% \\withsolutions"))
            with self.assertRaises(ValueError) as caught:
                C.build(out, cache, root)
            self.assertIn("is the paper again", str(caught.exception))

    def test_the_clubs_own_papers(self):
        with tempfile.TemporaryDirectory() as out:
            for c in C.build(out):                                       # the build's cache: compiled once
                self.assertNotIn("Solution.", text_of(os.path.join(out, c["paper"])), c["slug"])
                pdf, err = C.compile_paper(c, True)                      # shown or not, the solutions compile
                self.assertTrue(pdf, err)
                self.assertIn("Solution.", text_of(pdf), c["slug"])
                self.assertEqual(c["solutions"] is not None, c["show_solutions"])


if __name__ == "__main__":
    unittest.main()
