// carousel.js: the competitions on the Events page, one at a time.  Only the arrows are here (they wrap round); sliding
// by finger, trackpad or keyboard is the browser's own scrolling, stopped on each by site.css.  Nothing moves by itself.
const box = document.querySelector('.carousel');
if (box) {
  const track = box.querySelector('.carousel-track'), count = track.children.length;
  const calm = matchMedia('(prefers-reduced-motion: reduce)');
  const at = () => Math.round(track.scrollLeft / track.clientWidth);
  const go = k => track.scrollTo({ left: ((k % count) + count) % count * track.clientWidth, behavior: calm.matches ? 'auto' : 'smooth' });
  box.querySelector('.carousel-prev').addEventListener('click', () => go(at() - 1));
  box.querySelector('.carousel-next').addEventListener('click', () => go(at() + 1));
}
