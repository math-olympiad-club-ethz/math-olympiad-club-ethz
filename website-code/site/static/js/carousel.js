// carousel.js: the competitions on the Events page, one at a time. The arrows go to the next one or the one before,
// from the last back to the first; a finger or a trackpad slides the row (site.css stops it on each), and so do the
// keyboard's arrows once the row has the focus. Nothing moves by itself.
const box = document.querySelector('.carousel');
if (box) {
  const track = box.querySelector('.carousel-track'), count = track.children.length;
  const calm = matchMedia('(prefers-reduced-motion: reduce)');
  const at = () => Math.round(track.scrollLeft / track.clientWidth);
  const go = k => track.scrollTo({ left: ((k % count) + count) % count * track.clientWidth, behavior: calm.matches ? 'auto' : 'smooth' });
  box.querySelector('.carousel-prev').addEventListener('click', () => go(at() - 1));
  box.querySelector('.carousel-next').addEventListener('click', () => go(at() + 1));
}
