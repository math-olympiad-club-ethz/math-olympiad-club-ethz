"""Validator, derived fields, visibility rule, filename/title check, stitched document, proposed problems.
Run:  python3 -m unittest discover -s tests/python -v
"""
import json
import re
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # website-code/
sys.path.insert(0, ROOT)
from bank import appendix as A  # noqa: E402
from bank import paths  # noqa: E402
from bank import problems as P  # noqa: E402
from bank import number  # noqa: E402
from bank import sources as S  # noqa: E402
from bank.data import MASKED_SOLUTION, PROPOSED_NOTE, build_index, build_tag_catalogue, mask_solutions, visible_problems  # noqa: E402
from bank.stitch import bank_sources, build_bodies, drop_comment_lines, figure_context, find_figures, make_main, namespace_labels, origin_line, parse_ids, pdf_info, resolve_citations, parse_bib, split_body  # noqa: E402
from bank.validate import proof_sources  # noqa: E402
from bank.tags import load_tags  # noqa: E402
sys.path.insert(0, os.path.join(ROOT, "tests", "python"))
from check_public_build import check as check_site  # noqa: E402

FIX = os.path.join(ROOT, "tests", "fixtures", "broken")
CONTRIB = os.path.join(ROOT, "tests", "fixtures", "contrib")
TAGS = load_tags(paths.TAGS_FILE)
BIB_KEYS = set(parse_bib(paths.BIB_FILE))


def parse(name, folder=FIX):
    p = P.parse_problem_file(os.path.join(folder, name))
    P.validate(p, TAGS, BIB_KEYS)
    return p


def messages(p):
    return [m for _, m in p["errors"]]


class KebabAndFilename(unittest.TestCase):
    def test_kebab(self):
        self.assertEqual(P.kebab("Roots on the unit circle"), "roots-on-the-unit-circle")
        self.assertEqual(P.kebab("Simon's favourite factoring trick"), "simons-favourite-factoring-trick")
        self.assertEqual(P.kebab("Sudakov & Milojević, 2 planets!"), "sudakov-milojevic-2-planets")
        self.assertEqual(P.kebab("  Hello   World "), "hello-world")

    def test_good_file_has_no_errors(self):
        p = parse("0001-good-problem.tex")
        self.assertEqual(messages(p), [])
        self.assertEqual(p["id"], 1)
        self.assertTrue(p["has_solution"])
        self.assertEqual(p["difficulty_effective"], "easy")

    def test_filename_title_mismatch_prints_expected_name(self):
        p = parse("0002-wrong-title.tex")
        self.assertTrue(any("expected file name: 0002-another-title-entirely.tex" in m for m in messages(p)), messages(p))

    def test_malformed_filename(self):
        p = parse("bad-name.tex")
        self.assertIsNone(p["id"])
        self.assertTrue(any("file name must look like" in m for m in messages(p)))

    def test_title_too_long(self):
        p = parse("0007-a-very-long-title-with-far-too-many-words.tex")
        self.assertTrue(any("words" in m for m in messages(p)))


class HeaderValidation(unittest.TestCase):
    def test_bad_tags_and_enums(self):
        p = parse("0003-bad-tags.tex")
        msgs = "\n".join(messages(p))
        for needle in ("unknown area tag 'sequencez'", "unknown methods tag 'inductio'", "'difficulty-ai' must be one of",
                       "'status' must be one of", "'review' must be one of", "unknown origin 'nowhere'", "'origin-date' must be"):
            self.assertIn(needle, msgs)
        self.assertNotIn("algebra", msgs.split("unknown area tag")[-1][:12])   # 'algebra' is a valid tag

    def test_missing_area_unknown_key_preamble_and_two_solutions(self):
        p = parse("0004-no-area.tex")
        msgs = "\n".join(messages(p))
        self.assertIn("at least one '% area:' tag is required", msgs)
        self.assertIn("unknown header field 'titel'", msgs)
        self.assertIn("must not contain \\documentclass", msgs)
        self.assertIn("at most one \\begin{solution}", msgs)

    def test_partial_without_solution(self):
        p = parse("0005-partial-without-solution.tex")
        self.assertTrue(any("status: partial only makes sense" in m for m in messages(p)))

    def test_duplicate_ids(self):
        probs = [parse("0003-bad-tags.tex"), parse("0003-duplicate-id.tex")]
        dup = P.check_ids(probs)
        self.assertEqual(len(dup), 1)
        self.assertIn("duplicate ID 0003", dup[0][2])

    def test_blank_optional_fields_are_fine(self):
        p = parse("0002-wrong-title.tex")           # only the title/filename error
        self.assertEqual([m for m in messages(p) if "expected file name" not in m], [])
        self.assertEqual(p["difficulty_effective"], "unrated")
        self.assertEqual(p["review"], "none")
        self.assertFalse(p["has_solution"])


class Visibility(unittest.TestCase):
    def test_unreviewed_problems_are_published_as_proposed(self):
        good = parse("0001-good-problem.tex")       # review: human
        other = parse("0002-wrong-title.tex")       # review: none
        self.assertEqual([p["id"] for p in visible_problems([good, other])], [1, 2])
        self.assertEqual([p["id"] for p in visible_problems([good, other], preview=True)], [1, 2])
        idx = build_index([other, good], preview=True)
        self.assertEqual([r["id"] for r in idx["problems"]], [1, 2])
        self.assertEqual(idx["problems"][1]["difficulty"], "unrated")
        self.assertTrue(idx["preview"])
        self.assertEqual([r["proposed"] for r in idx["problems"]], [False, False])    # preview: review badges instead
        pub = build_index([other, good])
        self.assertEqual([(r["id"], r["proposed"]) for r in pub["problems"]], [(1, False), (2, True)])
        self.assertEqual(origin_line({"origin": "Putnam 1989, A3", "note": PROPOSED_NOTE}), "Putnam 1989, A3; proposed, not reviewed yet")
        self.assertEqual(origin_line({"origin": "", "note": PROPOSED_NOTE}), "Proposed, not reviewed yet")

    def test_proposed_solutions_are_masked_on_the_public_site(self):
        good = parse("0001-good-problem.tex")                                       # review: human, with a solution
        masked = dict(parse("0001-good-problem.tex"), review="none")
        pub = build_index([masked])["problems"][0]
        self.assertEqual((pub["proposed"], pub["solutionMasked"], pub["hasSolution"], pub["partial"]),
                         (True, True, False, False))
        pre = build_index([masked], preview=True)["problems"][0]
        self.assertEqual((pre["solutionMasked"], pre["hasSolution"]), (False, True))
        self.assertFalse(build_index([good])["problems"][0]["solutionMasked"])
        source = [{"id": "0001", "solution": "S", "cites": ["alpha"]}, {"id": "0002", "solution": "T", "cites": ["beta"]},
                  {"id": "0003", "solution": None, "cites": []}]
        mask_solutions(source, {"0002", "0003"})
        self.assertEqual([(x["solution"], x["cites"]) for x in source],
                         [("S", ["alpha"]), (MASKED_SOLUTION, []), (None, [])])


class Stitch(unittest.TestCase):
    def test_labels_are_namespaced(self):
        tex = r"\label{eq:1} see \eqref{eq:1} and \cref{lem} \hyperref[A1]{A.1} \begin{lemma}\label{lem}\end{lemma}"
        out = namespace_labels(tex, "p0042")
        self.assertIn(r"\label{p0042:eq:1}", out)
        self.assertIn(r"\eqref{p0042:eq:1}", out)
        self.assertIn(r"\cref{p0042:lem}", out)
        self.assertIn(r"\hyperref[p0042:A1]{A.1}", out)

    def test_citations_are_resolved(self):
        bib = parse_bib(paths.BIB_FILE)
        st, sol, n = resolve_citations("Text \\cite{solomon1967Hurwitz}.", "More \\cite{sato1972algebraic,solomon1967Hurwitz}.", bib)
        self.assertEqual(n, 2)                      # distinct keys
        self.assertIn("[1]", st)
        self.assertIn("[2, 1]", sol)
        self.assertIn(r"\begin{problemreferences}", sol)
        self.assertNotIn(r"\cite", st + sol)

    def test_comment_lines_are_not_published(self):
        tex = ["% written by a tool, to check", "Half \\% of it, \\href{https://example.org/Newton%27s}{a link},", "    % indented", "\t%% twice",
               "the same paragraph.", "", "% between two paragraphs", "", "\\begin{lstlisting}", "% printed as it stands", "\\end{lstlisting}", "%"]
        # an empty line ends a paragraph: none may come or go
        self.assertEqual(drop_comment_lines("\n".join(tex)).split("\n"), [tex[k] for k in (1, 4, 5, 7, 8, 9, 10)])
        # where % is an ordinary character every line stays, and the note after it still goes
        for lines, gone in ((["\\verb+n % 2+ is odd. \\begin{lstlisting}", "print('%d'", "      % n)", "\\end{lstlisting}", "% a note"], [4]),
                            (["\\begin {verbatim*}", "% printed", "\\end {verbatim*}", "% printed too", "\\end{verbatim*}", "% a note"], [5]),
                            (["\\href{https://example.org/Pisot", "%E2%80%93Vijayaraghavan}{a link}", "% a note"], [2]),
                            (["\\verb|n % 2| is odd.", "% a note", "Then \\( |x| < 1 \\)."], [1]),
                            (["a % \\begin{lstlisting}", "% a note", "b \\\\% \\begin{verbatim}", "% a note", "50 \\% \\begin{verbatim}", "% printed", "\\end{verbatim}"], [1, 3])):
            self.assertEqual(drop_comment_lines("\n".join(lines)).split("\n"), [line for k, line in enumerate(lines) if k not in gone], lines)
        source = [{"id": "0001", "title": "T", "origin": "", "status": "", "statement": "Show it.\n    % a note", "solution": "% a note\nDone."},
                  {"id": "0002", "title": "T", "origin": "", "status": "", "statement": "Show it too.", "solution": None},
                  # a note goes before labels and citations are read: it is not joined to its neighbours, and cites nothing
                  {"id": "0003", "title": "T", "origin": "", "status": "", "statement": "See \\cref{eq:a,\n    % a note\n    eq:b}.",
                   "solution": "Clear.\n% to check: \\cite{mckay1959cauchy}"}]
        with tempfile.TemporaryDirectory() as out:
            bodies, _ = build_bodies(source, out)
        self.assertEqual([(b["statement"], b["solution"]) for b in bodies.values()],
                         [("Show it.", "Done."), ("Show it too.", None), ("See \\cref{p0003:eq:a,p0003:eq:b}.", "Clear.")])

    def test_make_main_variants_and_not_solved_marker(self):
        bodies = {"0001": {"id": "0001", "title": "A & B", "origin": "Putnam 1989, A3", "status": "", "methods": ["Induction"], "statement": "S1", "solution": "Sol1", "figures": {}},
                  "0002": {"id": "0002", "title": "T2", "origin": "", "status": "", "methods": [], "statement": "S2", "solution": None, "figures": {}},
                  "0003": {"id": "0003", "title": "T3", "origin": "", "status": "partial", "methods": [], "statement": "S3", "solution": "Sol3", "figures": {}}}
        pr = make_main(bodies, [3, 1, 2], "problems")
        self.assertIn(r"\bankproblem{1}{T3}{}{0003}", pr)          # order as given
        self.assertIn(r"\bankproblem{2}{A \& B}{Putnam 1989, A3}{0001}", pr)
        self.assertIn(r"\bankproblem{3}{T2}{}{0002}", pr)
        self.assertNotIn(r"\begin{solution}", pr)
        self.assertNotIn(r"\banknosolution", pr)
        self.assertIn("3 problems", pr)
        so = make_main(bodies, [1, 2, 3], "solutions", show_methods=True)
        self.assertEqual(so.count(r"\banknosolution"), 2)            # unsolved + partial
        self.assertEqual(so.count(r"\begin{solution}"), 2)
        self.assertIn(r"\bankmethods{Induction}", so)
        self.assertNotIn(r"\bankmethods", make_main(bodies, [1], "solutions"))
        self.assertNotIn(r"\today", so)

    def test_a_pdf_is_given_its_title_and_the_club_as_author(self):
        bodies = {"0042": {"id": "0042", "title": "T", "origin": "", "status": "", "methods": [], "statement": "S", "solution": "Sol", "figures": {}}}
        for variant, name in (("problems", "Problems"), ("solutions", "Problems and solutions")):
            lines = make_main(bodies, [42], variant).split("\n")
            # before the first page (hyperref writes them with it), named as on the cover, without the problems' numbers
            self.assertEqual(lines[:2], [r"\begin{document}", r"\hypersetup{pdftitle={%s},pdfauthor={Math Olympiad Club at ETHZ}}" % name])
            self.assertIn(r"{\LARGE %s}\\[4ex]" % name, lines)
        self.assertEqual(pdf_info("x}, pdfauthor={y} 100% of $a_1 #2 & ~ \\input{z}^"),
                         r"\hypersetup{pdftitle={x, pdfauthor=y 100\% of \$a\_1 \#2 \&  inputz},pdfauthor={Math Olympiad Club at ETHZ}}")

    def test_parse_ids_keeps_the_written_order(self):
        self.assertEqual(parse_ids("5,3,1-2"), [5, 3, 1, 2])
        self.assertEqual(parse_ids("2,2,1"), [2, 1])
        self.assertEqual(parse_ids("all", [3, 1, 2]), [1, 2, 3])


class Sources(unittest.TestCase):
    """bank/sources.py: the name of a problem's source and one link, read from its header.  The notes here are made up
    in the forms of the bank's notes, which may change any day."""
    LEAD = "Earliest known appearance (to the best of our knowledge): "

    def problem(self, origin, references, date="", number=""):
        return {"origin": origin, "origin_date": date, "origin_number": number, "references": self.LEAD + references}

    def test_a_competition_is_named_by_its_tags_and_linked_to_the_first_link(self):
        p = self.problem("imc", "IMC 2012 (19th IMC, Blagoevgrad), Day 2, Problem 2 (answer 1/2), proposed by A. Author; Official "
                         "paper - https://www.imc-math.org.uk/archive/problems/2012/IMC_2012_Day_2_Problems.pdf ; solutions - https://www.imc-math.org.uk/s.pdf",
                         "2012-07-29", "Day 2, Problem 2")
        self.assertEqual(S.source(p, TAGS), {"label": "IMC 2012, Day 2, Problem 2", "cited": False,
                                             "url": "https://www.imc-math.org.uk/archive/problems/2012/IMC_2012_Day_2_Problems.pdf"})
        folklore = self.problem("folklore", "classical result (every bijection is a product of two involutions). A. Author, "
                                "A Book, 1992 - https://example.org/book.html")
        self.assertEqual(S.source(folklore, TAGS), {"label": "Folklore", "url": "https://example.org/book.html", "cited": False})

    def test_a_publication_is_named_by_its_note(self):
        cite = lambda refs, origin="paper": S.source(self.problem(origin, refs, "1976-05", "Theorem 2, p. 598"), TAGS)
        # the citation stops at the first remark, here a parenthesis that explains; "(2)" and "(1976)" belong to it
        got = cite("L. E. Baum, M. M. Sweet, Continued Fractions of Algebraic Power Series in Characteristic 2, Ann. of Math. (2) "
                   "103 (1976), no. 3, 593-610, remark following Theorem 2, p. 598 (the root f of f^3 + x^{-1} f + 1 = 0 has f_n = 1 "
                   "iff the blocks are even; this is the identity), doi:10.2307/1970953 - https://api.crossref.org/works/10.2307/1970953; "
                   "attribution per https://en.wikipedia.org/wiki/Baum%E2%80%93Sweet_sequence")
        self.assertEqual(got, {"label": "L. E. Baum, M. M. Sweet, Continued Fractions of Algebraic Power Series in Characteristic 2, "
                                        "Ann. of Math. (2) 103 (1976), no. 3, 593–610, remark following Theorem 2, p. 598",
                               "url": "https://doi.org/10.2307/1970953", "cited": True})         # the page of the DOI, not its record
        # a DOI, a colon before a quotation, " - " and a semicolon end it too; a title in quotation marks is part of it
        self.assertEqual(cite("W. H. Gustafson, 'What is the probability that two group elements commute?', Amer. Math. Monthly "
                              "80(9) (Nov. 1973) 1031-1034, doi:10.1080/x, 5/8 bound on p. 1032 (paywalled) - https://example.org/a")["label"],
                         "W. H. Gustafson, ‘What is the probability that two group elements commute?’, Amer. Math. Monthly 80(9) (Nov. 1973) 1031–1034")
        self.assertEqual(cite("A.H. Clifford & G.B. Preston, The Algebraic Theory of Semigroups, Vol. I (AMS Mathematical Surveys 7), "
                              "1961, Section 1.7, Exercise 6(c): 'Every cancellative periodic semigroup is a group' (excerpt)", "book")["label"],
                         "A.H. Clifford & G.B. Preston, The Algebraic Theory of Semigroups, Vol. I (AMS Mathematical Surveys 7), 1961, "
                         "Section 1.7, Exercise 6(c)")
        self.assertEqual(cite("G. Monge, Géométrie descriptive, Paris: Baudouin, an VII [1798/99], art. 44, pp. 54-55: the three-circle "
                              "statement with a proof", "book")["label"],
                         "G. Monge, Géométrie descriptive, Paris: Baudouin, an VII [1798/99], art. 44, pp. 54–55")
        self.assertEqual(cite("Apollonius of Perga, Conics, Book III, Proposition 48 (late 3rd century BC): equal angles - T. L. Heath, "
                              "Treatise (1896) - https://archive.org/x_djvu.txt;", "historical"),
                         {"label": "Apollonius of Perga, Conics, Book III, Proposition 48", "url": "https://archive.org/x_djvu.txt", "cited": True})
        self.assertEqual(cite("T. M. Cover, 'Pick the largest number', in T. Cover & B. Gopinath (eds.), Open Problems, Springer, 1987, "
                              "DOI 10.1007/978-1-4612-4808-8_43 (the randomised problem)", "book")["label"],
                         "T. M. Cover, ‘Pick the largest number’, in T. Cover & B. Gopinath (eds.), Open Problems, Springer, 1987")
        self.assertEqual(cite("Martin Gardner, column 'A fifth collection of \"brain-teasers\"', Scientific American 202(2), February "
                              "1960, p. 150 (first appearance in print; devised in 1958)", "journal")["label"],
                         "Martin Gardner, column ‘A fifth collection of “brain-teasers”’, Scientific American 202(2), February 1960, p. 150")
        # a lead-in before the citation is skipped, and a formula ends it (the statement, quoted)
        self.assertEqual(cite("as a lemma of the left-factorial literature (!p = 0!+1!+...+(p-1)!), A. Ivić & Ž. Mijajlović, On Kurepa's "
                              "problems in number theory, Publ. Inst. Math. (Beograd) N.S. 57(71), 1995, 19-28, formula (2.5.7) "
                              "'!p ≡ [(p-1)!/e] + 1 (mod p)' - https://arxiv.org/pdf/math/0312202; same identity: V. Other - https://x.org/y")["label"],
                         "A. Ivić & Ž. Mijajlović, On Kurepa's problems in number theory, Publ. Inst. Math. (Beograd) N.S. 57(71), 1995, 19–28")
        # an apostrophe is not a quotation mark, a date not a range; the Romanian letters print (T1, comma below)
        self.assertEqual(S.citation("D. Andrica, Revista Matematică Timișoara, No. 1-2 (1989), l'an 3, posted 2025-04-01"),
                         "D. Andrica, Revista Matematică Timișoara, No. 1–2 (1989), l'an 3, posted 2025-04-01")
        self.assertEqual(P.unprintable("Timișoara, Ștefan Țițeica"), [])

    def test_a_note_that_does_not_start_with_a_citation_keeps_the_origin_label(self):
        plain = "Research paper 1976, Theorem 2, p. 598"
        for refs in ("see the paper cited below for the result and its history",               # no citation at its start
                     "A. B, C",                                                                # too short to be one
                     "A. Author, " + "a very long title " * 20,                                # longer than a heading holds
                     "K. Satylkhanov (Сатылханов К.), On a problem of Euler, Vestnik 3 (2019)",   # letters a PDF heading cannot print...
                     "A. Author, On x^2 + y^2 = z^2",                                         # ...and nothing left before a formula
                     "none found. Background: A. Author, A Paper, J. Math. 3 (1999) - https://example.org/p",
                     ""):
            p = self.problem("paper", refs, "1976-05", "Theorem 2, p. 598")
            self.assertEqual((S.source(p, TAGS)["label"], S.source(p, TAGS)["cited"]), (plain, False), refs)
        self.assertEqual(S.citation("K. Satylkhanov (Сатылханов К.), On a problem of Euler, Vestnik 3 (2019)"),
                         "K. Satylkhanov (Сатылханов К.), On a problem of Euler, Vestnik 3 (2019)")     # it is the PDF that cannot
        self.assertEqual(S.source({"origin": "", "origin_date": "", "origin_number": "", "references": "A. Author, A Paper - https://x.org"}, TAGS),
                         {"label": "", "url": None, "cited": False})                           # no origin: nothing is said

    def test_the_link_is_the_first_one_the_site_shows(self):
        link = lambda refs, publication=False: S.link(self.LEAD + refs, publication)
        self.assertIsNone(link("none found. Method: Wikipedia - https://en.wikipedia.org/wiki/X"))
        self.assertIsNone(link("A source with no link"))
        # as written in running text: the punctuation after it is not part of it; the Wayback Machine over https
        self.assertEqual(link("this is taken from arXiv:1411.7847 (https://arxiv.org/pdf/1411.7847); the paper was not opened"),
                         "https://arxiv.org/pdf/1411.7847")
        self.assertEqual(link("Wikipedia - https://en.wikipedia.org/wiki/Fermat_point_(geometry)."), "https://en.wikipedia.org/wiki/Fermat_point_(geometry)")
        self.assertEqual(link("the proposers' statement - http://web.archive.org/web/2011/http://www.msri.org/x.pdf"),
                         "https://web.archive.org/web/2011/http://www.msri.org/x.pdf")
        self.assertEqual(link("A handout - http://math.stanford.edu/~vakil/putnam03/03mc4.pdf"), "http://math.stanford.edu/~vakil/putnam03/03mc4.pdf")
        # a page for people where the note opened one for programs
        self.assertEqual(link("Putnam 2017, B4 - https://kskedlaya.org/putnam-archive/2017.tex; solution - https://kskedlaya.org/putnam-archive/2017s.tex"),
                         "https://kskedlaya.org/putnam-archive/2017.pdf")
        # a copy of a book put online without its publisher, or an answer written for programs: the next link
        self.assertEqual(link("A. Author, A Book (1992) - https://vdoc.pub/documents/a-book-6tff ; the publisher's page - https://www.ams.org/books/mmono/107/"),
                         "https://www.ams.org/books/mmono/107/")
        self.assertIsNone(link("A. Author, A Book - https://www.google.com/books/feeds/volumes?q=%22x%22&max-results=20"))
        # a publication: only a link of the first source (a semicolon then a capital starts another work)...
        first = "D. Andrica, Revista (RMT), No. 1-2 (1989), p. 67, Problem 6143 (issue not online; attribution printed in the book)"
        self.assertEqual(link(first + "; T. Andreescu, D. Andrica, 360 Problems, GIL 2003 - https://archive.org/x.txt"), "https://archive.org/x.txt")
        self.assertIsNone(link(first + "; T. Andreescu, D. Andrica, 360 Problems, GIL 2003 - https://archive.org/x.txt", publication=True))
        # ...and a semicolon then a small letter is still about the first
        self.assertEqual(link("R. P. Stanley, Problem E2701, Amer. Math. Monthly 85 (1978), p. 197: compute the volume, which is p_n; our "
                              "problem asks only for the limit - https://api.crossref.org/works/10.2307/2321067 ; Solutions - https://x.org/s",
                              publication=True), "https://doi.org/10.2307/2321067")

    def test_a_heading_takes_the_link(self):
        self.assertEqual(S.tex_url("https://x.org/a b~c^d{e}\\f$g'h(i)j\"k<l>m|n`o%20p#r&s_t?u=кл;v"),
                         r"https://x.org/a\%20b\%7Ec\%5Ed\%7Be\%7D\%5Cf\%24g\%27h\%28i\%29j\%22k\%3Cl\%3Em\%7Cn\%60o\%20p\#r\&s\_t?u=\%D0\%BA\%D0\%BB;v")
        b = {"origin": "A. Ivić & Ž. Mijajlović, On Kurepa's problems", "link": "https://arxiv.org/pdf/math/0312202?a=1&b_c=2"}
        self.assertEqual(origin_line(b), r"\href{https://arxiv.org/pdf/math/0312202?a=1\&b\_c=2}{A. Ivić \& Ž. Mijajlović, On Kurepa's problems}")
        self.assertEqual(origin_line(dict(b, note=PROPOSED_NOTE)), origin_line(b) + "; proposed, not reviewed yet")   # the note is not the link
        self.assertEqual(origin_line({"origin": "", "link": "https://x.org"}), "")
        bodies = {"0001": {"id": "0001", "title": "T", "origin": "IMC 2012, Day 2, Problem 2", "link": "https://www.imc-math.org.uk/q.pdf",
                           "note": PROPOSED_NOTE, "status": "", "methods": [], "statement": "S", "solution": None, "figures": {}}}
        self.assertIn(r"\bankproblem{1}{T}{\href{https://www.imc-math.org.uk/q.pdf}{IMC 2012, Day 2, Problem 2}; proposed, not reviewed yet}{0001}",
                      make_main(bodies, [1], "problems"))

    def test_the_site_data_carry_the_source(self):
        good = parse("0001-good-problem.tex")
        good.update(origin="putnam", origin_date="1989-12-02", origin_number="A3",
                    references=self.LEAD + "Putnam 1989, A3 (exam of 2 Dec 1989) - https://kskedlaya.org/putnam-archive/1989.pdf; Kalva - https://prase.cz/k.html")
        row = build_index([good], tags=TAGS)["problems"][0]
        self.assertEqual((row["source"], row["link"]), ("Putnam 1989, A3", "https://kskedlaya.org/putnam-archive/1989.pdf"))
        self.assertEqual((build_index([good])["problems"][0]["source"], build_index([good])["problems"][0]["link"]), ("", None))
        src = bank_sources([good], TAGS)[0]
        self.assertEqual((src["origin"], src["link"]), ("Putnam 1989, A3", "https://kskedlaya.org/putnam-archive/1989.pdf"))
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "figures"))
            body = build_bodies([dict(src, note=PROPOSED_NOTE)], d)[0]["0001"]
            self.assertEqual((body["origin"], body["link"], body["note"]), (src["origin"], src["link"], PROPOSED_NOTE))
            self.assertNotIn("note", build_bodies([src], d)[0]["0001"])
        main, _ = proof_sources(good, TAGS)                # the proofs of CI print the heading the site's PDFs print
        self.assertIn(r"{\href{https://kskedlaya.org/putnam-archive/1989.pdf}{Putnam 1989, A3}}", main)

    def test_every_problem_of_the_bank_has_a_heading_a_pdf_can_print(self):
        for p in P.load_problems(paths.PROBLEMS_DIR):
            src = S.source(p, TAGS)
            self.assertEqual(P.unprintable(src["label"], forbidden=set("\\{}~^")), [], p["file"])
            self.assertLessEqual(len(src["label"]), S.MAX_CITATION, p["file"])
            if src["url"] is not None:
                self.assertRegex(src["url"], r"^https?://\S+$", p["file"])
                self.assertRegex(S.tex_url(src["url"]), r"^[A-Za-z0-9\-._:/?\[\]@!*+,;=\\%#&]+$", p["file"])


class ProposedProblems(unittest.TestCase):
    """new-<title>.tex: accepted by the validator, numbered after the merge (bank/number.py)."""

    def test_new_file_is_valid_and_unnumbered(self):
        p = parse("new-a-proposed-problem.tex", CONTRIB)
        self.assertEqual(messages(p), [])
        self.assertTrue(p["new"])
        self.assertIsNone(p["id"])
        self.assertEqual(p["slug"], "a-proposed-problem")

    def test_blank_title_is_untitled_problem(self):
        p = parse("new-untitled-problem.tex", CONTRIB)
        self.assertEqual(messages(p), [])
        self.assertEqual(p["title"], "Untitled problem")
        self.assertFalse(p["has_solution"])

    def test_new_file_name_must_match_the_title(self):
        p = parse("new-wrong-name.tex", CONTRIB)
        self.assertTrue(any("expected file name: new-some-other-title.tex" in m for m in messages(p)), messages(p))

    def test_latex_rules(self):
        msgs = "\n".join(messages(parse("0010-bad-latex.tex", CONTRIB)))
        self.assertIn("citation key 'nowhere2020' is neither in references.bib", msgs)
        self.assertNotIn("\\begin\\{", msgs)                                  # messages show commands, not regexes
        self.assertIn("inline \\tikz is not supported", msgs)
        self.assertIn("must not contain \\begin{document} / \\end{document}", msgs)
        self.assertIn("BibTeX key(s) given twice in the bibentries block: twice", msgs)
        msgs = "\n".join(messages(parse("0011-empty-bib-block.tex", CONTRIB)))
        self.assertIn("the bibentries block contains no BibTeX entry", msgs)

    def test_rules_after_the_review(self):
        p = parse("new-late-cite.tex", CONTRIB)
        errs = {m: l for l, m in p["errors"]}
        msgs = "\n".join(errs)
        line = lambda needle: next(l for m, l in errs.items() if needle in m)
        self.assertEqual(line("citation key 'nokey'"), 14)                    # after the bibentries block: still the right line
        self.assertEqual(line("\\begin{document} / \\end{document}"), 14)   # "\end {document}" with a space
        self.assertEqual(line("without spaces"), 14)                          # "\begin {problem}"
        self.assertEqual(line("remove \\bibliography"), 15)
        self.assertIn("origin-number contains characters that cannot be printed", msgs)
        self.assertEqual(line("must not contain \\usepackage"), 10)           # BibTeX fields are printed in the reference list:
        self.assertEqual(line("inline \\tikz"), 10)                           # the same LaTeX rules apply to them
        self.assertEqual(p["n_problem_blocks"], 2)                            # TeX reads "\begin {problem}" as a second block
        self.assertIn("exactly one \\begin{problem}", msgs)

    def test_printable_titles(self):
        self.assertEqual(P.unprintable("Euler φ sums – Ωmega, naïve Łódź"), [])
        self.assertEqual(P.unprintable("√2 ≤ π^2"), ["^", "\u221a", "\u2264"])
        self.assertEqual(P.unprintable("Ħ ſ"), ["\u0126", "\u017f"])
        for t in TAGS.values():                                               # every tag name can be printed on a PDF cover
            for tag in t.values():
                self.assertEqual(P.unprintable(tag["name"], forbidden=set("\\{}~^")), [], tag["name"])

    def test_error_lines_point_into_the_file(self):
        p = parse("0010-bad-latex.tex", CONTRIB)
        lines = {m.split(" ")[0]: l for l, m in p["errors"]}
        self.assertEqual(lines["citation"], 4)
        self.assertEqual(lines["inline"], 4)

    def test_numbering_plan(self):
        probs = [parse("0001-good-problem.tex"), parse("0005-partial-without-solution.tex"),
                 parse("new-wrong-name.tex", CONTRIB), parse("new-a-proposed-problem.tex", CONTRIB)]
        plan = [(p["file"], pid, name) for p, pid, name in number.plan(probs)]
        self.assertEqual(plan, [("new-a-proposed-problem.tex", 6, "0006-a-proposed-problem.tex"),
                                ("new-wrong-name.tex", 7, "0007-some-other-title.tex")])     # the title decides the name
        number.assign_provisional_ids(probs)
        self.assertEqual([p["id"] for p in probs], [1, 5, 7, 6])
        self.assertTrue(probs[3]["provisional"])

    def test_numbers_are_never_reused(self):
        probs = [parse("0001-good-problem.tex"), parse("new-a-proposed-problem.tex", CONTRIB)]
        self.assertEqual(number.plan(probs, last_id=41)[0][1], 42)            # 42, not 2: 2..41 were given before
        with tempfile.TemporaryDirectory() as d:
            number.write_last_id(d, 17)
            self.assertEqual(number.read_last_id(d), 17)
            self.assertEqual(number.read_last_id(os.path.join(d, "missing")), 0)

    def test_number_cli_renames(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as out:
            for f in ("new-a-proposed-problem.tex", "new-untitled-problem.tex"):
                shutil.copy(os.path.join(CONTRIB, f), d)
            shutil.copy(os.path.join(FIX, "0003-duplicate-id.tex"), d)
            number.write_last_id(d, 3)
            msg = os.path.join(out, "msg.txt")                                  # nothing but problem files in problems/
            r = subprocess.run([sys.executable, "-m", "bank.number", "--problems-dir", d, "--apply", "--no-git", "--message", msg],
                               cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual(sorted(f for f in os.listdir(d) if f.endswith(".tex")),
                             ["0003-duplicate-id.tex", "0004-a-proposed-problem.tex", "0005-untitled-problem.tex"])
            with open(msg) as f:
                self.assertIn("new-untitled-problem.tex -> 0005-untitled-problem.tex", f.read())
            self.assertEqual(number.read_last_id(d), 5)                         # remembered: a deleted 0005 is not given again
            os.remove(os.path.join(d, "0005-untitled-problem.tex"))
            shutil.copy(os.path.join(CONTRIB, "new-untitled-problem.tex"), d)
            r = subprocess.run([sys.executable, "-m", "bank.number", "--problems-dir", d, "--apply", "--no-git"], cwd=ROOT, capture_output=True, text=True)
            self.assertIn("new-untitled-problem.tex -> 0006-untitled-problem.tex", r.stdout)
            r = subprocess.run([sys.executable, "-m", "bank.number", "--problems-dir", d, "--apply", "--no-git"], cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0)
            self.assertIn("no new-*.tex file to number", r.stdout)                  # idempotent: a second run does nothing

    def test_number_cli_refuses_an_invalid_tree(self):
        """A proposal merged while its checks were red, a stray file, a broken _last-id.txt: nothing is renamed."""
        cases = [("new-wrong-name.tex", None, "3", "expected file name: new-some-other-title.tex"),
                 ("new-a-proposed-problem.tex", "new-forgotten-extension", "3", "not a problem file"),
                 ("new-a-proposed-problem.tex", None, "3 # highest", "must hold one number"),
                 ("new-a-proposed-problem.tex", None, "2", "below the highest problem number 0003"),
                 ("new-a-proposed-problem.tex", None, "9999", "no four-digit number left")]
        for new, stray, last, needle in cases:
            with self.subTest(needle), tempfile.TemporaryDirectory() as d:
                shutil.copy(os.path.join(CONTRIB, new), d)
                shutil.copy(os.path.join(FIX, "0003-duplicate-id.tex"), d)
                if stray:
                    shutil.copy(os.path.join(CONTRIB, new), os.path.join(d, stray))
                with open(os.path.join(d, number.LAST_ID_FILE), "w") as f:
                    f.write(last + "\n")
                before = sorted(os.listdir(d))
                r = subprocess.run([sys.executable, "-m", "bank.number", "--problems-dir", d, "--apply", "--no-git"],
                                   cwd=ROOT, capture_output=True, text=True)
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertIn(needle, r.stdout)
                self.assertIn("nothing renamed", r.stdout)
                self.assertEqual(sorted(os.listdir(d)), before)

    def test_visibility_of_new_problems(self):
        good = parse("0001-good-problem.tex")
        new = parse("new-a-proposed-problem.tex", CONTRIB)
        new["review"] = "human"
        self.assertEqual(visible_problems([good, new]), [good])                    # no ID yet: never listed
        number.assign_provisional_ids([good, new], 7)
        self.assertEqual(new["id"], 8)                                             # the number it will get: past the highest ever given
        self.assertEqual(visible_problems([good, new]), [good])                    # provisional: preview only
        self.assertEqual(visible_problems([good, new], preview=True), [good, new])
        self.assertTrue(build_index([good, new], preview=True)["problems"][1]["provisional"])

    def test_figure_context_takes_multiline_definitions_whole(self):
        tex = "\\newcommand{\\norm}[1]{%\n  \\left\\lVert #1\\right\\rVert}\n\\tikzset{\n  dot/.style={circle,fill}\n}\n\\usepgfplotslibrary{fillbetween}\nText % \\def\\x{\n\\begin{tikzpicture}"
        ctx, libs = figure_context(tex, len(tex))
        self.assertEqual(ctx, "\\newcommand{\\norm}[1]{%\n  \\left\\lVert #1\\right\\rVert}\n\\tikzset{\n  dot/.style={circle,fill}\n}")
        self.assertEqual(libs, "\\usepgfplotslibrary{fillbetween}")
        one_line = "\\begin{tikzpicture}\\draw (0,0) -- (1,1);\\end{tikzpicture}\n\\tikzset{dot/.style={circle}}\n\\begin{tikzpicture}"
        self.assertEqual(figure_context(one_line, len(one_line))[0], "\\tikzset{dot/.style={circle}}")   # after a one-line figure

    def test_bibtex_titles_keep_inner_braces(self):
        from bank.bib import format_entry
        self.assertEqual(format_entry({"title": "On a theorem of {Euler}"}), "\\emph{On a theorem of {Euler}},")
        self.assertEqual(format_entry({"title": "{Protected Title}"}), "\\emph{Protected Title},")
        self.assertEqual(format_entry({"title": "{A} and {B}"}), "\\emph{{A} and {B}},")
        self.assertIn("\\nolinkurl{doi:10.1007/x_7}", format_entry({"doi": "10.1007/x_7"}))

    def test_own_bibentries_resolve_and_win_locally(self):
        p = parse("new-a-proposed-problem.tex", CONTRIB)
        number.assign_provisional_ids([p])
        with tempfile.TemporaryDirectory() as d:
            bodies, _ = build_bodies(bank_sources([p], TAGS), d)
        b = bodies["0001"]
        self.assertIn("Statement citing [1] and [2].", b["statement"])
        self.assertIn("Jane Doe, \\emph{Own Paper}", b["statement"])
        self.assertIn("\\emph{Local Override}", b["statement"])            # the file's own entry wins for this problem
        self.assertIn("Solution [1, p.~3].", b["solution"])
        self.assertNotIn("bibentries", b["statement"] + b["solution"])


HEADER = "% title:          Probe\n% area:           algebra\n"


def probe(body, header=HEADER, name="new-probe.tex"):
    """Parse + validate a problem file with this body (in a temporary folder); returns the parsed problem."""
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(header + body)
        p = P.parse_problem_file(path)
        P.validate(p, TAGS, BIB_KEYS)
        return p


class BlockStructure(unittest.TestCase):
    """The problem block, then the solution, then the bibentries: nothing nested, nothing outside, comments ignored."""

    def test_valid_layouts(self):
        for body in ("\\begin{problem}\nS.\n\\end{problem}\n",
                     "\\begin{problem}\nS.\n\\end{problem}\n% a comment between\n\n\\begin{solution}\nT.\n\\end{solution}\n",
                     "\\begin{problem}\nS \\cite{own}.\n\\end{problem}\n\\begin{bibentries}\n@misc{own, title={X}}\n\\end{bibentries}\n"):
            self.assertEqual(messages(probe(body)), [], body)

    def test_solution_inside_the_problem_block_is_rejected(self):
        p = probe("\\begin{problem}\nStatement.\n\\begin{solution}\nSECRET\n\\end{solution}\n\\end{problem}\n")
        self.assertTrue(p["solution_inside_problem"])
        self.assertTrue(any("not inside the problem block" in m for m in messages(p)), messages(p))

    def test_wrong_order_nesting_and_missing_ends(self):
        for body, line in (("\\begin{solution}\nT.\n\\end{solution}\n\\begin{problem}\nS.\n\\end{problem}\n", 3),
                           ("\\begin{problem}\nS.\n\\begin{bibentries}\n@misc{a, title={x}}\n\\end{bibentries}\n\\end{problem}\n", 5),
                           ("\\begin{problem}\nS.\n\\end{problem}\n\\begin{bibentries}\n@misc{a, title={x}}\n\\end{bibentries}\n"
                            "\\begin{solution}\nT.\n\\end{solution}\n", 9),
                           ("\\begin{problem}\nS.\n", 4)):
            p = probe(body)
            errs = [(l, m) for l, m in p["errors"] if "the blocks must be" in m or "not inside the problem block" in m]
            self.assertEqual(len(errs), 1, (body, p["errors"]))
            if "the blocks must be" in errs[0][1]:
                self.assertEqual(errs[0][0], line, body)

    def test_text_outside_the_blocks_is_rejected_with_its_line(self):
        p = probe("\\newcommand{\\myset}{\\mathbb{R}}\n\\begin{problem}\nLet \\( f\\colon\\myset\\to\\myset \\).\n\\end{problem}\n"
                  "Hint between the blocks.\n\\begin{solution}\nT.\n\\end{solution}\n")
        lines = sorted(l for l, m in p["errors"] if "outside the problem, solution and bibentries blocks" in m)
        self.assertEqual(lines, [3, 7])                                    # file lines (two header lines first)

    def test_commented_markers_are_ignored(self):
        p = probe("\\begin{problem}\nFirst line. % old version ended here: \\end{problem}\nSecond line.\n\\end{problem}\n"
                  "% \\begin{solution}\n% a draft idea\n% \\end{solution}\n")
        self.assertEqual(messages(p), [])
        self.assertFalse(p["has_solution"])                               # a commented-out draft does not make it solved
        statement, solution = split_body(p["body"])
        self.assertIn("Second line.", statement)                          # not cut at the commented \\end{problem}
        self.assertIsNone(solution)
        self.assertEqual(P.mask_comments("a \\% b % c\n\\\\% d\ne"), "a \\% b    \n\\\\   \ne")

    def test_commented_figure_is_not_a_figure(self):
        tex = "Real text.\n% \\begin{tikzpicture}\n% \\draw (0,0)--(1,1);\n% \\end{tikzpicture}\nMore.\n"
        self.assertEqual(find_figures(tex), [])
        tex2 = "% old: \\begin{tikzpicture}\nKEEP THIS LINE.\n\\begin{tikzpicture}\\draw (0,0);\\end{tikzpicture}"
        [(s, e)] = find_figures(tex2)
        self.assertTrue(tex2[s:].startswith("\\begin{tikzpicture}\\draw"))
        self.assertIn("KEEP THIS LINE.", tex2[:s])

    def test_statement_only_proof_compiles_what_the_site_compiles(self):
        p = parse("0001-good-problem.tex")
        main, body = proof_sources(p, TAGS, with_solution=False)
        self.assertNotIn("Solution.", body)
        # file line 7: errors point into the file; the closing line apart: a comment that ends the statement must not take it
        self.assertEqual(body.split("\n")[6:8], ["\\begin{problem}Statement.", "\\end{problem}"])
        main, body = proof_sources(p, TAGS, with_solution=True)
        self.assertEqual(body.split("\n")[5], "\\begin{problem}")                    # file line 6

    def test_a_statement_referring_to_a_label_in_the_solution(self):
        p = probe("\\begin{problem}\nFind $x$; see \\eqref{eq:answer} and Lemma~\\ref{lem:key}.\n\\end{problem}\n"
                  "\\begin{solution}\n\\begin{lemma}\\label{lem:key} L.\\end{lemma}\n\\begin{equation}\\label{eq:answer} x=1\\end{equation}\n\\end{solution}\n")
        errs = [(l, m) for l, m in p["errors"] if "which is labelled in the solution" in m]
        self.assertEqual([m.split("'")[1] for _, m in errs], ["eq:answer", "lem:key"])
        self.assertEqual(errs[0][0], 4)
        ok = probe("\\begin{problem}\n\\begin{equation}\\label{eq:a} x\\end{equation}\nSee \\eqref{eq:a}.\n\\end{problem}\n"
                   "\\begin{solution}\n\\begin{equation}\\label{eq:b} y\\end{equation} By \\eqref{eq:a} and \\eqref{eq:b}.\n\\end{solution}\n")
        self.assertEqual(messages(ok), [])


class UnsafeTeX(unittest.TestCase):
    """What a problem must not contain: it could change the other problems of a stitched PDF, or reach the CI runner."""

    REJECTED = [r"\gdef\bankx{A}", r"\global\everypar{X}", r"\xdef\x{y}", r"\def\x{y}", r"\let\epsilon\varepsilon",
                r"\makeatletter\def\@currenvir{document}", r"\csname enddocument\endcsname", r"\endinput", r"\endgroup x",
                r"\aftergroup\x", r"\catcode`\|=0", r"\scantokens{x}", r"^^5cgdef", r"\AtEndDocument{X}", r"\AddToHook{shipout}{X}",
                r"\everypar{X}", r"\output={}", r"\RenewDocumentEnvironment{solution}{}{}{}", r"\NewDocumentCommand{\x}{}{}",
                r"\ExplSyntaxOn", r"\end{\x}", r"\begin\x", r"\def\a{\end}", r"\bankproblem{9}{Fake}{}{0001}", r"\banknosolution",
                r"\renewcommand{\bankmethods}[1]{}", r"\begin{problemreferences}", r"\refitem{1}", r"\newtheorem{conj}{Conjecture}",
                r"\newcounter{c}", r"\newlength{\l}", r"\input{/etc/hostname}", r"\input{../../preamble}", r"\include{x}",
                r"\includegraphics{/tmp/x.pdf}", r"\openin1=/etc/passwd", r"\read1 to\x", r"\immediate\write18{ls}", r"\write\x{y}",
                r"\verbatiminput{x}", r"\lstinputlisting{x}", r"\today", r"\the\year", r"\the\time", r"\pdfuniformdeviate 100",
                r"\pdfsetrandomseed 1", r"\pdffiledump length 10 {/etc/passwd}", r"\citeauthor{solomon1967Hurwitz}",
                r"\fullcite{solomon1967Hurwitz}", r"\cites{a}{b}",
                # shared results live in problem-bank/appendix/ (bank/appendix.py); a statement never cites one
                r"\appendix", r"\begin{appendixitem}{X} y \end{appendixitem}", r"\appendixref{cauchy-group-theorem}",
                r"\eqref{appendix:field-norm:A.2.3}", r"\appendixref", r"\bankappendixitem{x}", r"\appendixitem x",
                r"\setcounter{bankappendixitem}{5}", r"\addtocounter{ bankappendixitem }{1}", r"\label{appendix:x}",
                # a reference to a label that is not set in the file prints ??
                r"See \ref{nowhere}.",
                # mathematics in \( \) and \[ \] only
                r"Let $x$ be real.", r"$$x = 1$$", r"A line\\$x$"]
    ACCEPTED = [r"\newcommand{\R}{\mathbb{R}}", r"\renewcommand{\phi}{\varphi}", r"\DeclareRobustCommand{\x}{y}",
                r"\( a \times b \leq \left( c \right) \deg f \det A \)", r"\begin{align*} x \end{align*}", r"\begin{enumerate}[label=(\alph*)]\item x\end{enumerate}",
                r"\setcounter{enumi}{2}", r"\definecolor{c}{rgb}{1,0,0}", r"\href{https://en.wikipedia.org/wiki/Legendre%27s_formula}{L}",
                r"\cite*{solomon1967Hurwitz}", r"\parencite[p.~3]{solomon1967Hurwitz}", r"\nocite{solomon1967Hurwitz}",
                r"\label{a} \ref{a} \hyperref[a]{x}", r"\EndIf \EndWhile", r"\footnote{x}", r"\@.",
                r"% \appendix and \appendixref{x} in a comment", r"It costs 5\$, the sign \( \$ \). % $x$ in a comment"]

    def test_rejected(self):
        for snippet in self.REJECTED:
            with self.subTest(snippet):
                p = probe("\\begin{problem}\n" + snippet + "\n\\end{problem}\n")
                self.assertTrue(any(l == 4 for l, m in p["errors"]), p["errors"])

    def test_accepted(self):
        for snippet in self.ACCEPTED:
            with self.subTest(snippet):
                self.assertEqual(messages(probe("\\begin{problem}\n" + snippet + "\n\\end{problem}\n")), [])

    def test_bibentries_fields_are_checked_too(self):
        p = probe("\\begin{problem}\nS \\cite{b1}.\n\\end{problem}\n\\begin{bibentries}\n@misc{b1, title = {A \\gdef trap}}\n\\end{bibentries}\n")
        self.assertTrue(any("\\gdef" in m for m in messages(p)), messages(p))

    def test_every_problem_of_the_bank_passes(self):
        probs = P.load_problems(paths.PROBLEMS_DIR)
        cat = A.catalogue(A.load_items())
        for p in probs:
            P.validate(p, TAGS, BIB_KEYS, cat)
        self.assertEqual([(p["file"], p["errors"]) for p in probs if p["errors"]], [])

    def test_every_shared_result_of_the_bank_passes(self):
        from bank.validate import appendix_errors
        self.assertEqual(appendix_errors(A.load_items(), BIB_KEYS), [])

    @unittest.skipUnless(shutil.which("pdflatex"), "needs pdflatex")
    def test_ci_pdflatex_cannot_read_outside_its_folder(self):
        from bank.stitch import _local_pdflatex
        with tempfile.TemporaryDirectory() as secret_dir, tempfile.TemporaryDirectory() as work:
            secret = os.path.join(secret_dir, "secret.tex")
            with open(secret, "w") as f:
                f.write("RUNNERSECRET\n")
            doc = "\\documentclass{article}\\begin{document}\\input{" + secret + "}\\end{document}\n"
            with self.assertRaises(RuntimeError):
                _local_pdflatex(doc, work, "fig")


class CitationsAndLabels(unittest.TestCase):
    def test_starred_and_spaced_cite_are_resolved(self):
        bib = parse_bib(paths.BIB_FILE)
        st, _, n = resolve_citations("A \\cite*{solomon1967Hurwitz}, B \\cite [p.~3] {sato1972algebraic}.", None, bib)
        self.assertIn("A [1], B [2, p.~3].", st)
        self.assertEqual(n, 2)

    def test_label_forms_are_namespaced(self):
        out = namespace_labels("\\label {a} \\label[lemma]{b} \\ref {a} \\crefrange{a}{b} \\namecref{b} \\hyperref [a]{t} \\Cpageref{a,b}", "p0001")
        self.assertEqual(out, "\\label{p0001:a} \\label[lemma]{p0001:b} \\ref{p0001:a} \\crefrange{p0001:a}{p0001:b} "
                              "\\namecref{p0001:b} \\hyperref[p0001:a]{t} \\Cpageref{p0001:a,p0001:b}")


    def test_unclosed_brackets_stay_fast(self):
        """Bracketed arguments are bounded: many unclosed \\cite[ / \\ref[ / \\hyperref[ must not take quadratic time."""
        import time
        from bank.bib import CITE_RE
        from bank.stitch import label_refs
        for run in (lambda: list(CITE_RE.finditer("\\cite[" * 16000)), lambda: label_refs("\\ref[" * 20000),
                    lambda: label_refs("\\hyperref[" * 20000)):
            t0 = time.time()
            run()
            self.assertLess(time.time() - t0, 1.0)


class FigureContext(unittest.TestCase):
    def test_definitions_anywhere_in_a_line_but_not_in_comments_or_earlier_figures(self):
        tex = ("Throughout, \\renewcommand{\\phi}{\\varphi}we write $\\phi$.\n\\let\\epsilon\\varepsilon\nText % \\def\\x{1}\n"
               "\\begin{tikzpicture}\\tikzset{inner/.style={red}}\\end{tikzpicture} and \\definecolor{c}{rgb}{1,0,0}.\n")
        ctx, libs = figure_context(tex, len(tex))
        self.assertEqual(ctx.split("\n"), ["\\renewcommand{\\phi}{\\varphi}", "\\let\\epsilon\\varepsilon", "\\definecolor{c}{rgb}{1,0,0}"])
        self.assertEqual(libs, "")


class HeaderAndDates(unittest.TestCase):
    def test_dates(self):
        for d in ("1989", "1989-12", "1989-12-02", "2024-02-29", "0050-01-01", "0001"):
            self.assertTrue(P._valid_date(d), d)
        for d in ("20240102", "2024-W01-1", "2024-W01", "\u0661\u0669\u0668\u0669", "\uff11\uff19\uff18\uff19", "0000", "1989-13",
                  "1989-02-30", "2023-02-29", "89", "1989-1", " 1989"):
            self.assertFalse(P._valid_date(d), d)

    def test_bom_capitals_titles_and_encoding(self):
        p = probe("\\begin{problem}\nS.\n\\end{problem}\n", header="\ufeff" + HEADER)
        self.assertEqual(messages(p), [])                                   # a BOM does not hide the header
        self.assertEqual(p["title"], "Probe")
        p = probe("\\begin{problem}\nS.\n\\end{problem}\n", header=HEADER + "% Review:         human\n")
        self.assertEqual([(l, m.split(":")[0]) for l, m in p["errors"]], [(3, "write the header field in lowercase")])
        self.assertEqual(p["review"], "none")
        p = probe("\\begin{problem}\nS.\n\\end{problem}\n", header="% title: \u6570\u5b66 !\n% area: algebra\n")
        self.assertIn("the title needs at least one ASCII letter or digit (it gives the file name)", messages(p))
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "new-probe.tex")
            with open(path, "wb") as f:
                f.write(HEADER.encode() + b"\\begin{problem}\nCaf\xe9.\n\\end{problem}\n")
            p = P.parse_problem_file(path)
            self.assertEqual(p["errors"], [(4, "the file is not UTF-8 (byte 0xe9): save it as UTF-8")])

    def test_duplicate_list_entries(self):
        p = probe("\\begin{problem}\nS.\n\\end{problem}\n", header="% title: Probe\n% area: algebra, algebra\n% methods: induction, induction\n")
        self.assertEqual(sorted(m for m in messages(p)), ["'area' lists algebra twice", "'methods' lists induction twice"])


class Tags(unittest.TestCase):
    def load(self, edit):
        import yaml
        from bank.tags import TagError
        with open(paths.TAGS_FILE, encoding="utf-8") as f:
            raw = yaml.safe_load(f)
        edit(raw)
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "tags.yml")
            with open(path, "w", encoding="utf-8") as f:
                yaml.safe_dump(raw, f, allow_unicode=True)
            try:
                load_tags(path)
                return ""
            except TagError as err:
                return str(err)

    def test_slugs_groups_and_clashes(self):
        self.assertEqual(self.load(lambda raw: None), "")
        self.assertIn("bad slug '\u0430lgebra'", self.load(lambda raw: raw["area"].append({"slug": "\u0430lgebra", "name": "Algebra"})))
        self.assertIn("bad slug '-x--'", self.load(lambda raw: raw["area"].append({"slug": "-x--", "name": "X"})))
        self.assertIn("bad slug 'x\u00b2'", self.load(lambda raw: raw["area"].append({"slug": "x\u00b2", "name": "X"})))
        self.assertIn("(area/difficulty): ['easy']", self.load(lambda raw: raw["area"].append({"slug": "easy", "name": "Easy"})))
        self.assertIn("group name must be a non-empty string", self.load(lambda raw: raw["methods"][0].update(group="")))


class TopicColours(unittest.TestCase):
    """bank/colours.py: every first-level topic has a colour, and two topics next to each other keep the limits of the
    dataviz palette validator, in both themes."""

    @staticmethod
    def tags(*tops):
        return {"area": {slug: {"parent": None} for slug in tops}}

    def test_the_topics_of_tags_yml(self):
        from bank import colours as C
        got, tops = C.topic_colours(TAGS), [s for s, t in TAGS["area"].items() if not t["parent"]]
        self.assertEqual(list(got), tops, "every first-level topic has a colour (none is grey)")
        for a, b in zip(tops, tops[1:]):
            self.assertGreaterEqual(C.fit(got[a], got[b]), 1, f"{a} and {b} are next to each other and look too much alike")
        for slug, pair in got.items():
            for colour, bg in zip(pair, C.BACKGROUNDS):
                self.assertGreaterEqual(C.contrast(colour, bg), C.CONTRAST_FLOOR, f"{slug} ({colour}) does not stand out from {bg}")
        for slug, pair in C.COLOURS.items():
            self.assertGreaterEqual(C.fit(C.SPARE, pair), 1, f"the spare colour is too close to {slug}'s")
        for colour, bg in zip(C.SPARE, C.BACKGROUNDS):
            self.assertGreaterEqual(C.contrast(colour, bg), C.CONTRAST_FLOOR)

    def test_the_backgrounds_are_the_pages(self):
        from bank import colours as C
        with open(os.path.join(ROOT, "site", "static", "css", "site.css"), encoding="utf-8") as f:
            self.assertEqual(tuple(re.findall(r"^  --bg: (#[0-9a-f]{6});", f.read(), re.M)), C.BACKGROUNDS)

    def test_a_new_topic_gets_a_colour_by_itself(self):
        from bank import colours as C
        known = list(C.COLOURS)
        self.assertEqual(C.topic_colours(self.tags(*known, "game-theory"))["game-theory"], C.SPARE)
        self.assertEqual(C.topic_colours(self.tags("game-theory", *known))["game-theory"], C.SPARE)
        got = C.topic_colours(self.tags(*known[:5], "game-theory", *known[5:], "set-theory"))
        self.assertEqual(got["game-theory"], C.SPARE)
        self.assertGreaterEqual(C.fit(got["set-theory"], got[known[-1]]), 1, "a second new topic: apart from the one next to it")
        self.assertEqual({s: got[s] for s in known}, C.COLOURS, "the others keep theirs")
        # a topic gone from tags.yml leaves its colour free
        self.assertIn(C.topic_colours(self.tags(*known[1:], "a", "b"))["b"], (C.SPARE, C.COLOURS[known[0]]))


class WebFonts(unittest.TestCase):
    def test_the_ranges_of_the_fonts_are_those_of_fonts_css(self):
        """tools/subset_fonts.py cuts the fonts, fonts.css tells the browser what is in each file: the same ranges, the
        files it names there."""
        import ast
        from build import font_ranges
        with open(os.path.join(ROOT, "tools", "subset_fonts.py"), encoding="utf-8") as f:
            tree = ast.parse(f.read())
        consts = {n.targets[0].id: ast.literal_eval(n.value) for n in tree.body
                  if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and n.targets[0].id in ("RANGES", "VERSION")}
        points = lambda r: {c for part in r.split(",") for lo, _, hi in [part.strip()[2:].partition("-")]
                            for c in range(int(lo, 16), int(hi or lo, 16) + 1)}
        self.assertEqual(font_ranges(), (points(consts["RANGES"][""]), points(consts["RANGES"]["-ext"])))
        fonts = os.path.join(ROOT, "site", "static", "fonts")
        with open(os.path.join(ROOT, "site", "static", "css", "fonts.css"), encoding="utf-8") as f:
            named = re.findall(r'url\("\.\./fonts/([^"]+)"\)', f.read())
        self.assertTrue(named and all(n.endswith(f"-v{consts['VERSION']}.woff2") and os.path.isfile(os.path.join(fonts, n)) for n in named))
        self.assertEqual(sorted(n for n in os.listdir(fonts) if n.endswith(".woff2")), sorted(named), "no font file left over")


class Previews(unittest.TestCase):
    """bank/stitch.py::make_previews: every statement typeset in advance, one PDF per measure, a statement per page."""
    BODIES = {"0001": {"id": "0001", "statement": r"Show \begin{equation}\label{p0001:e} x = 1 \end{equation} as (\ref{p0001:e}) says.\footnote{A note.}"},
              "0002": {"id": "0002", "statement": " ".join(["A long statement, longer than a sheet at the least measure."] * 140)},
              "0003": {"id": "0003", "statement": r"Again \begin{equation} y = 2 \end{equation} and a note.\footnote{Its own.}"}}

    def test_the_measures(self):
        from bank.stitch import PREVIEW_MEASURES as M, PREVIEW_LEAST_PT, SHEET_PT
        self.assertEqual((len(M), M[0], M[-1]), (12, PREVIEW_LEAST_PT, SHEET_PT))
        self.assertTrue(all(1 < b / a <= 1.1 for a, b in zip(M, M[1:])), "10 % apart at most: the page draws them within 5 % of its size")

    def test_each_page_is_the_statement_alone(self):
        from bank.stitch import make_preview, make_previews
        doc = make_previews(self.BODIES, [1, 3], 200)
        lines = doc.split("\n")
        self.assertEqual(lines[:5], [r"\documentclass[11pt]{article}", r"\def\BankStitched{}", r"\input{preamble}", r"\newwrite\bankpages",
                                     r"\immediate\openout\bankpages=\jobname.pages"])
        kept = [l for l in lines[5:] if l != r"\bankresetcounters" and not l.startswith(r"\write\bankpages")]
        one, three = (make_preview(self.BODIES, i, 200).split("\n") for i in (1, 3))
        head = one[:one.index(r"\begin{problem}") - 1]
        self.assertEqual(kept, one[:-2] + three[len(head):])            # the head once, then each statement as alone
        self.assertEqual(doc.count(r"\write\bankpages{0001 \the\value{page}}"), 1)

    def test_compiled_one_page_each_counters_afresh(self):
        from pypdf import PdfReader
        import io
        from bank.stitch import _compile_previews, make_previews
        with tempfile.TemporaryDirectory() as figs:
            pdf, pages = _compile_previews(make_previews(self.BODIES, [1, 2, 3], 150), figs)
        self.assertEqual(pages, [("0001", 1), ("0002", 2), ("0003", 3)], "a statement per page, the long one too")
        texts = [p.extract_text() for p in PdfReader(io.BytesIO(pdf)).pages]
        self.assertEqual(len(texts), 3)
        self.assertIn("(1)", texts[0])
        self.assertNotIn("??", texts[0], "the reference resolved (run again while LaTeX asks)")
        self.assertIn("(1)", texts[2], "the equations of each statement number from 1")
        self.assertNotIn("(2)", texts[2])


class ProblemsFolder(unittest.TestCase):
    def test_stray_files(self):
        with tempfile.TemporaryDirectory() as d:
            for f in ("new-foo", "0081-x.TEX", "new-foo.tex.txt", ".latexmkrc", "_other.tex", "0001-good-problem.tex", "new-x.tex",
                      "_preview.tex", "_template.tex", "_last-id.txt", "0001-good-problem.pdf", "0001-good-problem.synctex.gz", ".DS_Store"):
                open(os.path.join(d, f), "w").close()
            os.mkdir(os.path.join(d, "sub"))
            # problems/ holds problems and the numbering counter; a wrapper or a template lives in problem-bank/
            self.assertEqual(sorted(os.path.basename(path) for path, _, _ in P.stray_files(d)),
                             [".latexmkrc", "0081-x.TEX", "_other.tex", "_preview.tex", "_template.tex", "new-foo", "new-foo.tex.txt", "sub"])
        self.assertEqual(P.stray_files(paths.PROBLEMS_DIR), [])

    def test_last_id_checks(self):
        probs = [parse("0003-duplicate-id.tex"), parse("new-a-proposed-problem.tex", CONTRIB)]
        with tempfile.TemporaryDirectory() as d:
            self.assertIn("is missing", number.check_last_id(d, probs)[0][2])
            for text, needle in (("80 # highest\n", "must hold one number"), ("2\n", "below the highest problem number 0003"),
                                 ("9999\n", "no four-digit number left"), ("", "must hold one number")):
                with open(os.path.join(d, number.LAST_ID_FILE), "w") as f:
                    f.write(text)
                self.assertIn(needle, " ".join(m for _, _, m in number.check_last_id(d, probs)), text)
            number.write_last_id(d, 3)
            self.assertEqual(number.check_last_id(d, probs), [])
            with open(os.path.join(d, number.LAST_ID_FILE), "w") as f:
                f.write("80 # highest\n")
            with self.assertRaises(ValueError):
                number.read_last_id(d)                                      # never silently 0: numbers would be given again


@unittest.skipUnless(shutil.which("git"), "needs git")
class NumberingInGit(unittest.TestCase):
    """bank.number --apply as the Action runs it: git mv, _last-id.txt staged, the git history as the floor."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = self.tmp.name
        self.dir = os.path.join(self.repo, "problems")
        os.mkdir(self.dir)
        env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@x", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@x")
        self.git = lambda *a: subprocess.run(["git", *a], cwd=self.repo, env=env, capture_output=True, text=True, check=True).stdout
        self.git("init", "-q")
        for i in (1, 2, 3):
            with open(os.path.join(FIX, "0003-duplicate-id.tex")) as f:
                text = f.read().replace("Duplicate id", f"Duplicate id {i}")
            with open(os.path.join(self.dir, f"{i:04d}-duplicate-id-{i}.tex"), "w") as f:
                f.write(text)
        number.write_last_id(self.dir, 3)
        self.git("add", "-A")
        self.git("commit", "-qm", "three problems")

    def tearDown(self):
        self.tmp.cleanup()

    def number(self):
        return subprocess.run([sys.executable, "-m", "bank.number", "--problems-dir", self.dir, "--apply"], cwd=ROOT, capture_output=True, text=True)

    def test_rename_is_staged(self):
        shutil.copy(os.path.join(CONTRIB, "new-a-proposed-problem.tex"), self.dir)
        self.git("add", "-A")
        self.git("commit", "-qm", "proposal")
        r = self.number()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("new-a-proposed-problem.tex -> 0004-a-proposed-problem.tex", r.stdout)
        staged = self.git("diff", "--cached", "--name-status")
        self.assertIn("0004-a-proposed-problem.tex", staged)
        self.assertIn("problems/_last-id.txt", staged)
        self.assertEqual(number.read_last_id(self.dir), 4)

    def test_history_is_the_floor_when_last_id_was_lowered(self):
        """0003 deleted and _last-id.txt lowered to 2 in the same pull request: 3 is still not given again."""
        os.remove(os.path.join(self.dir, "0003-duplicate-id-3.tex"))
        number.write_last_id(self.dir, 2)
        shutil.copy(os.path.join(CONTRIB, "new-a-proposed-problem.tex"), self.dir)
        self.git("add", "-A")
        self.git("commit", "-qm", "delete 0003, lower the counter, propose")
        r = self.number()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("-> 0004-a-proposed-problem.tex", r.stdout)
        self.assertEqual(number.read_last_id(self.dir), 4)

    def test_a_raised_counter_is_refused(self):
        number.write_last_id(self.dir, 50)
        shutil.copy(os.path.join(CONTRIB, "new-a-proposed-problem.tex"), self.dir)
        self.git("add", "-A")
        self.git("commit", "-qm", "raise the counter")
        r = self.number()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("the highest number ever given (git history) is 3", r.stdout)
        self.assertTrue(os.path.exists(os.path.join(self.dir, "new-a-proposed-problem.tex")))
        self.assertEqual(self.git("diff", "--cached", "--name-only"), "")


def item_probe(files):
    """Parse the result files {name.tex: text} in a temporary folder and validate them against each other."""
    from bank.validate import appendix_errors
    with tempfile.TemporaryDirectory() as d:
        for name, text in files.items():
            with open(os.path.join(d, name), "w", encoding="utf-8") as f:
                f.write(text)
        items = A.load_items(d)
        cat = A.catalogue(items)
        for it in items:
            A.validate_item(it, BIB_KEYS, cat)
        return {it["file"]: it for it in items}, A.cycle_errors(items), A.stray_files(d)


RESULT = "%% A shared result\n\\begin{appendixitem}{%s}\n%s\n\\end{appendixitem}\n"


class SharedResults(unittest.TestCase):
    """problem-bank/appendix/: results written once, cited from solutions with \\appendixref (bank/appendix.py)."""

    def test_citations_in_text_order_without_comments(self):
        tex = ("See \\appendixref{b-result} % \\appendixref{hidden}\n and \\eqref{appendix:a-result:eq} then "
               "\\appendixref {a-result}, \\appendixref{b-result}, \\ref{appendix:c-result} \\appendixref{Bad Name} \\appendixref x")
        # only \appendixref cites (a \ref to a result's label needs its \appendixref next to it: check_text)
        self.assertEqual(A.cited_names(tex), ["b-result", "a-result"])
        self.assertEqual([t for _, t in A.malformed_refs(tex)], ["\\appendixref{Bad Name}", "\\appendixref"])
        self.assertEqual(A.ref_name("appendix:x-y:eq:1"), "x-y")
        self.assertIsNone(A.ref_name("appendix:X"))
        self.assertIsNone(A.ref_name("p0001:appendix:x"))

    def test_a_good_result_file(self):
        items, cycles, stray = item_probe({
            "alpha.tex": RESULT % ("Alpha Result", "\\begin{theorem}\\label{thm} A, by \\appendixref{beta} and \\cite{mckay1959cauchy}."
                                   "\\end{theorem}\n\\begin{equation}\\label{appendix:alpha:eq} x\\end{equation}"),
            "beta.tex": RESULT % ("Beta", "B. \\begin{tikzpicture}\\draw (0,0) -- (1,1);\\end{tikzpicture}"),
            "alpha.pdf": "%PDF"})
        self.assertEqual({f: messages(it) for f, it in items.items()}, {"alpha.tex": [], "beta.tex": []})
        self.assertEqual((cycles, stray), ([], []))
        a = items["alpha.tex"]
        self.assertEqual((a["name"], a["title"], a["cites"]), ("alpha", "Alpha Result", ["beta"]))
        self.assertTrue(a["text"].startswith("\\begin{theorem}") and a["text"].endswith("\\end{equation}"))

    def test_result_file_errors(self):
        items, cycles, stray = item_probe({
            "Bad_Name.tex": RESULT % ("T", "x"),
            "no-title.tex": "\\begin{appendixitem}\nx\n\\end{appendixitem}\n",
            "outside.tex": RESULT % ("T", "x") + "stray text\n",
            "self.tex": RESULT % ("T", "\\appendixref{self} \\appendixref{nowhere} \\cite{nokey} \\def\\x{y}"),
            "labels.tex": RESULT % ("T", "\\label{appendix:other:k} \\tikz \\draw (0,0);"),
            "blocks.tex": "\\begin{problem}\nx\n\\end{problem}\n",
            "two.tex": RESULT % ("T", "x") + RESULT % ("U", "y"),
            "title.tex": RESULT % ("√2 and a very long title with far too many words", "x"),
            "notes.txt": "x", "_template.tex": "x"})
        m = {f: " | ".join(messages(it)) for f, it in items.items()}
        self.assertIn("file name must be the result's name", m["Bad_Name.tex"])
        self.assertIn("the title must be plain text in braces right after the block marker", m["no-title.tex"])
        self.assertIn("text outside the appendixitem", m["outside.tex"])
        for what in ("does not cite itself", "unknown result 'nowhere'", "'nokey'", "\\def"):
            self.assertIn(what, m["self.tex"])
        self.assertIn("label 'appendix:other:k'", m["labels.tex"])
        self.assertIn("inline \\tikz", m["labels.tex"])
        self.assertIn("must not contain a problem block", m["blocks.tex"])
        self.assertIn("one block", m["two.tex"])
        self.assertIn("cannot be printed", m["title.tex"])
        self.assertIn("title has 11 words", m["title.tex"])
        self.assertEqual(sorted(os.path.basename(p) for p, _, _ in stray), ["_template.tex", "notes.txt"])   # the template is in problem-bank/templates/

    def test_cycles_are_reported(self):
        _, cycles, _ = item_probe({"a.tex": RESULT % ("A", "x\n\\appendixref{d} \\appendixref{b}"), "b.tex": RESULT % ("B", "\\appendixref{c}"),
                                   "c.tex": RESULT % ("C", "\\appendixref{a}"), "d.tex": RESULT % ("D", "y")})
        self.assertEqual([m for _, _, m in cycles], ["results cite each other in a circle: a -> b -> c -> a"])
        self.assertEqual([(os.path.basename(p), l) for p, l, _ in cycles], [("a.tex", 4)])     # the \appendixref{b} line

    def test_problems_cite_results_only_from_the_solution(self):
        body = "\\begin{problem}\nS\n\\end{problem}\n\\begin{solution}\nBy \\appendixref{known} and \\eqref{appendix:known:eq}.\n\\end{solution}\n"
        self.assertEqual(messages(probe(body)), [])                               # names not checked
        cat = {"known": {"appendix:known", "appendix:known:eq"}}

        def check(text):
            with tempfile.TemporaryDirectory() as d:
                path = os.path.join(d, "new-probe.tex")
                with open(path, "w", encoding="utf-8") as f:
                    f.write(HEADER + text)
                p = P.parse_problem_file(path)
                P.validate(p, TAGS, BIB_KEYS, cat)
                return p

        self.assertEqual(messages(check(body)), [])
        p = check(body.replace("\\appendixref{known}", "\\appendixref{unknown}"))
        self.assertEqual(messages(p), ["unknown result 'unknown': there is no problem-bank/appendix/unknown.tex",
                                       "'appendix:known:eq': cite the result with \\appendixref{known} in the same text too "
                                       "(the local preview and the CI proof print only the results cited with \\appendixref)"])
        self.assertEqual([l for l, _ in p["errors"]], [7, 7])
        p = check(body.replace("\\appendixref{known}", "\\appendixref{unknown}, \\appendixref{unknown}, \\appendixref{known}"))
        self.assertEqual(messages(p), ["unknown result 'unknown': there is no problem-bank/appendix/unknown.tex"])   # once
        p = check(body.replace("appendix:known:eq", "appendix:known:nope"))
        self.assertEqual(messages(p), ["'appendix:known:nope': problem-bank/appendix/known.tex sets no label with this full "
                                       "name (write \\label{appendix:known:nope} there)"])
        p = check(body.replace("appendix:known:eq", "appendix:gone:eq"))
        self.assertEqual(messages(p), ["'appendix:gone:eq': there is no such result in problem-bank/appendix/"])
        p = check(body.replace("\\eqref{appendix:known:eq}", "\\begin{tikzpicture}\\node {\\appendixref{known}};\\end{tikzpicture}"))
        self.assertEqual(messages(p), ["a drawing is made on its own, without the appendix: cite the result next to it, not inside it"])
        p = check(body.replace("\\eqref{appendix:known:eq}", "\\eqref{eq:mine} \\ref{#1}"))
        self.assertEqual(messages(p), ["'eq:mine' is not labelled in this file (a label of a shared result is referred to as "
                                       "appendix:<name>:<key>)"])
        p = check(body.replace("\\eqref{appendix:known:eq}", "\\begin{equation}\\label{appendix:known:eq} x\\end{equation}"))
        self.assertTrue(any(m.startswith("label 'appendix:known:eq'") for m in messages(p)), messages(p))
        p = check(body.replace("\\appendixref{known}", "\\ref{appendix:Bad_Name}"))
        self.assertIn("'appendix:Bad_Name': there is no such result in problem-bank/appendix/", messages(p))
        p = probe("\\begin{problem}\nS\n\\end{problem}\n\\begin{bibentries}\n@misc{k, note = {\\appendixref{x}}}\n\\end{bibentries}\n")
        self.assertTrue(any("only a solution may cite" in m for m in messages(p)), messages(p))

    def test_closure_and_order(self):
        cites = {"a": ["b"], "b": ["c", "a"], "c": [], "d": ["a"]}
        self.assertEqual(A.closure(["d", "zz"], cites), ["d", "a", "b", "c"])
        appendix = {n: {"cites": c} for n, c in cites.items()}
        sel = [{"solution": "x", "cites": ["c", "zz"]}, {"solution": None, "cites": ["d"]}, {"solution": "y", "cites": ["b", "c"]}]
        self.assertEqual(A.appendix_order(sel, appendix), ["c", "b", "a"])        # printed solutions first, then what they cite

    def test_make_main_appends_the_cited_results_to_the_solutions_pdf(self):
        body = lambda i, cites: {"id": f"{i:04d}", "title": f"T{i}", "origin": "", "status": "", "methods": [], "statement": f"S{i}",
                                 "solution": f"Sol{i}", "cites": cites, "figures": {}}
        bodies = {"0001": body(1, ["b-res"]), "0002": body(2, [])}
        appendix = {"a-res": {"name": "a-res", "title": "A & co", "text": "TEXT A", "cites": [], "figures": {}},
                    "b-res": {"name": "b-res", "title": "B", "text": "TEXT B \\appendixref{a-res}", "cites": ["a-res"], "figures": {}}}
        so = make_main(bodies, [1, 2], "solutions", appendix=appendix)
        tail = so[so.index("\\bankappendix\n"):]
        self.assertEqual(tail, "\\bankappendix\n\\bankappendixitem{b-res}\n\\begin{appendixitem}{B}\nTEXT B \\appendixref{a-res}\n"
                               "\\end{appendixitem}\n\\bankappendixitem{a-res}\n\\begin{appendixitem}{A \\& co}\nTEXT A\n"
                               "\\end{appendixitem}\n\\end{document}\n")
        self.assertEqual(make_main(bodies, [1, 2], "problems", appendix=appendix), make_main(bodies, [1, 2], "problems"))
        self.assertEqual(make_main(bodies, [2], "solutions", appendix=appendix), make_main(bodies, [2], "solutions"))

    def test_website_text_of_a_result(self):
        from bank.stitch import build_appendix
        items, _, _ = item_probe({"alpha.tex": RESULT % ("Alpha", "\\begin{equation}\\label{eq} x\\end{equation} (\\ref{eq}), "
                                                         "\\eqref{appendix:alpha:eq2}, \\appendixref{beta}, \\cite{mckay1959cauchy}.\n% a note"),
                                  "beta.tex": RESULT % ("Beta", "y")})
        with tempfile.TemporaryDirectory() as out:
            data, stats = build_appendix(list(items.values()), ["alpha"], out)
        a = data["alpha"]
        self.assertEqual(list(data), ["alpha"])
        self.assertIn("\\label{a-alpha:eq}", a["text"])                           # its own labels: a-<name>:
        self.assertIn("(\\ref{a-alpha:eq})", a["text"])
        self.assertIn("\\eqref{appendix:alpha:eq2}", a["text"])                  # already global: unchanged
        self.assertIn("\\appendixref{beta}", a["text"])
        self.assertIn("[1]", a["text"])
        self.assertIn("\\begin{problemreferences}", a["text"])
        self.assertNotIn("a note", a["text"])
        self.assertEqual((a["cites"], stats["citations"]), (["beta"], 1))
        self.assertEqual(namespace_labels("\\ref{appendix:x} \\ref{y}", "p0001"), "\\ref{appendix:x} \\ref{p0001:y}")

    def test_proof_cache_key_follows_the_cited_results(self):
        from bank.validate import _appendix_digest
        items = lambda a, b, c: [{"name": "a", "cites": ["b"], "body": a}, {"name": "b", "cites": [], "body": b},
                                 {"name": "c", "cites": [], "body": c}]
        key = _appendix_digest(["a"], items("A", "B", "C"))
        self.assertEqual(key, _appendix_digest(["a"], items("A", "B", "C changed")))    # c is not cited
        self.assertNotEqual(key, _appendix_digest(["a"], items("A", "B changed", "C")))  # b is cited by a
        self.assertNotEqual(key, _appendix_digest(["a"], items("A changed", "B", "C")))
        self.assertEqual(_appendix_digest([], items("A", "B", "C")), "")
        self.assertEqual(_appendix_digest(["gone"], items("A", "B", "C")), "")

    def test_proof_prints_the_cited_results_with_the_solution_only(self):
        p = probe("\\begin{problem}\nS\n\\end{problem}\n\\begin{solution}\nBy \\appendixref{x}.\n\\end{solution}\n")
        self.assertIn("\\bankappendixall", proof_sources(p, TAGS, with_solution=True)[0])
        self.assertNotIn("\\bankappendixall", proof_sources(p, TAGS, with_solution=False)[0])

    def test_every_citation_of_the_bank_resolves(self):
        items = A.load_items()
        names = {it["name"] for it in items if it["name"]}
        from bank.validate import problem_cites
        cited = {n for p in P.load_problems(paths.PROBLEMS_DIR) for n in problem_cites(p)}
        self.assertLessEqual(cited, names)
        self.assertLessEqual({n for it in items for n in it["cites"]}, names)


def write(site, rel, data):
    """Write one file of a fake site (a dict is written as JSON)."""
    with open(os.path.join(site, rel), "w", encoding="utf-8") as f:
        f.write(data if isinstance(data, str) else json.dumps(data))


def carry(site, page, script_id, data):
    """Write a page of a fake site that carries `data` inline, as build.py::render_pages writes it."""
    write(site, page, '<script type="application/json" id="%s">%s</script>' % (script_id, json.dumps(data).replace("<", "\\u003c")))


CATALOGUE = build_tag_catalogue(TAGS)


class PublicBuildCheck(unittest.TestCase):
    def test_check_catches_unpublished_content(self):
        good, other = parse("0001-good-problem.tex"), parse("0002-wrong-title.tex")      # review: human / none
        with tempfile.TemporaryDirectory() as site:
            bank = os.path.join(site, "static", "bank")
            os.makedirs(os.path.join(bank, "figures"))
            os.makedirs(os.path.join(site, "static", "busytex"))
            write(site, "static/bank/bodies.json", {"build": "b1", "problems": {"0001": {"figures": {"fig0001-1.pdf": {}}},
                                                                             "0002": {"figures": {}, "note": "proposed, not reviewed yet"}}})
            write(site, "static/bank/figures/fig0001-1.pdf", "%PDF")
            for f in ("static/bank/preamble.tex", "static/bank/references.bib", "index.html", "events.html", "riddles.html"):
                write(site, f, "{}")
            carry(site, "propose.html", "propose-data", {"tags": CATALOGUE})
            page = lambda index=build_index([good, other]), **more: carry(site, "problems.html", "bank-data",
                                                                         {"tags": CATALOGUE, "index": index, "build": "b1", "engine": "e1", **more})
            page()
            write(site, "static/busytex/busytex.wasm.gz", "12345")
            write(site, "static/busytex/manifest.json", {"version": "e1", "files": {"busytex.wasm.gz": {"bytes": 5}}})
            self.assertEqual(check_site(site, [good, other]), [])
            # the statement previews
            previews = lambda ids: {"ids": ids, "measures": [{"pt": 150, "url": "static/bank/previews/statements-150pt-a.pdf"}]}
            page(previews=previews([1, 2]))
            os.makedirs(os.path.join(bank, "previews"))
            write(site, "static/bank/previews/statements-150pt-a.pdf", "%PDF")
            self.assertEqual(check_site(site, [good, other]), [])
            page(previews=previews([1, 2, 3]))
            self.assertIn("the previews hold the statements of [1, 2, 3], the published problems are [1, 2]", "\n".join(check_site(site, [good, other])))
            page(previews=previews([1, 2]))
            write(site, "static/bank/previews/statements-150pt-old.pdf", "%PDF")
            self.assertIn("holds files the page does not name: ['statements-150pt-old.pdf']", "\n".join(check_site(site, [good, other])))
            shutil.rmtree(os.path.join(site, "static", "bank", "previews"))
            self.assertIn("misses ['statements-150pt-a.pdf']", "\n".join(check_site(site, [good, other])))
            page()
            write(site, "static/bank/bodies.json", {"build": "b1", "problems": {"0001": {"figures": {"fig0001-1.pdf": {}}},
                                                                             "0002": {"figures": {}, "note": "proposed, not reviewed yet",
                                                                                      "solution": "A proof."}}})
            self.assertIn("the solutions of proposed problems must not be published: ['0002']", "\n".join(check_site(site, [good, other])))
            write(site, "static/bank/bodies.json", {"build": "b1", "problems": {"0001": {"figures": {"fig0001-1.pdf": {}}, "solution": "Done.\n  % a note"},
                                                                             "0002": {"figures": {}, "note": "proposed, not reviewed yet"}}})
            self.assertEqual(check_site(site, [good, other]), ["static/bank/bodies.json: comment lines (working notes) must not be published: ['0001']"])
            index = build_index([good, other])
            index["problems"][1]["proposed"] = False                                    # an unreviewed problem shown as reviewed
            page(index)
            write(site, "static/bank/bodies.json", {"build": "b1", "problems": {"0001": {"figures": {"fig0001-1.pdf": {}}},
                                                                             "0002": {"figures": {}, "origin": "Putnam 1989"}}})
            errors = "\n".join(check_site(site, [good, other]))
            self.assertIn("(not marked: [2]; marked but reviewed: [])", errors)
            self.assertIn("must end with 'proposed, not reviewed yet' (the note) exactly for the proposed problems: wrong in ['0002']", errors)
            write(site, "static/bank/bodies.json", {"build": "b1", "problems": {"0001": {"figures": {"fig0001-1.pdf": {}}},
                                                                             "0002": {"figures": {}, "note": "proposed, not reviewed yet"}}})
            write(site, "static/bank/figures/fig0003-1.pdf", "%PDF")                            # a figure of no published problem
            page(build_index([good, other], preview=True))
            errors = "\n".join(check_site(site, [good, other]))
            self.assertIn("figures of no published problem or shared result: ['fig0003-1.pdf']", errors)
            self.assertIn("'preview' is not false", errors)
            write(site, "static/bank/bodies.json", {"build": "b2", "problems": {"0001": {"figures": {"fig0001-1.pdf": {}}},
                                                                             "0002": {"figures": {}, "note": "proposed, not reviewed yet"}}})
            self.assertIn("come from different builds", "\n".join(check_site(site, [good, other])))

    def test_check_wants_exactly_the_results_the_published_solutions_cite(self):
        good = parse("0001-good-problem.tex")                                        # review: human
        good["body"] = good["body"].replace("\\end{solution}", "By \\appendixref{alpha}.\n\\end{solution}")
        items = [{"name": "alpha", "cites": ["beta"]}, {"name": "beta", "cites": []}, {"name": "gamma", "cites": []}]
        with tempfile.TemporaryDirectory() as site:
            bank = os.path.join(site, "static", "bank")
            os.makedirs(os.path.join(bank, "figures"))
            os.makedirs(os.path.join(site, "static", "busytex"))

            def bodies(appendix):
                write(site, "static/bank/bodies.json", {"build": "b1", "problems": {"0001": {"figures": {}}}, "appendix": appendix})
            for f in ("static/bank/preamble.tex", "static/bank/references.bib", "index.html", "events.html", "riddles.html"):
                write(site, f, "{}")
            carry(site, "problems.html", "bank-data", {"tags": CATALOGUE, "index": build_index([good]), "build": "b1", "engine": "e1"})
            carry(site, "propose.html", "propose-data", {"tags": CATALOGUE})
            write(site, "static/busytex/manifest.json", {"version": "e1", "files": {}})
            bodies({"alpha": {"figures": {"figa-alpha-1.pdf": {}}}, "beta": {"figures": {}}})
            write(site, "static/bank/figures/figa-alpha-1.pdf", "%PDF")
            self.assertEqual(check_site(site, [good], items), [])
            bodies({"alpha": {"figures": {}}, "beta": {"figures": {}}, "gamma": {"figures": {}}})    # gamma: cited by nobody
            errors = "\n".join(check_site(site, [good], items))
            self.assertIn("holds the shared results ['alpha', 'beta', 'gamma'], the published problems cite ['alpha', 'beta']", errors)
            self.assertIn("figures of no published problem or shared result: ['figa-alpha-1.pdf']", errors)



class LeaveOut(unittest.TestCase):
    """bank/leave_out.py: on main, CI deletes broken problem files from its checkout instead of stopping the deploy."""

    def test_spread_follows_the_citations(self):
        from bank.leave_out import spread
        lp, lr, why = spread({"p1"}, {"a"}, {"p1": [], "p2": ["b"], "p3": ["c"], "p4": []},
                             {"a": [], "b": ["a"], "c": [], "d": ["b"]})
        self.assertEqual(lp, {"p1", "p2"})                  # p2 cites b, which cites the broken a
        self.assertEqual(lr, {"a", "b", "d"})               # d cites b: left out too
        self.assertIn("cites the shared result b", why["p2"])
        self.assertIn("cites the shared result a", why["b"])

    def _folder(self, d, files, last_id=None):
        for src, name in files:
            shutil.copy(src, os.path.join(d, name))
        if last_id is not None:
            number.write_last_id(d, last_id)

    def test_only_the_broken_files_are_left_out(self):
        from bank import leave_out
        with tempfile.TemporaryDirectory() as d:
            self._folder(d, [(os.path.join(FIX, "0001-good-problem.tex"), "0001-good-problem.tex"),
                             (os.path.join(FIX, "0002-wrong-title.tex"), "0002-wrong-title.tex"),
                             (os.path.join(FIX, "0004-no-area.tex"), "0004-no-area.tex")], last_id=7)
            open(os.path.join(d, "notes.txt"), "w").close()           # not a problem file: it goes too
            left, fatal = leave_out.plan(problems_dir=d, compile=False)
            self.assertIsNone(fatal)
            self.assertEqual(sorted(os.path.basename(p) for p in left), ["0002-wrong-title.tex", "0004-no-area.tex", "notes.txt"])
            self.assertTrue(all(left[p] for p in left), "every file left out says why")

    def test_too_many_broken_problems_stop_the_deploy(self):
        from bank import leave_out
        with tempfile.TemporaryDirectory() as d:
            self._folder(d, [(os.path.join(FIX, "0004-no-area.tex"), f"{i:04d}-no-area.tex")
                             for i in range(10, 11 + leave_out.MAX_LEFT_OUT)], last_id=99)
            left, fatal = leave_out.plan(problems_dir=d, compile=False)
            self.assertIn("fail at once", fatal)                     # a shared file is the likely cause: nothing deploys
            self.assertEqual(len(left), leave_out.MAX_LEFT_OUT + 1)  # but the report still names them

    def test_a_wrong_last_id_stops_the_deploy(self):
        from bank import leave_out
        with tempfile.TemporaryDirectory() as d:
            self._folder(d, [(os.path.join(FIX, "0001-good-problem.tex"), "0001-good-problem.tex")])   # no _last-id.txt
            left, fatal = leave_out.plan(problems_dir=d, compile=False)
            self.assertIn("_last-id.txt", fatal)

    def test_delete_runs_only_in_github_actions(self):
        from unittest import mock
        from bank import leave_out
        env = {k: v for k, v in os.environ.items() if k != "GITHUB_ACTIONS"}
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(leave_out, "plan") as plan:
            self.assertEqual(leave_out.main(["--delete"]), 2)
            plan.assert_not_called()

    def test_workflow_command_escaping(self):
        from bank.leave_out import _data, _prop
        self.assertEqual(_data("100% sure\nnext"), "100%25 sure%0Anext")
        self.assertEqual(_prop("a:b,c"), "a%3Ab%2Cc")

    @unittest.skipUnless(shutil.which("pdflatex"), "needs pdflatex")
    def test_a_problem_that_does_not_compile_is_left_out(self):
        from bank import leave_out
        with open(os.path.join(FIX, "0001-good-problem.tex"), encoding="utf-8") as f:
            good = f.read()
        bad = good.replace("% title:          Good problem", "% title:          Bad macro").replace(
            "\\begin{problem}\n", "\\begin{problem}\nThis uses \\nosuchmacroanywhere.\n", 1)
        self.assertNotEqual(bad, good)
        with tempfile.TemporaryDirectory() as d:
            self._folder(d, [(os.path.join(FIX, "0001-good-problem.tex"), "0001-good-problem.tex")], last_id=2)
            with open(os.path.join(d, "0002-bad-macro.tex"), "w", encoding="utf-8") as f:
                f.write(bad)
            left, fatal = leave_out.plan(jobs=2, problems_dir=d)
            self.assertIsNone(fatal)
            self.assertEqual([os.path.basename(p) for p in left], ["0002-bad-macro.tex"])
            self.assertIn("pdflatex fails", left[os.path.join(d, "0002-bad-macro.tex")][0][1])


if __name__ == "__main__":
    unittest.main()
