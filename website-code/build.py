#!/usr/bin/env python3
"""
Static site generator for the Math Olympiad Club at ETHZ website and problem bank.

    python3 build.py                 # full build: validate + compile every problem, site data, bundle, HTML
    python3 build.py --preview       # show everything as a reviewer sees it: no problem marked proposed, solutions
                                     # unmasked, review badges, new-*.tex under their provisional number
    python3 build.py --no-compile    # skip the per-problem pdflatex proofs (fast local iteration)
    python3 build.py --no-bundle     # skip the in-browser engine bundle (site/static/busytex/ kept as is; built if
                                     # missing or made from an older preamble.tex)

Steps (any failure stops the build: nothing deploys):
  1. tags.yml is loaded and checked (bank/tags.py).
  2. every problem file and shared result is validated, with the folder checks (bank/validate.py::check_bank).
  3. every problem is compiled standalone with pdflatex, with and without its solution, and every shared result
     (compile_failures; successes are remembered in .cache/proofs/).
  4. site data: the index and the tag catalogue, which the pages carry inline, and site/static/bank/ (bodies.json,
     figures/, previews/: bank/stitch.py; copies of preamble.tex and references.bib).  bank/data.py decides what is
     published: every numbered problem, the unreviewed ones marked proposed and their solution masked.
  5. the club's own competitions are checked and written to site/static/competitions/ (bank/competitions.py).
  6. the in-browser engine bundle, site/static/busytex/ (tools/busytex_bundle.py), unless --no-bundle and the bundle
     was made from the current preamble.tex and the current page of the competitions' papers.
  7. PDF.js (the npm package pdfjs-dist) is copied into site/static/pdfjs/.
  8. the riddles are checked and written to site/static/riddles/ (bank/riddles.py).
  9. the HTML pages, from templates/ into site/.
Everything written is a build output, git-ignored: CI builds and deploys its own copies.  On main, CI first runs
bank/leave_out.py, which deletes broken problem files from its own checkout; this script itself stays strict.
"""
import argparse
import datetime
import glob
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
from urllib.parse import urlsplit

from jinja2 import Environment, FileSystemLoader

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bank import appendix as A  # noqa: E402
from bank import competitions as C  # noqa: E402
from bank import paths  # noqa: E402
from bank import problems as P  # noqa: E402
from bank import riddles as R  # noqa: E402
from bank import sources  # noqa: E402
from bank import stitch  # noqa: E402
from bank.number import assign_provisional_ids, read_last_id  # noqa: E402
from bank.data import PROPOSED_NOTE, build_index, build_tag_catalogue, is_proposed, mask_solutions, visible_problems  # noqa: E402
from bank.tags import TagError, load_tags  # noqa: E402
from bank.validate import PROOF_CACHE, check_bank, compile_failures  # noqa: E402

ASSETS_DIR = os.path.join(paths.CACHE_DIR, "busytex-assets", "busytex")     # texlyre-busytex assets, downloaded if absent
JOBS = os.cpu_count() or 4                    # pdflatex runs at once
BODIES_WARN_BYTES = 2_000_000        # a visitor downloads bodies.json for the first PDF
ASSETS_URL = "https://github.com/TeXlyre/texlyre-busytex/releases/download/assets-v1.4.1/busytex-assets.tar.gz"


def fail(msg):
    print(f"\n❌ {msg}")
    sys.exit(1)


def step(msg):
    print(f"\n== {msg}")


def load_and_validate(tags):
    probs, items, errors = check_bank(tags)
    for path, line, msg in errors:
        print(f"{os.path.relpath(path, paths.REPO)}:{line}: {msg}")
    if errors:
        fail(f"{len(errors)} problem(s) in the problem files and shared results — fix them (messages above are file:line: what is wrong)")
    n_new = sum(1 for p in probs if p["new"])
    print(f"{len(probs)} problem files valid" + (f" ({n_new} proposed new-*.tex, numbered after the merge)" if n_new else "")
          + f", {len(items)} shared result{'' if len(items) == 1 else 's'} in problem-bank/appendix/")
    return probs, items


def compile_all(probs, items, tags, jobs):
    failed, n_compiles = compile_failures(probs, items, tags, jobs, PROOF_CACHE)
    for p, ws, err in failed:
        tag = "shared result" if ws is None else "with solution" if ws else "statement only"
        print(f"FAIL {os.path.relpath(p['path'], paths.REPO)} ({tag}):\n{err}\n")
    if failed:
        fail(f"{len(failed)} compile failure(s)")
    print(f"{n_compiles} standalone compiles OK")


def report_sources(problems, tags):
    """Say which problems from a publication the site cannot name by its citation (bank/sources.py): their `references`
    line does not start with it, or has a character a PDF heading cannot print."""
    unnamed = []
    for p in problems:
        if (tags["origin"].get(p["origin"]) or {}).get("kind") in sources.PUBLICATIONS and not sources.source(p, tags)["cited"]:
            unnamed.append(f"{p['file']} ({P.origin_label(p, tags)})")
    if unnamed:
        print(f"ℹ️  sources: {len(unnamed)} problem(s) from a publication that the site cannot name, since their references line "
              "does not start with its citation (problem-bank/README.md says how to write it): " + ", ".join(unnamed))


def write_site_data(probs, items, tags, preview, jobs):
    os.makedirs(paths.BANK_DATA_DIR, exist_ok=True)
    visible = visible_problems(probs, preview)
    index = build_index(probs, preview, tags)
    catalogue = build_tag_catalogue(tags)
    fig_dir = os.path.join(paths.BANK_DATA_DIR, "figures")
    if os.path.isdir(fig_dir):
        shutil.rmtree(fig_dir)
    os.makedirs(fig_dir, exist_ok=True)
    source = stitch.bank_sources(visible, tags)
    if not preview:                     # proposed problems: a note on the PDF's origin line, no solution published
        proposed = {f"{p['id']:04d}" for p in visible if is_proposed(p)}
        for s in source:
            if s["id"] in proposed:
                s["note"] = PROPOSED_NOTE
        mask_solutions(source, proposed)
    report_sources(visible, tags)
    # only the shared results these problems cite, directly or through another, are published
    cites_of = {it["name"]: it["cites"] for it in items if it["name"]}
    wanted = A.closure([n for s in source for n in s["cites"]], cites_of)
    try:
        bodies, stats = stitch.build_bodies(source, paths.BANK_DATA_DIR)
        appendix, astats = stitch.build_appendix(items, wanted, paths.BANK_DATA_DIR)
    except RuntimeError as e:
        fail(str(e))
    # "build" = a hash of the texts; the page carries the same value and refuses texts of another deploy
    problems_json = json.dumps(bodies, ensure_ascii=False, separators=(",", ":"))
    appendix_json = json.dumps(appendix, ensure_ascii=False, separators=(",", ":"))
    build = hashlib.sha256((problems_json + "\0" + appendix_json).encode("utf-8")).hexdigest()[:16]
    payload = '{"build":%s,"problems":%s,"appendix":%s}' % (json.dumps(build), problems_json, appendix_json)
    with open(os.path.join(paths.BANK_DATA_DIR, "bodies.json"), "w", encoding="utf-8") as f:
        f.write(payload)
    size = len(payload.encode("utf-8"))
    if size > BODIES_WARN_BYTES:
        print(f"⚠️  bodies.json is {size / 1e6:.1f} MB: every visitor downloads it on the first Create or Preview "
              f"(time to split it, e.g. one file per problem)")
    shutil.copyfile(paths.PREAMBLE_FILE, os.path.join(paths.BANK_DATA_DIR, "preamble.tex"))   # "Download .tex", the LaTeX help of the Propose page
    shutil.copyfile(paths.BIB_FILE, os.path.join(paths.BANK_DATA_DIR, "references.bib"))      # \cite in the propose page's preview
    n_proposed = sum(1 for r in index["problems"] if r["proposed"])
    print(f"site data: {index['count']} problem(s) {'(PREVIEW: all, with review badges)' if preview else f'published ({n_proposed} proposed)'}, "
          f"{astats['results']} shared result(s) cited, "
          f"{stats['figures'] + astats['figures']} figure(s), {stats['citations'] + astats['citations']} citation(s), "
          f"{len(catalogue['area'])} area / {len(catalogue['methods'])} methods tags")
    previews, missing = stitch.build_previews(bodies, paths.BANK_DATA_DIR, jobs)
    for m in missing:
        print(f"⚠️  previews, {m}: the page draws these statements from the nearest other measure, scaled")
    if previews:
        sizes = [os.path.getsize(os.path.join(paths.SITE_DIR, m["url"])) for m in previews["measures"]]
        print(f"previews: {len(previews['ids'])} statements at {len(sizes)} measures, {sum(sizes) / 1e6:.1f} MB in all")
    return index, catalogue, build, previews


def ensure_assets(assets_dir):
    if os.path.isdir(assets_dir) and os.path.exists(os.path.join(assets_dir, "busytex.wasm")):
        return assets_dir
    step(f"downloading the texlyre-busytex assets (~520 MB, once) to {os.path.dirname(assets_dir)}")
    os.makedirs(os.path.dirname(assets_dir), exist_ok=True)
    tar = os.path.join(os.path.dirname(assets_dir), "busytex-assets.tar.gz")
    subprocess.run(["curl", "-L", "--fail", "--progress-bar", "-o", tar, ASSETS_URL], check=True)
    subprocess.run(["tar", "-xzf", tar, "-C", os.path.dirname(assets_dir)], check=True)
    os.remove(tar)
    if not os.path.exists(os.path.join(assets_dir, "busytex.wasm")):
        fail(f"assets extracted but {assets_dir}/busytex.wasm is missing")
    return assets_dir


def build_bundle(assets_dir):
    cmd = [sys.executable, os.path.join(paths.WEBSITE, "tools", "busytex_bundle.py"), "--assets", assets_dir, "--bodies", os.path.join(paths.BANK_DATA_DIR, "bodies.json")]
    r = subprocess.run(cmd)
    if r.returncode != 0:
        fail("the engine bundle failed to build (see tools/busytex_bundle.py output above)")


def read_manifest():
    """The engine bundle's manifest.json (raises OSError without a bundle, ValueError if it is not JSON)."""
    with open(os.path.join(paths.BUSYTEX_DIR, "manifest.json"), encoding="utf-8") as f:
        return json.load(f)


def bundle_is_current():
    """True if the bundle was built from the current preamble.tex (a format made from an older one lacks its new macros)
    and the current page of the competitions' papers (the bundle holds only the packages that page loads)."""
    try:
        manifest = read_manifest()
        for key, path in (("preamble_sha256", paths.PREAMBLE_FILE), ("paper_sha256", paths.PAPER_FILE)):
            if os.path.exists(path) or key == "preamble_sha256":
                with open(path, "rb") as f:
                    if manifest.get(key) != hashlib.sha256(f.read()).hexdigest():
                        return False
        return True
    except (OSError, ValueError, AttributeError):
        return False


def engine_version():
    """The engine bundle's version, from its manifest (None without a bundle)."""
    try:
        return read_manifest().get("version")
    except (OSError, ValueError):
        return None


def engine_download_mb():
    """The engine's first download in MB, from its manifest (the Propose page says it); None without a bundle."""
    try:
        return max(1, round(sum(f["bytes"] for f in read_manifest()["files"].values()) / 1e6))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


# The foot of every page, and where the Propose page sends a proposal
CLUB_EMAIL = "olympiadclub@math.ethz.ch"
# The WhatsApp group chat: the home page and the Events page
CLUB_CHAT = "https://chat.whatsapp.com/Lb3YqmnlctwBltOA1r1PLO"
# Where the site is served (a custom domain, set on GitHub's side): the picture of a link's preview needs a whole
# address, and the page for a wrong address links from its root
SITE_URL = "https://ethmathclub.ch/"

PDFJS_PACKAGE = os.path.join(paths.WEBSITE, "node_modules", "pdfjs-dist")


def copy_pdfjs():
    """Copy PDF.js (pdfjs-dist; its legacy build, which older Safari runs too) and its licence into site/static/pdfjs/.
    Returns its version, which the pages put on the files' address (?v=), so that releases never mix in a cache."""
    try:
        with open(os.path.join(PDFJS_PACKAGE, "package.json"), encoding="utf-8") as f:
            version = json.load(f)["version"]
    except (OSError, ValueError):
        fail("node_modules/pdfjs-dist is missing: run `npm ci` in website-code/ first")
    out = os.path.join(paths.STATIC_DIR, "pdfjs")
    os.makedirs(out, exist_ok=True)
    for src, dst in (("legacy/build/pdf.min.mjs", "pdf.min.mjs"), ("legacy/build/pdf.worker.min.mjs", "pdf.worker.min.mjs"),
                     ("LICENSE", "LICENSE")):
        shutil.copyfile(os.path.join(PDFJS_PACKAGE, src), os.path.join(out, dst))
    return version


def asset_version():
    """A short hash of the page scripts and styles, put on their address (?v=): a browser never mixes two deploys."""
    h = hashlib.sha256()
    for f in sorted(glob.glob(os.path.join(paths.STATIC_DIR, "js", "*.js")) + glob.glob(os.path.join(paths.STATIC_DIR, "css", "*.css"))):
        with open(f, "rb") as fh:
            h.update(fh.read())
    return h.hexdigest()[:10]


def tree_top(index):
    """The root row of the Problems page's tree, written into the page so that nothing jumps when bank-ui.js draws the
    same row: the number of reviewed problems, whether they have topics (none: no tree), whether some are proposed."""
    shown = [p for p in index["problems"] if not p.get("proposed")]
    return {"bank_topics": any(p["area"] for p in shown), "bank_total": len(shown), "bank_proposed": len(shown) < len(index["problems"])}


def origin_forms(probs):
    """How the bank numbers each source's problems, for "Where is it from?" on the Propose page (bank-propose-ui.js):
    {slug: {"n": its problems, "date", "number": the year and number of its latest problem of the most common form}}."""
    shape = lambda s: re.sub(r"\d+", "#", s)
    seen = {}
    for p in probs:
        if not p.get("origin"):
            continue
        o = seen.setdefault(p["origin"], {"n": 0, "forms": {}, "ex": {}})
        o["n"] += 1
        num = (p.get("origin_number") or "").strip()
        if num:
            k, year = shape(num), (p.get("origin_date") or "")[:4]
            o["forms"][k] = o["forms"].get(k, 0) + 1
            if year >= o["ex"].get(k, ("", ""))[0]:
                o["ex"][k] = (year, num)
    out = {}
    for slug, o in seen.items():
        out[slug] = {"n": o["n"]}
        if o["forms"]:
            k = max(o["forms"], key=lambda f: (o["forms"][f], f))
            out[slug]["date"], out[slug]["number"] = o["ex"][k]
    return out


def font_ranges():
    """(basic, ext): the code points of the web fonts' basic and second files, from the unicode-ranges of fonts.css."""
    with open(os.path.join(paths.STATIC_DIR, "css", "fonts.css"), encoding="utf-8") as f:
        css = f.read()
    basic, more = set(), set()
    for url, ranges in re.findall(r'src: url\("([^"]+)"\)[^}]*?unicode-range: ([^;]+);', css):
        for part in ranges.split(","):
            lo, _, hi = part.strip()[2:].partition("-")
            (more if "-ext" in url else basic).update(range(int(lo, 16), int(hi or lo, 16) + 1))
    return basic, more


def check_fonts(catalogue, index, pages):
    """Say which tag, title or page brings a character the web fonts' basic files lack (tools/subset_fonts.py): a page
    showing it downloads a second font file, or falls back to another font.  A source's name is not the site's own
    text: there, only a character that no file holds is reported."""
    basic, more = font_ranges()
    texts = [(t[k], t["name"] if k == "name" else f"the description of {t['slug']}") for tags in catalogue.values()
             for t in tags for k in ("name", "description") if t.get(k)]
    texts += [(p["title"], p["title"]) for p in index["problems"]]
    cited = [(p["source"], f"the source of {p['title']}") for p in index["problems"] if p.get("source")]
    for name in pages:
        with open(os.path.join(paths.SITE_DIR, name), encoding="utf-8") as f:
            page = re.sub(r"<(script|style)\b.*?</\1>", " ", f.read(), flags=re.S)
        texts.append((html.unescape(re.sub(r"<[^>]+>", " ", page)), name))
    second, none = {}, {}
    for own, some in ((True, texts), (False, cited)):
        for text, where in some:
            for ch in text:
                if ord(ch) in basic or not ch.isprintable():
                    continue
                if ord(ch) not in more:
                    none.setdefault(ch, where)
                elif own:
                    second.setdefault(ch, where)
    if second:
        print("⚠️  web fonts: " + ", ".join(f"{ch} ({w})" for ch, w in second.items()) + " not in their basic files: a page "
              "that shows one downloads one more font file (about 30 KB). Add it to RANGES in tools/subset_fonts.py and "
              "to fonts.css, and cut the fonts again.")
    if none:
        print("ℹ️  web fonts: no glyph for " + ", ".join(f"{ch} ({w})" for ch, w in none.items()) + ": the browser draws "
              f"{'it' if len(none) == 1 else 'them'} in another font.")


def write_riddles():
    """The riddles (bank/riddles.py): checked, and each one shown written to site/static/riddles/.  Returns them all."""
    try:
        riddles, texts = R.load()
    except ValueError as e:
        fail(str(e))
    wrong = R.errors(riddles, texts)
    if wrong:
        fail("riddles (problem-bank/miscellaneous/calendrier-mathematique/):\n" + "\n".join(wrong))
    count = R.write_site(riddles)
    print(f"{count} riddles → site/static/riddles/" + (f" ({len(riddles) - count} on hold)" if count < len(riddles) else ""))
    return riddles


def write_competitions(preview):
    """The club's own competitions (bank/competitions.py): checked, written to site/static/competitions/, each document
    compiled once.  Returns them, the latest first."""
    try:
        competitions = C.build(preview=preview)
    except ValueError as e:
        fail("competitions (problem-bank/competitions/):\n" + str(e))
    for c in competitions:
        n = sum(1 for p in c["problems"] if p["has_solution"])
        print(f"{c['title']}, {c['day']}: {len(c['problems'])} problems, {len(c['shown'])} of {n} solutions shown"
              + (" (PREVIEW: all)" if preview else "") + f" → site/static/competitions/{c['data']}")
    return competitions


def render_pages(index, catalogue, build, items, pdfjs, forms, previews, riddles, competitions):
    env = Environment(loader=FileSystemLoader(paths.TEMPLATES_DIR), autoescape=False)

    def url_for(endpoint, **kw):
        if "filename" in kw:
            return f"static/{kw['filename']}"
        return "index.html" if endpoint == "home" else f"{endpoint}.html"

    def inline_json(obj):
        return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")   # no "</script" or "<!--" inside

    engine = engine_version()
    # build, engine: what this page was built with (bank-compile.js::expectBuild); previews: see pickPreview there
    bank_data = inline_json({"tags": catalogue, "index": index, "build": build, "engine": engine,
                             "pdfjs": pdfjs, "previews": previews})
    # the shared results a proposed solution may cite, without their texts
    results = [{"name": it["name"], "title": it["title"], "cites": list(it["cites"]), "labels": sorted(A.global_labels(it))}
               for it in items if it["name"]]
    # without the descriptions and aliases the Propose page does not read (half its weight)
    slim = lambda tags, drop: [{k: v for k, v in t.items() if k not in drop} for t in tags]
    propose_tags = {"area": slim(catalogue["area"], {"description", "aliases"}), "methods": slim(catalogue["methods"], {"description", "aliases"}),
                    "difficulty": catalogue["difficulty"], "origin": slim(catalogue["origin"], {"description"})}
    propose_data = inline_json({"tags": propose_tags, "appendix": results, "pdfjs": pdfjs, "originForms": forms})
    months = R.by_month(riddles)
    # riddle_count: riddle.js takes the riddle of the day modulo it
    pages = [("index.html", {"page": "home", "riddle_count": len(R.shown(riddles))}),
             ("events.html", {"page": "events", "page_title": "Events", "competitions": competitions, "engine": engine}),
             ("riddles.html", {"page": "riddles", "page_title": "Miscellaneous", "riddle_months": months}),
             ("problems.html", {"page": "problems", "page_title": "Problems", "bank_data_json": bank_data, **tree_top(index)}),
             ("propose.html", {"page": "propose", "page_title": "Propose a problem", "propose_data_json": propose_data,
                               "appendix_results": results, "engine_mb": engine_download_mb()})]
    shared = {"asset_version": asset_version(), "club_email": CLUB_EMAIL, "site_url": SITE_URL,
              "year": datetime.date.today().year}   # site.js updates the year

    def write(name, **context):
        with open(os.path.join(paths.SITE_DIR, name), "w", encoding="utf-8") as f:
            f.write(env.get_template(name).render(**shared, **context))
        print(f"built site/{name}")

    for name in os.listdir(paths.SITE_DIR):
        if name.endswith(".html"):
            os.remove(os.path.join(paths.SITE_DIR, name))
    for name, context in pages:
        write(name, url_for=url_for, club_chat=CLUB_CHAT, **context)
    # riddles.html: each month's riddles in a file of their own, fetched when the month is opened (riddle.js)
    months_dir = os.path.join(paths.RIDDLES_DATA_DIR, "months")
    os.makedirs(months_dir, exist_ok=True)
    for name in os.listdir(months_dir):
        if re.fullmatch(r"\d\d\.html", name):
            os.remove(os.path.join(months_dir, name))
    for month in months:
        with open(os.path.join(months_dir, f"{month['number']:02d}.html"), "w", encoding="utf-8") as f:
            f.write(env.get_template("riddle-list.html").render(riddles=month["riddles"]))
    # GitHub Pages serves this for a wrong address, at any depth: so its links are absolute (and the CSP has base-uri 'none')
    root = urlsplit(SITE_URL).path
    write("404.html", url_for=lambda endpoint, **kw: root + url_for(endpoint, **kw), page="404", page_title="Page not found")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--preview", action="store_true", help="show everything as a reviewer sees it: no problem marked proposed, "
                    "solutions unmasked, review badges, new-*.tex under their provisional number")
    ap.add_argument("--no-compile", action="store_true", help="skip the per-problem pdflatex proofs")
    ap.add_argument("--no-bundle", action="store_true", help="skip building site/static/busytex/ (still built when missing)")
    a = ap.parse_args(argv)

    step("tags.yml")
    try:
        tags = load_tags(paths.TAGS_FILE)
    except TagError as e:
        fail(f"tags.yml is invalid:\n{e}")
    print({k: len(v) for k, v in tags.items()})

    step("problem files")
    probs, items = load_and_validate(tags)
    if a.preview:
        assign_provisional_ids(probs, read_last_id())   # new-*.tex under the number they will get after the merge

    if not a.no_compile:
        step("compiling every problem standalone (with and without solution) and every shared result")
        compile_all(probs, items, tags, JOBS)

    step("site data")
    index, catalogue, build, previews = write_site_data(probs, items, tags, a.preview, JOBS)

    step("competitions")
    competitions = write_competitions(a.preview)

    # a missing or stale bundle is built despite --no-bundle: the pages' PDFs and the browser tests need a current one
    stale = not bundle_is_current()
    if not a.no_bundle or stale:
        step("in-browser engine bundle" + (" (missing, or built from an older preamble.tex or page of the papers, so built despite --no-bundle)"
                                           if a.no_bundle else ""))
        build_bundle(ensure_assets(ASSETS_DIR))

    step("PDF.js (draws the previews and the Propose page's sheet)")
    pdfjs = copy_pdfjs()
    print(f"pdfjs-dist {pdfjs} → site/static/pdfjs/")

    step("riddles")
    riddles = write_riddles()

    step("HTML pages")
    render_pages(index, catalogue, build, items, pdfjs, origin_forms(probs), previews, riddles, competitions)
    month_files = sorted(os.path.relpath(f, paths.SITE_DIR) for f in glob.glob(os.path.join(paths.RIDDLES_DATA_DIR, "months", "*.html")))
    check_fonts(catalogue, index, ("index.html", "events.html", "riddles.html", "problems.html", "propose.html", "404.html", *month_files))
    print(f"\n🎉 Site built in 'website-code/site/'{' (preview)' if a.preview else ''}. Serve it from website-code/ with: python3 -m http.server 8000 --directory site")


if __name__ == "__main__":
    main()
