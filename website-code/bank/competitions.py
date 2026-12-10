"""The club's own competitions, the ones it sets itself: a folder each in problem-bank/competitions/, named after its
day and its name (2026-12-09-combinatorics-cup/), with

    <name>.tex    the paper (combinatorics-cup.tex): a LaTeX document of its own (its margins, its masthead, its numbered
                  problems) on the bank's shared preamble, problem-bank/preamble.tex, so that the club's papers and its
                  problem sets are set in the same letters (Antoine, 2026-12-10).  It prints each solution after its
                  problem when \\withsolutions is defined, and only then.  It writes its date itself, never \\today: the
                  build's clock is fixed.
    event.yml     title: and line:, what the Events page says of it; and solutions: yes once its solutions may be shown.

Any other file of the folder (a figure of the paper) goes with the paper.  The seal of a masthead, logo.pdf, is the one
of association-documents/logo/.

The build compiles each paper twice, as it was given and with its solutions, and writes the paper to
site/static/competitions/<folder>.pdf, which the Events page links (templates/events.html).  The paper with its solutions,
<folder>-solutions.pdf, is written and linked only when event.yml says solutions: yes; until then it is compiled all the
same, to know that it compiles, and stays off the site.  A compile is kept in .cache/competitions/ under a hash of all
that goes in, so a paper that has not changed is not compiled again.

    python3 -m bank.competitions       checks them, compiles them, and says where the PDFs are
"""
import datetime
import filecmp
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile

import yaml

from . import paths
from .stitch import COMPILE_TIMEOUT, PDFLATEX, tex_env

CACHE = os.path.join(paths.CACHE_DIR, "competitions")
CACHE_VERSION = "2"                      # raise it when the way a paper is compiled changes: it is part of every key
FOLDER = re.compile(r"(\d{4}-\d{2}-\d{2})-([a-z0-9]+(?:-[a-z0-9]+)*)")
SWITCH = "\\withsolutions"
ABOUT = "event.yml"
LEFTOVERS = {".aux", ".log", ".out", ".toc", ".fls", ".fdb_latexmk", ".gz"}      # of a compile by hand in the folder
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")


def _about(path, where):
    """(title, line, whether the solutions are shown) of an event.yml, and what is wrong with it."""
    try:
        with open(path, encoding="utf-8") as f:
            data = yaml.safe_load(f)
    except OSError:
        return None, [f"{where}: {ABOUT} is missing (title: and line:, what the Events page says; solutions: yes to show the solutions)"]
    except (yaml.YAMLError, UnicodeDecodeError) as err:
        return None, [f"{where}/{ABOUT}: {str(err).splitlines()[0]}"]
    if not isinstance(data, dict) or not {"title", "line"} <= set(data) <= {"title", "line", "solutions"}:
        return None, [f"{where}/{ABOUT}: title: and line:, then solutions: yes or no if you wish, and nothing else"]
    wrong = []
    if not isinstance(data.get("solutions", False), bool):
        wrong.append(f"{where}/{ABOUT}: solutions is yes or no")
    for key in ("title", "line"):
        text = data[key]
        if not isinstance(text, str) or not text.strip() or "\n" in text.strip():
            wrong.append(f"{where}/{ABOUT}: {key} is one line of text")
        elif "—" in text or "<" in text:
            wrong.append(f"{where}/{ABOUT}: {key} has an em dash or a tag (the site's text has neither)")
    return (None if wrong else (data["title"].strip(), data["line"].strip(), data.get("solutions", False))), wrong


def load(folder=None):
    """The competitions, the latest first: {"slug": the folder's name, "name", "date", "day": "9 December 2026", "title",
    "line", "show_solutions", "folder", "files": the paper and what goes with it}.  Raises ValueError, a line per thing
    to correct."""
    folder = folder or paths.COMPETITIONS_DIR
    out, wrong = [], []
    for slug in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        d = os.path.join(folder, slug)
        if not os.path.isdir(d):
            continue
        where = os.path.relpath(d, paths.REPO)
        m = FOLDER.fullmatch(slug)
        try:
            date = datetime.date.fromisoformat(m.group(1))
        except (AttributeError, ValueError):
            wrong.append(f"{where}: a competition's folder is named after its day and its name, like 2026-12-09-combinatorics-cup")
            continue
        name = m.group(2)
        try:
            with open(os.path.join(d, name + ".tex"), encoding="utf-8") as f:
                source = f.read()
        except OSError:
            wrong.append(f"{where}: the paper, {name}.tex, is missing")
            continue
        except UnicodeDecodeError:
            wrong.append(f"{where}/{name}.tex is not UTF-8")
            continue
        if SWITCH not in source:
            wrong.append(f"{where}/{name}.tex never asks whether {SWITCH} is defined: the PDF with the solutions would be the paper again")
        if "\\today" in source:
            wrong.append(f"{where}/{name}.tex says \\today: the build's clock is fixed, so write the date")
        about, errs = _about(os.path.join(d, ABOUT), where)
        wrong += errs
        if about is None:
            continue
        files = sorted(n for n in os.listdir(d) if os.path.isfile(os.path.join(d, n)) and not n.startswith(".")
                       and n not in (ABOUT, name + ".pdf") and os.path.splitext(n)[1] not in LEFTOVERS)
        out.append({"slug": slug, "name": name, "date": date, "day": f"{date.day} {MONTHS[date.month - 1]} {date.year}",
                    "title": about[0], "line": about[1], "show_solutions": about[2], "folder": d, "files": files})
    if wrong:
        raise ValueError("\n".join(wrong))
    return sorted(out, key=lambda c: c["date"], reverse=True)


def _digest(comp, solutions):
    """What decides a PDF: the paper and its files, the shared preamble, the seal, the TeX installation, and which of
    the two it is."""
    h = hashlib.sha256((CACHE_VERSION + ("\0solutions" if solutions else "\0paper")).encode())
    logo = sorted(os.listdir(paths.LOGO_DIR)) if os.path.isdir(paths.LOGO_DIR) else []
    for folder, names in ((comp["folder"], comp["files"]), (paths.BANK_DIR, [os.path.basename(paths.PREAMBLE_FILE)]), (paths.LOGO_DIR, logo)):
        for n in names:
            path = os.path.join(folder, n)
            if os.path.isfile(path):
                with open(path, "rb") as f:
                    h.update(n.encode("utf-8") + b"\0" + f.read() + b"\0")
    try:
        h.update(subprocess.run(["pdflatex", "--version"], capture_output=True, text=True).stdout.encode())
    except OSError:
        pass
    return h.hexdigest()


def compile_paper(comp, solutions, cache_dir=None):
    """A paper's PDF, as it was given or with its solutions: (its path in the cache, "") or (None, what pdflatex said).
    Compiled like a problem (bank/stitch.py::tex_env: the bank's folder on the search path, for preamble.tex; no shell
    escape, nothing read or written outside the working folder), in a folder of its own that holds the competition's
    files, with the seal's folder on the search path too."""
    cache_dir = cache_dir or CACHE
    pdf = os.path.join(cache_dir, _digest(comp, solutions) + ".pdf")
    if os.path.isfile(pdf):
        return pdf, ""
    env = tex_env()
    env["TEXINPUTS"] = paths.LOGO_DIR + ":" + env["TEXINPUTS"]
    first = ("\\def" + SWITCH + "{}" if solutions else "") + "\\input{" + comp["name"] + ".tex}"
    with tempfile.TemporaryDirectory() as d:
        for n in comp["files"]:
            shutil.copyfile(os.path.join(comp["folder"], n), os.path.join(d, n))
        for _ in range(3):                      # again while LaTeX asks for another run: references, page numbers, and
                                                # the first run under the shared preamble (biblatex has no data yet)
            try:
                r = subprocess.run(PDFLATEX + ["-file-line-error", "-jobname=paper", first], cwd=d, env=env,
                                   capture_output=True, text=True, errors="replace", timeout=COMPILE_TIMEOUT)
            except subprocess.TimeoutExpired:
                return None, f"pdflatex timed out after {COMPILE_TIMEOUT} s"
            if r.returncode != 0 or not os.path.exists(os.path.join(d, "paper.pdf")):
                err = [l for l in r.stdout.split("\n") if re.match(r"^(\./|!|l\.\d+ |.*:\d+: )", l) or "Emergency stop" in l]
                return None, "\n".join(err[-12:]) or r.stdout[-1500:]
            if "Rerun to get" not in r.stdout and "undefined references" not in r.stdout:
                break
        os.makedirs(cache_dir, exist_ok=True)
        shutil.copyfile(os.path.join(d, "paper.pdf"), pdf + ".part")
        os.replace(pdf + ".part", pdf)
    return pdf, ""


def build(out_dir=None, cache_dir=None, folder=None):
    """Every competition's paper into out_dir (site/static/competitions/), and the paper with its solutions when its
    event.yml shows them; out_dir then holds nothing else.  Returns the competitions, the latest first, each with
    "paper" and "solutions", the names of its PDFs ("solutions" is None while they are not shown).  Raises ValueError:
    what load() found, or a paper that does not compile, as given or with its solutions."""
    comps = load(folder)
    out_dir = out_dir or paths.COMPETITIONS_DATA_DIR
    made, wrong = {}, []
    for c in comps:
        where = os.path.relpath(os.path.join(c["folder"], c["name"] + ".tex"), paths.REPO)
        pdfs = []
        for solutions in (False, True):
            pdf, err = compile_paper(c, solutions, cache_dir)
            if pdf is None:
                wrong.append(f"{where} does not compile ({'with its solutions' if solutions else 'the paper'}):\n{err}")
                break
            pdfs.append(pdf)
        else:
            if filecmp.cmp(pdfs[0], pdfs[1], shallow=False):
                wrong.append(f"{where}: its PDF with the solutions is the paper again ({SWITCH} changes nothing)")
            c["paper"], c["solutions"] = c["slug"] + ".pdf", (c["slug"] + "-solutions.pdf" if c["show_solutions"] else None)
            made[c["paper"]] = pdfs[0]
            if c["solutions"]:
                made[c["solutions"]] = pdfs[1]
    if wrong:
        raise ValueError("\n".join(wrong))
    os.makedirs(out_dir, exist_ok=True)
    for n in os.listdir(out_dir):
        if n not in made and os.path.isfile(os.path.join(out_dir, n)):
            os.remove(os.path.join(out_dir, n))
    for n, pdf in made.items():
        shutil.copyfile(pdf, os.path.join(out_dir, n))
    return comps


def main():
    try:
        comps = build()
    except ValueError as err:
        print(err)
        return 1
    out = os.path.relpath(paths.COMPETITIONS_DATA_DIR, paths.REPO)
    for c in comps:
        print(f"{c['day']}, {c['title']}: {out}/{c['paper']}" + (f" and {c['solutions']}" if c["solutions"]
              else " (its solutions compile, and are not shown: solutions: yes in event.yml shows them)"))
    print(f"{len(comps)} competition{'' if len(comps) == 1 else 's'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
