/* bank-page.js — shared by bank-ui.js (Problems), bank-propose-ui.js (Propose) and events.js (Events): two DOM helpers,
   what a PDF made in the page shows, and what drawing a PDF's pages with PDF.js needs.  Imported with the page's ?v=,
   as the other modules. */

export const $ = id => document.getElementById(id);
export const el = (tag, attrs = {}, ...children) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === 'class') e.className = v;
    else if (k === 'text') e.textContent = v;
    else if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (v === true) e.setAttribute(k, '');
    else if (v !== false && v != null) e.setAttribute(k, v);
  }
  for (const c of children) if (c != null) e.append(c);
  return e;
};

/* ---- a PDF made in the page (Problems, Events) */
/* Open PDF and Download always; the PDF itself in the page only where the browser has a PDF viewer. */
export function pdfLinks(url, filename) {
  return el('div', { class: 'bank-out-actions' },
    el('a', { class: 'btn btn-sm btn-outline-primary', href: url, target: '_blank', rel: 'noopener', text: 'Open PDF' }),
    el('a', { class: 'btn btn-sm btn-outline-primary', href: url, download: filename, text: 'Download PDF' }));
}

/* After an engine or compile failure: start again from a fresh download of the engine (not for a cancel, nor when
   the page itself is out of date, nor with noReset: no network, or the texts did not download). */
export function resetButton(err, onclick) {
  if (err && (err.name === 'AbortError' || err.name === 'StaleError' || err.noReset)) return null;
  return el('button', { type: 'button', class: 'btn btn-link btn-sm bank-reset-engine', onclick }, 'Reset the LaTeX engine');
}

/* The keyboard focus is nowhere: what was focused went away (a PDF replaced, a card cleared, Cancel hidden). */
export const lost = () => !document.activeElement || document.activeElement === document.body;

export const failureBox = (message, reset) =>
  el('div', { class: 'alert alert-danger small mb-0', role: 'alert' }, el('strong', { text: 'Could not build this PDF. ' }), message, reset);

/* ---- drawing a PDF's pages with PDF.js */
export const SHEET_PT = 426.79;    // the sheets' measure (preamble.tex: A4, 3 cm side margins): wider screens use it as it is
export const pxPerPt = () => (parseFloat(getComputedStyle(document.body).fontSize) || 18) / 10.95;   // the bank's \normalsize: 11pt class

let pdfjsLib = null, pdfWorker = null;
/* PDF.js, fetched once; `version` (the page data's pdfjs) goes on its address, so a new release is never mixed with a
   cached one.  One worker for every drawing, started once (else each opening reads its 1 MB again: on an iPhone a
   statement drawn again in 226 ms instead of 113), and the page's own, given to each loading task (docOptions), which
   then cannot take it down when it ends (Safari, a statement reopened at once: "the worker is being destroyed"). */
export function loadPdfjs(version) {
  if (!pdfjsLib) {
    const v = version ? `?v=${encodeURIComponent(version)}` : '';
    pdfjsLib = import(new URL(`../pdfjs/pdf.min.mjs${v}`, import.meta.url).href).then(lib => {
      lib.GlobalWorkerOptions.workerSrc = new URL(`../pdfjs/pdf.worker.min.mjs${v}`, import.meta.url).href;
      try { pdfWorker = new lib.PDFWorker({ port: new Worker(lib.GlobalWorkerOptions.workerSrc, { type: 'module' }) }); } catch (e) { pdfWorker = null; /* workerSrc then */ }
      return lib;
    });
    pdfjsLib.catch(() => { pdfjsLib = null; });       // tried again at the next drawing
  }
  return pdfjsLib;
}

/* The most pixels a drawing may have: on a phone or a tablet what Safari allows a canvas (about 16.7 million, it
   refuses more); on a computer 48 million, sharp for a long statement at the largest zoom on a Retina screen (some
   50 ms to draw, measured). */
export const COARSE = matchMedia('(pointer: coarse)').matches;      // a touch screen
const IOS = /iP(hone|ad|od)/.test(navigator.userAgent) || (/Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1);   // an iPad says it is a Mac
export const PIXELS = COARSE || IOS ? 16e6 : 48e6;

/* The options of a loading task (lib.getDocument).  On a touch screen the glyphs are drawn as shapes: the PDF's fonts
   added to the page would make it restyle all of itself (low-end Android: 63-75 ms at each opening, measured).  A
   computer keeps the fonts' own drawing: shapes come out about 8% lighter. */
export const docOptions = () => ({ useWasm: false, stopAtErrors: false, disableFontFace: COARSE, ...(pdfWorker ? { worker: pdfWorker } : {}) });

/* How magnified an element is shown: a trackpad pinch (site.js lays the page out bigger, or scales it) times a touch
   screen's own pinch (the visual viewport). */
export const magnified = e => { const w = e.offsetWidth, vv = window.visualViewport; return (w ? Math.max(1, e.getBoundingClientRect().width / w) : 1) * Math.max(1, (vv && vv.scale) || 1); };

/* A drawing nobody will see again gives back its memory at once (Safari on iOS counts every canvas against one budget). */
export function freeCanvases(root) { for (const c of root.querySelectorAll('canvas')) { c.width = 0; c.height = 0; } }
