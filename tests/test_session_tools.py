"""tools/session_logs.py, session_check.py and process_metrics.py on synthetic saved sessions (issue #40)."""
import csv
import json
from pathlib import Path

import pytest

from tools import process_metrics as pm
from tools import session_check as sc
from tools import session_logs as sl

# issue #40 4.1 number sheet (computed with frontend/building-test/session-guide.js guideOrder, shuffle on)
SHEET = {
    1: ["left_hand", "right_hand", "right_foot", "both_hands", "left_foot"],
    2: ["both_hands", "left_foot", "left_hand", "right_foot", "right_hand"],
    15: ["right_foot", "left_hand", "right_hand", "left_foot", "both_hands"],
    31: ["right_hand", "both_hands", "left_foot", "left_hand", "right_foot"],
    63: ["left_foot", "right_foot", "both_hands", "right_hand", "left_hand"],
}


def write_jsonl(path: Path, rows) -> None:
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


def directed_session(root: Path, name: str, number: int, outcomes: dict, *, photos_per_s: float = 5.0,
                     shuffle: bool = True, order=None, end_last: bool = True) -> Path:
    """A saved directed session. outcomes[motion] = seconds to the hit, or None for a 10 s timeout."""
    order = order or sl.guide_order(number, shuffle)
    d = root / name
    d.mkdir(parents=True)
    t = 1000.0
    markers = [{"server_ms": 0.0, "label": "session_start"}, {"server_ms": t, "label": "directed_start"}]
    events, frames, joints = [], [], []
    for i, motion in enumerate(order):
        t += 5000.0                                   # preparation countdown
        start = t
        markers.append({"server_ms": start, "label": f"motion:{motion}", "seq": i})
        hit = outcomes.get(motion)
        length = (hit + 0.05) if hit is not None else 10.0
        if hit is not None:
            events.append({"server_ms": start + hit * 1000.0, "event": {"type": "hit_3d", "joint": "right_wrist"},
                           "score": 1})
        n = int(length * photos_per_s)
        for k in range(n):
            ts = start + (k + 0.5) * 1000.0 / photos_per_s
            for cam in ("C0", "C1", "V"):
                frames.append({"camera": cam, "file": f"frames/{cam}/{int(ts)}.jpg", "t_ms": ts, "server_ms": ts})
            joints.append({"camera": "C0", "server_ms": ts - 1, "owner": True, "msg": {}})
            joints.append({"camera": "C1", "server_ms": ts - 1, "owner": False, "msg": {}})
        t = start + length * 1000.0
        if end_last or i < len(order) - 1:
            markers.append({"server_ms": t, "label": "directed_end", "seq": i})
    markers.append({"server_ms": t + 500.0, "label": "session_stop", "reason": "manual"})
    meta = {"session_id": name, "participant": name, "state": "saved", "stop_reason": "manual",
            "duration_ms": round(t + 500.0), "dropped": 0, "write_errors": 0,
            "stage": {"session_kind": "directed",
                      "guided": {"participant": number, "shuffle": shuffle, "order": order}}}
    (d / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    write_jsonl(d / "markers.jsonl", markers)
    write_jsonl(d / "events.jsonl", events)
    write_jsonl(d / "frames.jsonl", frames)
    write_jsonl(d / "joints.jsonl", joints)
    return d


def free_session(root: Path, name: str, seconds: float = 60.0) -> Path:
    d = root / name
    d.mkdir(parents=True)
    markers = [{"server_ms": 0.0, "label": "session_start"}, {"server_ms": 10.0, "label": "free_start"},
               {"server_ms": 10.0 + seconds * 1000.0, "label": "session_stop"}]
    frames = [{"camera": "C0", "file": f"f{k}.jpg", "t_ms": 20.0 + k * 200, "server_ms": 20.0 + k * 200}
              for k in range(int(seconds * 5))]
    joints = [{"camera": "C0", "server_ms": 15.0, "owner": True, "msg": {}}]
    meta = {"participant": name, "state": "saved", "stop_reason": "manual", "duration_ms": seconds * 1000 + 10,
            "stage": {"session_kind": "free"}}
    (d / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    write_jsonl(d / "markers.jsonl", markers)
    write_jsonl(d / "frames.jsonl", frames)
    write_jsonl(d / "joints.jsonl", joints)
    return d


def test_guide_order_matches_number_sheet_and_is_latin_square():
    for number, order in SHEET.items():
        assert sl.guide_order(number) == order
    for position in range(5):
        assert sorted(SHEET[n][position] for n in sl.SCREEN_NUMBERS) == sorted(sl.MOTIONS)
    assert sl.guide_order(7, shuffle=False) == list(sl.MOTIONS)


def test_windows_hits_and_timeouts(tmp_path):
    d = directed_session(tmp_path, "R00", 1, {"left_hand": 1.2, "right_hand": 0.8, "right_foot": None,
                                               "both_hands": 2.0, "left_foot": 3.5})
    ws = {w.motion: w for w in sl.load_session(d).windows()}
    assert [w.motion for w in sl.load_session(d).windows()] == SHEET[1]
    assert ws["left_hand"].broke and ws["left_hand"].first_hit_s == pytest.approx(1.2)
    assert ws["left_hand"].window_s == pytest.approx(1.25)
    assert not ws["right_foot"].broke and ws["right_foot"].full_length
    assert sl.load_session(d).frames_by_camera(ws["right_foot"].start_ms, ws["right_foot"].end_ms,
                                               judging_only=True) == {"C0": 50}


def test_session_check_passes_a_good_rehearsal(tmp_path, capsys):
    d = directed_session(tmp_path, "R00", 15, {m: 1.0 for m in sl.MOTIONS})
    r = sc.check(d, screen_number=15)
    assert r.fails == 0 and r.warns == 0, r.lines
    assert sc.main([str(d), "--screen-number", "15"]) == 0
    assert "[OK] R00" in capsys.readouterr().out


def test_session_check_flags_wrong_number_shuffle_off_and_thin_cells(tmp_path):
    d = directed_session(tmp_path, "M01", 2, {m: 0.4 for m in sl.MOTIONS})   # 0.45 s windows -> 2 photos each
    r = sc.check(d, screen_number=1)
    assert any("화면 입력 번호가 2" in line for line in r.lines)
    assert any("3장 미만" in line for line in r.lines)
    off = directed_session(tmp_path, "M02", 2, {m: 1.0 for m in sl.MOTIONS}, shuffle=False)
    assert any("순서 섞기가 꺼져" in line for line in sc.check(off).lines)


def test_session_check_flags_missing_end_and_free_session(tmp_path):
    d = directed_session(tmp_path, "M03", 31, {m: 1.0 for m in sl.MOTIONS}, end_last=False)
    r = sc.check(d)
    assert r.fails and any("directed_end 없이" in line for line in r.lines)
    f = free_session(tmp_path, "M03_free")
    rf = sc.check(f)
    assert rf.fails == 0 and any("자유 동작 60.0초" in line for line in rf.lines)


def test_process_metrics_rows_and_timeouts(tmp_path):
    root = tmp_path / "pck"
    directed_session(root, "M01", 1, {"left_hand": 1.0, "right_hand": 2.0, "right_foot": None,
                                       "both_hands": 1.5, "left_foot": 3.0})
    directed_session(root, "R00", 2, {m: 1.0 for m in sl.MOTIONS})
    free_session(root, "M01_free")
    motions, sessions = pm.collect(root, prefix="M")
    assert {s["participant"] for s in sessions} == {"M01", "M01_free"}
    rows = {r["motion"]: r for r in motions}
    assert rows["right_foot"]["status"] == "timeout" and rows["right_foot"]["time_to_break_s"] == 10.0
    assert rows["right_hand"]["status"] == "broke" and rows["right_hand"]["time_to_break_s"] == pytest.approx(2.05)
    assert rows["right_hand"]["first_hit_s"] == pytest.approx(2.0) and rows["right_hand"]["hits"] == 1
    m01 = next(s for s in sessions if s["participant"] == "M01")
    assert m01["n_motions"] == 5 and m01["n_timeouts"] == 1


def test_process_metrics_writes_files(tmp_path):
    root = tmp_path / "pck"
    for i, number in enumerate(sl.SCREEN_NUMBERS):
        directed_session(root, f"M{i + 1:02d}", number,
                         {m: 0.5 + 0.4 * k + 0.1 * i for k, m in enumerate(sl.MOTIONS)})
    out = tmp_path / "out"
    result = pm.run(root, out, prefix="M")
    with (out / "process_motions.csv").open(encoding="utf-8") as f:
        assert len(list(csv.DictReader(f))) == 25
    assert result["timeouts"] == 0
    assert result["per_motion"]["left_hand"]["n"] == 5
    assert json.loads((out / "process.json").read_text(encoding="utf-8"))["n_cells"] == 25


def test_process_metrics_anova(tmp_path):
    pytest.importorskip("pingouin")
    root = tmp_path / "pck"
    for i, number in enumerate(sl.SCREEN_NUMBERS * 2):
        directed_session(root, f"M{i + 1:02d}", number,
                         {m: 0.5 + 1.0 * k + 0.13 * ((i * 7 + k * 3) % 5) for k, m in enumerate(sl.MOTIONS)})
    result = pm.run(root, tmp_path / "out", prefix="M")
    assert result["n_participants"] == 10 and result["dropped_incomplete"] == []
    assert result["rm_anova"][0]["p_unc"] < 0.05
    assert "friedman" in result and "pairwise_t_holm" in result


def test_lead_counts_hit_and_photos_before_the_marker(tmp_path):
    d = directed_session(tmp_path, "R00", 1, {m: 0.4 for m in sl.MOTIONS})
    s = sl.load_session(d)
    w0 = s.windows()[2]
    # a hit 47 ms before the marker (the marker reached the server late) and photos in the 0.5 s before it
    events = [json.loads(line) for line in (d / "events.jsonl").read_text(encoding="utf-8").splitlines()]
    events = [e for e in events if abs(e["server_ms"] - (w0.start_ms + 400.0)) > 1.0]
    events.append({"server_ms": w0.start_ms - 47.0, "event": {"type": "hit_3d"}, "score": 1})
    write_jsonl(d / "events.jsonl", events)
    frames = [json.loads(line) for line in (d / "frames.jsonl").read_text(encoding="utf-8").splitlines()]
    joints = [json.loads(line) for line in (d / "joints.jsonl").read_text(encoding="utf-8").splitlines()]
    for ts in (w0.start_ms - 400.0, w0.start_ms - 300.0, w0.start_ms - 200.0, w0.start_ms - 600.0):
        frames.append({"camera": "C0", "file": f"frames/C0/{int(ts)}.jpg", "t_ms": ts, "server_ms": ts})
    joints.append({"camera": "C0", "server_ms": w0.start_ms - 700.0, "owner": True, "msg": {}})
    write_jsonl(d / "frames.jsonl", frames)
    write_jsonl(d / "joints.jsonl", joints)

    s = sl.load_session(d)
    w = s.windows()[2]
    assert w.lead_start_ms == pytest.approx(w.start_ms - 500.0)
    assert w.broke and w.first_hit_s == pytest.approx(-0.047)         # the hit before the marker still breaks it
    assert w.window_s == pytest.approx(0.45)                          # time to break is still from the marker
    with_lead = s.frames_by_camera(w.scan_start_ms, w.end_ms, judging_only=True)["C0"]
    without = s.frames_by_camera(w.start_ms, w.end_ms, judging_only=True)["C0"]
    assert with_lead == without + 3                                   # -400, -300, -200 ms count, -600 ms does not
    rows = {r["motion"]: r for r in pm.collect(tmp_path)[0] if r["participant"] == "R00"}
    assert rows[w.motion]["status"] == "broke" and rows[w.motion]["time_to_break_s"] == pytest.approx(0.45)


def test_lead_never_reaches_the_marker_before(tmp_path):
    d = directed_session(tmp_path, "R00", 1, {m: 1.0 for m in sl.MOTIONS})
    markers = [json.loads(line) for line in (d / "markers.jsonl").read_text(encoding="utf-8").splitlines()]
    second = [m for m in markers if m["label"].startswith("motion:")][1]
    prev_end = next(m for m in markers if m["label"] == "directed_end" and m["seq"] == 0)
    second["server_ms"] = prev_end["server_ms"] + 200.0               # only 0.2 s of preparation
    write_jsonl(d / "markers.jsonl", markers)
    w = sl.load_session(d).windows()[1]
    assert w.lead_start_ms == pytest.approx(prev_end["server_ms"])
    assert all(t > prev_end["server_ms"] for t in w.hits)             # the previous motion's hit is not taken
