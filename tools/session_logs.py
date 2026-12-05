"""Shared readers for the sessions the server saves for the user test (backend/pck_recorder.py layout).

Used by tools/session_check.py (rehearsal / on-the-day check of one session) and tools/process_metrics.py
(H2 of issue #40: time to break per directed motion). Standard library only, so both run on any laptop.

A directed session writes these markers (frontend/building-test/session-guide.js guideMarkers):
    directed_start                 the first "next motion" countdown begins
    motion:<id>   (seq = index)    a motion starts (the building can be hit from now on)
    directed_end  (seq = index)    that motion ends: the building broke (guideSkip) or its time ran out
In a directed run the stage blasts the whole building on the first hit (main.js prepareDirected), so a hit event
(events.jsonl, type "hit_3d") inside a motion window is the break of that motion's building. The window also takes
the LEAD_S before its marker (hits and photos), see Window.
"""
from __future__ import annotations

import json
from bisect import bisect_right
from dataclasses import dataclass, field
from pathlib import Path

MOTIONS = ("left_hand", "right_hand", "left_foot", "right_foot", "both_hands")   # session-guide.js GUIDE_MOTIONS
MOTION_S = 10.0              # every motion's length (GUIDE_MOTIONS[].sec)
FULL_LENGTH_SLACK_S = 0.5    # a window this close to the motion length ran out of time
LEAD_S = 0.5                 # hits and photos this long before the motion marker belong to the motion (see Window)
MOTION_PREFIX = "motion:"
SCREEN_NUMBERS = (1, 2, 15, 31, 63)   # issue #40 4.1: these numbers give a Latin square with shuffle on
_MASK = 0xFFFFFFFF


def read_jsonl(path: Path) -> list[dict]:
    """Rows of a .jsonl file; a missing file is empty, a broken line (cut off by a crash) is skipped."""
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue
    return rows


def _imul(a: int, b: int) -> int:
    return (a * b) & _MASK


def _mulberry32(seed: int):
    state = seed & _MASK

    def random() -> float:
        nonlocal state
        state = (state + 0x6D2B79F5) & _MASK
        t = _imul(state ^ (state >> 15), 1 | state)
        t = ((t + _imul(t ^ (t >> 7), 61 | t)) & _MASK) ^ t
        return ((t ^ (t >> 14)) & _MASK) / 4294967296
    return random


def guide_order(participant: int, shuffle: bool = True) -> list[str]:
    """The motion order the PC shows for a screen number (a port of session-guide.js guideOrder)."""
    ids = list(MOTIONS)
    if not shuffle:
        return ids
    random = _mulberry32(int(participant) * 7919 + 13)
    for i in range(len(ids) - 1, 0, -1):
        j = int(random() * (i + 1))
        ids[i], ids[j] = ids[j], ids[i]
    return ids


@dataclass
class Window:
    """One directed motion of a session: from its motion:<id> marker to the directed_end that closes it.

    The swing starts in the last moment of the preparation countdown (the building cannot be hit yet, but the
    person is already moving), and the marker reaches the server a little after the motion really starts. A hit
    can therefore come before the marker (first_hit_s < 0) and a quick motion has few photos. Hits and photos from
    `lead_start_ms` (LEAD_S before the marker, never earlier than the marker before it) count for this motion;
    time to break (window_s) is still measured from the marker."""
    seq: int | None
    motion: str
    start_ms: float
    end_ms: float | None                      # None: the session stopped before the motion ended
    hits: list[float] = field(default_factory=list)   # server_ms of hit events from lead_start_ms to the end
    lead_start_ms: float | None = None        # where hits and photos start to count; None: at the marker

    @property
    def scan_start_ms(self) -> float:
        return self.start_ms if self.lead_start_ms is None else self.lead_start_ms

    @property
    def window_s(self) -> float | None:
        return None if self.end_ms is None else (self.end_ms - self.start_ms) / 1000.0

    @property
    def first_hit_s(self) -> float | None:
        return (self.hits[0] - self.start_ms) / 1000.0 if self.hits else None

    @property
    def broke(self) -> bool:
        return bool(self.hits)

    @property
    def full_length(self) -> bool:
        return self.window_s is not None and self.window_s >= MOTION_S - FULL_LENGTH_SLACK_S


@dataclass
class Session:
    path: Path
    meta: dict
    markers: list[dict]
    events: list[dict]
    frames: list[dict]
    joints: list[dict]

    @property
    def name(self) -> str:
        return self.meta.get("participant") or self.path.name

    @property
    def kind(self) -> str:
        """'directed', 'free' or 'unknown' (meta stage.session_kind, else guessed from the markers)."""
        kind = (self.meta.get("stage") or {}).get("session_kind")
        if kind in ("directed", "free"):
            return kind
        if any(m.get("label", "").startswith(MOTION_PREFIX) for m in self.markers):
            return "directed"
        if any(m.get("label") == "free_start" for m in self.markers):
            return "free"
        return "unknown"

    @property
    def guided(self) -> dict:
        return (self.meta.get("stage") or {}).get("guided") or {}

    def marker_ms(self, label: str) -> float | None:
        return next((m["server_ms"] for m in self.markers if m.get("label") == label), None)

    def hit_times(self) -> list[float]:
        return sorted(e["server_ms"] for e in self.events
                      if isinstance(e.get("event"), dict) and e["event"].get("type", "hit_3d") == "hit_3d")

    def windows(self) -> list[Window]:
        """Directed motion windows in the order they were shown."""
        marks = sorted(self.markers, key=lambda m: m["server_ms"])
        hits = self.hit_times()
        out: list[Window] = []
        for i, m in enumerate(marks):
            label = m.get("label", "")
            if not label.startswith(MOTION_PREFIX):
                continue
            end = None
            for later in marks[i + 1:]:
                if later.get("label") == "directed_end" and later.get("seq", m.get("seq")) == m.get("seq"):
                    end = later["server_ms"]
                    break
                if later.get("label", "").startswith(MOTION_PREFIX) or later.get("label") == "session_stop":
                    break
            stop = end if end is not None else self.marker_ms("session_stop")
            previous = marks[i - 1]["server_ms"] if i else float("-inf")   # the lead never reaches the marker before
            lead_start = max(m["server_ms"] - LEAD_S * 1000.0, previous)
            inside = [t for t in hits if t >= lead_start and (t > previous) and (stop is None or t <= stop)]
            out.append(Window(m.get("seq"), label[len(MOTION_PREFIX):], m["server_ms"], end, inside, lead_start))
        return out

    def frames_by_camera(self, start_ms: float, end_ms: float | None, judging_only: bool = False) -> dict[str, int]:
        """Saved photos per camera between two server times. With `judging_only`, only photos taken while that
        phone's joints were the judging ones (joints.jsonl owner = true), as tools/pck_eval.py scores by default."""
        owner_at: dict[str, tuple[list[float], list[bool]]] = {}
        if judging_only:
            for j in sorted(self.joints, key=lambda r: r["server_ms"]):
                times, flags = owner_at.setdefault(j.get("camera"), ([], []))
                times.append(j["server_ms"])
                flags.append(bool(j.get("owner")))
        counts: dict[str, int] = {}
        for f in self.frames:
            t = f.get("server_ms")
            if t is None or t < start_ms or (end_ms is not None and t > end_ms):
                continue
            cam = f.get("camera")
            if judging_only:
                times, flags = owner_at.get(cam, ([], []))
                k = bisect_right(times, t) - 1
                if k < 0 or not flags[k]:
                    continue
            counts[cam] = counts.get(cam, 0) + 1
        return counts


def load_session(path: Path) -> Session:
    meta = json.loads((path / "meta.json").read_text(encoding="utf-8"))
    return Session(path, meta, read_jsonl(path / "markers.jsonl"), read_jsonl(path / "events.jsonl"),
                   read_jsonl(path / "frames.jsonl"), read_jsonl(path / "joints.jsonl"))


def session_dirs(root: Path) -> list[Path]:
    """`root` itself when it is a session, else its saved session folders (not _unsaved/)."""
    if (root / "meta.json").exists():
        return [root]
    return sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith("_") and (p / "meta.json").exists())
