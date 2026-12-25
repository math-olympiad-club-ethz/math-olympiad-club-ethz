/* events.js: the Events page.  A competition's paper, or the paper with its solutions, is compiled in the browser when
   asked for (bank-compile.js::compileDocument, which also keeps the PDF) and shown in its card, as on the Problems
   page: the paper on top, each with its ×, Cancel while it is made, the same messages.  The build writes both
   documents to static/competitions/<folder>.json (bank/competitions.py): {title, paper, solutions, files}. */

// the other modules are imported with this file's own ?v=<build>, as in bank-ui.js
const V = new URL(import.meta.url).search;
const [C, D] = await Promise.all([import(`./bank-compile.js${V}`), import(`./bank-page.js${V}`)]);
const { el, pdfLinks, failureBox, resetButton, lost } = D;
const inlinePdf = navigator.pdfViewerEnabled !== false;     // no built-in PDF viewer (Chrome on Android): links, no frame
const smooth = () => matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth';
const NAMES = { paper: 'the paper', solutions: 'the paper with its solutions' };

const list = document.querySelector('.events');
const announce = document.getElementById('event-announce');
let busy = null;              // {event, job}: one PDF at a time on the page, as the engine makes one at a time
let said = '';

if (list) {
  C.expectBuild({ engine: list.dataset.engine || null });     // an engine of another deploy: "reload the page", not a PDF of mixed parts
  C.onStatus(msg => { if (busy && msg && msg.text) setStatus(busy.event, msg.text); });
  list.addEventListener('click', e => {
    const t = e.target.closest ? e.target : null;
    const event = t && t.closest('.event');
    if (!event) return;
    const make = t.closest('.event-make'), x = t.closest('.bank-out-x');
    if (make && !make.disabled) build(event, make.dataset.variant);
    else if (t.closest('.event-cancel') && busy && busy.job) busy.job.abort();
    else if (x && !x.disabled) clear(event, x.closest('.card').dataset.variant);
  });
}

const card = (event, variant) => event.querySelector(`.event-out > .card[data-variant="${variant}"]`);
const maker = (event, variant) => event.querySelector(`.event-make[data-variant="${variant}"]`);

/* The line under the buttons is seen, not read out at each step (the engine's bytes move every 100 ms): a screen reader
   is told each new stage, or an error, once and without the counter ("… 5.2 MB / 16.3 MB", "… 3 / 5"). */
function setStatus(event, text, kind = 'muted') {
  const s = event.querySelector('.event-status');
  s.textContent = text;
  s.className = 'event-status small ' + (kind === 'muted' ? 'text-muted' : `text-${kind}-emphasis`);
  const stage = text.replace(/… \d.*$/, '…');
  if (announce && stage && stage !== said) announce.textContent = stage;
  said = stage;
}

/* While a PDF is made: nothing else is made, no card is cleared, and Cancel stands beside the buttons of its event. */
function setBusy(now) {
  busy = now;
  for (const b of list.querySelectorAll('.event-make, .bank-out-x')) b.disabled = !!now;
  for (const b of list.querySelectorAll('.event-cancel')) b.hidden = !(now && now.job && b.closest('.event') === now.event);
}

/* What the build wrote for this competition, read once (again after a failure, or a cancel: `signal`).  noReset: a
   failure here is not the engine's (bank-page.js::resetButton). */
function documents(event, signal) {
  if (!event._documents) {
    event._documents = fetch(event.dataset.paper, { cache: 'no-cache', signal })
      .then(r => { if (!r.ok) throw new Error(`Could not download the paper's text (HTTP ${r.status}).`); return r.json(); },
        err => { throw err.name === 'AbortError' ? err : new Error("Could not download the paper's text (network error)."); })
      .catch(err => { event._documents = null; throw Object.assign(err.name === 'SyntaxError' ? new Error("Could not read the paper's text.") : err, { noReset: true }); });
  }
  return event._documents;
}

async function build(event, variant) {
  if (busy) return;
  const job = new AbortController();
  setBusy({ event, job });
  const c = card(event, variant), body = c.querySelector('.bank-out-body'), x = c.querySelector('.bank-out-x');
  const before = { nodes: [...body.childNodes], hidden: c.hidden, x: x.hidden };      // what a cancel puts back
  c.hidden = false;
  x.hidden = true;
  body.replaceChildren(el('div', { class: 'small text-muted', text: 'Compiling…' }));
  c.scrollIntoView({ behavior: smooth(), block: 'nearest' });
  setStatus(event, `Compiling ${NAMES[variant]}…`);
  try {
    const data = await documents(event, job.signal);
    if (!data || typeof data[variant] !== 'string') throw C.staleError();     // the page says more than the data: another deploy
    const res = await C.compileDocument(data[variant], data.files || {}, { label: data.title || '', signal: job.signal });
    show(event, variant, res);
    setStatus(event, '');
    if (announce) announce.textContent = variant === 'solutions' ? 'The paper with its solutions is ready.' : 'The paper is ready.';
  } catch (err) {
    if (err && err.name === 'AbortError') {
      body.replaceChildren(...before.nodes);
      c.hidden = before.hidden;
      x.hidden = before.x;
      setStatus(event, 'Cancelled.');
    } else {
      console.error(err);
      const message = ((err && err.message) || String(err)).split('\n')[0];
      drop(c);
      body.replaceChildren(failureBox(message, resetButton(err, () => reset(event))));
      x.hidden = false;
      setStatus(event, `${NAMES[variant][0].toUpperCase()}${NAMES[variant].slice(1)} could not be built: ${message}`, 'danger');
    }
  } finally {
    const button = maker(event, variant), a = document.activeElement;
    const onCancel = a && a.classList.contains('event-cancel');
    setBusy(null);
    if (job.signal.aborted) { if (lost() || onCancel) button.focus({ preventScroll: true }); }
    else if (!c.hidden && (lost() || a === button)) focusCard(c);
  }
}

/* A PDF is ready: a keyboard user still on its button moves to its card, which comes into sight. */
function focusCard(c) {
  c.querySelector('.card-header').focus({ preventScroll: true });
  const r = c.getBoundingClientRect();
  if (r.top < 0 || r.top > innerHeight * .5) c.scrollIntoView({ block: 'start', behavior: smooth() });
}

function drop(c) {
  if (c._url) URL.revokeObjectURL(c._url);
  c._url = null;
}

/* The PDF in its card: the two links always, the problems and pages, the PDF itself where the browser has a viewer. */
function show(event, variant, res) {
  const c = card(event, variant), n = Number(event.querySelector('.event-out').dataset.problems) || 0;
  drop(c);
  const url = c._url = URL.createObjectURL(new Blob([res.pdf], { type: 'application/pdf' }));
  const name = event.dataset.paper.split('/').pop().replace(/\.json$/, '') + (variant === 'solutions' ? '-solutions' : '') + '.pdf';
  const title = event.querySelector('h2').textContent;
  const body = c.querySelector('.bank-out-body');
  body.replaceChildren(pdfLinks(url, name),
    el('div', { class: 'small text-muted', text: `${n} problem${n === 1 ? '' : 's'}${res.pages ? `, ${res.pages} page${res.pages === 1 ? '' : 's'}` : ''}` }));
  if (inlinePdf) body.append(el('iframe', { class: 'bank-pdf', src: url, 'aria-label': `${title}: ${NAMES[variant]}` }));
  c.hidden = false;
  c.querySelector('.bank-out-x').hidden = false;
}

/* A card's ×: its PDF goes, and a keyboard user goes back to the button that made it. */
function clear(event, variant) {
  if (busy) return;
  const c = card(event, variant), inside = c.contains(document.activeElement);
  drop(c);
  c.querySelector('.bank-out-body').replaceChildren();
  c.querySelector('.bank-out-x').hidden = true;
  c.hidden = true;
  if (inside || lost()) maker(event, variant).focus({ preventScroll: true });
}

/* "Reset the LaTeX engine", offered with a failure, as on the Problems page. */
async function reset(event) {
  if (busy) return;
  setBusy({ event, job: null });
  setStatus(event, 'Resetting the LaTeX engine…');
  try {
    await C.resetEngine();
    setStatus(event, 'The LaTeX engine was reset. Try again.', 'success');
  } catch (e) {
    if (!(e && e.name === 'AbortError')) setStatus(event, 'The LaTeX engine could not be reset: ' + ((e && e.message) || e), 'danger');
  } finally {
    setBusy(null);
  }
}

document.documentElement.setAttribute('data-ready', '');          // read by site.js, which has kept a press made before now
const early = document.querySelector('[data-pressed]');
if (early) early.click();
