// riddle.js: the riddle of the day, in the Miscellaneous block of the home page; and on riddles.html, its months.
// The build mixes the riddles once and for all and writes each to static/riddles/<place>.json (bank/riddles.py); the
// page takes the one whose place is the number of the day modulo how many there are. So every visitor has the same
// riddle on a given day, it changes at midnight in Zurich, and none comes back before all have been shown. Only that
// one riddle is fetched, a few hundred bytes. (The whole list: riddles.html, written by the build.)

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
    if (!got.ok) return;
    riddle = await got.json();
  } catch (e) { return; }                      // no network: the block keeps its link to all the riddles
  // what the build wrote: text with <sup> and <sub> alone, a figure of plain shapes (bank/riddles.py checks both)
  const text = box.querySelector('.riddle-text'), figure = box.querySelector('.riddle-fig'), answer = box.querySelector('.riddle-answer');
  text.innerHTML = riddle.text;
  if (riddle.figure) {
    figure.innerHTML = riddle.figure;
    if (riddle.alt) { figure.setAttribute('role', 'img'); figure.setAttribute('aria-label', riddle.alt); }      // what it shows, in words
    figure.hidden = false;
  }
  answer.querySelector('.riddle-said').innerHTML = riddle.answer;
  if (riddle.why) answer.querySelector('.riddle-why').innerHTML = riddle.why; else answer.querySelector('.riddle-why').hidden = true;
  answer.hidden = false;
  box.dataset.riddle = riddle.id;
}

// riddles.html: the months folded, one open at a time under their row. A month's name opens it, and again closes it; the
// address keeps it (#october), without a new step in the history and without the page jumping down to it. A month's
// riddles are fetched the first time it opens (the build writes each month to static/riddles/months/MM.html), so the page
// arrives light however many there are. A link to a month or to one riddle (#r2019-03-d1) opens that month.
function months(nav) {
  const all = [...document.querySelectorAll('.riddle-month')], links = [...nav.querySelectorAll('a[href^="#"]')];
  const load = async month => {
    const list = month && month.querySelector('.riddles');
    if (!list || !list.dataset.src || list.dataset.loaded) return;
    list.dataset.loaded = 'loading';
    try {
      const got = await fetch(list.dataset.src);
      if (!got.ok) throw new Error(got.status);
      list.innerHTML = await got.text();             // written by the build from the bank's files (bank/riddles.py checks them)
      list.dataset.loaded = 'yes';
    } catch (e) { delete list.dataset.loaded; }      // no network: the next opening tries again
  };
  const open = (month, address) => {
    for (const m of all) m.classList.toggle('is-open', m === month);
    for (const a of links) a.setAttribute('aria-expanded', String(!!month && a.hash === '#' + month.id));
    if (address) history.replaceState(null, '', month ? '#' + month.id : location.pathname + location.search);
    return load(month);
  };
  const fromAddress = async () => {
    const id = decodeURIComponent(location.hash.slice(1));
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
    open(month && month.classList.contains('is-open') ? null : month, true);
  });
}

if (typeof document !== 'undefined') {
  const box = document.getElementById('riddle');
  if (box) show(box);
  const nav = document.querySelector('.riddle-months');
  if (nav) months(nav);
}
