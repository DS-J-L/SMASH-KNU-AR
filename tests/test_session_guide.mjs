import test from 'node:test';
import assert from 'node:assert/strict';
import {GUIDE_MOTIONS, GUIDE_TIMES, guideOrder, guideTimeline, guideAt, guideSkip, guideMarkers} from '../frontend/building-test/session-guide.js';

test('every participant number gives the same order each time, a permutation of the five motions', () => {
  const ids = GUIDE_MOTIONS.map(m => m.id).sort();
  for (let n = 1; n <= 9; n++) {
    const a = guideOrder(n, true);
    assert.deepEqual([...a].sort(), ids);
    assert.deepEqual(guideOrder(n, true), a);
  }
  assert.deepEqual(guideOrder(5, false), GUIDE_MOTIONS.map(m => m.id));
  assert.ok(new Set([1, 2, 3, 4, 5, 6, 7, 8, 9].map(n => guideOrder(n, true).join())).size >= 7, 'orders differ between participants');
  for (const position of [0, 1, 2, 3, 4]) {
    const firsts = new Set([1, 2, 3, 4, 5, 6, 7, 8, 9].map(n => guideOrder(n, true)[position]));
    assert.ok(firsts.size >= 3, `position ${position} is not always the same motion`);
  }
});

test('the timeline is lead, then prep 5 s + do 10 s per motion, back to back (no free part)', () => {
  const order = guideOrder(1, false), tl = guideTimeline(order, GUIDE_TIMES);
  assert.deepEqual(tl.segs.map(s => s.kind), ['lead', ...order.flatMap(() => ['prep', 'do'])]);
  assert.equal(tl.segs[0].start, 0);
  tl.segs.slice(1).forEach((s, i) => assert.equal(s.start, tl.segs[i].end));
  assert.equal(tl.total, (5 + 5 * (5 + 10)) * 1000);                                   // 80 s at most
  assert.ok(tl.segs.filter(s => s.kind === 'prep').every(s => s.end - s.start === 5000));
  assert.ok(tl.segs.filter(s => s.kind === 'do').every(s => s.end - s.start === 10000));
  assert.equal(guideTimeline(order, {...GUIDE_TIMES, motionS: 1}).total, (5 + 5 * (5 + 1)) * 1000);
});

test('guideAt reports the segment, the time left and the progress', () => {
  const tl = guideTimeline(guideOrder(1, false), {leadS: 1, prepS: 1, motionS: 2});
  assert.equal(guideAt(tl, 0).seg.kind, 'lead');
  const prep = guideAt(tl, 1500);
  assert.equal(prep.seg.kind, 'prep'); assert.equal(prep.remainingMs, 500); assert.equal(prep.progress, 0.5);
  assert.equal(guideAt(tl, 2000).seg.kind, 'do');
  assert.equal(guideAt(tl, tl.total - 1).seg.kind, 'do');
  assert.equal(guideAt(tl, tl.total).done, true);
});

test('guideSkip: a broken building ends its motion at once and the rest moves up', () => {
  const tl = guideTimeline(guideOrder(1, false), {leadS: 1, prepS: 1, motionS: 4});    // lead 0-1000, prep 1000-2000, do 2000-6000
  const cut = guideSkip(tl, 3000);
  assert.equal(cut.total, tl.total - 3000);
  assert.deepEqual(cut.segs[2], {...tl.segs[2], end: 3000, broke: true});
  assert.equal(cut.segs[3].kind, 'prep'); assert.equal(cut.segs[3].start, 3000); assert.equal(cut.segs[3].end, 4000);
  cut.segs.slice(1).forEach((s, i) => assert.equal(s.start, cut.segs[i].end));
  assert.equal(guideAt(cut, 3000).seg.kind, 'prep');
  assert.equal(guideSkip(tl, 1500), tl, 'a preparation cannot be cut short');
  assert.equal(guideSkip(tl, 2000), tl, 'nor the very start of a motion');
  const last = guideSkip(tl, tl.total - 500);                                          // the last motion: the run ends there
  assert.equal(last.total, tl.total - 500); assert.equal(guideAt(last, last.total).done, true);
});

test('markers: directed_start at the first preparation, motion:<id> at each motion, directed_end when it stops', () => {
  const order = ['right_hand', 'both_hands'].concat(GUIDE_MOTIONS.map(m => m.id).filter(id => !['right_hand', 'both_hands'].includes(id)));
  const tl = guideTimeline(order, {...GUIDE_TIMES, motionS: 1});
  const all = [...tl.segs.keys(), tl.segs.length].flatMap(i => guideMarkers(tl, i).map(m => m.label));
  assert.deepEqual(all, ['directed_start', ...order.flatMap(id => [`motion:${id}`, 'directed_end'])]);
  assert.equal(all.filter(l => l.startsWith('motion:')).length, 5);
  assert.ok(!all.includes('free_start'));                                              // the free part is its own session
  assert.deepEqual(guideMarkers(tl, 0), []);                                           // the lead writes nothing
  assert.deepEqual(guideMarkers(tl, 99), []);
  assert.deepEqual(guideMarkers(tl, tl.segs.length), [{label: 'directed_end', seq: 4}]);
});
