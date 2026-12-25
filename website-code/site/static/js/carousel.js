// carousel.js: the competitions on the Events page, one at a time.  Here are the arrows (they wrap round) and the arrow
// keys (by Safari's own scrolling, two quick presses left the row between two slides); sliding by finger or trackpad is
// the browser's own scrolling, stopped on each by site.css.  Nothing moves by itself.
const box = document.querySelector('.carousel');
if (box) {
  const track = box.querySelector('.carousel-track'), count = track.children.length;
  const calm = matchMedia('(prefers-reduced-motion: reduce)');
  let to = null, rest;                      // the slide the row is on its way to: a quick second press counts from there
  const free = () => { to = null; };        // it rests, or a hand moves it
  const at = () => to ?? Math.round(track.scrollLeft / track.clientWidth);
  const go = k => { to = (k + count) % count; track.scrollTo({ left: to * track.clientWidth, behavior: calm.matches ? 'auto' : 'smooth' }); };
  track.addEventListener('scroll', () => { clearTimeout(rest); rest = setTimeout(free, 120); });
  track.addEventListener('wheel', free, { passive: true });
  track.addEventListener('pointerdown', free);
  box.querySelector('.carousel-prev').addEventListener('click', () => go(at() - 1));
  box.querySelector('.carousel-next').addEventListener('click', () => go(at() + 1));
  track.addEventListener('keydown', e => {
    const step = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
    if (!step || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
    e.preventDefault();
    const k = at() + step;
    if (k >= 0 && k < count) go(k);
  });
}
