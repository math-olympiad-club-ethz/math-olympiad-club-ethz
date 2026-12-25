/* tips.js: the one bubble of the Problems page, moved to whatever element has data-tip="its text".  A mouse shows it
   while over the element, and goes through it (site.css): it covers the title below, which must take the click.  A
   click or a tap keeps it until the next one, or Escape: only then does it take the pointer (to select its text).  A
   tap is read from the pointer events: iOS sends no click for a tap on something without a handler of its own.  A tag
   that filters when pressed gives no bubble. */
(function () {
  'use strict';
  var SEL = '[data-tip]:not([data-tip=""])';
  var box = null, owner = null, kept = false, timer = 0;

  function place() {
    var r = owner.getBoundingClientRect(), b = box.getBoundingClientRect(), m = 8;
    var x = Math.max(m, Math.min(r.left, document.documentElement.clientWidth - b.width - m));
    var y = r.bottom + 6 + b.height <= window.innerHeight - m ? r.bottom + 6 : Math.max(m, r.top - 6 - b.height);
    box.style.setProperty('--x', Math.round(x) + 'px');
    box.style.setProperty('--y', Math.round(y) + 'px');
  }
  function show(el, keep) {
    clearTimeout(timer);
    if (!box) {
      box = document.createElement('div');
      box.id = 'tip'; box.className = 'tip'; box.setAttribute('role', 'tooltip');
      document.body.appendChild(box);
    }
    if (owner && owner !== el) owner.removeAttribute('aria-describedby');
    owner = el; kept = !!keep;
    box.textContent = el.getAttribute('data-tip');
    box.classList.toggle('is-kept', kept);
    box.hidden = false;
    el.setAttribute('aria-describedby', 'tip');
    place();
  }
  function hide() {
    clearTimeout(timer);
    if (!owner) return;
    owner.removeAttribute('aria-describedby');
    owner = null; kept = false; box.hidden = true;
  }

  document.addEventListener('pointerover', function (e) {
    if (e.pointerType !== 'mouse' || kept || !e.target.closest) return;
    var el = e.target.closest(SEL);
    if (el) { if (el === owner) clearTimeout(timer); else show(el); }
    else if (owner) { clearTimeout(timer); timer = setTimeout(hide, 150); }
  });
  document.addEventListener('focusout', function (e) {
    if (!kept && e.target === owner) hide();
  });
  function pressed(target) {
    if (!target.closest || (box && box.contains(target))) return;
    var el = target.closest(SEL);
    if (el && target.closest('.bank-chip-clickable')) el = null;
    if (el && !(kept && el === owner)) show(el, true);
    else if (owner) hide();
  }
  // in the capture phase: a tag's own handler may stop the click, or remove the tag from the page
  var down = null, lastTap = 0;
  document.addEventListener('pointerdown', function (e) { down = e.pointerType === 'mouse' ? null : e.target; }, true);
  document.addEventListener('pointercancel', function () { down = null; }, true);     // the finger went on to scroll
  document.addEventListener('pointerup', function () {
    if (!down) return;
    lastTap = Date.now();
    pressed(down);
    down = null;
  }, true);
  document.addEventListener('click', function (e) {
    if (Date.now() - lastTap > 600) pressed(e.target);      // the mouse and the keyboard; a tap has been dealt with
  }, true);
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') hide();
  });
  function moved() {
    if (owner) { if (kept && owner.getClientRects().length) place(); else hide(); }      // no box: its row has been filtered away
  }
  window.addEventListener('scroll', moved, { passive: true, capture: true });     // capture: the list's own scrolling too
  for (var ev of ['input', 'change', 'keyup']) document.addEventListener(ev, moved);      // typing or a filter may hide its row
  window.addEventListener('resize', moved);
})();
