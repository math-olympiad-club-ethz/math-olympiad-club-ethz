/* bank-propose.js — the Propose page's logic: a draft (what the form holds) becomes the problem file
   problem-bank/problems/new-<title>.tex, is checked with the same rules as bank/problems.py::validate (change both:
   tests/unit/propose-parity.test.mjs), and is turned into the document the live preview compiles.  Pure, no DOM.
   draft = {title, statement, solution, area: [slugs], methods: [slugs], newArea: [names], newMethods: [names], difficulty,
            origin, originDate, originNumber, references, bibtex}     (strings; all but statement + one area may be blank)
   The page also keeps, outside the file: `from` (the line "Where is it from?", parseOrigin below), `note` (a file of
   its own), newAreaUnder (name -> the slug of its parent topic) and newMethodsUnder (name -> the group). */
// Imports carry this file's ?v=<build> (a relative import does not inherit it): modules of two deploys never mix.
const V = new URL(import.meta.url).search;
const [{ appendixOrder, pdfInfo, texEscape }, { APPENDIX_LABEL_PREFIX, CITE_RE, DROP_RE, appendixCitations, citeKeys, citedNames, findFigures,
  labelRefs, malformedAppendixRefs, maskComments, parseBibEntries, parseBibText, placeholderFigures, pyStrip, refName,
  resolveCitations }] = await Promise.all([import(`./bank-compile.js${V}`), import(`./bank-tex.js${V}`)]);

const UNTITLED = 'Untitled problem';            // bank/problems.py::UNTITLED
const MAX_TITLE_WORDS = 6;
const TITLE_FORBIDDEN = '\\&%#{}~^_$';
const DIFFICULTIES = ['easy', 'medium', 'hard', 'extreme'];

export function emptyDraft() {
  return { title: '', statement: '', solution: '', area: [], methods: [], newArea: [], newMethods: [], difficulty: '', origin: '',
    originDate: '', originNumber: '', references: '', bibtex: '' };
}

/* Lowercase letters that NFKD does not reduce to ASCII: spelled out, so that they do not vanish from file names.
   Same table as bank/problems.py::TRANSLIT (applied after NFKD and lowercasing, so Æ, ẞ, Σ, ά, µ are covered too). */
export const TRANSLIT = {"ß": "ss", "æ": "ae", "œ": "oe", "ø": "o", "ł": "l", "đ": "d", "ð": "d", "þ": "th", "ı": "i", "ħ": "h",
  "ŧ": "t", "ŋ": "ng", "ĸ": "k", "α": "alpha", "β": "beta", "γ": "gamma", "δ": "delta", "ε": "epsilon", "ζ": "zeta",
  "η": "eta", "θ": "theta", "ι": "iota", "κ": "kappa", "λ": "lambda", "μ": "mu", "ν": "nu", "ξ": "xi", "ο": "omicron",
  "π": "pi", "ρ": "rho", "ς": "sigma", "σ": "sigma", "τ": "tau", "υ": "upsilon", "φ": "phi", "χ": "chi", "ψ": "psi",
  "ω": "omega"};

/* Title -> file-name slug.  Mirrors bank/problems.py::kebab. */
export function kebab(title) {
  return [...String(title || '').normalize('NFKD').replace(/\p{Mn}/gu, '').toLowerCase()].map(c => TRANSLIT[c] || c).join('')
    .replace(/['’]/g, '').replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '');
}

const oneLine = s => String(s || '').replace(/\s+/g, ' ').trim();
export const effectiveTitle = draft => oneLine(draft.title) || UNTITLED;
const slug = draft => kebab(effectiveTitle(draft)) || 'untitled-problem';
export const fileName = draft => `new-${slug(draft)}.tex`;
/* Its PDF and the proposer's note: the same name, without new- (a person opens these). */
export const pdfName = draft => `${slug(draft)}.pdf`;
export const noteName = draft => `${slug(draft)}-note.txt`;

/* Text of a LaTeX box as it goes into the file: no leading blank lines, no trailing whitespace. */
const block = s => String(s || '').replace(/\r\n?/g, '\n').replace(/^(?:[ \t]*\n)+/, '').replace(/\s+$/, '');
/* References: one line in the header; the lines of the box are joined with "; ". */
const refsLine = s => String(s || '').split(/\r?\n/).map(oneLine).filter(Boolean).join('; ');

/* Human-readable origin, "Putnam 1989, A3"; a bare number reads as one, "IMO 1959, Problem 1".  Mirrors
   bank/problems.py::origin_label. */
export function originLabel(cat, origin, originDate, originNumber) {
  if (!origin) return '';
  const t = cat.byType.origin.get(origin);
  let s = [t ? t.name : origin, ...(originDate ? [originDate.slice(0, 4)] : [])].join(' ');
  if (originNumber) { const number = String(originNumber).trim(); s += /^[0-9]+$/.test(number) ? `, Problem ${number}` : `, ${number}`; }
  return s;
}

/* ------------------------------------------------------------------ the file */

const header = (key, value) => (value ? `% ${key}:`.padEnd(18) + value : `% ${key}:`);

/* Tags the proposer asks for that are not in tags.yml yet go into the file as one plain comment line of the header,
   which the validator skips (it does not look like "% key:"), for the reviewer to add to tags.yml. */
export const MAX_NEW_TAG = 60;
export const newTagName = s => oneLine(s).replace(/"/g, "'");
function newTagsLine(d) {
  const under = d.newAreaUnder || {}, group = d.newMethodsUnder || {};
  const parts = [...d.newArea.map(n => `area "${newTagName(n)}"${under[n] ? ` under ${under[n]}` : ''}`),
    ...d.newMethods.map(n => `method "${newTagName(n)}"${group[n] ? ` in "${newTagName(group[n])}"` : ''}`)];
  return parts.length ? `% Proposed new tags, not in tags.yml yet: ${parts.join('; ')}` : '';
}

/* The problem file, in the layout of problem-bank/templates/problem.tex.  Blank fields stay blank; no solution = no block. */
export function problemFile(draft) {
  const d = { ...emptyDraft(), ...draft }, newTags = newTagsLine(d);
  const lines = [
    header('title', effectiveTitle(d)),
    header('area', d.area.join(', ')),
    header('methods', d.methods.join(', ')),
    ...(newTags ? [newTags] : []),
    header('difficulty', d.difficulty),
    header('difficulty-ai', ''),
    header('status', ''),
    header('review', 'none'),
    '% --- history: all optional, leave EMPTY if unknown ---',
    header('origin', d.origin),
    header('origin-date', oneLine(d.originDate)),
    header('origin-number', oneLine(d.originNumber)),
    header('also-in', ''),
    header('references', refsLine(d.references)),
    header('history', 'none'),
    '\\begin{problem}', block(d.statement), '\\end{problem}',
  ];
  if (block(d.solution)) lines.push('\\begin{solution}', block(d.solution), '\\end{solution}');
  if (block(d.bibtex)) lines.push('\\begin{bibentries}', block(d.bibtex), '\\end{bibentries}');
  return lines.join('\n') + '\n';
}

/* ------------------------------------------------------------------ checks (same rules as the CI validator) */

/* YYYY, YYYY-MM or YYYY-MM-DD: ASCII digits and a real calendar date, year 0001 or later.  Mirrors
   bank/problems.py::_valid_date. */
export function validDate(s) {
  const m = /^([0-9]{4})(?:-([0-9]{2})(?:-([0-9]{2}))?)?$/.exec(s);
  if (!m) return false;
  const [y, mo, da] = [+m[1], +(m[2] || 1), +(m[3] || 1)];
  const dt = new Date(0);
  dt.setUTCFullYear(y, mo - 1, da);                    // (Date.UTC would read the years 0-99 as 1900-1999)
  return y >= 1 && dt.getUTCFullYear() === y && dt.getUTCMonth() === mo - 1 && dt.getUTCDate() === da;
}

/* The characters of `text` that the club preamble cannot print in a title or an origin number, sorted: TeX specials
   (TITLE_FORBIDDEN) and what the fonts lack (√ ≤ ∑).  Mirrors bank/problems.py::unprintable. */
const NOT_IN_T1 = 'ĦħĸĿŀŉŦŧſ';
const PRINTABLE_EXTRA = '–—‘’“”…·•€„‚«»†‡‰' + 'ȘșȚț'
  + 'αβγδεζηθικλμνξοπρς'
  + 'στυφχψωϑϕϖϱϵΑΒΓΔΕΖ'
  + 'ΗΘΙΚΛΜΝΞΟΠΡΣΤΥΦΧΨΩ';
export function unprintable(text) {
  const ok = (c) => {
    const o = c.codePointAt(0);
    return !TITLE_FORBIDDEN.includes(c) && ((o >= 0x20 && o <= 0x7e) || (o >= 0xa0 && o <= 0x17f && !NOT_IN_T1.includes(c)) || PRINTABLE_EXTRA.includes(c));
  };
  return [...new Set([...String(text || '')].filter(c => !ok(c)))].sort((a, b) => a.codePointAt(0) - b.codePointAt(0));
}

/* Preamble-only LaTeX, also with the spaces TeX accepts ("\end {document}").  Same list as bank/problems.py::FORBIDDEN_TEX. */
const FORBIDDEN_TEX = [
  [/\\documentclass(?![A-Za-z@])/, '\\documentclass'],
  [/\\usepackage(?![A-Za-z@])/, '\\usepackage'],
  [/\\(begin|end)\s*\{\s*document\s*\}|\\(end|begin)document(?![A-Za-z@])/, '\\begin{document} / \\end{document}'],
  [/\\input\s*\{\s*preamble/, '\\input{preamble}'],
  [/\\maketitle(?![A-Za-z@])/, '\\maketitle'],
];
/* TeX that reaches beyond the problem's own text: a PDF from the website is ONE document holding many problems, and CI
   compiles every problem on its runner.  Same regexes as bank/problems.py::UNSAFE_TEX (checked there on the whole body,
   comments and bibentries included). */
const UNSAFE_TEX = [
  [new RegExp('\\\\(?:global|globaldefs|gdef|xdef|edef|def|let|futurelet|chardef|mathchardef|countdef|dimendef|skipdef|muskipdef|'
    + 'toksdef|aftergroup|begingroup|csname|scantokens|catcode|makeatletter|makeatother|ExplSyntaxOn|everypar|everymath|'
    + 'everydisplay|everyhbox|everyvbox|everycr|everyeof|everyjob|output|shipout|dump|batchmode|nonstopmode|scrollmode|'
    + 'errorstopmode|AtBeginDocument|AtEndDocument|AtBeginShipout|AtBeginEnvironment|AtEndEnvironment|AddToHook|'
    + 'AddToHookNext|NewDocumentCommand|RenewDocumentCommand|ProvideDocumentCommand|DeclareDocumentCommand|'
    + 'NewDocumentEnvironment|RenewDocumentEnvironment|ProvideDocumentEnvironment|DeclareDocumentEnvironment|'
    + 'NewCommandCopy|RenewCommandCopy|DeclareCommandCopy|NewEnvironmentCopy|RenewEnvironmentCopy|'
    + 'DeclareEnvironmentCopy)(?![A-Za-z@])|\\\\end[A-Za-z]+|\\^\\^'),
   c => `${c} cannot be used: it could change the other problems of a PDF (define macros with \\newcommand in the text)`],
  [/\\(?:begin|end)(?![A-Za-z@])(?![ \t\n]*\{[ \t\n]*[A-Za-z*]+[ \t\n]*\})/,
   c => `write the environment name in braces right after ${c}, e.g. \\begin{align*}`],
  [/\\(?:newcounter|newlength|newtheorem|newsavebox|newif|newcount|newdimen|newskip|newmuskip|newtoks|newbox|newread|newwrite|newlanguage|newfam|newinsert)(?![A-Za-z@])/,
   c => `${c} cannot be used: it defines a name for the whole PDF (use the club's environments, e.g. lemma)`],
  [/\\(?:input|include|includegraphics|includeonly|InputIfFileExists|IfFileExists|lstinputlisting|verbatiminput|VerbatimInput|openin|closein|read|readline|openout|closeout|write|immediate|ShellEscape)(?![A-Za-z@])/,
   c => `${c} cannot be used: a problem is one self-contained text (no other files, no images: draw with TikZ)`],
  [/\\(?:today|year|month|day|time|pdf[A-Za-z]+)(?![A-Za-z@])/,
   c => `${c} cannot be used: the same problems must always give the same PDF (no date, clock or random numbers)`],
  [/\\(?:[Bb]ank[A-Za-z]*|refitem|appendixitem)(?![A-Za-z@])|\{[ \t\n]*(?:problemreferences|bankappendixitem)[ \t\n]*\}/,
   c => `${c} cannot be used: it belongs to the website's PDF layout`],
];
/* The citation commands the website resolves (bank-tex.js::CITE_RE); \nocite is harmless.  Same as bank/problems.py. */
const SUPPORTED_CITES = new Set(['cite', 'citep', 'citet', 'parencite', 'textcite', 'autocite', 'Cite', 'Parencite', 'Textcite',
  'Autocite', 'supercite', 'footcite', 'nocite']);
const CITE_COMMAND_RE = /\\([A-Za-z]*[Cc]ite[A-Za-z]*)(?![A-Za-z@])/g;
const STRUCTURE = /\\(begin|end)\s*\{\s*(problem|solution|bibentries)\s*\}/;
/* Shared results (problem-bank/appendix/): same rules as bank/problems.py::validate (bank/appendix.py). */
const APPENDIX_CMD = /\\appendix(?![A-Za-z@])/;
const APPENDIX_ITEM = /\\(begin|end)\s*\{\s*appendixitem\s*\}/;
const BIB_COMMANDS = /\\(bibliography|addbibresource|bibliographystyle)\s*[[{]/;
/* Mathematics is written \( … \) and \[ … \], never $ … $ or $$ … $$ (bank/problems.py::dollar_at): an unescaped $
   outside comments and verbatim text (\$ is a dollar sign). */
const DOLLAR = /(^|[^\\])(?:\\\\)*\$/;                // (no lookbehind: Safari before 16.4 cannot parse it)
const VERBATIM = /\\begin\{(lstlisting|verbatim|minted|comment|bibentries)\}[\s\S]*?\\end\{\1\}|\\verb\*?([^A-Za-z\s*])[\s\S]*?\2/g;
const maskVerbatim = text => maskComments(text).replace(VERBATIM, s => s.replace(/[^\n]/g, ' '));
const dollarAt = text => {
  const m = DOLLAR.exec(maskVerbatim(text));
  return m ? m.index + m[0].length - 1 : -1;
};

/* $ … $ and $$ … $$ rewritten the bank's way, \( … \) and \[ … \], also one inside the \text{…} of another.  \$, comments
   and verbatim text stay; dollars that do not pair up ($$ closed by $, one left over) leave the text as it is, for the
   check above to point at.  Lines stay where they were. */
export function bankDelimiters(text) {
  const src = String(text || ''), masked = maskVerbatim(src);
  const at = dollarPairs(masked, true) || dollarPairs(masked, false);        // a brace left open: paired as they come
  if (!at) return src;
  let out = '', done = 0;
  for (const [i, n, closes] of at) {
    out += src.slice(done, i) + (n === 2 ? (closes ? '\\]' : '\\[') : (closes ? '\\)' : '\\('));
    done = i + n;
  }
  return out + src.slice(done);
}
/* [[offset, 1 ($) or 2 ($$), whether it closes a formula]] of the dollars of `masked`, or null when they do not pair up.
   `nested`: a dollar deeper in braces than the formula it is in opens one of its own. */
function dollarPairs(masked, nested) {
  const at = [], open = [];                             // open: [1 or 2, depth in braces] of the formulas not closed yet
  let depth = 0;
  for (let i = 0; i < masked.length; i++) {
    const c = masked[i];
    if (c === '\\') i++;                                // \$ \{ \} \\: neither a dollar nor a brace
    else if (c === '{') depth++;
    else if (c === '}') depth--;
    else if (c === '$') {
      const n = masked[i + 1] === '$' ? 2 : 1, last = open[open.length - 1];
      const closes = !!last && !(nested && depth > last[1]);
      if (closes && last[0] !== n) return null;
      if (closes) open.pop(); else open.push([n, depth]);
      at.push([i, n, closes]);
      i += n - 1;
    }
  }
  return open.length ? null : at;
}
const lineOf = (text, i) => text.slice(0, i).split('\n').length;

/* The rules of bank/problems.py that apply to every text box (statement, solution and the Bibliography box: its fields
   are printed into the reference list).  `where(i)` = "Statement, line 3" for the offset i. */
function texErrors(text, where) {
  const out = [];
  for (const [rx, message] of UNSAFE_TEX) {
    const m = rx.exec(text);
    if (m) out.push(`${where(m.index)}: ${message(m[0])}.`);
  }
  const m = [...text.matchAll(CITE_COMMAND_RE)].find(c => !SUPPORTED_CITES.has(c[1]));
  if (m) out.push(`${where(m.index)}: \\${m[1]} is not supported on the website: write \\cite{key} (or \\cite[p.~3]{key}).`);
  return out;
}

/* The rules on shared results for one box (bank/appendix.py::check_text).  `cites` false = the box may not cite
   results (statement, Bibliography box); cat = {name: Set of global labels} (null = not checked); `labels` = the
   draft's own labels; `where(i)` as in texErrors. */
function appendixErrors(text, where, cites, cat, labels) {
  const out = [];
  const masked = maskComments(text);
  let m = APPENDIX_CMD.exec(masked);
  if (m) out.push(`${where(m.index)}: \\appendix is not used in problems: shared results live in problem-bank/appendix/ and are cited with \\appendixref{name}.`);
  m = APPENDIX_ITEM.exec(masked);
  if (m) out.push(`${where(m.index)}: an appendixitem block belongs in problem-bank/appendix/<name>.tex, not in a problem.`);
  for (const [i, call] of malformedAppendixRefs(text)) out.push(`${where(i)}: ${call.split(/\s+/).join(' ')}: write \\appendixref{name} with the name of a shared result.`);
  const citations = appendixCitations(text);
  const cited = new Set(citations.map(c => c[1]));
  const figures = findFigures(masked);
  const inFigure = i => figures.some(([s, e]) => s <= i && i < e);
  const unknown = new Set();                            // each unknown name is reported once, like unknown \cite keys
  for (const [i, name] of citations) {
    if (!cites) out.push(`${where(i)}: only the solution may cite a shared result (a problems-only PDF has no appendix).`);
    else if (inFigure(i)) out.push(`${where(i)}: a drawing is made on its own: cite the shared result next to it, not inside it.`);
    else if (cat !== null && !Object.prototype.hasOwnProperty.call(cat, name) && !unknown.has(name)) {
      unknown.add(name);
      out.push(`${where(i)}: unknown shared result "${name}" (the list is in LaTeX help).`);
    }
  }
  const { targets, refs } = labelRefs(masked);
  for (const k of Object.keys(targets)) {
    if (k.startsWith(APPENDIX_LABEL_PREFIX)) out.push(`${where(targets[k])}: the label "${k}": labels named appendix:… belong to the shared results.`);
  }
  for (const [k, i] of refs) {
    if (k.includes('#')) continue;                        // a macro parameter (\ref{#1} inside \newcommand)
    if (!k.startsWith(APPENDIX_LABEL_PREFIX)) {
      if (!labels.has(k)) out.push(`${where(i)}: "${k}" is not labelled in this problem (a label of a shared result is written appendix:<name>:<key>).`);
      continue;
    }
    const name = refName(k);
    if (!cites) out.push(`${where(i)}: only the solution may refer to a shared result (a problems-only PDF has no appendix).`);
    else if (inFigure(i)) out.push(`${where(i)}: a drawing is made on its own: refer to the shared result next to it, not inside it.`);
    else if (name === null || (cat !== null && !Object.prototype.hasOwnProperty.call(cat, name))) out.push(`${where(i)}: "${k}": there is no such shared result.`);
    else if (cat !== null && !cat[name].has(k)) out.push(`${where(i)}: "${k}": the shared result "${name}" has no label with this full name.`);
    else if (!cited.has(name)) out.push(`${where(i)}: "${k}": cite the shared result with \\appendixref{${name}} too.`);
  }
  return out;
}

/* {name: Set of global labels} from the page's list of shared results [{name, labels}] (bank/appendix.py::catalogue). */
function appendixCatalogue(results) {
  return Object.fromEntries((results || []).map(r => [r.name, new Set([`${APPENDIX_LABEL_PREFIX}${r.name}`, ...(r.labels || [])])]));
}

/* [{field, message}] — empty = the file will pass the CI validator.  `bibKeys`: keys of references.bib
   (null = not loaded: \cite keys are not checked).  `appendix`: the shared results [{name, labels}] (null = names and
   labels of results not checked). */
export function validateDraft(draft, cat, bibKeys = null, appendix = null) {
  const d = { ...emptyDraft(), ...draft };
  const errors = [];
  const err = (field, message) => errors.push({ field, message });
  const results = appendix === null ? null : appendixCatalogue(appendix);
  const st = labelRefs(maskComments(d.statement)), soTargets = labelRefs(maskComments(d.solution)).targets;
  const labels = new Set([...Object.keys(st.targets), ...Object.keys(soTargets)]);

  const title = effectiveTitle(d);
  let bad = unprintable(title);
  if (bad.length) err('title', `The title cannot contain ${bad.join(' ')}: keep it plain text (write maths symbols in words).`);
  const words = title.split(' ').length;
  if (words > MAX_TITLE_WORDS) err('title', `The title is too long: keep it to ${MAX_TITLE_WORDS} words or fewer.`);
  if (!kebab(title)) err('title', 'The title needs at least one Latin letter or digit.');

  if (!block(d.statement)) err('statement', 'Write the problem statement (required).');
  for (const field of ['statement', 'solution']) {
    const text = String(d[field] || '');
    const where = (i) => `${field === 'statement' ? 'Statement' : 'Solution'}, line ${lineOf(text, i)}`;
    let m = STRUCTURE.exec(text);
    if (m) err(field, `${where(m.index)}: remove ${m[0]}; the page adds the problem / solution / bibliography blocks itself.`);
    for (const [rx, label] of FORBIDDEN_TEX) {
      m = rx.exec(text);
      if (m) err(field, `${where(m.index)}: ${label} cannot be used; only the club's LaTeX is available (see LaTeX help).`);
    }
    m = BIB_COMMANDS.exec(text);
    if (m) err(field, `${where(m.index)}: remove \\${m[1]}; citations are resolved automatically (put the entries in the Bibliography box).`);
    m = /\\tikz(?![A-Za-z@])/.exec(text);
    if (m) err(field, `${where(m.index)}: inline \\tikz is not supported; draw inside \\begin{tikzpicture} … \\end{tikzpicture}.`);
    const dollar = dollarAt(text);
    if (dollar >= 0) err(field, `${where(dollar)}: write mathematics as \\( … \\) and \\[ … \\], not $ … $ or $$ … $$; a dollar sign is written \\$.`);
    for (const message of texErrors(text, where)) err(field, message);
    for (const message of appendixErrors(text, where, field === 'solution', results, labels)) err(field, message);
  }
  {                                                     // the problems-only PDF holds the statement alone: a reference
    const reported = new Set();                         // into the solution would print ??
    for (const [k, i] of st.refs) {
      if (k in st.targets || !(k in soTargets) || reported.has(k)) continue;
      reported.add(k);
      err('statement', `Statement, line ${lineOf(String(d.statement), i)}: "${k}" is labelled in the solution, and the problems-only PDF `
        + 'would print ?? (label it in the statement, or refer to it only in the solution).');
    }
  }

  if (!d.area.length) err('area', d.newArea.length ? 'Pick at least one existing area too, the closest one: the new area is proposed with it.'
    : 'Pick at least one area (required).');
  for (const [type, names] of [['area', d.newArea], ['methods', d.newMethods]]) {
    const seen = new Set();
    for (const raw of names) {
      const name = newTagName(raw), key = name.toLowerCase();
      if (!name) continue;
      if (name.length > MAX_NEW_TAG) err(type, `The new tag "${name.slice(0, 24)}…" is too long: keep it to ${MAX_NEW_TAG} characters.`);
      const known = [...cat.byType[type].values()].find(t => t.name.toLowerCase() === key || t.slug === key);
      if (known) err(type, `"${name}" is already a tag (${known.name}): pick it in the list instead.`);
      else if (seen.has(key)) err(type, `The new tag "${name}" is proposed twice.`);
      seen.add(key);
    }
  }
  for (const a of d.area) if (!cat.byType.area.has(a)) err('area', `Unknown area "${a}".`);
  for (const m of d.methods) if (!cat.byType.methods.has(m)) err('methods', `Unknown method "${m}".`);
  for (const k of ['area', 'methods']) {
    const twice = [...new Set(d[k].filter((x, i) => d[k].indexOf(x) !== i))].sort();
    if (twice.length) err(k, `${twice.join(', ')} ${twice.length > 1 ? 'are' : 'is'} chosen twice.`);
  }
  if (d.difficulty && !DIFFICULTIES.includes(d.difficulty)) err('difficulty', `Unknown difficulty "${d.difficulty}".`);
  if (d.origin && !cat.byType.origin.has(d.origin)) err('origin', `Unknown origin "${d.origin}".`);
  const date = oneLine(d.originDate);
  if (date && !validDate(date)) err('originDate', 'Write the date as YYYY, YYYY-MM or YYYY-MM-DD (e.g. 1989, 1989-12 or 1989-12-02).');
  bad = unprintable(oneLine(d.originNumber));
  if (bad.length) err('originNumber', `The number cannot contain ${bad.join(' ')}: keep it plain text (e.g. A3, Problem 6).`);

  const bib = String(d.bibtex || '');
  if (/\\(begin|end)\s*\{\s*bibentries\s*\}/.test(bib)) err('bibtex', 'Remove \\begin{bibentries} / \\end{bibentries}; paste only the BibTeX entries.');
  {                                                     // BibTeX fields are printed into the reference list: same LaTeX rules
    const where = i => `Bibliography, line ${lineOf(bib, i)}`;
    let m = /\\(begin|end)\s*\{\s*(problem|solution)\s*\}/.exec(bib);
    if (m) err('bibtex', `${where(m.index)}: remove ${m[0]}.`);
    for (const [rx, label] of FORBIDDEN_TEX) {
      m = rx.exec(bib);
      if (m) err('bibtex', `${where(m.index)}: ${label} cannot be used.`);
    }
    m = BIB_COMMANDS.exec(bib);
    if (m) err('bibtex', `${where(m.index)}: remove \\${m[1]}.`);
    m = /\\tikz(?![A-Za-z@])/.exec(bib);
    if (m) err('bibtex', `${where(m.index)}: \\tikz cannot be used here.`);
    for (const message of texErrors(bib, where)) err('bibtex', message);
    for (const message of appendixErrors(bib, where, false, results, labels)) err('bibtex', message);
  }
  const own = parseBibEntries(bib).map(([k]) => k);
  if (pyStrip(block(bib)) && !own.length) err('bibtex', 'No BibTeX entry found. Entries look like @article{key, author = {…}, title = {…}, year = {…}}.');
  if (own.some(k => !k)) err('bibtex', 'A BibTeX entry has no key (write @article{key, …}).');
  const dup = [...new Set(own.filter((k, i) => k && own.indexOf(k) !== i))].sort();
  if (dup.length) err('bibtex', `BibTeX key${dup.length > 1 ? 's' : ''} given twice: ${dup.join(', ')}.`);
  if (bibKeys !== null) {
    const known = new Set([...bibKeys, ...own]);
    for (const field of ['statement', 'solution']) {
      for (const k of citeKeys(d[field])) if (!known.has(k)) err(field, `\\cite{${k}}: no BibTeX entry with this key. Add it in the Bibliography box.`);
    }
  }
  return errors;
}

/* ------------------------------------------------------------------ live preview */

const leadingBlankLines = s => { const m = /^(?:[ \t]*\n)+/.exec(String(s || '').replace(/\r\n?/g, '\n')); return m ? m[0].split('\n').length - 1 : 0; };
/* \printbibliography / \nocite lines are dropped by the citation step; blank them first so the line count stays.
   A \cite spread over lines is put on one line, the lost line breaks moved in front of it as comment lines. */
const keepLines = t => t.replace(DROP_RE, m => (m.endsWith('\n') ? '%\n' : '%'))
  .replace(CITE_RE, m => { const k = (m.match(/\n/g) || []).length; return k ? '%\n'.repeat(k) + m.replace(/\s*\n\s*/g, ' ') : m; });

/* The document the preview compiles against the club format (the bank PDFs' macros, heading "Problem 1. Title"):
   figures as placeholders, citations resolved as CI does.  Returns {tex, lines, figures}: figures = how many drawings
   became boxes; lines.statement / lines.solution = [first, last, lead, end] (1-based lines of main.tex holding that
   box; lead = blank lines dropped at its top; end = the page's own \end{problem} / \end{solution} line); lines.refs =
   [[first, last], …] (the reference lists); lines.heading = the line of the title and the origin.
   `appendix`: the shared results [{name, title, cites}]; those the solution cites get a heading at the end (their
   text is not on this page), so \appendixref prints its number as in the bank's PDFs.
   `width` (pt): a narrower text block for a screen narrower than the sheet (\sloppy then); the page stays A4. */
export function previewMain(draft, cat, globalBib = {}, appendix = [], { width = null } = {}) {
  const d = { ...emptyDraft(), ...draft };
  const bib = Object.assign(Object.create(null), globalBib, parseBibText(d.bibtex));      // the draft's own entries win
  const stFigs = placeholderFigures(block(d.statement));
  const soFigs = block(d.solution) ? placeholderFigures(block(d.solution)) : null;
  const st = keepLines(stFigs.tex);
  const so = soFigs ? keepLines(soFigs.tex) : null;
  const r = resolveCitations(st, so, bib);
  const title = effectiveTitle(d).replace(/[\\{}~^]/g, '');
  const methods = d.methods.map(m => (cat.byType.methods.get(m) || { name: m }).name);
  const out = ['\\begin{document}', pdfInfo(title)];
  if (width > 0) out.push(`\\ifdim${width.toFixed(2)}pt<\\textwidth\\textwidth=${width.toFixed(2)}pt\\sloppy\\fi\\hsize=\\textwidth\\linewidth=\\textwidth\\columnwidth=\\textwidth`);
  const heading = out.push(`\\bankproblem{1}{${texEscape(title)}}{${texEscape(originLabel(cat, d.origin, oneLine(d.originDate), oneLine(d.originNumber)))}}{new}`);
  if (methods.length) out.push(`\\bankmethods{${texEscape(methods.join(', '))}}`);
  const lines = { heading, statement: null, solution: null, refs: [] };
  const push = (key, text, own, lead) => {
    const first = out.join('\n').split('\n').length + 1;
    const last = first + text.split('\n').length - 1;
    const mine = own.split('\n').length;                  // the box's own lines; a reference list may follow them
    out.push(text);
    lines[key] = [first, Math.min(last, first + mine - 1), lead, last + 1];
    if (last > first + mine - 1) lines.refs.push([first + mine, last]);
  };
  out.push('\\begin{problem}');
  push('statement', r.statement, st, leadingBlankLines(d.statement));
  out.push('\\end{problem}');
  if (r.solution !== null) { out.push('\\begin{solution}'); push('solution', r.solution, so, leadingBlankLines(d.solution)); out.push('\\end{solution}'); }
  else out.push('\\banknosolution');
  const known = Object.fromEntries((appendix || []).map(a => [a.name, a]));
  const order = r.solution !== null ? appendixOrder([{ solution: so, cites: citedNames(so) }], known) : [];
  if (order.length) {
    out.push('\\bankappendix');
    for (const name of order) {
      out.push(`\\bankappendixitem{${name}}`, `\\begin{appendixitem}{${texEscape(known[name].title)}}`,
        '\\noindent\\textit{The bank\'s PDFs print this shared result here.}', '\\end{appendixitem}');
    }
  }
  out.push('\\end{document}');
  return { tex: out.join('\n') + '\n', lines, figures: stFigs.figures + (soFigs ? soFigs.figures : 0) };
}

/* True when `text` opens more braces than it closes (\{ \} and % comments do not count). */
const opensBraces = text => [...String(text || '').replace(/\\[\\{}%]|%[^\n]*/g, '')]
  .reduce((depth, c) => depth + (c === '{' ? 1 : c === '}' ? -1 : 0), 0) > 0;

/* The field behind a TeX error of the heading: the one with a character LaTeX cannot print ('from': the line "Where is it
   from?").  The checks have their own message for it. */
const headingBox = d => (unprintable(effectiveTitle(d)).some(c => !TITLE_FORBIDDEN.includes(c)) ? 'title' : unprintable(oneLine(d.originNumber)).length ? 'from' : null);

/* TeX's log has each byte of a character outside ASCII as ^^xx: the characters again (without one TeX cut in two). */
const readable = s => s.replace(/(?:\^\^[89a-f][0-9a-f])+/g, run =>
  new TextDecoder().decode(Uint8Array.from(run.slice(2).split('^^'), x => parseInt(x, 16))).replace(/\uFFFD/g, ''));

/* The first TeX error of a preview log, located in the form:
   {message, box: 'title'|'from'|'statement'|'solution'|'bibtex'|null, line (in that box, or null), source, unclosed}.
   unclosed: a $, \[, { or environment opened in that box is never closed (TeX reports it on the page's own
   \end{problem} / \end{solution} line, a drawing at its \begin, or at the end of the file with no line; `draft` then
   tells which box). */
export function explainLog(log, lines, draft = null) {
  const all = String(log || '').split('\n');
  const i = all.findIndex(l => l.startsWith('!'));
  if (i < 0) return null;
  let message = readable(all[i].replace(/^!\s*/, '').trim());
  let box = null, line = null, source = '', unclosed = false, located = false;
  const boxLine = (key, n) => { const r = lines && lines[key]; return r && n >= r[0] && n <= r[1] ? n - r[0] + 1 + (r[2] || 0) : null; };
  for (let k = i + 1; k < Math.min(all.length, i + 40); k++) {
    const m = /^l\.(\d+)\s?(.*)$/.exec(all[k]);
    if (!m) continue;
    located = true;
    const n = Number(m[1]);
    source = readable(m[2]);
    for (const key of ['statement', 'solution']) {
      const r = lines && lines[key];
      if (!r) continue;
      if (boxLine(key, n) !== null) { box = key; line = boxLine(key, n); }
      else if (n === (r[3] || r[1] + 1)) { box = key; unclosed = true; source = ''; }
    }
    if (!box && lines && (lines.refs || []).some(([a, b]) => n >= a && n <= b)) box = 'bibtex';
    if (!box && lines && draft && n === lines.heading) box = headingBox(draft);
    break;
  }
  // "\begin{itemize} on input line 7 ended by …": that line's number in the box, or none when it is the page's own
  const named = / on input line (\d+)/.exec(message), at = named && boxLine(box, Number(named[1]));
  if (named) message = message.replace(named[0], at === null || unclosed ? '' : ` on line ${at}`);
  if (unclosed && at !== null) line = at;
  // a drawing is a box in the preview (placeholderFigures): LaTeX meets only one that has no \end
  const drawing = /^LaTeX Error: Environment (tikzpicture|tikzcd) undefined/.exec(message);
  if (drawing && source.includes(`\\begin{${drawing[1]}}`)) { unclosed = true; source = ''; message = `\\begin{${drawing[1]}} with no \\end{${drawing[1]}}`; }
  const lacks = /^LaTeX Error: Unicode character (.*) \((U\+[0-9A-F]+)\)/.exec(message);
  if (lacks) message = `LaTeX has no character ${lacks[1]} (${lacks[2]}).`;
  if (!located && draft && /^File ended while scanning/.test(message)) {
    box = /use of \\bankproblem/.test(message) ? headingBox(draft) : ['statement', 'solution'].find(key => opensBraces(draft[key])) || null;
    unclosed = !!box;
  }
  return { message, box, line, source, unclosed };
}

/* ------------------------------------------------------------------ "Where is it from?" in one line */

/* "IMC 2012, Day 2, Problem 6" -> {origin: 'imc', originDate: '2012', originNumber: 'Day 2, Problem 6', known: true}.
   A competition is recognised by its name, its slug or an alias (tags.yml), as whole words, accents and case aside; the
   longest wins.  The date is the first year in the text (or YYYY-MM, YYYY-MM-DD); what is left is the number, as
   written ("P3", "#3", "No. 3" become "Problem 3": a # could not be printed).  With no competition named, one's own
   problem (Original) or a folklore one; a book, a paper or a course gives known: false, and the page keeps it as a
   reference. */
const COMPETITION_KINDS = new Set(['university', 'high-school']), OTHER_KINDS = new Set(['original', 'folklore']);
const OWN = { original: ['my own', 'mine', 'made it up', 'i made it', 'my problem'] };   // said by a proposer, on top of the aliases of tags.yml
const fold = s => String(s || '').normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase();
const wordsOf = s => [...fold(s).matchAll(/[\p{L}\p{N}]+/gu)].map(m => m[0]);
export function parseOrigin(text, cat) {
  const none = { origin: '', originDate: '', originNumber: '', known: false };
  const raw = oneLine(text);
  if (!raw) return none;
  const cut = [];                                              // [start, end) of the raw text taken by the date and the name
  let originDate = '';
  // (no lookbehind: Safari before 16.4 could not read this file at all)
  const dm = /(^|[^\p{L}\p{N}])((?:1[5-9]|20)\d\d)(?:-(\d\d)(?:-(\d\d))?)?(?![\p{L}\p{N}])/u.exec(raw);
  if (dm) {
    const full = [dm[2], dm[3], dm[4]].filter(Boolean).join('-');
    originDate = validDate(full) ? full : dm[2];
    cut.push([dm.index + dm[1].length, dm.index + dm[0].length]);
  }
  const tokens = [...raw.matchAll(/[\p{L}\p{N}]+/gu)].map(m => ({ w: fold(m[0]), start: m.index, end: m.index + m[0].length }))
    .filter(t => !cut.some(([a, b]) => t.start >= a && t.end <= b));
  const find = kinds => {
    let best = null;
    for (const t of cat.byType.origin.values()) {
      if (!kinds.has(t.kind)) continue;
      for (const phrase of [t.name, t.slug.replace(/-/g, ' '), ...(t.aliases || []), ...(OWN[t.kind] || [])]) {
        const ws = wordsOf(phrase);
        if (!ws.length) continue;
        for (let i = 0; i + ws.length <= tokens.length; i++) {
          if (!ws.every((w, k) => tokens[i + k].w === w)) continue;
          const len = ws.join(' ').length;
          if (!best || len > best.len) best = { slug: t.slug, kind: t.kind, len, start: tokens[i].start, end: tokens[i + ws.length - 1].end };
        }
      }
    }
    return best;
  };
  const best = find(COMPETITION_KINDS) || find(OTHER_KINDS);
  if (!best) return none;
  cut.push([best.start, best.end]);
  let rest = raw;
  for (const [a, b] of cut.sort((x, y) => y[0] - x[0])) rest = rest.slice(0, a) + ' ' + rest.slice(b);
  rest = oneLine(rest).replace(/\s+([,;:.])/g, '$1').replace(/([,;:])(?:\s*[,;:])+/g, '$1')
    .replace(/^[\s,;:.()\-–—/]+|[\s,;:()\-–—/]+$/g, '');
  const p = /^(?:p|pb|prob|problem|no|nr|#)\.?\s*(\d+)$/i.exec(rest);
  // one's own problem or a folklore one has no number: the words left ("my") are not one
  return { origin: best.slug, originDate, originNumber: OTHER_KINDS.has(best.kind) ? '' : p ? `Problem ${p[1]}` : rest, known: true };
}

/* ------------------------------------------------------------------ the email */

/* The email the Send button prepares: a subject and one line, the title.  No more, on purpose: the files say the rest. */
export function emailMessage(draft) {
  const title = effectiveTitle(draft || {});
  return { subject: `Problem proposal: ${title}`, body: `Problem: ${title}\n` };
}
