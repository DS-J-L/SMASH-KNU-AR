// Directed session (2026-11-28, user; changed 2026-11-29): the PC shows one directed motion after another with a
// countdown, so the server gets every motion's start time on its own (markers.jsonl: directed_start, motion:<id>,
// directed_end; tools/pck_eval.py labels photos from those). The free part is its own session now. A motion is one
// hit on a fresh building: it ends as soon as the building breaks (guideSkip) or after its time. During the
// preparation the building cannot be hit. Pure functions: the page only draws what they return.

export const GUIDE_MOTIONS = [
  { id: 'left_hand', label: '왼손', how: '왼손 주먹으로 건물을 한 번 세게 치세요', sec: 10 },
  { id: 'right_hand', label: '오른손', how: '오른손 주먹으로 건물을 한 번 세게 치세요', sec: 10 },
  { id: 'left_foot', label: '왼발', how: '왼발로 건물을 한 번 세게 차세요 (오른발로 균형)', sec: 10 },
  { id: 'right_foot', label: '오른발', how: '오른발로 건물을 한 번 세게 차세요 (왼발로 균형)', sec: 10 },
  { id: 'both_hands', label: '양손', how: '두 손으로 동시에 건물을 한 번 세게 치세요', sec: 10 },
];

// leadS: getting ready before the first cue; prepS: the "next motion" countdown (the building cannot be hit);
// motionS (when set) replaces every motion's own length (the browser tests shorten the run with it).
export const GUIDE_TIMES = { leadS: 5, prepS: 5, motionS: null };

function mulberry32(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6D2B79F5) >>> 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// The same participant number always gives the same order (a repeat of the session is comparable); another number
// gives another one. Without `shuffle` the list order is used.
export function guideOrder(participant, shuffle = true) {
  const ids = GUIDE_MOTIONS.map(m => m.id);
  if (!shuffle) return ids;
  const random = mulberry32((Math.trunc(Number(participant) || 0) * 7919 + 13) >>> 0);
  for (let i = ids.length - 1; i > 0; i--) {
    const j = Math.floor(random() * (i + 1));
    [ids[i], ids[j]] = [ids[j], ids[i]];
  }
  return ids;
}

// Segments in order: lead, then for every motion prep + do. Times in ms from the session start.
export function guideTimeline(order, times = GUIDE_TIMES) {
  const segs = [];
  let at = 0;
  const add = (kind, ms, extra = {}) => { segs.push({ kind, start: at, end: at + ms, ...extra }); at += ms; };
  add('lead', times.leadS * 1000);
  order.forEach((id, index) => {
    const motion = GUIDE_MOTIONS.find(m => m.id === id);
    add('prep', times.prepS * 1000, { id, index });
    add('do', (times.motionS ?? motion.sec) * 1000, { id, index });
  });
  return { segs, total: at, order: [...order] };
}

// The motion being done at `ms` ends now (its building broke): later segments move up by what was left of it.
export function guideSkip(timeline, ms) {
  const index = timeline.segs.findIndex(s => s.kind === 'do' && ms > s.start && ms < s.end);
  if (index < 0) return timeline;
  const delta = timeline.segs[index].end - ms;
  const segs = timeline.segs.map((s, i) => i < index ? s : i === index ? { ...s, end: ms, broke: true }
    : { ...s, start: s.start - delta, end: s.end - delta });
  return { ...timeline, segs, total: timeline.total - delta };
}

// Where a run is `ms` after its start: the segment, its index, the time left in it and how far into it it is (0..1).
export function guideAt(timeline, ms) {
  const { segs, total } = timeline;
  if (ms >= total) return { done: true, index: segs.length, seg: null, remainingMs: 0, progress: 1 };
  const index = Math.max(0, segs.findIndex(s => ms >= s.start && ms < s.end));
  const seg = segs[index];
  return { done: false, index, seg, remainingMs: seg.end - ms, progress: (ms - seg.start) / (seg.end - seg.start) };
}

// Markers to write when the run enters segment `index` (the previous one is `segs[index - 1]`); `index` one past the
// last segment is the end of the run.
export function guideMarkers(timeline, index) {
  const seg = timeline.segs[index], prev = timeline.segs[index - 1];
  const out = [];
  if (prev?.kind === 'do') out.push({ label: 'directed_end', seq: prev.index });
  if (!seg) return out;
  if (seg.kind === 'prep' && seg.index === 0) out.push({ label: 'directed_start' });
  if (seg.kind === 'do') out.push({ label: `motion:${seg.id}`, seq: seg.index });
  return out;
}

export const motionLabel = id => GUIDE_MOTIONS.find(m => m.id === id)?.label ?? id;
