/* events.js: the Events page.  A competition's paper, or the paper with its solutions, is compiled in the browser when
   asked for (bank-compile.js::compileDocument, which also keeps the PDF).  The build writes both documents to
   static/competitions/<folder>.json (bank/competitions.py): {title, paper, solutions, files}. */

// the other modules are imported with this file's own ?v=<build>, as in bank-ui.js
const V = new URL(import.meta.url).search;
const [C, D] = await Promise.all([import(`./bank-compile.js${V}`), import(`./bank-page.js${V}`)]);
const { el } = D;
const inlinePdf = navigator.pdfViewerEnabled !== false;     // no built-in PDF viewer (Chrome on Android): links, no frame

const list = document.querySelector('.events');
const announce = document.getElementById('event-announce');
let busy = null;              // the competition whose paper is being made: one at a time
let said = '';

if (list) {
  C.expectBuild({ engine: list.dataset.engine || null });     // an engine of another deploy: "reload the page", not a PDF of mixed parts
  C.onStatus(msg => { if (busy && msg && msg.text) setStatus(busy, msg.text); });
  list.addEventListener('click', e => {
    const button = e.target.closest && e.target.closest('.event-make');
    if (button && !button.disabled) make(button.closest('.event'), button);
  });
}

/* The line under the buttons is seen, not read out at each step (the engine's bytes move every 100 ms): a screen reader
   is told each new stage, or an error, once and with the numbers left out. */
function setStatus(event, text, kind = 'muted') {
  const s = event.querySelector('.event-status');
  s.textContent = text;
  s.className = 'event-status small ' + (kind === 'muted' ? 'text-muted' : `text-${kind}-emphasis`);
  const stage = text.replace(/[\d.,]+\s*(\/\s*[\d.,]+)?\s*(MB|kB|B|%)?/g, '').replace(/\s+/g, ' ').trim();
  if (announce && stage && stage !== said) announce.textContent = stage;
  said = stage;
}

/* What the build wrote for this competition, read once (again after a failure). */
function documents(event) {
  if (!event._documents) {
    event._documents = fetch(event.dataset.paper, { cache: 'no-cache' })
      .then(r => { if (!r.ok) throw new Error(`Could not download the paper's text (HTTP ${r.status}).`); return r.json(); },
        () => { throw new Error("Could not download the paper's text (network error)."); })
      .catch(err => { event._documents = null; throw err.name === 'SyntaxError' ? new Error("Could not read the paper's text.") : err; });
  }
  return event._documents;
}

async function make(event, button) {
  if (busy) return;
  busy = event;
  const variant = button.dataset.variant;                 // "paper" or "solutions"
  const buttons = [...list.querySelectorAll('.event-make')];
  for (const b of buttons) b.disabled = true;
  setStatus(event, variant === 'solutions' ? 'Making the paper with its solutions…' : 'Making the paper…');
  try {
    const data = await documents(event);
    if (!data || typeof data[variant] !== 'string') throw new Error('This page was updated. Reload it.');     // the page says more than the data: another deploy
    const res = await C.compileDocument(data[variant], data.files || {}, { label: data.title || '' });
    show(event, button, variant, res);
    setStatus(event, '');
    if (announce) announce.textContent = variant === 'solutions' ? 'The paper with its solutions is shown.' : 'The paper is shown.';
  } catch (err) {
    console.error(err);
    setStatus(event, 'Could not make this PDF. ' + (((err && err.message) || String(err)).split('\n')[0]), 'danger');
  } finally {
    busy = null;
    for (const b of buttons) b.disabled = false;
  }
}

/* The PDF under its competition: the two links always, the PDF itself where the browser has a viewer.  What was shown
   before goes. */
function show(event, button, variant, res) {
  const out = event.querySelector('.event-out');
  if (out._url) URL.revokeObjectURL(out._url);
  const url = out._url = URL.createObjectURL(new Blob([res.pdf], { type: 'application/pdf' }));
  const name = event.dataset.paper.split('/').pop().replace(/\.json$/, '') + (variant === 'solutions' ? '-solutions' : '') + '.pdf';
  const title = event.querySelector('h2').textContent;
  out.replaceChildren(el('div', { class: 'bank-out-actions' },
    el('a', { class: 'btn btn-sm btn-outline-primary', href: url, target: '_blank', rel: 'noopener', text: 'Open PDF' }),
    el('a', { class: 'btn btn-sm btn-outline-primary', href: url, download: name, text: 'Download PDF' })));
  if (inlinePdf) out.append(el('iframe', { class: 'bank-pdf', src: url, 'aria-label': `${title}: ${variant === 'solutions' ? 'the paper with its solutions' : 'the paper'}` }));
  out.hidden = false;
  out.dataset.variant = variant;
  for (const b of event.querySelectorAll('.event-make')) b.setAttribute('aria-pressed', String(b === button));
}
