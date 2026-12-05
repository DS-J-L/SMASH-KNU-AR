"""tools/pck_eval.py on synthetic 2-camera-stage sessions (no RTMPose: a fake reference model)."""
import csv
import json
from pathlib import Path

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")
pytest.importorskip("pingouin")

from tools import pck_eval as pe  # noqa: E402

CALIB_W, CALIB_H = 960, 720          # phone video size used for calibration
IMG_W, IMG_H = 480, 360              # saved JPEG size (calibration image resized)
K = {"fx": 800.0, "fy": 800.0, "cx": 480.0, "cy": 360.0, "width": CALIB_W, "height": CALIB_H}
R = [1, 0, 0, 0, 1, 0, 0, 0, 1]
T = [0.0, 0.0, 3.0]
SCHEDULE = [("right_punch", 2.0), ("left_punch", 2.0), ("kick", 2.0)]
START = 10_000.0                     # server_ms of the 'directed_start' marker
ERROR_PX = {"right_punch": 2.0, "left_punch": 4.0, "kick": 40.0}   # reference vs system disagreement
NAMES = list(pe.JOINTS)
TRUTH: dict[int, np.ndarray] = {}


def body(dx: float = 0.0) -> dict:
    """A standing person in the phone's marker frame (metres)."""
    y = {"nose": -0.8, "left_shoulder": -0.6, "right_shoulder": -0.6, "left_elbow": -0.35, "right_elbow": -0.35,
         "left_wrist": -0.1, "right_wrist": -0.1, "left_hip": 0.0, "right_hip": 0.0,
         "left_knee": 0.4, "right_knee": 0.4, "left_ankle": 0.8, "right_ankle": 0.8}
    x = {n: (0.2 if n.startswith("left") else -0.2 if n.startswith("right") else 0.0) for n in y}
    return {n: [x[n] + dx, y[n], 0.0] for n in y}


def to_px(p):
    c = np.array(p) + np.array(T)
    return np.array([(K["fx"] * c[0] / c[2] + K["cx"]) * IMG_W / CALIB_W,
                     (K["fy"] * c[1] / c[2] + K["cy"]) * IMG_H / CALIB_H])


def landmarks(joints: dict) -> list:
    """33 normalized MediaPipe landmarks consistent with the 3D joints (as the phone sends them)."""
    out = [[0.0, 0.0, 0.0]] * 33
    for n, i in pe.MEDIAPIPE.items():
        if joints.get(n) is not None:
            px = to_px(joints[n])
            out[i] = [px[0] / IMG_W, px[1] / IMG_H, 0.99]
    return out


def frame_line(t_ms, server_ms, joints, owner=True, valid=True):
    return {"camera": "C0", "server_ms": server_ms, "owner": owner,
            "msg": {"type": "mono3d_frame", "t_ms": t_ms, "valid": valid,
                    "joints": joints if valid else None, "landmarks": landmarks(joints)}}


def write_session(root: Path, pid: str, skill: float = 1.0, missing_wrist: bool = False, noise_px: float = 0.0,
                  owner=True, untracked_kick: bool = False) -> None:
    rng = np.random.default_rng(int(pid[1:]))
    s = root / f"s_{pid}"
    (s / "frames" / "C0").mkdir(parents=True)
    (s / "meta.json").write_text(json.dumps({"session_id": s.name, "participant": pid}))
    calib = {"type": "mono3d_calib", "image": {"width": CALIB_W, "height": CALIB_H}, "K": K,
             "camera": {"R": R, "t": T}}
    (s / "calib.jsonl").write_text(json.dumps({"camera": "C0", "server_ms": 0, "msg": calib}) + "\n")
    (s / "markers.jsonl").write_text(json.dumps({"server_ms": START, "label": "directed_start"}) + "\n")
    frames, joints = [], []
    for i in range(-3, 30):                      # 5 images/s, a few before the start marker
        server_ms = START + i * 200
        t_img = 50_000 + i * 200                 # phone time of the inference the JPEG shows
        motion = pe.motion_at(server_ms, START, SCHEDULE)
        key = len(TRUTH) + 1
        img = np.zeros((IMG_H, IMG_W, 3), np.uint8)
        img[0, 0] = (key % 256, key // 256, 0)  # PNG keeps it exact: the fake reference reads it back
        name = f"frames/C0/{t_img}.png"
        cv2.imwrite(str(s / name), img)
        sysj = body()
        if missing_wrist:
            sysj["right_wrist"] = None
        err = ERROR_PX.get(motion or "", 0.0) * skill
        ref = np.array([to_px(body()[n]) for n in NAMES])
        if motion == "kick":
            ref[[NAMES.index("left_ankle"), NAMES.index("right_ankle")], 0] += err
        else:
            ref[:, 0] += err
        if motion and noise_px:
            ref += rng.normal(0, noise_px * (2.0 if motion == "kick" else 1.0), ref.shape)
        TRUTH[key] = ref
        frames.append({"camera": "C0", "file": name, "t_ms": t_img, "server_ms": server_ms})
        # The previous inference's frame was sent 3 ms before this image's time: nearest in time, but stale.
        joints.append(frame_line(t_img - 3, server_ms - 3, body(dx=0.5), owner))
        # This image's frame is sent 40 ms later (inference + send delay).
        joints.append(frame_line(t_img + 40, server_ms + 40, sysj, owner,
                                 valid=not (untracked_kick and motion == "kick")))
    (s / "frames.jsonl").write_text("".join(json.dumps(f) + "\n" for f in frames))
    (s / "joints.jsonl").write_text("".join(json.dumps(j) + "\n" for j in joints))


def fake_reference(img):
    ref13 = TRUTH[int(img[0, 0, 0]) + 256 * int(img[0, 0, 1])]
    kps = np.zeros((2, 17, 2))
    scores = np.full((2, 17), 0.9)
    for n, j in pe.JOINTS.items():
        kps[0, j] = ref13[NAMES.index(n)]
    kps[1] = kps[0] + [200, 0]                 # a second person (operator) far from the prediction
    scores[0, [1, 2, 3, 4]] = 0.1              # eyes/ears unused
    return kps, scores


def read_summary(out: Path) -> dict:
    return {(r["participant"], r["motion"]): r for r in csv.DictReader((out / "pck_summary.csv").open())}


def test_projection_matches_known_pixels():
    cal = pe.parse_calib({"server_ms": 0, "msg": {"image": {"width": CALIB_W, "height": CALIB_H}, "K": K,
                                                  "camera": {"R": R, "t": T}}})
    p = pe.project(cal, {"nose": [0.0, -0.8, 0.0]}, IMG_W, IMG_H)["nose"]
    assert np.allclose(p, to_px([0.0, -0.8, 0.0]))


def test_motion_schedule():
    assert pe.motion_at(START - 1, START, SCHEDULE) is None
    assert pe.motion_at(START + 1999, START, SCHEDULE) == "right_punch"
    assert pe.motion_at(START + 4500, START, SCHEDULE) == "kick"
    assert pe.motion_at(START + 6000, START, SCHEDULE) is None


def test_frame_for_image_takes_first_frame_after_the_image():
    times = [997.0, 1040.0, 1073.0]
    assert pe.frame_for_image(times, 1000.0) == 1          # not 997, although it is nearer
    assert pe.frame_for_image(times, 1040.0) == 1
    assert pe.frame_for_image(times, 1100.0) is None       # nothing after
    assert pe.frame_for_image([2000.0], 1000.0) is None    # too late to be the same inference


def test_pck_values_exact(tmp_path):
    TRUTH.clear()
    root = tmp_path / "pck"
    write_session(root, "P01")
    write_session(root, "P04", missing_wrist=True)
    out = tmp_path / "results"
    result = pe.run(root, out, fake_reference, SCHEDULE)
    summary = read_summary(out)
    # punches: every joint within 0.2 x torso (~19 px); kick: both ankles 40 px off -> 11/13.
    # A stale frame (0.5 m off) would give 0 here, so this also checks the frame matching.
    assert float(summary[("P01", "right_punch")]["pck"]) == pytest.approx(1.0)
    assert float(summary[("P01", "kick")]["pck"]) == pytest.approx(11 / 13, abs=1e-3)
    # a joint the system did not output counts as wrong
    assert float(summary[("P04", "right_punch")]["pck"]) == pytest.approx(12 / 13, abs=1e-3)
    # 30 directed images per session (6 s x 5/s); images before the start marker are skipped
    assert result["row_status_counts"]["missing_prediction"] == 30
    assert (root / "s_P01" / "reference_rtmpose.jsonl").exists()
    # projected joints land on the phone's own 2D landmarks
    assert result["projection_check_px"]["median"] < 0.5
    # 2 participants: still an F value; Mauchly cannot run, so the uncorrected ANOVA is reported
    assert result["rm_anova"][0]["ddof2"] == 2
    assert "sphericity" in result.get("stat_errors", {})


def test_untracked_images_count_as_wrong_and_are_reported(tmp_path):
    TRUTH.clear()
    root = tmp_path / "pck"
    write_session(root, "P01", untracked_kick=True)
    out = tmp_path / "results"
    pe.run(root, out, fake_reference, SCHEDULE)
    summary = read_summary(out)
    assert float(summary[("P01", "kick")]["pck"]) == 0.0
    assert float(summary[("P01", "kick")]["tracked_rate"]) == 0.0
    assert float(summary[("P01", "right_punch")]["tracked_rate"]) == 1.0


def test_only_the_judging_phone_is_scored(tmp_path):
    TRUTH.clear()
    root = tmp_path / "pck"
    write_session(root, "P01", owner=False)
    out = tmp_path / "results"
    assert pe.run(root, out, fake_reference, SCHEDULE)["error"] == "no data"
    assert pe.run(root, out, fake_reference, SCHEDULE, owner_only=False)["means"]["right_punch"] == 1.0


def test_anova_over_participants(tmp_path):
    TRUTH.clear()
    root = tmp_path / "pck"
    for i, skill in enumerate([1.0, 1.2, 0.8, 1.1, 0.9, 1.0, 1.3, 0.7, 1.05], start=1):
        write_session(root, f"P{i:02d}", skill, noise_px=10.0)
    result = pe.run(root, tmp_path / "r", fake_reference, SCHEDULE)
    assert result["n_participants"] == 9
    assert set(result["motions"]) == {"right_punch", "left_punch", "kick"}
    a = result["rm_anova"][0]
    assert (a["ddof1"], a["ddof2"]) == (2, 16)
    assert a["p_unc"] < 0.05                      # kick is clearly worse in this synthetic data
    assert result["means"]["kick"] < result["means"]["right_punch"]
    assert "friedman" in result and len(result["pairwise_t_holm"]) == 3
    # cached reference is reused on a second run
    again = pe.run(root, tmp_path / "r2", lambda img: (_ for _ in ()).throw(AssertionError("not cached")),
                   SCHEDULE)
    assert again["means"] == result["means"]


def test_one_participant_is_not_enough(tmp_path):
    TRUTH.clear()
    root = tmp_path / "pck"
    write_session(root, "P01")
    result = pe.run(root, tmp_path / "r", fake_reference, SCHEDULE)
    assert "need at least 2" in result["error"]


# ---------- marker mode: the operator marks each change of the directed motion ----------
MOTIONS = ["right_punch", "left_punch", "right_kick", "left_kick", "both_hands"]
MOTION_ERR = {"right_punch": 2.0, "left_punch": 4.0, "right_kick": 30.0, "left_kick": 40.0, "both_hands": 6.0}
BLOCK_MS = 3000                      # 15 images per block; 10 remain after the 1 s settle time


def write_marker_session(root: Path, pid: str, blocks: list[str], noise_px: float = 8.0) -> None:
    rng = np.random.default_rng(int(pid[1:]))
    s = root / f"s_{pid}"
    (s / "frames" / "C0").mkdir(parents=True)
    (s / "meta.json").write_text(json.dumps({"session_id": s.name, "participant": pid}))
    calib = {"type": "mono3d_calib", "image": {"width": CALIB_W, "height": CALIB_H}, "K": K,
             "camera": {"R": R, "t": T}}
    (s / "calib.jsonl").write_text(json.dumps({"camera": "C0", "server_ms": 0, "msg": calib}) + "\n")
    markers = [{"server_ms": START + k * BLOCK_MS, "label": f"motion:{m}"} for k, m in enumerate(blocks)]
    markers.append({"server_ms": START + len(blocks) * BLOCK_MS, "label": "directed_end"})
    (s / "markers.jsonl").write_text("".join(json.dumps(m) + "\n" for m in markers))
    label_of = pe.make_labeler(markers, [], skip_ms=0)
    frames, joints = [], []
    for i in range(-3, len(blocks) * BLOCK_MS // 200 + 5):       # a few images before and after
        server_ms, t_img = START + i * 200, 50_000 + i * 200
        motion = label_of(server_ms)
        key = len(TRUTH) + 1
        img = np.zeros((IMG_H, IMG_W, 3), np.uint8)
        img[0, 0] = (key % 256, key // 256, 0)
        name = f"frames/C0/{t_img}.png"
        cv2.imwrite(str(s / name), img)
        ref = np.array([to_px(body()[n]) for n in NAMES])
        if motion:
            if "kick" in motion:
                ref[[NAMES.index("left_ankle"), NAMES.index("right_ankle")], 0] += MOTION_ERR[motion]
            else:
                ref[:, 0] += MOTION_ERR[motion]
            ref += rng.normal(0, noise_px, ref.shape)
        TRUTH[key] = ref
        frames.append({"camera": "C0", "file": name, "t_ms": t_img, "server_ms": server_ms})
        joints.append(frame_line(t_img + 40, server_ms + 40, body()))
    (s / "frames.jsonl").write_text("".join(json.dumps(f) + "\n" for f in frames))
    (s / "joints.jsonl").write_text("".join(json.dumps(j) + "\n" for j in joints))


def test_labeler_follows_motion_markers():
    markers = [{"server_ms": 0, "label": "motion:a"}, {"server_ms": 5000, "label": "motion:b"},
               {"server_ms": 10000, "label": "motion:a"}, {"server_ms": 15000, "label": "directed_end"}]
    label = pe.make_labeler(markers, [], skip_ms=1000)
    assert label(-10) is None                 # before the first marker
    assert label(500) is None                 # still switching
    assert label(1000) == "a" and label(4999) == "a"
    assert label(5200) is None and label(6000) == "b"
    assert label(11000) == "a"                # a motion may come back (cycling)
    assert label(15500) is None               # after directed_end
    assert pe.make_labeler([{"server_ms": 0, "label": "other"}], [], 0) is None


def test_labeler_lead_takes_the_swing_before_a_motion_marker():
    markers = [{"server_ms": 1000, "label": "motion:a"}, {"server_ms": 2000, "label": "directed_end"},
               {"server_ms": 7000, "label": "motion:b"}, {"server_ms": 8000, "label": "directed_end"}]
    label = pe.make_labeler(markers, [], skip_ms=0, lead_ms=500)
    assert label(400) is None and label(500) == "a" and label(999) == "a"      # the 500 ms before the marker
    assert label(2500) is None and label(6400) is None                         # preparation, out of the lead
    assert label(6500) == "b" and label(7000) == "b" and label(8500) is None
    assert pe.make_labeler(markers, [], skip_ms=0)(900) is None                # lead off by default (API)
    # a running motion is never cut short by the next marker's lead (cycling without directed_end)
    cycling = [{"server_ms": 0, "label": "motion:a"}, {"server_ms": 1000, "label": "motion:b"}]
    assert pe.make_labeler(cycling, [], skip_ms=0, lead_ms=500)(800) == "a"


def test_five_directed_motions_cycled_until_done(tmp_path):
    TRUTH.clear()
    root = tmp_path / "pck"
    for i in range(1, 6):
        write_marker_session(root, f"P{i:02d}", MOTIONS * 2)              # two rounds of the five motions
    write_marker_session(root, "P06", MOTIONS[:4] * 2)                    # never did the fifth motion
    write_marker_session(root, "P07", MOTIONS * 2)
    out = tmp_path / "r"
    result = pe.run(root, out, fake_reference, [], skip_ms=1000.0)
    summary = read_summary(out)
    assert int(summary[("P01", "right_punch")]["n_images"]) == 20         # 2 blocks x 10 images after settling
    assert result["motions"] == sorted(MOTIONS)
    assert result["dropped_incomplete"] == ["P06"]
    assert result["n_participants"] == 6
    a = result["rm_anova"][0]
    assert (a["ddof1"], a["ddof2"]) == (4, 20) and a["p_unc"] < 0.05
    assert len(result["pairwise_t_holm"]) == 10
    assert result["means"]["left_kick"] < result["means"]["right_punch"]


def test_cells_with_too_few_images_are_left_out(tmp_path):
    TRUTH.clear()
    root = tmp_path / "pck"
    write_marker_session(root, "P01", MOTIONS * 2)
    write_marker_session(root, "P02", MOTIONS * 2)
    write_marker_session(root, "P03", MOTIONS + MOTIONS[:4])              # fifth motion only once: 10 images
    result = pe.run(root, tmp_path / "r", fake_reference, [], min_images=15, skip_ms=1000.0)
    assert result["thin_cells"] == ["P03/both_hands (10 images)"]
    assert result["dropped_incomplete"] == ["P03"] and result["n_participants"] == 2


def write_free_session(root: Path, pid: str, seconds: int = 22, noise_px: float = 8.0) -> None:
    """A free session (2026-11-29): no motion markers, images every 200 ms from free_start to session_stop."""
    rng = np.random.default_rng(int(pid[1:]))
    s = root / f"free_{pid}"
    (s / "frames" / "C0").mkdir(parents=True)
    (s / "meta.json").write_text(json.dumps({"session_id": s.name, "participant": pid, "stage": {"session_kind": "free"}}))
    calib = {"type": "mono3d_calib", "image": {"width": CALIB_W, "height": CALIB_H}, "K": K, "camera": {"R": R, "t": T}}
    (s / "calib.jsonl").write_text(json.dumps({"camera": "C0", "server_ms": 0, "msg": calib}) + "\n")
    markers = [{"server_ms": START, "label": "session_start"}, {"server_ms": START, "label": "free_start"},
               {"server_ms": START + seconds * 1000, "label": "session_stop"}]
    (s / "markers.jsonl").write_text("".join(json.dumps(m) + "\n" for m in markers))
    frames, joints = [], []
    for i in range(-3, seconds * 5 + 5):                         # a few images before and after the session
        server_ms, t_img = START + i * 200, 50_000 + i * 200
        key = len(TRUTH) + 1
        img = np.zeros((IMG_H, IMG_W, 3), np.uint8)
        img[0, 0] = (key % 256, key // 256, 0)
        name = f"frames/C0/{t_img}.png"
        cv2.imwrite(str(s / name), img)
        TRUTH[key] = np.array([to_px(body()[n]) for n in NAMES]) + rng.normal(0, noise_px, (len(NAMES), 2))
        frames.append({"camera": "C0", "file": name, "t_ms": t_img, "server_ms": server_ms})
        joints.append(frame_line(t_img + 40, server_ms + 40, body()))
    (s / "frames.jsonl").write_text("".join(json.dumps(f) + "\n" for f in frames))
    (s / "joints.jsonl").write_text("".join(json.dumps(j) + "\n" for j in joints))


def test_free_session_scores_one_image_every_interval_apart_from_the_anova(tmp_path):
    TRUTH.clear()
    root = tmp_path / "pck"
    write_free_session(root, "P01")
    write_free_session(root, "P02", seconds=12)
    out = tmp_path / "r"
    result = pe.run(root, out, fake_reference, [], min_images=4, free_interval_s=5.0)
    free = result["free"]
    assert free["n_participants"] == 2
    assert free["per_participant"]["P01"]["n_images"] == 5               # 22 s -> samples at 0, 5, 10, 15, 20 s
    assert free["per_participant"]["P02"]["n_images"] == 3               # 12 s -> 0, 5, 10 s
    assert free["thin_participants"] == ["P02 (3 images)"]
    assert 0.5 < free["mean"] <= 1 and "error" not in result and "rm_anova" not in result
    rows = [r for r in csv.DictReader((out / "pck_frames.csv").open(encoding="utf-8")) if r["participant"] == "P01" and r["joint"] == "nose"]
    times = [float(r["server_ms"]) for r in rows]
    assert all(START <= t <= START + 22_000 for t in times) and all(b - a >= 4_800 for a, b in zip(times, times[1:]))
    assert all(r["motion"] == "free" for r in rows)
