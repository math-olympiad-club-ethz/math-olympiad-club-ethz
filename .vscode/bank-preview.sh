#!/bin/sh
# Live preview in VS Code: LaTeX Workshop's external build (.vscode/settings.json) runs this from the workspace folder
# on every save of a .tex.  It is not told which file was saved, so it compiles the .tex modified last, when that is:
#   - a bank problem, a shared result, a seminar file or a problem of a competition (the first case below), through
#     problem-bank/preview.tex (the shared preamble);
#   - a competition's own file, through problem-bank/paper.tex: the whole paper, with the solutions.
# Any other .tex is left alone.  The PDF is written next to the .tex (git-ignored), and only the preview of the file
# saved last is kept (the end of this script).
PATH="/Library/TeX/texbin:/usr/local/bin:/opt/homebrew/bin:$PATH"
WS=$(pwd)

f=$(python3 - "$WS" <<'EOF'
import os, sys
ws, best = sys.argv[1], (0.0, "")
skip = {".git", "node_modules", ".cache", "inspiration", "site"}
for d, dirs, files in os.walk(ws):
    dirs[:] = [x for x in dirs if x not in skip]
    for n in files:
        if n.endswith(".tex"):
            p = os.path.join(d, n)
            m = os.path.getmtime(p)
            if m > best[0]:
                best = (m, p)
print(best[1])
EOF
)

case "$f" in
    "$WS"/problem-bank/problems/[0-9][0-9][0-9][0-9]-*.tex | "$WS"/problem-bank/problems/new-*.tex | \
    "$WS"/problem-bank/appendix/[a-z0-9]*.tex | "$WS"/problem-bank/seminar_antoine_problems_solutions/*/[a-z0-9]*.tex | \
    "$WS"/problem-bank/topics-in-competition-seminar/*/*/[a-z0-9]*.tex | \
    "$WS"/problem-bank/competitions/*/[0-9][0-9][0-9][0-9]-*.tex) wrapper=preview.tex ;;
    "$WS"/problem-bank/competitions/*/[a-z]*.tex) wrapper=paper.tex ;;
    *)
        echo "bank-preview: the last saved .tex is not a problem, a shared result, a seminar file or a competition: nothing to build."
        echo "  ($f)"
        exit 0 ;;
esac

dir=$(dirname "$f")
name=$(basename "$f" .tex)
echo "bank-preview: $f"
cd "$WS/problem-bank" || exit 1
# What the wrapper is told.  For a paper: its title (its "% title:" line), its day (the folder's name), its problems
# (the folder's NNNN-*.tex, in order) and the solutions switched on.  Otherwise: the file.
if [ "$wrapper" = paper.tex ]; then
    pretex=$(python3 - "$f" <<'EOF'
import os, re, sys
path, title = sys.argv[1], ""
with open(path, encoding="utf-8") as f:
    for line in f:
        if not line.lstrip().startswith("%"):
            break
        m = re.match(r"%\s*title\s*:(.*)$", line.strip())
        if m:
            title = m.group(1).strip()
months = "January February March April May June July August September October November December".split()
m = re.match(r"(\d{4})-(\d{2})-(\d{2})-", os.path.basename(os.path.dirname(path)))
day = f"{int(m.group(3))} {months[int(m.group(2)) - 1]} {m.group(1)}" if m and 1 <= int(m.group(2)) <= 12 else ""
title = re.sub(r"(?<!\\)([&%$#_])", r"\\\1", title)
folder = os.path.dirname(path)
problems = "".join("\\input{%s}" % os.path.join(folder, n[:-4]) for n in sorted(os.listdir(folder)) if re.fullmatch(r"\d{4}-.*\.tex", n))
print("\\def\\papertitle{%s}\\def\\paperdate{%s}\\def\\withsolutions{}\\def\\paperfile{%s}\\def\\paperproblems{%s}" % (title, day, path[:-4], problems))
EOF
)
else
    pretex="\\def\\bankfile{$dir/$name}"
fi
# -bibtex-: no biber run (it fails on some Macs), so a \cite shows its key.
# TEXINPUTS: a shared result is looked for in problem-bank/appendix/ first, then in the seminar's appendix/.
TEXINPUTS="$WS/problem-bank:$WS/problem-bank/seminar_antoine_problems_solutions:" BIBINPUTS="$WS/problem-bank:" latexmk -norc -pdf -bibtex- -f -interaction=nonstopmode \
    -synctex=1 -file-line-error "-usepretex=$pretex" "-jobname=$name" "-outdir=$dir" \
    "$WS/problem-bank/$wrapper"
status=$?
# The .synctex.gz stays: Cmd-click in the PDF jumps to the source.
for ext in aux bbl bcf blg fdb_latexmk fls log out run.xml toc; do
    rm -f "$dir/$name.$ext"
done
# Delete the previews of the other files.  A preview is recognised by <name>.tex and <name>.synctex.gz side by side,
# so a PDF of any other origin (a scan, a downloaded paper) is never touched.
python3 - "$WS/problem-bank" "$dir/$name" <<'EOF'
import glob, os, re, sys
pb, keep = sys.argv[1], sys.argv[2]
kinds = [("problems", r"(\d{4}|new)-.*"), ("appendix", r"[a-z0-9].*"),
         ("seminar_antoine_problems_solutions/*", r"[a-z0-9].*"), ("topics-in-competition-seminar/*/*", r"[a-z0-9].*"),
         ("competitions/*", r"[a-z0-9].*")]
for folder, pattern in kinds:
    for synctex in glob.glob(os.path.join(pb, folder, "*.synctex.gz")):
        stem = synctex[: -len(".synctex.gz")]
        if stem == keep or not re.fullmatch(pattern, os.path.basename(stem)) or not os.path.isfile(stem + ".tex"):
            continue
        for path in (stem + ".pdf", synctex):
            if os.path.isfile(path):
                os.remove(path)
EOF
exit $status
