// Unit tests of the riddle of the day (node --test): which riddle a day gets.  No dependencies.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { dayOf, placeOf } from '../../site/static/js/riddle.js';

test('the day is the one on a calendar in Zurich, whatever the visitor\'s clock says', () => {
  // 23:30 in Zurich on 5 December 2026 (winter: one hour ahead of UTC), and half an hour later
  const before = dayOf(new Date('2026-12-05T22:30:00Z')), after = dayOf(new Date('2026-12-05T23:30:00Z'));
  assert.equal(after, before + 1);
  assert.equal(before, Date.UTC(2026, 11, 5) / 86400000);
  // summer time: two hours ahead, so midnight in Zurich is 22:00 UTC
  assert.equal(dayOf(new Date('2026-07-01T21:59:00Z')), Date.UTC(2026, 6, 1) / 86400000);
  assert.equal(dayOf(new Date('2026-07-01T22:01:00Z')), Date.UTC(2026, 6, 2) / 86400000);
  // the same instant gives the same day everywhere: the zone asked for is Zurich's, not the machine's
  assert.equal(dayOf(new Date('2026-12-05T12:00:00Z')), dayOf(new Date('2026-12-05T12:00:00Z'), 'Europe/Zurich'));
});

test('one riddle a day, each in its turn: none comes back before all have been shown', () => {
  const count = 239, first = dayOf(new Date('2026-12-05T12:00:00Z'));
  const places = Array.from({ length: count }, (_, k) => placeOf(first + k, count));
  assert.equal(new Set(places).size, count);
  assert.ok(places.every(p => Number.isInteger(p) && p >= 0 && p < count));
  assert.equal(placeOf(first + count, count), places[0]);          // and then round again
  assert.equal(placeOf(first + 1, count), (places[0] + 1) % count);
});

test('a day before 1970 still has a place', () => {
  assert.equal(placeOf(-1, 7), 6);
  assert.equal(placeOf(-7, 7), 0);
});
