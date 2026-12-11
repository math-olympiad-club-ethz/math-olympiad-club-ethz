/* tree-fold.js — the trees' colours, and how a branch opens and closes, shared by the Problems page (bank-ui.js) and
   the Propose page (bank-propose-ui.js).  A fold closes the branches open inside it first, the deepest first, each
   level FOLD_STEP ms after the one inside it, its node turning to +. */
export const EASE = 'cubic-bezier(.4, 0, .2, 1)';
const OPEN_MS = 260, FOLD_MS = 240, FOLD_STEP = 100;
/* A first-level topic's colours, light and dark (bank/colours.py, in the page's tags), set on `node`: everything
   inside takes them (site.css [data-topic]).  No tag: the node's own colour again. */
export function paint(node, tag) {
  const c = tag && tag.colour;
  for (const [i, name] of ['--c-light', '--c-dark'].entries()) {
    if (c) node.style.setProperty(name, c[i]); else node.style.removeProperty(name);
  }
}

export const reducedMotion = () => { try { return matchMedia('(prefers-reduced-motion: reduce)').matches; } catch (e) { return true; } };

/* A branch's height from or to nothing; the clip keeps its lines that rise above it (site.css .tt li li::before).  A
   slide that starts while another runs on the same branch goes from where that one is, and only the last one to end
   takes the clip away. */
export function slide(ul, open, delay = 0) {
  if (!ul.animate || reducedMotion()) return Promise.resolve();
  const now = ul.getBoundingClientRect().height;
  for (const a of ul.getAnimations()) a.cancel();
  const h = open ? ul.getBoundingClientRect().height : now;
  const mine = ul._slide = (ul._slide || 0) + 1;
  ul.style.setProperty('clip-path', 'inset(-8px -100vw 0 -100vw)');
  const frames = [{ height: '0px', opacity: 0 }, { height: `${h}px`, opacity: 1 }];
  return ul.animate(open ? frames : frames.reverse(), { duration: open ? OPEN_MS : FOLD_MS, delay, easing: EASE, fill: open ? 'none' : 'both' })
    .finished.catch(() => {}).then(() => { if (ul._slide === mine) ul.style.removeProperty('clip-path'); });
}

/* Folds the branch `old` (a <ul>) with the branches open inside it.  Resolves when folded: the caller then removes it. */
export function foldBranch(old) {
  old.inert = true;                                   // going: no click, no focus lands in it any more
  const levels = [[old]];
  for (const ul of old.querySelectorAll('ul')) {
    let d = 1;
    for (let p = ul.parentElement.closest('ul'); p && p !== old; p = p.parentElement.closest('ul')) d++;
    (levels[d] = levels[d] || []).push(ul);
  }
  const deepest = levels.length - 1;
  let done = Promise.resolve();
  levels.forEach((uls, d) => {
    const delay = (deepest - d) * FOLD_STEP;
    for (const ul of uls) {
      const going = slide(ul, false, delay);
      if (!d) { done = going; continue; }
      const tg = ul.parentElement.querySelector(':scope > .tt-row > .tt-tg');
      if (tg) setTimeout(() => { tg.textContent = '+'; tg.setAttribute('aria-expanded', 'false'); }, reducedMotion() ? 0 : delay);
    }
  });
  return done;
}
