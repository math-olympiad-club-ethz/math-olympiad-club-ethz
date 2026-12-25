"""The club's own competitions.  Each is a folder problem-bank/competitions/<date>-<name>/
(2026-12-09-combinatorics-cup/):

    <name>.tex              the competition's own file, with no preamble:
                                % title:   Combinatorics Cup          the paper's title; the file is named after it
                                % line:    what the Events page says of the competition, in a sentence
                                \\begin{instructions} ... \\end{instructions}    the lines under the paper's title
    0001-<title>.tex ...    its problems, numbered in the paper's order, each written and validated exactly like a
                            problem of the bank (bank/problems.py)

They are NOT problems of the bank: none is on the Problems page, and none of their header fields is shown.
problem-bank/paper.tex is the page of a paper, put around a competition as preview.tex is put around a problem
(.vscode/bank-preview.sh does so too); problem-bank/templates/competition.tex is what one copies to add one.

For each competition the build writes site/static/competitions/<folder>.json, from which the Events page compiles a
paper in the browser when it is asked for (site/static/js/events.js, bank-compile.js::compileDocument):

    {"title", "day", "paper": the document of the paper, statements only,
     "solutions": the document with the solutions, or null while none is shown,
     "files": {name: {"url", "sha256"}}: what the documents read (the seal, drawings)}

A document starts where the engine's precompiled preamble ends (document()).  A solution is shown by the bank's rule
(bank/data.py): once its problem says review: human (a preview build shows all); until then its text is not in the
.json.  The build also compiles every document with pdflatex, the one with all the solutions too: all must compile.

    python3 -m bank.competitions       checks and compiles them; each paper, and each paper with all its solutions,
                                       goes to .cache/competitions/
"""
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

from . import appendix as A
from . import paths
from . import problems as P
from . import stitch
from .bib import parse_bib
from .data import is_proposed, mask_solutions
from .stitch import COMPILE_TIMEOUT, PDFLATEX, tex_env, tex_escape
from .tags import load_tags

CACHE = os.path.join(paths.CACHE_DIR, "competitions")
CACHE_VERSION = "5"                      # raise it when the way a paper is compiled changes: it is part of every key
PAGE_MARK = "% ---- the page ----"       # in the wrapper: the page stands between this line and \begin{document}
FOLDER = re.compile(r"(\d{4}-\d{2}-\d{2})-([a-z0-9]+(?:-[a-z0-9]+)*)")
HEADER_KEYS = ("title", "line")
BLOCK_RE = re.compile(r"\\(begin|end)\{(instructions|problem|solution)\}")
GRAPHICS_RE = re.compile(r"\\includegraphics\s*(?:\[[^\]]*\])?\s*\{([^{}]+)\}")
SWITCH = "\\withsolutions"
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
SITE_URL = "static/competitions/"        # where the pages find what the build writes (relative to a page)


def parse(path):
    """A competition's own file: {"header": its % fields, "header_lines", "body": the rest, "body_line": the line it
    starts on, "errors": [(line, message)]}."""
    c = {"path": path, "header": {}, "header_lines": {}, "errors": []}
    lines = P.read_tex(path, c["errors"]).split("\n")
    start = 0
    for i, line in enumerate(lines):
        s = line.strip()
        if not s.startswith("%"):
            break
        start = i + 1
        m = P.HEADER_LINE_RE.match(s)
        if not m:
            continue
        key, value = m.group(1), m.group(2).strip()
        if key not in HEADER_KEYS:
            c["errors"].append((i + 1, f"unknown header field '{key}' (a competition's are: {', '.join(HEADER_KEYS)}; a problem's fields "
                                       "are in the problem's own file)"))
        elif key in c["header"]:
            c["errors"].append((i + 1, f"header field '{key}' given twice"))
        else:
            c["header"][key], c["header_lines"][key] = value, i + 1
    c["body"], c["body_line"] = "\n".join(lines[start:]), start + 1
    return c


def validate(c, name):
    """What is wrong with a parsed competition's own file, as [(line, message)].  Also sets its "title", its "line" and
    its "instructions" (the inside of the block)."""
    e = list(c["errors"])
    line_of = lambda key: c["header_lines"].get(key, 1)
    c["title"], c["line"] = (c["header"].get(k, "") for k in HEADER_KEYS)
    if not c["title"]:
        e.append((line_of("title"), "the header needs a title, e.g. '% title: Combinatorics Cup'"))
    elif P.unprintable(c["title"]):
        e.append((line_of("title"), "the title has characters a PDF heading cannot print: " + " ".join(P.unprintable(c["title"]))))
    elif P.kebab(c["title"]) != name:
        e.append((line_of("title"), f"file name does not match the title; expected {P.kebab(c['title'])}.tex in a folder <date>-{P.kebab(c['title'])}"))
    if not c["line"]:
        e.append((line_of("line"), "the header needs a line, what the Events page says of the competition"))
    for key in HEADER_KEYS:
        if "\u2014" in c[key] or "<" in c[key]:
            e.append((line_of(key), f"the {key} has an em dash or a tag (the site's text has neither)"))
    body, masked = c["body"], P.mask_comments(c["body"])
    at = lambda pos: c["body_line"] + body[:pos].count("\n")
    e += P.tex_errors(body, masked, at, "a competition's file", ["instructions"], [], "", None)
    marks = list(BLOCK_RE.finditer(masked))
    c["instructions"] = ""
    for m in marks:
        if m.group(2) != "instructions":
            e.append((at(m.start()), f"\\{m.group(1)}{{{m.group(2)}}}: a problem of the paper is a file of its own in this folder, "
                                     "0001-<title>.tex, written like a problem of the bank"))
            return e
    if [m.group(1) for m in marks] != ["begin", "end"]:
        e.append((at(marks[0].start() if marks else 0), "a competition's file holds one \\begin{instructions} ... \\end{instructions}: the lines "
                                                         "under the paper's title"))
        return e
    if masked[:marks[0].start()].strip() or masked[marks[1].end():].strip():
        rest = masked[marks[1].end():]
        pos = 0 if masked[:marks[0].start()].strip() else marks[1].end() + len(rest) - len(rest.lstrip())
        e.append((at(pos), "text outside the instructions: a competition's file holds its header and its instructions, nothing else"))
    c["instructions"] = body[marks[0].end():marks[1].start()].strip("\n")
    if not P.mask_comments(c["instructions"]).strip():
        e.append((at(marks[0].start()), "the instructions are empty: say what to give and how it is marked"))
    return e


def load(folder=None, paper=None):
    """The competitions, the latest first: each its parsed file (parse, validate) with "slug": its folder's name, "name",
    "date", "day": "9 December 2026", "folder", "wrapper" (paper: the page put around it, problem-bank/paper.tex), and
    "problems": its problems as bank/problems.py parses them, in the paper's order.  Raises ValueError, a line per thing
    to correct (file:line: message)."""
    folder, paper = folder or paths.COMPETITIONS_DIR, paper or paths.PAPER_FILE
    out, wrong = [], []
    entries = sorted(os.listdir(folder)) if os.path.isdir(folder) else []
    slugs = [s for s in entries if os.path.isdir(os.path.join(folder, s))]
    for n in entries:
        if n not in slugs and n != ".DS_Store":
            wrong.append(f"{os.path.relpath(os.path.join(folder, n), paths.REPO)} does not belong here: competitions/ holds one folder "
                         "per competition and nothing else")
    if slugs:
        tags = load_tags(paths.TAGS_FILE)
        bib_keys = set(parse_bib(paths.BIB_FILE))
        results = A.catalogue(A.load_items())
    for slug in slugs:
        d = os.path.join(folder, slug)
        where = os.path.relpath(d, paths.REPO)
        m = FOLDER.fullmatch(slug)
        try:
            date = datetime.date.fromisoformat(m.group(1))
        except (AttributeError, ValueError):
            wrong.append(f"{where}: a competition's folder is named after its day and its name, like 2026-12-09-combinatorics-cup")
            continue
        name = m.group(2)
        path = os.path.join(d, name + ".tex")
        if not os.path.isfile(path):
            wrong.append(f"{where}: the competition's own file, {name}.tex, is missing (its title, its line, its instructions)")
            continue
        c = parse(path)
        wrong += [f"{where}/{name}.tex:{line}: {message}" for line, message in sorted(validate(c, name))]
        problems = []
        for n in sorted(os.listdir(d)):
            if n == name + ".tex" or n.startswith(".") or n.endswith(P.LOCAL_LEFTOVERS):
                continue
            if not P.FILENAME_RE.match(n):
                wrong.append(f"{where}/{n} does not belong here: a competition is its own file, {name}.tex, and its problems, "
                             "0001-<title>.tex, 0002-<title>.tex, ...")
                continue
            p = P.parse_problem_file(os.path.join(d, n))
            P.validate(p, tags, bib_keys, results)
            wrong += [f"{where}/{n}:{line}: {message}" for line, message in sorted(p["errors"])]
            problems.append(p)
        numbers = [p["id"] for p in problems]
        if not problems:
            wrong.append(f"{where}: the competition has no problem: one file each, 0001-<title>.tex, 0002-<title>.tex, ..., written like "
                         "a problem of the bank")
        elif numbers != list(range(1, len(numbers) + 1)):
            wrong.append(f"{where}: its problems are numbered {', '.join(format(i, '04d') for i in numbers)}: a problem's number is its place "
                         f"in the paper, 0001 to {len(numbers):04d}")
        c.update(slug=slug, name=name, date=date, day=f"{date.day} {MONTHS[date.month - 1]} {date.year}", folder=d,
                 wrapper=paper, problems=problems)
        out.append(c)
    if out:
        try:
            page_of(paper)
        except ValueError as err:
            wrong.append(str(err))
    if wrong:
        raise ValueError("\n".join(wrong))
    return sorted(out, key=lambda c: c["date"], reverse=True)


def page_of(wrapper):
    """The page of the papers: what stands in the wrapper between its PAGE_MARK line and \\begin{document}.  The
    website's engine reads it after its own, precompiled, copy of the preamble."""
    where = os.path.relpath(wrapper, paths.REPO)
    try:
        with open(wrapper, encoding="utf-8") as f:
            text = f.read()
    except OSError:
        raise ValueError(f"{where}, the page of the papers, is missing") from None
    head, mark, rest = text.partition(PAGE_MARK + "\n")
    page, begin, _ = rest.partition("\\begin{document}")
    if not mark or not begin or "\\input{preamble}" not in P.mask_comments(head):
        raise ValueError(f"{where}: \\input{{preamble}}, then the line '{PAGE_MARK}', then the page, then \\begin{{document}}")
    if SWITCH not in P.mask_comments(page):
        raise ValueError(f"{where} never asks whether {SWITCH} is defined: the document with the solutions would be the paper again")
    return page.strip("\n")


def shown_solutions(comp, preview=False):
    """The problems whose solution the site shows (rule: top of this file); in a preview build, all that have one."""
    return [p for p in comp["problems"] if p["has_solution"] and (preview or not is_proposed(p))]


def document(comp, page, bodies, with_solutions, results=None):
    """The document the engine compiles, from the end of the preamble on: the paper's title and day, the page, the
    instructions, the problems (`bodies`: bank/stitch.py::build_bodies), each followed by its solution when
    with_solutions, then the shared results those cite (`results`), as a PDF of the bank ends."""
    out = ["\\def\\papertitle{%s}\\def\\paperdate{%s}" % (tex_escape(comp["title"]), comp["day"]) + ("\\def" + SWITCH + "{}" if with_solutions else ""),
           page, "\\begin{document}", "", "\\begin{instructions}", stitch.drop_comment_lines(comp["instructions"]), "\\end{instructions}"]
    sel = [bodies[f"{p['id']:04d}"] for p in comp["problems"]]
    for b in sel:
        out += ["", "\\begin{problem}", b["statement"], "\\end{problem}"]
        if with_solutions:
            if b["solution"] is not None:
                out += ["\\begin{solution}", b["solution"], "\\end{solution}"]
            if b["solution"] is None or b.get("status") == "partial":
                out.append("\\banknosolution")
    order = A.appendix_order(sel, results) if with_solutions and results else []
    if order:
        out += ["", "\\bankappendix"]
        for name in order:
            out += ["\\bankappendixitem{%s}" % name, "\\begin{appendixitem}{%s}" % tex_escape(results[name]["title"]), results[name]["text"],
                    "\\end{appendixitem}"]
    out += ["", "\\end{document}"]
    return "\n".join(out) + "\n"


def documents(comp, data_dir, shown):
    """The two documents of a paper, their solutions those of the problems `shown`: {"paper", "solutions" (None when
    `shown` is empty), "files": {name: its path}}.  The drawings they read are written to <data_dir>/<slug>/figures/,
    and nothing of a solution that is not shown."""
    page = page_of(comp["wrapper"])
    out_dir = os.path.join(data_dir, comp["slug"])
    source = stitch.bank_sources(comp["problems"], load_tags(paths.TAGS_FILE))
    mask_solutions(source, {f"{p['id']:04d}" for p in comp["problems"] if p not in shown})
    bodies, _ = stitch.build_bodies(source, out_dir)
    items = A.load_items()
    wanted = A.closure([n for b in bodies.values() for n in b["cites"]], {it["name"]: it["cites"] for it in items if it["name"]})
    results, _ = stitch.build_appendix(items, wanted, out_dir)
    files = {}
    for entry in list(bodies.values()) + list(results.values()):
        for name, info in entry["figures"].items():
            files[name] = os.path.join(out_dir, info["url"])
    for name in dict.fromkeys(GRAPHICS_RE.findall(P.mask_comments(page))):      # the seal of the masthead
        files[name] = os.path.join(paths.LOGO_DIR, name)
        if not os.path.isfile(files[name]):
            raise ValueError(f"{os.path.relpath(comp['wrapper'], paths.REPO)}: \\includegraphics{{{name}}}, but "
                             f"{os.path.relpath(paths.LOGO_DIR, paths.REPO)} has no such file")
    return {"paper": document(comp, page, bodies, False),
            "solutions": document(comp, page, bodies, True, results) if shown else None, "files": files}


def _sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def proof(tex, files, cache_dir):
    """Compile a document as the website's engine will, with the local pdflatex: (the PDF's path in the cache, "") or
    (None, what pdflatex said).  The engine's start (\\BankStitched, the class, the preamble) is put in front.  Run as
    a problem's proof is (bank/stitch.py::tex_env: no shell escape, nothing read or written outside its folder)."""
    h =hashlib.sha256("\0".join([CACHE_VERSION, tex] + [f"{n}:{_sha256(p)}" for n, p in sorted(files.items())]).encode("utf-8"))
    with open(paths.PREAMBLE_FILE, "rb") as f:
        h.update(f.read())
    try:
        h.update(subprocess.run(["pdflatex", "--version"], capture_output=True, text=True).stdout.encode())
    except OSError:
        pass
    pdf = os.path.join(cache_dir, h.hexdigest() + ".pdf")
    if os.path.isfile(pdf):
        return pdf, ""
    with tempfile.TemporaryDirectory() as d:
        for name, path in files.items():
            shutil.copyfile(path, os.path.join(d, name))
        with open(os.path.join(d, "main.tex"), "w", encoding="utf-8") as f:
            f.write("\\def\\BankStitched{}\n" + stitch.DOCUMENTCLASS + "\n\\input{preamble}\n" + tex)
        for _ in range(3):                      # again while LaTeX asks for another run (references, page numbers)
            try:
                r = subprocess.run(PDFLATEX + ["-file-line-error", "main.tex"], cwd=d, env=tex_env(), capture_output=True,
                                   text=True, errors="replace", timeout=COMPILE_TIMEOUT)
            except subprocess.TimeoutExpired:
                return None, f"pdflatex timed out after {COMPILE_TIMEOUT} s"
            if r.returncode != 0 or not os.path.exists(os.path.join(d, "main.pdf")):
                err = [l for l in r.stdout.split("\n") if re.match(r"^(\./|!|l\.\d+ |.*:\d+: )", l) or "Emergency stop" in l]
                return None, "\n".join(err[-12:]) or r.stdout[-1500:]
            if "Rerun to get" not in r.stdout and "undefined references" not in r.stdout:
                break
        os.makedirs(cache_dir, exist_ok=True)
        shutil.copyfile(os.path.join(d, "main.pdf"), pdf + ".part")
        os.replace(pdf + ".part", pdf)
    return pdf, ""


def build(out_dir=None, cache_dir=None, folder=None, preview=False, paper=None):
    """Write what the Events page needs into out_dir (site/static/competitions/), emptied first: <slug>.json (the top
    of this file) and the files its documents read, every document compiled first.  Returns the competitions, each
    with "data": the name of its .json, "solutions": whether the site shows some, "shown": the problems whose solution
    it shows, "pdfs": the proofs ("paper", "shown", "all").  ValueError: what load() found, or what does not compile."""
    comps = load(folder, paper)
    out_dir = out_dir or paths.COMPETITIONS_DATA_DIR
    cache_dir = cache_dir or CACHE
    if os.path.isdir(out_dir):
        shutil.rmtree(out_dir)
    os.makedirs(out_dir)
    wrong = []
    for c in comps:
        where = os.path.relpath(c["folder"], paths.REPO)
        c["shown"] = shown_solutions(c, preview)
        try:
            docs = documents(c, out_dir, c["shown"])
            with tempfile.TemporaryDirectory() as scratch:      # every solution, shown or not: it must compile, and stays here
                with_one = [p for p in c["problems"] if p["has_solution"]]
                everything = documents(c, scratch, with_one) if with_one else None
                c["pdfs"] = {}
                for kind, said, tex, files in (("paper", "the paper", docs["paper"], docs["files"]),
                                               ("shown", "with the solutions that are shown", docs["solutions"], docs["files"]),
                                               ("all", "with all its solutions", everything and everything["solutions"], everything and everything["files"])):
                    if tex is None:
                        continue
                    pdf, err = proof(tex, files, cache_dir)
                    if pdf is None:
                        wrong.append(f"{where} does not compile ({said}):\n{err}")
                        break
                    c["pdfs"][kind] = pdf
        except (ValueError, RuntimeError) as err:
            wrong.append(f"{where}: {err}")
            continue
        served = {}
        for name, path in docs["files"].items():
            if os.path.commonpath([os.path.abspath(path), os.path.abspath(out_dir)]) != os.path.abspath(out_dir):
                shutil.copyfile(path, os.path.join(out_dir, name))       # the seal: one copy for all the papers
                path = os.path.join(out_dir, name)
            served[name] = {"url": SITE_URL + os.path.relpath(path, out_dir).replace(os.sep, "/"), "sha256": _sha256(path)}
        c["data"], c["solutions"] = c["slug"] + ".json", docs["solutions"] is not None
        with open(os.path.join(out_dir, c["data"]), "w", encoding="utf-8") as f:
            json.dump({"title": c["title"], "day": c["day"], "paper": docs["paper"], "solutions": docs["solutions"], "files": served},
                      f, ensure_ascii=False, separators=(",", ":"))
    if wrong:
        raise ValueError("\n".join(wrong))
    return comps


def main():
    try:
        comps = build(out_dir=os.path.join(CACHE, "site"))      # not the site's folder: this only checks and compiles
    except ValueError as err:
        print(err)
        return 1
    for c in comps:
        with_one = [p for p in c["problems"] if p["has_solution"]]
        print(f"{c['day']}, {c['title']}: {len(c['problems'])} problems; the site shows {len(c['shown'])} of its {len(with_one)} solutions "
              "(a solution is shown once its problem says review: human)")
        for kind, said, suffix in (("paper", "the paper", ".pdf"), ("all", "with all its solutions", "-solutions.pdf")):
            if kind in c["pdfs"]:
                mine = os.path.join(CACHE, c["slug"] + suffix)
                shutil.copyfile(c["pdfs"][kind], mine)
                print(f"  {said}: {os.path.relpath(mine, paths.REPO)}")
    print(f"{len(comps)} competition{'' if len(comps) == 1 else 's'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
