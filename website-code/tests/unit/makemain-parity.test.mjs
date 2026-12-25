// The browser (bank-compile.js::makeMain) and CI (bank/stitch.py::make_main) must write byte-identical documents,
// with the problems in the order given.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { spawnSync } from 'node:child_process';
import { appendixOrder, makeMain, makePreview, originLine, pdfInfo, pickPreview, standaloneTex, texUrl } from '../../site/static/js/bank-compile.js';

const ROOT = new URL('../../', import.meta.url).pathname;
const BODIES = ROOT + 'site/static/bank/bodies.json';

test('JS makeMain == Python make_main on the built bodies (problems / solutions / methods / figures / any order)', (t) => {
  if (!existsSync(BODIES)) { t.skip('site/static/bank/bodies.json not built'); return; }
  const bodies = JSON.parse(readFileSync(BODIES, 'utf8')).problems;
  const all = Object.keys(bodies).map(Number).sort((a, b) => a - b);
  const cases = [
    { ids: all.slice(0, 5), variant: 'problems', showMethods: false },
    { ids: all.slice(0, 5), variant: 'solutions', showMethods: false },
    { ids: all, variant: 'solutions', showMethods: true },
    { ids: all.filter(i => Object.keys(bodies[String(i).padStart(4, '0')].figures || {}).length), variant: 'solutions', showMethods: true },   // figures
    { ids: [...all.slice(0, 12)].reverse().concat(all.slice(20, 23)), variant: 'solutions', showMethods: false },   // any order, kept as given
  ];
  const appendix = JSON.parse(readFileSync(BODIES, 'utf8')).appendix || {};
  for (const c of cases) {
    if (!c.ids.length) continue;
    const args = ['-m', 'bank.stitch', 'main', '--bodies', BODIES, '--ids', c.ids.join(','), '--variant', c.variant];
    if (c.showMethods) args.push('--show-methods');
    const py = spawnSync('python3', args, { cwd: ROOT, encoding: 'utf8', maxBuffer: 64 * 1024 * 1024 });
    assert.equal(py.status, 0, py.stderr);
    const js = makeMain(bodies, c.ids, c.variant, { showMethods: c.showMethods, appendix });
    assert.equal(js, py.stdout, `mismatch for ${JSON.stringify({ ...c, ids: c.ids.length })}`);
  }
});

// Synthetic data: runs without a build.
test('JS makeMain == Python make_main with shared results (order, closure, cycles, missing names, problems-only PDFs)', () => {
  const body = (i, cites, solution = `Sol ${i} \\appendixref{x}`) => ({ id: String(i).padStart(4, '0'), title: `T${i} & co`, origin: '', status: '',
    methods: [], statement: `S${i}`, solution, cites, figures: {} });
  const bodies = { '0001': body(1, ['c-res', 'gone']), '0002': body(2, ['b-res'], null), '0003': body(3, ['a-res', 'c-res']), '0004': body(4, []) };
  const res = (name, cites, title = name) => ({ name, title, text: `Text of ${name}.`, cites, figures: {} });
  const appendix = { 'a-res': res('a-res', ['b-res'], 'A_1 & 50%'), 'b-res': res('b-res', ['a-res']), 'c-res': res('c-res', []), 'd-res': res('d-res', ['a-res']) };
  assert.deepEqual(appendixOrder([bodies['0001'], bodies['0002'], bodies['0003']], appendix), ['c-res', 'a-res', 'b-res']);
  const dir = mkdtempSync(join(tmpdir(), 'bank-appendix-'));
  try {
    const file = join(dir, 'bodies.json');
    writeFileSync(file, JSON.stringify({ build: 'x', problems: bodies, appendix }));
    const cases = [[[1, 2, 3], 'solutions'], [[3, 1], 'solutions'], [[2, 4], 'solutions'], [[1, 2, 3], 'problems'], [[4], 'solutions']];
    for (const [ids, variant] of cases) {
      const py = spawnSync('python3', ['-m', 'bank.stitch', 'main', '--bodies', file, '--ids', ids.join(','), '--variant', variant],
        { cwd: ROOT, encoding: 'utf8' });
      assert.equal(py.status, 0, py.stderr);
      assert.equal(makeMain(bodies, ids, variant, { appendix }), py.stdout, `mismatch for ${ids} ${variant}`);
    }
    const tex = makeMain(bodies, [3, 1], 'solutions', { appendix });
    assert.ok(tex.includes('\\bankappendix\n\\bankappendixitem{a-res}\n\\begin{appendixitem}{A\\_1 \\& 50\\%}\nText of a-res.\n\\end{appendixitem}\n'
      + '\\bankappendixitem{c-res}\n'), tex);
    assert.equal(makeMain(bodies, [1, 3], 'problems', { appendix }), makeMain(bodies, [1, 3], 'problems'));
    assert.equal(makeMain(bodies, [2, 4], 'solutions', { appendix }), makeMain(bodies, [2, 4], 'solutions'));
  } finally { rmSync(dir, { recursive: true, force: true }); }
});

// The line under a heading: the origin, its link, the note of a proposed problem.  Synthetic data too.
test('JS originLine / texUrl == Python origin_line / tex_url (links with every character TeX would read, notes)', () => {
  const urls = ['https://www.imc-math.org.uk/?year=2014&item=problems', 'https://klasirane.com/api/OLI/3-%D0%9D%D0%B0/2025/9-12%20кл/sol',
    'https://isl.stanford.edu/~cover/papers/paper73.pdf', 'https://en.wikipedia.org/wiki/Fermat_point_(geometry)#History',
    'https://x.org/a b~c^d{e}\\f$g\'h(i)j"k<l>m|n`o%20p%zq#r&s_t?u=кл;v[1]@!*+,=é€𝔽'];
  const body = (i, extra) => ({ id: String(i).padStart(4, '0'), title: `T${i}`, origin: '', status: '', methods: [], statement: `S${i}`, solution: null, cites: [], figures: {}, ...extra });
  const bodies = { '0001': body(1, { origin: 'IMC 2014, Day 1, Problem 4', link: urls[0] }),
    '0002': body(2, { origin: 'A. Ivić & Ž. Mijajlović, On Kurepa’s problems, 19–28', link: urls[1], note: 'proposed, not reviewed yet' }),
    '0003': body(3, { note: 'proposed, not reviewed yet' }), '0004': body(4, { origin: 'Folklore 2002' }), '0005': body(5, { link: urls[2] }),
    '0006': body(6, { origin: 'T. M. Cover, ‘Pick the largest number’, 100% & #1_a', link: urls[4] }) };
  const dir = mkdtempSync(join(tmpdir(), 'bank-origin-'));
  try {
    const file = join(dir, 'bodies.json');
    writeFileSync(file, JSON.stringify({ build: 'x', problems: bodies, appendix: {} }));
    const py = spawnSync('python3', ['-m', 'bank.stitch', 'main', '--bodies', file, '--ids', '1,2,3,4,5,6', '--variant', 'problems'], { cwd: ROOT, encoding: 'utf8' });
    assert.equal(py.status, 0, py.stderr);
    const js = makeMain(bodies, [1, 2, 3, 4, 5, 6], 'problems');
    assert.equal(js, py.stdout);
    assert.ok(js.includes('\\bankproblem{1}{T1}{\\href{https://www.imc-math.org.uk/?year=2014\\&item=problems}{IMC 2014, Day 1, Problem 4}}{0001}\n'), js);
    assert.ok(js.includes('{\\href{https://klasirane.com/api/OLI/3-\\%D0\\%9D\\%D0\\%B0/2025/9-12\\%20\\%D0\\%BA\\%D0\\%BB/sol}{A. Ivić \\& Ž. Mijajlović, On Kurepa’s problems, 19–28}; proposed, not reviewed yet}{0002}\n'), js);
    assert.ok(js.includes('\\bankproblem{3}{T3}{Proposed, not reviewed yet}{0003}\n') && js.includes('\\bankproblem{4}{T4}{Folklore 2002}{0004}\n'), js);
    assert.ok(js.includes('\\bankproblem{5}{T5}{}{0005}\n'), 'a link with nothing to name it is not printed');
    const tex = spawnSync('python3', ['-c', 'import json, sys\nfrom bank.sources import tex_url\nprint(json.dumps([tex_url(u) for u in json.load(sys.stdin)]))'],
      { cwd: ROOT, encoding: 'utf8', input: JSON.stringify(urls) });
    assert.equal(tex.status, 0, tex.stderr);
    assert.deepEqual(urls.map(texUrl), JSON.parse(tex.stdout));
    for (const u of urls.map(texUrl)) assert.match(u, /^[A-Za-z0-9\-._:/?[\]@!*+,;=\\%#&]+$/, 'only characters a heading can hold');
    assert.equal(texUrl(urls[2]), 'https://isl.stanford.edu/\\%7Ecover/papers/paper73.pdf');
    assert.equal(originLine({ origin: 'x' }), 'x');
    assert.equal(originLine({}), '');
  } finally { rmSync(dir, { recursive: true, force: true }); }
});

// The PDF's Title and Author: the line that sets them, and the names of the two PDFs of the Problems page.
test('JS pdfInfo == Python pdf_info (whatever a title holds); a problem set is named as on its cover', () => {
  const titles = ['Problems', 'Sum of two cubes', 'Erdős & Rényi, 100% of α = (x_1) #2 $', 'x}, pdfauthor={y}', 'a\\b ~c^d \\& e', '\\input{x}%', '', 'é€𝔽 中文 😀', '  two  spaces '];
  const py = spawnSync('python3', ['-c', 'import json, sys\nfrom bank.stitch import pdf_info\nprint(json.dumps([pdf_info(t) for t in json.load(sys.stdin)]))'],
    { cwd: ROOT, encoding: 'utf8', input: JSON.stringify(titles) });
  assert.equal(py.status, 0, py.stderr);
  assert.deepEqual(titles.map(pdfInfo), JSON.parse(py.stdout));
  const AUTHOR = ',pdfauthor={Math Olympiad Club at ETHZ}}';
  for (const line of titles.map(pdfInfo)) {
    assert.ok(line.startsWith('\\hypersetup{pdftitle={') && line.endsWith('}' + AUTHOR), line);
    assert.doesNotMatch(line.slice('\\hypersetup{pdftitle={'.length, -AUTHOR.length - 1), /[{}~^]|\\(?![&%$#_])|(^|[^\\])[&%$#_]/, 'nothing left that TeX would read');
  }
  assert.equal(pdfInfo(titles[2]), '\\hypersetup{pdftitle={Erdős \\& Rényi, 100\\% of α = (x\\_1) \\#2 \\$}' + AUTHOR);
  assert.equal(pdfInfo(titles[3]), '\\hypersetup{pdftitle={x, pdfauthor=y}' + AUTHOR);
  const body = { id: '0042', title: 'T', origin: '', status: '', methods: [], statement: 'S', solution: 'Sol', cites: [], figures: {} };
  for (const [variant, name] of [['problems', 'Problems'], ['solutions', 'Problems and solutions']]) {
    const lines = makeMain({ '0042': body }, [42], variant).split('\n');
    assert.equal(lines[0], '\\begin{document}');
    assert.equal(lines[1], `\\hypersetup{pdftitle={${name}}${AUTHOR}`, 'before the first page, and without the problems\' numbers');
    assert.ok(lines.includes(`{\\LARGE ${name}}\\\\[4ex]`), 'the title is the cover\'s line');
  }
});

// "Download .tex": the document that is compiled, after its preamble; only the problems' names in it are others.
test('standaloneTex: headings, labels and drawings give a problem its number in the PDF, never its ID', () => {
  const body = (id, statement, solution, cites = []) => ({ id, title: `T${Number(id)}`, origin: 'Rome 0070', status: '', methods: [], statement, solution, cites, figures: {} });
  const bodies = { '0070': body('0070', '0070 \\label{p0070:a} \\cref{p0070:a,p0070:b} \\hyperref[p0070:a]{p}', '\\crefrange{p0070:a}{p0070:b} \\appendixref{r}', ['r']),
    '0049': body('0049', '\\includegraphics{fig0049-1.pdf} \\url{https://x.org/p0049:1/fig0049-1.pdf}', '\\ref{p0049:0070} \\includegraphics{fig0049-2.pdf} p0070:a') };
  const appendix = { r: { title: 'R', text: '\\label{a-r:x} \\includegraphics{figa-r-1.pdf} \\ref{a-r:x}', cites: [], figures: {} } };
  const main = makeMain(bodies, [70, 49], 'solutions', { appendix }), tex = standaloneTex(main, '% p0070:a');
  const head = '\\documentclass[11pt]{article}\n\\def\\BankStitched{}\n% ---- preamble.tex (inlined) ----\n% p0070:a\n% ---- end of preamble ----\n';
  assert.ok(tex.startsWith(head));
  const before = main.split('\n'), after = tex.slice(head.length).split('\n');
  assert.equal(after.length, before.length);
  assert.deepEqual(after.filter((line, i) => line !== before[i]), [
    '\\bankproblem{1}{T70}{Rome 0070}{1}',
    '0070 \\label{p1:a} \\cref{p1:a,p1:b} \\hyperref[p1:a]{p}',
    '\\crefrange{p1:a}{p1:b} \\appendixref{r}',
    '\\bankproblem{2}{T49}{Rome 0070}{2}',
    '\\includegraphics{fig2-1.pdf} \\url{https://x.org/p0049:1/fig0049-1.pdf}',
    '\\ref{p2:0070} \\includegraphics{fig2-2.pdf} p0070:a']);
  assert.equal(standaloneTex(main, '% p0070:a'), tex, 'the same set, the same file');
});

test('standaloneTex on the built bodies: no ID left, and as many labels as before', (t) => {
  if (!existsSync(BODIES)) { t.skip('site/static/bank/bodies.json not built'); return; }
  const { problems, appendix } = JSON.parse(readFileSync(BODIES, 'utf8'));
  const main = makeMain(problems, Object.keys(problems).map(Number).reverse(), 'solutions', { appendix }), tex = standaloneTex(main);
  const names = s => new Set(s.match(/\\label\{[^}]*\}|\\includegraphics\{[^}]*\}/g)).size;
  assert.doesNotMatch(tex, /p\d{4}:|fig\d{4}-|^\\bankproblem.*\{\d{4}\}$/m);
  assert.equal(names(tex), names(main));
});

// The Problems page's previews: the build typesets every statement in advance (make_previews) from the head and the
// page that the browser's makePreview writes.
test('JS makePreview == Python make_preview (the sheets\' measure and narrower ones)', (t) => {
  if (!existsSync(BODIES)) { t.skip('site/static/bank/bodies.json not built'); return; }
  const bodies = JSON.parse(readFileSync(BODIES, 'utf8')).problems;
  const ids = Object.keys(bodies).map(Number).sort((a, b) => a - b);
  const withFigure = ids.find(i => Object.keys(bodies[String(i).padStart(4, '0')].figures || {}).length);
  for (const [id, width] of [[ids[0], null], [ids[1], 200], [ids[ids.length - 1], 150], [withFigure, 241.27]]) {
    if (id === undefined) continue;
    const args = ['-m', 'bank.stitch', 'preview', '--bodies', BODIES, '--id', String(id), ...(width ? ['--width', String(width)] : [])];
    const py = spawnSync('python3', args, { cwd: ROOT, encoding: 'utf8' });
    assert.equal(py.status, 0, py.stderr);
    assert.equal(makePreview(bodies, id, { width }), py.stdout, `problem ${id} at ${width || 'the sheets\''} measure`);
  }
});

test('pickPreview: the measure nearest in proportion, the statement\'s page, how much to fill', () => {
  const previews = { ids: [1, 4, 9], measures: [150, 165, 181.5, 426.79].map(pt => ({ pt, url: `p${pt}.pdf` })) };
  assert.deepEqual(pickPreview(previews, 4, 160), { url: 'p165.pdf', page: 2, pt: 165, fill: 160 / 165 });
  assert.deepEqual(pickPreview(previews, '9', 426.79), { url: 'p426.79.pdf', page: 3, pt: 426.79, fill: 1 });
  assert.equal(pickPreview(previews, 1, 152).pt, 150);
  assert.equal(pickPreview(previews, 1, 250).pt, 181.5, 'nearest in proportion: 250 / 181.5 < 426.79 / 250');
  assert.equal(pickPreview(previews, 1, 300).pt, 426.79, '426.79 / 300 < 300 / 181.5');
  assert.equal(pickPreview(previews, 2, 200), null, 'a statement the build left out: typeset in the browser');
  assert.equal(pickPreview(null, 1, 200), null);
  assert.equal(pickPreview({ ids: [1], measures: [] }, 1, 200), null);
});
