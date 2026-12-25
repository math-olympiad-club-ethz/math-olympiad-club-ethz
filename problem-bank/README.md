# Problem bank

One LaTeX file per problem in `problems/`, the list of allowed tags in `tags.yml`, the shared `preamble.tex` and `references.bib`. The website (`../website-code/`) reads this folder; nothing here depends on the website.

```
problems/NNNN-short-title.tex   ← one problem (header in % comments, \begin{problem}, optional \begin{solution})
problems/new-short-title.tex    ← a proposed problem, not numbered yet (numbered automatically after the merge)
problems/_last-id.txt           ← highest number ever given (kept by the numbering Action; numbers are never reused)
appendix/<name>.tex             ← a shared result (theorem + proof), cited from solutions with \appendixref{<name>}
competitions/<date>-<name>/     ← one of the club's own competitions: its own file <name>.tex and its problems, NNNN-<title>.tex (see below)
miscellaneous/calendrier-mathematique/riddles/  ← the riddles of the website's Miscellaneous corner, one file per riddle (see below)
miscellaneous/calendrier-mathematique/texts/    ← the calendar's texts that open each month, one file per month
miscellaneous/calendrier-mathematique/missing.txt  ← what we do not have of the calendars
preamble.tex                    ← shared preamble (author/CI mode with TikZ + biblatex; stitched browser mode)
preview.tex                     ← puts the preamble around one problem or shared result, to compile it alone (VS Code, on save)
paper.tex                       ← puts the preamble and the page of a paper around a competition (VS Code, and the website)
templates/problem.tex           ← copy this to add a problem
templates/shared-result.tex     ← copy this to add a shared result
templates/competition.tex       ← copy this to add a competition (its problems are copied from templates/problem.tex)
tags.yml                        ← the ONLY list of allowed tags (areas as a tree, methods, difficulty, origins)
references.bib                  ← shared bibliography for \cite
work-in-progress/               ← problems still in construction (the magic problems); git-ignored, local only
writing-style.md                ← how statements and solutions are written here (from the fully solved problems)
checklist.md                    ← the mechanical checks before a file is done (layout, delimiters, compilation, spelling)
known-errors.md                 ← mistakes found in statements/solutions, still to fix (temporary)
history-review.md               ← what the AI history pass changed, with sources; still to review (temporary)
inspiration/                    ← personal reference material, git-ignored
```

## Add a problem

**From the website (no git):** **Propose a problem**, in the site's header, then **Send to the club** (what the page asks for and what it sends: [`../README.md`](../README.md#add-or-improve-a-problem-no-git-needed), "Add or improve a problem"); whoever reads the email adds the .tex to `problems/` (by hand, as below, or with GitHub's *Add file*), and the numbering Action does the rest.

**By hand:**

1. Copy `templates/problem.tex` to `problems/new-short-title.tex`, `short-title` = your title in kebab-case (lowercase ASCII, hyphens). Don't pick a number: after the merge, the GitHub Action `number-new-problems.yml` renames the file to the next free `NNNN-short-title.tex` (the number never changes afterwards). Renaming the title later = renaming the file.
2. Fill the header (`templates/problem.tex` explains every field): at least one `area` slug from `tags.yml`; everything else is optional and may stay empty (a blank `title` means "Untitled problem", file `new-untitled-problem.tex`). `title` and `origin-number` are printed in the PDF headings, so they are plain text: letters (accents and Greek are fine), digits, punctuation; math symbols in words (not √ or ≤). Write the statement inside `\begin{problem}…\end{problem}` and, if you have one, the solution inside `\begin{solution}…\end{solution}` (after the problem block, not inside it; nothing outside the blocks but `%` comments). TikZ (inside `tikzpicture` / `tikzcd` environments, not inline `\tikz`) and `\cite` work as usual. Define macros with `\newcommand` inside the block. A PDF from the website holds many problems in one document, and CI compiles every file, so the validator rejects what could reach beyond the problem: `\def`, `\let`, `\global`, `\catcode`, `\csname`, `\makeatletter`, `\input`, `\includegraphics`, `\newtheorem`, `\today`, … (it names the command and the line).
3. Preview: save the file in VS Code (LaTeX Workshop runs `.vscode/bank-preview.sh`, which builds it through `preview.tex`; open the PDF next to the file once from the Explorer, it refreshes on every save; only the preview of the file saved last is kept), or run `cd website-code && python3 -m bank.validate --compile ../problem-bank/problems/new-*.tex`.
4. Open a pull request. CI validates the file, compiles it (also in the website's engine, under its future number) and prints exactly what is wrong (`file:line: message`).

**Bibliography:** `\cite{key}` needs `key` in `references.bib` or in an optional block at the end of the file, used by that problem only (LaTeX skips it; the website turns citations into a numbered reference list; no `\bibliography` / `\addbibresource` lines):

```latex
\begin{bibentries}
@article{key, author = {…}, title = {…}, journal = {…}, year = {…}}
\end{bibentries}
```

New tag or origin = one entry in `tags.yml` (slug, name, optional description and aliases).

## Shared results (the appendix)

A result that several solutions use (a theorem with its proof: Cauchy's theorem, the Spectral Mapping Theorem, Capelli's lemma, …) is written once, in `appendix/<name>.tex`, and a solution cites it with `\appendixref{<name>}`. Every PDF whose solutions cite results ends with an **Appendix** holding each of them once, and the results they cite in turn, numbered A.1, A.2, … in order of first citation; `\appendixref{<name>}` prints that number (e.g. `A.2`) as a link, so write it as you would write a number: `see Appendix~\appendixref{cauchy-group-theorem}`.

```latex
% appendix/cauchy-group-theorem.tex   (the file name is the citation key: lowercase kebab-case, never rename it)
\begin{appendixitem}{Cauchy's Theorem for Groups}
\begin{theorem} ... \end{theorem}
\begin{proof} ... \end{proof}
\end{appendixitem}
```

- One `appendixitem` block per file, with the title (plain text) as its argument; `%` comments outside it (source, notes), and optionally a `bibentries` block after it. The same LaTeX rules as problems; TikZ and `\cite` work.
- A result may cite other results with `\appendixref`; they are added too (results citing each other in a circle are an error).
- Labels inside a result are its own. When a solution refers to an equation or a lemma inside a result, give that label the full name `appendix:<name>:<key>` (both at `\label` and at `\ref`), e.g. `\eqref{appendix:field-norm:A.2.3}`, and cite the result with `\appendixref{<name>}` in the same solution: only `\appendixref` makes a PDF print the result (the validator checks both). `appendix:<name>` is the label of the result's heading. In the local preview and the CI proofs a problem and the results it cites share one set of labels, so do not reuse, in a solution, a label name that a cited result sets (the website keeps them apart).
- Only solutions cite results (a problems-only PDF has no appendix); `\appendix` is not used in problem files any more.
- Preview: saving `appendix/<name>.tex` in VS Code shows that result (followed by the results it cites); saving a problem shows it followed by the results its solution cites. Local previews and CI proofs print the result's name next to its number, `A.1 (cauchy-group-theorem)`; the website's PDFs do not. Terminal: `cd website-code && python3 -m bank.validate --compile ../problem-bank/appendix/<name>.tex`.
- Results have no header and no `review` field: the website publishes a result when a published solution cites it (or a result cited by one), so a result is reviewed together with the first problem that cites it. The propose page lists every result of the folder (name and title) for proposers to cite.

## Improve a problem, review

- To change a problem, edit its file on GitHub (`problem-bank/problems/`); saving proposes the change as a pull request (an extra tag, a second solution, a fix).
- Only people with write access to the repository merge. Merging = approved, not finished: tags, solutions and history can be added later by anyone, through another pull request.
- `review: human` publishes the problem on the website as reviewed; without it, the problem is listed as "proposed", only once the visitor turns on "Show the proposed problems" (the Proposed filter of the Problems page), with its statement but not its solution (the solution stays in the file; the site prints "This solution is not published yet").
- Two independent fields say who checked what:
  - `review` — the problem itself (statement, solution, tags): `none` nobody yet, `ai` a tool looked at it, `human` the club accepted it → published.
  - `history` — only the history fields (`origin`, `origin-date`, `origin-number`, `also-in`, `references`): `none` nobody looked, `ai` filled by an AI pass from sources it found (for 0001-0080, what it changed and how sure it was: [`history-review.md`](history-review.md)), `human` checked by a person against the source. `history` never decides whether a problem is published.
  - The history fields record the earliest source known to us, never a final truth: when an earlier source turns up, they change. For that reason every `references` field starts with "Earliest known appearance (to the best of our knowledge):" ("none found." when no source of the problem is known).
  - What the website shows of them: under a statement and in a PDF heading, the source by name, as a link to where it can be read (`../website-code/bank/sources.py`). The `references` line itself is never shown: it is our research record, with answers, working remarks and every page opened. The site reads two things in it:
    - **The link**: the first address of the line. Write the source first, then ` - ` and the page where it can be read (the official paper, the DOI, a scan). Copies of books put online without their publisher are not linked (`NOT_LINKED` in `sources.py`).
    - **The name**, only for a paper, a journal, a book or a historical text (the origins `paper`, `journal`, `book`, `historical`, whose tag names a kind of source, not a source): the line starts with the source as one would cite it, `L. E. Baum, M. M. Sweet, Continued Fractions of Algebraic Power Series in Characteristic 2, Ann. of Math. (2) 103 (1976), no. 3, 593-610, remark following Theorem 2, p. 598`, and the name stops at the first remark: a parenthesis that explains, a colon before a quotation, ` - `, a semicolon, a DOI. Put remarks there, after the citation. A next source starts after a semicolon with a capital letter, and its links are not the first source's. When the line does not start with a citation, the heading keeps "Research paper 1976" and the build says so (`ℹ️  sources: …`).

## The riddles (Miscellaneous)

The home page shows a riddle a day, to be done in one's head; the block's title, which does not look like a link, leads to a hidden page that lists them all. They are the riddles of a wall calendar, the *Calendrier mathématique* (Presses universitaires de Grenoble): all of 2020, the month or two of each calendar that the publisher shows online (pug.fr/extract/3996 for 2019, 4422 for 2021, 4594 for 2022, 4853 for 2024, 5003 for 2025, 5096 for 2026), the challenge of each week of 2014 to 2026 that Images des Mathématiques (CNRS) published with the authors' solution (images.math.cnrs.fr/billets/defis-du-calendrier-YYYY/), and single riddles quoted elsewhere with their day (all of January 2015 in a leaflet of Sésamath; days given by Daniel Perrin, Étienne Ghys, a forum; the day of 43 challenges of 2021 from René D.'s solutions); what we still lack is in `miscellaneous/calendrier-mathematique/missing.txt`. The statements in French are as printed; the English, the answers, the justifications and the figures were written by AI on 2026-12-05, each answer compared with the printed one or the authors' one.

In `miscellaneous/calendrier-mathematique/`, one file per riddle in `riddles/`, named after its date in the calendar: `2020-01-06.yml`, or `2016-06-d4.yml` for the 4th weekly challenge of June 2016, whose day is not known. From 2024 on a calendar marks one day's riddle as its challenge of the month: it is filed under its day like the others. Every file starts with the same two-line header:

```yaml
date: 2020-01-06       # the date in the calendar; a weekly challenge: 2016-06, week 26
review: ai             # ai, or human once a person has checked it

fr: the statement as printed
en: the statement in English (what the website shows)
answer: the answer, short
why: a sentence or two that justify it        # optional
official: the answer as the calendar prints it # optional, for checking
figure: <svg ...>...</svg>                     # optional: the drawing the statement needs
figure-alt: what the drawing shows, in words   # optional: read out to a visitor who cannot see it
hold: why it is not shown yet                  # optional: a riddle on hold stays here, off the website
```

The texts that open the months are in `texts/`, one file per month (`2020-01.txt`), kept for a later page: the same header (`date: 2020-01`), then the French as printed (its title, then its paragraphs), a line `---`, and the English in the same way.

- Text is plain, with `^{...}` for an exponent and `_{...}` for an index. A figure is one `<svg>` of plain shapes, `stroke="currentColor"`, with no style or colour of its own (`class="shade"` for what the calendar shades): the website colours it in both themes.
- A riddle is shown as soon as it has no `hold:`. A riddle that a calendar prints again in a later year is kept once only. To check the files: `python3 -m bank.riddles` in `website-code/` (the build runs the same check and stops on an error).
- Which riddle a day gets is not chosen by anyone: the build mixes them once and for all, and the page takes the one whose turn it is (`website-code/bank/riddles.py`, `site/static/js/riddle.js`).

## The club's own competitions

A competition that the club sets itself is a folder, `competitions/<date>-<name>/` (`competitions/2026-12-09-combinatorics-cup/`), with two kinds of files, none of which has a preamble. To add one, copy `templates/competition.tex` for its own file and `templates/problem.tex` for each problem:

- **Its problems, one file each**: `0001-<title>.tex`, `0002-<title>.tex`, ..., numbered in the paper's order and written exactly like a problem of the bank: the same header (`title`, `area`, `methods`, `difficulty`, `review`, `origin`, ...), the same `problem` and `solution` blocks, the same validator. So each one is worked on alone, as a bank problem is: its review, its methods, where it comes from.
- **Its own file**, `<name>.tex` (`combinatorics-cup.tex`), named after its title:

```latex
% title:          Combinatorics Cup
% line:           What the website's Events page says of the competition, in a sentence.
\begin{instructions}
    The lines under the paper's title: what to give, how it is marked.
\end{instructions}
```

These problems are **not** problems of the bank: they are not in `problems/` and not on the website's Problems page, and none of their fields is shown on the website. The fields are for the repository. One enters the bank like any other problem, as a file of `problems/`.

- The page of a paper is `paper.tex`, put around a competition as `preview.tex` is around a problem: the shared `preamble.tex`, the margins, the masthead with the club's seal (`../association-documents/logo/logo.pdf`), the title and the day, the numbers of the problems. Change the look of the papers there, once for all of them.
- In VS Code, saving the competition's own file shows the whole paper, with the solutions, next to it; saving one of its problems shows that problem, as for a bank problem. In a terminal: `python3 -m bank.competitions` in `website-code/` checks everything, compiles the paper and the paper with all its solutions, and says where the PDFs are.
- On the website nothing is compiled in advance: on the Events page, a click on "Paper" makes the paper in the visitor's browser, with the engine that makes the PDFs of the Problems page, and "Solutions" makes the paper with its solutions. A solution is shown by the bank's rule: once its problem says `review: human`. Until then it is not on the website at all, and the paper with the solutions says of it "This solution is not published yet: it is waiting for its review."; "Solutions" appears with the first reviewed problem.

## Rules

- Statements and solutions are written by humans. Tools may only fill header fields. (Exception, decided by Antoine on 2026-09-29: statements, and solutions when he asks for them, may be written by AI; such files say so in a `% AI-WRITTEN, NEEDS HUMAN REVIEW` comment under the header and keep `review: none` until a person has checked them. A shared result has no header: the comment is at the top of its file, and the result is checked before any problem citing it gets `review: human`.)
- IDs are sequential integers without meaning, given automatically after the merge; they never change and are never reused.
- Every header field except `area` may be empty; an empty field never breaks anything.
- The repository is public: every file here (unreviewed problems and their solutions, `known-errors.md`, `history-review.md`) can be read on GitHub, and stays in the history, whatever the website shows of a problem (see "Improve a problem, review"). The website leaves out every line of a statement, a solution or a shared result that holds only a `%` comment: a working note on a line of its own stays in its file (one written after other text on its line, or in a `comment` environment, is published).
- The ID never appears on the website (list, search, PDFs); it only names the file.
