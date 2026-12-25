// The Propose page redoes in the browser what CI does in Python.  Both sides are run on the same input: a file the
// page writes passes the Python validator with the same fields, an invalid draft fails both, and kebab, the BibTeX
// parser, the entry formatter and the citation resolver give identical results.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import * as S from '../../site/static/js/bank-search.js';
import * as P from '../../site/static/js/bank-propose.js';
import * as T from '../../site/static/js/bank-tex.js';
import { pageData } from '../lib/page-data.mjs';

const ROOT = new URL('../../', import.meta.url).pathname;
const PROPOSE = ROOT + 'site/propose.html';           // the built page: the tags it checks a draft against, in its propose-data
const BIB = ROOT + '../problem-bank/references.bib';
const PRICE = 'It costs $5.';

const PY = String.raw`
import json, os, sys, tempfile
sys.path.insert(0, os.getcwd())
from bank import paths, problems as P
from bank import appendix as A
from bank.bib import format_entry, parse_bib, parse_bib_entries
from bank.stitch import find_figures, label_refs, resolve_citations, split_body
from bank.tags import load_tags
req = json.load(sys.stdin)
out = {}
out["kebab"] = [P.kebab(t) for t in req.get("kebab", [])]
out["bib"] = [parse_bib_entries(t) for t in req.get("bib", [])]
out["format"] = [format_entry(e) for e in req.get("format", [])]
out["cite"] = [list(resolve_citations(s, sol, bib)) for s, sol, bib in req.get("cite", [])]
out["unprintable"] = [P.unprintable(t) for t in req.get("unprintable", [])]
out["mask"] = [P.mask_comments(t) for t in req.get("mask", [])]
out["labels"] = [[label_refs(t)[0], [list(r) for r in label_refs(t)[1]]] for t in req.get("labels", [])]
out["figures"] = [[list(f) for f in find_figures(t)] for t in req.get("figures", [])]
out["dates"] = [P._valid_date(t) for t in req.get("dates", [])]
out["cited"] = [A.cited_names(t) for t in req.get("cited", [])]
out["malformed"] = [[list(x) for x in A.malformed_refs(t)] for t in req.get("cited", [])]
out["citations"] = [[list(x) for x in A.citations(t)] for t in req.get("cited", [])]
files = []
if req.get("files"):
    tags, keys = load_tags(paths.TAGS_FILE), set(parse_bib(paths.BIB_FILE))
    names = None if req.get("appendix") is None else \
        {r["name"]: set(r.get("labels", [])) | {A.LABEL_PREFIX + r["name"]} for r in req["appendix"]}
    with tempfile.TemporaryDirectory() as d:
        for name, text in req["files"]:
            path = os.path.join(d, name)
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
            p = P.parse_problem_file(path)
            P.validate(p, tags, keys, names)
            st, so = split_body(p["body"])
            files.append({"errors": [m for _, m in p["errors"]], "new": p["new"], "title": p["title"], "area": p["area"],
                          "methods": p["methods"], "difficulty": p["difficulty"], "origin": p["origin"], "originDate": p["origin_date"],
                          "originNumber": p["origin_number"], "references": p["references"], "review": p["review"], "history": p["history"],
                          "statement": st, "solution": so, "bibKeys": [k for k, _ in p["bib_entries"]], "label": P.origin_label(p, tags)})
out["files"] = files
print(json.dumps(out, ensure_ascii=False))
`;

function python(req) {
  const r = spawnSync('python3', ['-c', PY], { cwd: ROOT, input: JSON.stringify(req), encoding: 'utf8', maxBuffer: 64 * 1024 * 1024 });
  assert.equal(r.status, 0, r.stderr);
  return JSON.parse(r.stdout);
}

test('kebab: JS == Python (with the transliteration table: ß, æ, ø, œ, ł, Greek letters…)', () => {
  const titles = ["Simon's favourite factoring trick", 'Sudakov & Milojević, 2 planets!', '  Hello   World ', 'Théorème de Fermat’s',
    'Straße über Öl', 'x^2 + y^2 = z^2', 'Ǆemal İstanbul', '1+1=2', '', '!!!', 'Untitled problem',
    'ÆØÅ æøå Œœ', 'Σ-algebras and π', 'µ-law', 'π and e', 'φ and e', 'αβγ', 'Łódź, Đakovo, Þórr', 'ẞ ı ŋ ħ ŧ ĸ ð', 'ϑ ϕ ϖ ϱ ϵ ς', 'Ἀλφα ΆΩ ΣΑΣ',
    Object.keys(P.TRANSLIT).join(' '), Object.keys(P.TRANSLIT).join('').toUpperCase()];
  // the same table must be in bank/problems.py::kebab, or CI refuses the file names the page writes
  assert.deepEqual(titles.map(P.kebab), python({ kebab: titles }).kebab, 'bank/problems.py::kebab must use the same transliteration table');
});

test('BibTeX parser: JS == Python (references.bib and awkward input)', () => {
  const texts = [readFileSync(BIB, 'utf8'),
    '@article{a, title = {Nested {braces} here}, year = 2020, author = "Doe, J. and Roe, R."}',
    'stray text @comment{ignored} @misc{nokey} @book{b, title={Unclosed quote}, note = "never closed}',
    '@ARTICLE{ c , Title={X},\n\n  pages = 1--2 ,}  @string{s = "x"} @preamble{"p"} @@@ @misc{d,title={é ü}}',
    '@misc{e, title}', '@misc{f, = {x}}', '@misc{g, title = }', '', 'no entries at all',
    // whitespace that JS and Python disagree on (JS \\s has U+FEFF, Python's has U+001C-U+001F and U+0085)
    '@misc{k\ufeff, title={a\ufeffb}} @misc{\u001ck\u001d\u001e\u001f, title = {x\u0085y}, year\u001f=\u001f2020\u001f, note = z\ufeff}',
    '@misc\u001f{a, title={t}} @misc\ufeff{b, title={t}} @misc{c,\u0085author = {Doe, Jane\u001fand\u001fRoe, R.}}'];
  const py = python({ bib: texts }).bib;
  texts.forEach((t, i) => assert.deepEqual(T.parseBibEntries(t), py[i], `text ${i}`));
});

test('entry formatter: JS == Python on every entry of references.bib and edge cases', () => {
  const entries = T.parseBibEntries(readFileSync(BIB, 'utf8')).map(([, f]) => f);
  entries.push({ title: 'k' }, { title: 'Springer chapter', doi: '10.1007/978-3-642-15546-8_7' }, { title: 'On a theorem of {Euler}' },
    { title: '{{Protected}}' }, { title: '{A} and {B}' }, { title: '}{' }, { author: 'A and B and C', title: '{T}', journal: 'J', volume: '1', number: '2', year: '3', pages: '4--5' },
    { eprint: '1234.5678', archiveprefix: 'arXiv', url: 'https://x.y', note: 'see arXiv' }, { publisher: 'P', howpublished: 'H', note: 'N' }, {},
    // one page (p.) or several (pp.)
    { journal: 'J', pages: '119' }, { journal: 'J', pages: '241–246' }, { journal: 'J', pages: '3, 7' }, { journal: 'J', pages: '12+' });
  assert.ok(entries.length >= 9);
  assert.deepEqual(entries.map(T.formatEntry), python({ format: entries }).format);
});

test('printable characters of titles / origin numbers: JS == Python on every code point up to U+33FF', () => {
  const chunks = [];
  for (let c = 0; c < 0x3400; c += 256) chunks.push(Array.from({ length: 256 }, (_, i) => String.fromCodePoint(c + i)).join(''));
  chunks.push('√2 ≤ π^2 😀 Ωmega φ – … € ‰ ′');
  assert.deepEqual(chunks.map(t => P.unprintable(t)), python({ unprintable: chunks }).unprintable);
});

test('citation resolver: JS == Python', () => {
  const bib = Object.fromEntries(T.parseBibEntries(readFileSync(BIB, 'utf8')));
  const cases = [
    ['See \\cite{solomon1967Hurwitz} and \\parencite[p.~3]{sato1972algebraic, solomon1967Hurwitz}.', 'Also \\textcite[see][12]{missing,sato1972algebraic}.\n\\printbibliography\nEnd.', bib],
    ['No citations.', null, bib],
    ['\\cite[]{a}\n  \\nocite{*}\n\\cite{b}', 'Only \\cite{c} here.  ', {}],
    ['Text', 'Sol \\cite{x}', { x: { title: 'X' } }],
    ['\\cite{a\u001f, \ufeffb} \\cite[\u0085p. 2\u001f]{a}\u001f\u0085', null, { a: { author: 'X\u0085and\u0085Y', title: 'A' } }],
    // the optional notes are bounded to 300 characters on both sides (many unclosed \cite[ would be quadratic)
    ['\\cite[' + 'n'.repeat(300) + ']{a} \\cite[' + 'n'.repeat(301) + ']{b} \\cite[x \\cite[y]{c}', null, {}],
    // \cite* and the spaces TeX allows; \citeauthor & co. are not resolved (the validator refuses them)
    ['\\cite*{a} \\cite [p.~3] {b} \\parencite\n[see][12]\n{a,c} \\citeauthor{a} \\cite*[x]{d}', 'Sol \\textcite *{e} \\footcite{a}', { a: { title: 'A' } }],
  ];
  const py = python({ cite: cases }).cite;
  cases.forEach(([st, so, b], i) => {
    const js = T.resolveCitations(st, so, b);
    assert.deepEqual([js.statement, js.solution, js.count], py[i], `case ${i}`);
  });
});

test('comments, labels, figures and dates: JS == Python', () => {
  const texts = ['a % c\n50\\% b %x\n\\\\% y\n%z', '\\\\\\% odd, \\\\\\\\% even\n%% two\n\\%%', '', 'no comment', '%\n%\n', 'x%',
    '% \\begin{tikzpicture}\n\\begin{tikzpicture}\\draw (0,0) -- (1,1); % \\end{tikzpicture}\n\\end{tikzpicture} \\begin{tikzcd}A\\end{tikzcd}',
    '\\label{a} \\ref {a,b} \\labelcref[lemma]{c} \\crefrange{x}{y} \\Crefrange * {x} {z} \\hyperref [z, w]{t} \\label[t] {d} \\eqref*{e}\n\\hypertarget{h}{H} \\hyperlink{h}{H} \\label{a} \\cref{ a ,\u001fb}'];
  const py = python({ mask: texts, labels: texts, figures: texts });
  assert.deepEqual(texts.map(T.maskComments), py.mask);
  assert.deepEqual(texts.map(t => { const r = T.labelRefs(t); return [{ ...r.targets }, r.refs]; }), py.labels);
  assert.deepEqual(texts.map(T.findFigures), py.figures);
  const dates = ['1989', '1989-12', '1989-12-02', '2024-02-29', '2023-02-29', '0000', '0000-01', '0001', '0050-01-31', '0099-12-31', '9999-12-31',
    '1989-00', '1989-13', '1989-1-2', '89', '1989/12', '１９８９', '1989-12-02T00', ' 1989', '1989-12-32', '2000-02-30'];
  assert.deepEqual(dates.map(P.validDate), python({ dates }).dates);
});

test('files made by the page pass the Python validator with the same fields; invalid drafts fail both', (t) => {
  if (!existsSync(PROPOSE)) { t.skip('site/propose.html not built'); return; }
  const cat = S.buildCatalogue(pageData(PROPOSE, 'propose-data').tags);
  const bibKeys = T.parseBibEntries(readFileSync(BIB, 'utf8')).map(([k]) => k);
  const base = { ...P.emptyDraft(), statement: 'Prove that \\( 1+1=2 \\).', area: ['primes'] };
  const good = [
    base,
    { ...base, title: 'Sum of two cubes', statement: 'Show \\cite{solomon1967Hurwitz} and \\cite{own}:\n\\begin{tikzpicture}\n\\draw (0,0) -- (1,1);\n\\end{tikzpicture}\n50\\% done.',
      solution: '\n\nBy induction \\cite[p.~2]{own}.\n\n  \n', area: ['primes', 'divisibility'], methods: ['induction', 'pigeonhole'], difficulty: 'medium',
      origin: 'putnam', originDate: '1989-12-02', originNumber: 'A3', references: 'https://example.org/a\nKalva, Putnam 1989', bibtex: '@article{own,\n  author = {Doe, Jane},\n  title = {Own},\n  year = {2020},\n}' },
    { ...base, title: 'Théorème de Fermat’s', originDate: '2001' },
    { ...base, origin: 'imo', originDate: '1959', originNumber: '1' }, { ...base, origin: 'imo', originDate: '2001', originNumber: '1a' },   // a bare number: Problem 1
    { ...base, title: '  spaced    out  title ', statement: '  \n% a comment line first\n\\[ x \\]\n' },
    { ...base, title: 'Euler φ sums', originNumber: 'Day 2, Problem 6', statement: 'See \\cite{b1}.', bibtex: '@misc{b1, title = {On a theorem of {Euler}}, doi = {10.1/a_b}}' },
    { ...base, title: 'Straße, Œuvre, αβγ', statement: 'See \\cite{k}.', bibtex: '@misc{k\u001f, title={x}}' },
    { ...base, originDate: '0050-01-31', statement: 'See \\cite*{own} and \\cite [p.~3] {own}.\n% \\begin{tikzpicture}\n\\begin {align*} x \\end{align*}',
      bibtex: '@misc{own, title = {Own}}' },
    { ...base, statement: 'Show (\\ref{eq}).\\begin{equation}\\label{eq} x \\end{equation}', solution: 'By \\eqref{eq} and \\cref{l}. \\label{l}' },
    { ...base, newArea: ['Graph colourings: proper ones'], newMethods: ['Zig-zag pairing', 'A % sign'] },   // a comment line for the reviewer
    { ...base, statement: 'It costs 5\\$, the sign \\( \\$ \\). % $x$ in a comment' },   // \$ is a dollar sign
    { ...base, statement: P.bankDelimiters('$f(x)=0 \\text{ for all $x$}$ and $$y \\text{ if $x$}$$') },   // a formula inside another one
  ];
  const bad = [
    { ...base, title: 'A & B' }, { ...base, title: 'one two three four five six seven' }, { ...base, originDate: '1989-13' },
    { ...base, statement: 'See \\cite{nowhere}.' }, { ...base, bibtex: '@misc{a, title={x}}\n@misc{a, title={y}}' },
    { ...base, statement: '\\tikz \\draw (0,0) -- (1,1);' }, { ...base, solution: '\\usepackage{xcolor}' }, { ...base, area: [] },
    { ...base, bibtex: 'nothing here' }, { ...base, statement: 'x\n\\end{document}' },
    { ...base, title: '√2 is irrational' }, { ...base, origin: 'putnam', originNumber: 'A^2' }, { ...base, statement: 'A \\end {problem}\\end {document}' },
    { ...base, statement: 'A\n\\bibliography{references}' }, { ...base, statement: 'x \\begin {problem} y' },
    { ...base, statement: 'See \\cite{b1}.', bibtex: '@misc{b1, title = {Why not \\usepackage{tikz}}}' },
    { ...base, statement: 'See \\cite{b1}.', bibtex: '@misc{b1, title = {Drawing with \\tikz here}}' },
    { ...base, statement: 'See \\cite{k}.', bibtex: '@misc{k\ufeff, title={x}}' },
    // what could change the other problems of a PDF or reach CI's runner (bank/problems.py::UNSAFE_TEX and co.)
    { ...base, statement: '\\def\\x{1} $\\x$' }, { ...base, solution: 'x \\let\\a\\b' }, { ...base, statement: 'x % \\gdef\\y{2}' },
    { ...base, statement: 'x \\endinput' }, { ...base, statement: '$x^^41$' }, { ...base, statement: '\\begin align x' },
    { ...base, statement: '\\newtheorem{claim}{Claim}' }, { ...base, statement: '\\input{/etc/passwd}' }, { ...base, solution: '\\includegraphics{a.png}' },
    { ...base, statement: 'Today is \\today.' }, { ...base, statement: '\\pdfuniformdeviate 10' }, { ...base, statement: '\\bankproblem{2}{X}{}{}' },
    { ...base, statement: '\\begin{problemreferences}\\refitem{1} x\\end{problemreferences}' }, { ...base, statement: '\\citeauthor{solomon1967Hurwitz}' },
    { ...base, statement: 'See \\cite{b1}.', bibtex: '@misc{b1, title = {A \\def\\z{} title}}' }, { ...base, bibtex: '@misc{b1, note = {\\citeyear{x}}}' },
    { ...base, statement: 'By Lemma \\ref{lem}.', solution: '\\begin{lemma}\\label{lem} x \\end{lemma}' },
    { ...base, originDate: '0000' }, { ...base, area: ['primes', 'primes'] },
    // mathematics in \( \) and \[ \] only
    { ...base, statement: 'Let $x$ be real.' }, { ...base, solution: '$$x = 1$$' }, { ...base, statement: 'A line\\\\$x$' },
    { ...base, statement: PRICE },
  ];
  const all = [...good, ...bad];
  const py = python({ files: all.map(d => [P.fileName(d), P.problemFile(d)]) }).files;
  good.forEach((d, i) => {
    const r = py[i];
    assert.deepEqual(P.validateDraft(d, cat, bibKeys), [], `JS accepts good draft ${i}`);
    assert.deepEqual(r.errors, [], `Python accepts good draft ${i}`);
    assert.equal(r.new, true);
    assert.deepEqual([r.title, r.area, r.methods, r.difficulty, r.origin, r.originDate, r.originNumber, r.review, r.history],
      [P.effectiveTitle(d), d.area, d.methods, d.difficulty, d.origin, d.originDate.trim(), d.originNumber.trim(), 'none', 'none']);
    assert.equal(r.label, P.originLabel(cat, d.origin, d.originDate, d.originNumber));
    assert.equal(r.statement, d.statement.replace(/^(?:[ \t]*\n)+/, '').replace(/\s+$/, ''));
    assert.equal(r.solution, d.solution.trim() ? d.solution.replace(/^(?:[ \t]*\n)+/, '').replace(/\s+$/, '') : null);
    assert.deepEqual(r.bibKeys, T.parseBibEntries(d.bibtex).map(([k]) => k));
  });
  assert.equal(py[1].references, 'https://example.org/a; Kalva, Putnam 1989');
  bad.forEach((d, i) => {
    const r = py[good.length + i];
    assert.notDeepEqual(P.validateDraft(d, cat, bibKeys), [], `JS rejects bad draft ${i}`);
    assert.notDeepEqual(r.errors, [], `Python rejects bad draft ${i}: ${P.problemFile(d)}`);
    if (d.statement === PRICE) for (const said of [P.validateDraft(d, cat, bibKeys)[0].message, r.errors[0]]) assert.match(said, /; a dollar sign is written \\\$/, 'both say how');
  });
});

test('shared results: the citation scanner is the same on both sides (\\appendixref, appendix: labels, comments, malformed calls)', () => {
  const texts = ['See \\appendixref{b-res} % \\appendixref{hidden}\n and \\eqref{appendix:a-res:eq} then \\appendixref {a-res}, \\appendixref{b-res}',
    '\\ref{appendix:c-res} \\appendixref{Bad Name} \\appendixref x \\appendixref{} \\appendixref{a--b} \\appendixrefx{y} \\hyperref[appendix:d, appendix:e-f:1]{t}',
    '\\cref{appendix:g:1,appendix:h} \\label{appendix:i:j} \\appendixref\n{k-2} \\appendixref{\u001fl}', '', 'no citation', '\\\\% \\appendixref{m} \\appendixref{n}'];
  const py = python({ cited: texts });
  assert.deepEqual(texts.map(T.citedNames), py.cited);
  assert.deepEqual(texts.map(T.malformedAppendixRefs), py.malformed);
  assert.deepEqual(texts.map(T.appendixCitations), py.citations);
});

test('shared results: drafts citing them pass or fail on both sides', (t) => {
  if (!existsSync(PROPOSE)) { t.skip('site/propose.html not built'); return; }
  const cat = S.buildCatalogue(pageData(PROPOSE, 'propose-data').tags);
  const bibKeys = T.parseBibEntries(readFileSync(BIB, 'utf8')).map(([k]) => k);
  const results = [{ name: 'cauchy-group-theorem', labels: [] }, { name: 'field-norm', labels: ['appendix:field-norm:A.2.3'] }];
  const base = { ...P.emptyDraft(), statement: 'Prove that \\( 1+1=2 \\).', area: ['primes'] };
  const good = [
    { ...base, solution: 'By Cauchy (Appendix~\\appendixref{cauchy-group-theorem}), \\appendixref{field-norm} and \\eqref{appendix:field-norm:A.2.3}.' },
    { ...base, solution: 'By \\appendixref {field-norm}. % \\appendixref{nowhere}' },
    { ...base, statement: 'Prove it. % \\appendix and \\appendixref{nowhere}', solution: 'x' },
    { ...base, solution: 'See \\hyperref[appendix:field-norm]{the norm} (\\appendixref{field-norm}).' },
    { ...base, solution: '\\newcommand{\\myref}[1]{(\\ref{#1})} By \\appendixref{field-norm}.' },
    { ...base, statement: 'Show (\\ref{eq}). \\begin{equation}\\label{eq} x \\end{equation}', solution: 'By \\eqref{eq}.' },
  ];
  const bad = [
    { ...base, statement: 'By \\appendixref{cauchy-group-theorem}.' }, { ...base, solution: 'By \\appendixref{nowhere}.' },
    { ...base, solution: 'By \\ref{appendix:nowhere:1}.' }, { ...base, solution: 'By \\appendixref{Bad Name}.' },
    { ...base, solution: 'By \\appendixref.' }, { ...base, solution: '\\appendix x' }, { ...base, statement: '\\begin{appendixitem}{T} x \\end{appendixitem}' },
    { ...base, statement: 'See \\eqref{appendix:field-norm:A.2.3}.' },
    { ...base, statement: 'See \\cite{b1}.', bibtex: '@misc{b1, title = {A}, note = {\\appendixref{field-norm}}}' },
    // a label of a result without citing the result with \appendixref (the local preview would print ??)
    { ...base, solution: 'By \\eqref{appendix:field-norm:A.2.3}.' },
    // a label the result does not set; a label named appendix:... in a problem; a reference to no label at all
    { ...base, solution: 'By \\appendixref{field-norm} and \\eqref{appendix:field-norm:nope}.' },
    { ...base, solution: '\\begin{equation}\\label{appendix:field-norm:A.2.3} x \\end{equation}' },
    { ...base, solution: 'By \\eqref{nowhere}.' }, { ...base, solution: 'By \\ref{appendix:Bad_Name}.' },
    // inside a drawing (drawn on its own, without the appendix)
    { ...base, solution: '\\begin{tikzpicture}\\node {\\appendixref{field-norm}};\\end{tikzpicture}' },
    // layout commands of the appendix
    { ...base, solution: '\\appendixitem x' }, { ...base, solution: '\\setcounter{bankappendixitem}{5}' },
  ];
  const all = [...good, ...bad];
  const py = python({ files: all.map(d => [P.fileName(d), P.problemFile(d)]), appendix: results }).files;
  good.forEach((d, i) => {
    assert.deepEqual(P.validateDraft(d, cat, bibKeys, results), [], `JS accepts good draft ${i}`);
    assert.deepEqual(py[i].errors, [], `Python accepts good draft ${i}`);
  });
  bad.forEach((d, i) => {
    assert.notDeepEqual(P.validateDraft(d, cat, bibKeys, results), [], `JS rejects bad draft ${i}`);
    assert.notDeepEqual(py[good.length + i].errors, [], `Python rejects bad draft ${i}: ${P.problemFile(d)}`);
  });
  // without the list of results (not loaded), names and labels of results are not checked, the rest is
  assert.deepEqual(P.validateDraft({ ...base, solution: 'By \\appendixref{nowhere}.' }, cat, bibKeys, null), []);
  assert.notDeepEqual(P.validateDraft({ ...base, statement: 'By \\appendixref{nowhere}.' }, cat, bibKeys, null), []);
});
