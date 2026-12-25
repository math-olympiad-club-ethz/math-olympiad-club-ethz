"""check_pdf.py [--title=TITLE] FILE N [K [LINK ...]] : exit 1 unless the PDF has the headings 'Problem 1.' …
'Problem N.', prints no problem ID ('(#NNNN)': the website never shows it) and no '??', and carries the club's name as
its Author and a Title without a problem ID (a browser's tab shows the title); with --title=TITLE, that title exactly.
K (default 0): the shared results the PDF must end with, 'A.1.' … 'A.K.' after 'Appendix', without their file names.
LINK ...: addresses the PDF must link to (the sources of its problems), each as often as it is given and drawn in the
grey of the line under its heading (\\bankproblem, problem-bank/preamble.tex), not in the colour of the text's links.
The order of the problems is checked by the browser test, on the LaTeX source."""
import collections
import re
import sys
import urllib.parse

import pypdf

AUTHOR = "Math Olympiad Club at ETHZ"
args = sys.argv[1:]
title = args.pop(0)[len("--title="):] if args[0].startswith("--title=") else None
path, n = args[0], int(args[1])
k = int(args[2]) if len(args) > 2 else 0
links = args[3:]
reader = pypdf.PdfReader(path)
info = reader.metadata
named = ((info.title or "") if info else "", (info.author or "") if info else "")
text = "\n".join((p.extract_text() or "") for p in reader.pages)
found = sorted({int(k) for k in re.findall(r"Problem\s+(\d+)\s*\.", text)})
missing = [k for k in range(1, n + 1) if k not in found]
ids = re.findall(r"\(\s*#\s*\d{4}\s*\)", text)
appendix = text[text.rfind("Appendix"):] if k else ""
results = sorted({int(x) for x in re.findall(r"\bA\.(\d+)\.\s", appendix)})
print(f"{path}: {len(reader.pages)} pages, headings {found[:n]}{'…' if len(found) > n else ''}, IDs printed: {len(ids)}"
      + (f", appendix results {results}" if k else "") + f", title {named[0]!r}, author {named[1]!r}")
if named[1] != AUTHOR or not named[0] or re.search(r"\d{4}", named[0]) or (title is not None and named[0] != title):
    want = f"the title {title!r}" if title is not None else "a title without a problem ID"
    print(f"FAIL: expected {want} and the author {AUTHOR!r}")
    sys.exit(1)
if missing:
    print(f"FAIL: expected headings 1..{n}, missing {missing}")
    sys.exit(1)
if ids:
    print(f"FAIL: the PDF prints problem IDs {ids[:5]}")
    sys.exit(1)
if k and results != list(range(1, k + 1)):
    print(f"FAIL: expected an Appendix with the results A.1..A.{k}, found {results}")
    sys.exit(1)
if re.search(r"\bA\.\d+\s*\(", appendix):
    print("FAIL: the Appendix prints the results' file names (author mode only)")
    sys.exit(1)
if "??" in text:
    print(f"FAIL: unresolved reference: …{text[max(0, text.find('??') - 60):text.find('??') + 20]!r}…")
    sys.exit(1)
if links:
    # a heading writes its link with %XX for what TeX would read (~ as %7E): the same address
    GREY = (0.5,)                                        # \textcolor{gray}, as pdfTeX writes it: "0.5 g"
    found, grey = collections.Counter(), set()
    for page in reader.pages:
        runs, colour, saved = [], [None], []             # where each run of text starts on the page, and its colour

        def before(op, args, cm, tm):
            if op in (b"g", b"rg", b"k"):
                colour[0] = tuple(round(float(x), 3) for x in args)
            elif op == b"q":
                saved.append(colour[0])
            elif op == b"Q" and saved:
                colour[0] = saved.pop()
            elif op in (b"Tj", b"TJ"):
                runs.append((tm[4] * cm[0] + tm[5] * cm[2] + cm[4], tm[4] * cm[1] + tm[5] * cm[3] + cm[5], colour[0]))

        page.extract_text(visitor_operand_before=before)
        for a in page.get("/Annots") or []:
            a = a.get_object()
            action = a.get("/A")
            if action is not None and "/URI" in action.get_object():
                uri = urllib.parse.unquote(str(action.get_object()["/URI"]))
                found[uri] += 1
                x0, y0, x1, y1 = (float(v) for v in a["/Rect"])
                if {c for x, y, c in runs if x0 - 1 <= x <= x1 + 1 and y0 - 1 <= y <= y1 + 1} == {GREY}:
                    grey.add(uri)                        # a link of a heading starts its line: its text starts inside it
    want = collections.Counter(urllib.parse.unquote(u) for u in links)
    missing = sorted(u for u in want if found[u] < want[u])
    print(f"{path}: {sum(found.values())} links, {len(want) - len(missing)} of the {len(want)} sources among them")
    if missing:
        print(f"FAIL: the PDF does not link to {missing}")
        sys.exit(1)
    loud = sorted(u for u in want if u not in grey)
    if loud:
        print(f"FAIL: a source is not drawn in the grey of its line (the colour of the text's links instead?): {loud}")
        sys.exit(1)
