// riddle.js: the riddle of the day in the home page's Miscellaneous block, and the months of riddles.html.
// The build mixes the riddles once and for all and writes each to static/riddles/<place>.json (bank/riddles.py); the
// page fetches only the one whose place is the day's number in Zurich modulo their count: the same for every visitor.

// The number of the day it is in Zurich: the days from 1 January 1970 to the date on a calendar there.
export function dayOf(date, timeZone = 'Europe/Zurich') {
  const part = {};
  for (const p of new Intl.DateTimeFormat('en-GB', { timeZone, year: 'numeric', month: 'numeric', day: 'numeric' }).formatToParts(date)) part[p.type] = +p.value;
  return Math.round(Date.UTC(part.year, part.month - 1, part.day) / 86400000);
}

// The place of that day's riddle among `count`.
export const placeOf = (day, count) => ((day % count) + count) % count;

async function show(box) {
  const count = +box.dataset.count;
  if (!count) return;
  let riddle;
  try {
    const got = await fetch(`${box.dataset.from}${placeOf(dayOf(new Date()), count)}.json`);
    if (!got.ok) throw new Error(got.status);
    riddle = await got.json();
  } catch (e) { box.querySelector('[data-load-error]').hidden = false; return; }
  // innerHTML of what the build wrote: text with <sup> and <sub> alone, a figure of plain shapes (bank/riddles.py checks both)
  const text = box.querySelector('.riddle-text'), figure = box.querySelector('.riddle-fig'), answer = box.querySelector('.riddle-answer');
  text.innerHTML = riddle.text;
  if (riddle.figure) {
    figure.innerHTML = riddle.figure;
    if (riddle.alt) { figure.setAttribute('role', 'img'); figure.setAttribute('aria-label', riddle.alt); }
    figure.hidden = false;
  }
  answer.querySelector('.riddle-said').innerHTML = riddle.answer;
  if (riddle.why) answer.querySelector('.riddle-why').innerHTML = riddle.why; else answer.querySelector('.riddle-why').hidden = true;
  answer.hidden = false;
  box.dataset.riddle = riddle.id;
}

// riddles.html: the months folded, one open at a time.  The address keeps the open month (#october) through
// replaceState: no new step in the history, no jump down to it.  A month's riddles are fetched the first time it opens
// (static/riddles/months/MM.html, written by the build); when they do not come, the month says so, and a press on its
// name tries again.  A link to one riddle (#r2019-03-d1) opens its month.
function months(nav) {
  const all = [...document.querySelectorAll('.riddle-month')], links = [...nav.querySelectorAll('a[href^="#"]')];
  const load = async month => {
    const list = month && month.querySelector('.riddles');
    if (!list || !list.dataset.src || list.dataset.loaded) return;
    const word = month.querySelector('[data-load-error]');
    word.hidden = true;
    list.dataset.loaded = 'loading';
    try {
      const got = await fetch(list.dataset.src);
      if (!got.ok) throw new Error(got.status);
      list.innerHTML = await got.text();             // written by the build from the bank's files (bank/riddles.py checks them)
      list.dataset.loaded = 'yes';
    } catch (e) { delete list.dataset.loaded; word.hidden = false; }
  };
  const open = (month, address) => {
    for (const m of all) m.classList.toggle('is-open', m === month);
    for (const a of links) a.setAttribute('aria-expanded', String(!!month && a.hash === '#' + month.id));
    if (address) history.replaceState(null, '', month ? '#' + month.id : location.pathname + location.search);
    return load(month);
  };
  const fromAddress = async () => {
    let id = '';
    try { id = decodeURIComponent(location.hash.slice(1)); } catch (e) { /* "#%": it names no month, and no riddle */ }
    const riddle = /^r\d{4}-(\d\d)-/.exec(id);
    const month = riddle ? all.find(m => +m.dataset.month === +riddle[1]) : all.find(m => m.id === id);
    await open(month || null, false);
    if (riddle) { const li = document.getElementById(id); if (li) li.scrollIntoView(); }
  };
  document.documentElement.classList.add('months-js');
  fromAddress();
  addEventListener('hashchange', fromAddress);
  nav.addEventListener('click', e => {
    const a = e.target.closest('a[href^="#"]');
    if (!a) return;
    e.preventDefault();
    const month = document.getElementById(a.hash.slice(1));
    open(month && month.matches('.is-open') && !month.querySelector('[data-load-error]:not([hidden])') ? null : month, true);
  });
}

if (typeof document !== 'undefined') {
  document.documentElement.setAttribute('data-ready', '');          // site.js: from now on an error is not a failed page load
  const box = document.getElementById('riddle');
  if (box) show(box);
  const nav = document.querySelector('.riddle-months');
  if (nav) months(nav);
}
