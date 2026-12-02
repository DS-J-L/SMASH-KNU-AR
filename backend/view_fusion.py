"""duo stage: the view phone V's 2D wrist/ankle sharpen the judging phone's depth (2026-11-30).

The judging phones stand behind the person and see a forward punch almost along their view axis, so their single-camera
approximate depth is weakest exactly there. V stands in front of the person with a calibrated pose in the same stage frame
and sees the arm/leg come toward it. For a wrist/ankle the judging phone gives (stage point P, seen from its camera centre
Cj) and V gives a pixel. P is moved along the judging phone's own ray to the point nearest V's ray:

    P' = Cj + s u   (u = unit ray Cj -> P, s from the closest approach of the two rays)

Nothing is triangulated freely: the direction the judging phone sees is kept, only the distance along it changes, and only
when the two rays nearly meet (gap), cross at a usable angle (the closest point is then well determined), V sees the joint
and V's left/right agrees with the judge's. The shift is shrunk toward the judge's value by how well V pins s down.

The shift is not applied raw (2026-12-03): the two rays meet at a shallow angle, so a 1 cm wobble of the judging phone's own
estimate becomes a 4-10 cm jump of the corrected joint per frame (offline simulation, resting hand), which the model reads as a
fast swing: the building broke by itself. The shift is therefore low-passed per joint, and when a frame fails the checks the
last shift eases out instead of vanishing at once.

Offline check on three saved directed sessions (docs/DUO_STAGE_TEST.md): hands 0.54 -> 0.09 torso lengths once slid along the
judging ray, median shift 0.21 m; feet already agreed (shift about 0). No ground truth: the reference is V's own pose model.
"""

from __future__ import annotations

import math

# Joints V's pose may carry (the PC sends only these) and the ones that get corrected.
POSE_JOINTS = ("left_shoulder", "right_shoulder", "left_hip", "right_hip",
               "left_wrist", "right_wrist", "left_ankle", "right_ankle")
FUSION_JOINTS = ("left_wrist", "right_wrist", "left_ankle", "right_ankle")
TORSO_JOINTS = ("left_shoulder", "right_shoulder", "left_hip", "right_hip")   # left/right check: their depth error is small
MIN_VISIBILITY = 0.5
MAX_POSE_AGE_MS = 250.0       # V's pose must be this fresh when the judging frame arrives
MAX_GAP_M = 0.12              # the two rays must pass this close to each other (after the slide)
MAX_SHIFT_M = 0.8             # one joint never moves more than this along the judging ray
MIN_ANGLE_DEG = 6.0           # rays almost parallel (joint near V's axis behind the judge's): not usable
PIXEL_NOISE_PX = 6.0          # assumed V landmark noise, 1920 px wide frame
JUDGE_PRIOR_M = 0.25          # assumed spread of the judging phone's depth error (offline check: 0.2~0.5 m on hands)
MAX_SIGMA_M = 0.15            # V's own depth uncertainty above this: skip
MAX_SWAP_COST_RATIO = 0.6     # mean torso pixel error must be below this fraction of V's torso length
MIN_FLOOR_Z_M = -0.05
SMOOTH_ALPHA = 0.25           # each frame the applied shift moves this far toward the new one (2026-12-03, see below)
SMOOTH_HOLD_MS = 200.0        # a joint not corrected for longer than this starts again from the raw value
EASE_DONE_M = 0.01            # an easing-out shift this small is dropped


def parse_view_pose(m: dict) -> dict:
    """{name: (x, y, visibility)} with x, y normalised to V's frame, for the joints of POSE_JOINTS that came."""
    joints = m.get("joints")
    if not isinstance(joints, dict):
        raise ValueError("joints must be an object")
    out = {}
    for name, v in joints.items():
        if name not in POSE_JOINTS:
            continue
        if not isinstance(v, list) or len(v) != 3 or not all(
                isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) for x in v):
            raise ValueError(f"bad joint {name}")
        if not (-0.5 <= v[0] <= 1.5 and -0.5 <= v[1] <= 1.5):
            continue
        out[name] = (float(v[0]), float(v[1]), float(v[2]))
    return out


def _sub(a, b):
    return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _norm(a):
    return math.sqrt(_dot(a, a))


class ViewCamera:
    """V's pose in the stage frame (Xc = R X + t, OpenCV axes) from the parsed wide3d_view_calib."""

    def __init__(self, calib: dict) -> None:
        self.R = calib["R"]
        self.t = calib["t"]
        self.C = calib["C"]
        k = calib["K"]
        self.fx, self.fy, self.cx, self.cy = k["fx"], k["fy"], k["cx"], k["cy"]
        self.width, self.height = calib["image"]["width"], calib["image"]["height"]

    def project(self, P):
        R, t = self.R, self.t
        c = [R[3 * i] * P[0] + R[3 * i + 1] * P[1] + R[3 * i + 2] * P[2] + t[i] for i in range(3)]
        if c[2] <= 0.05:
            return None
        return (self.fx * c[0] / c[2] + self.cx, self.fy * c[1] / c[2] + self.cy)

    def ray(self, u: float, v: float) -> list[float]:
        """Unit direction, in the stage frame, of the ray through pixel (u, v)."""
        x, y = (u - self.cx) / self.fx, (v - self.cy) / self.fy
        R = self.R
        d = [R[i] * x + R[3 + i] * y + R[6 + i] for i in range(3)]     # R^T (x, y, 1)
        n = _norm(d)
        return [d[0] / n, d[1] / n, d[2] / n]


def choose_swap(view: ViewCamera, pose: dict, joints: dict) -> bool | None:
    """V faces the person's front or back; MediaPipe may name left/right the other way round. True: use the other name.
    None: cannot tell (too few torso joints or neither side lines up with the judging phone's torso)."""
    px = {n: (p[0] * view.width, p[1] * view.height) for n, p in pose.items() if p[2] >= MIN_VISIBILITY}
    if not all(n in px for n in TORSO_JOINTS):
        return None
    shoulders = [(px["left_shoulder"][i] + px["right_shoulder"][i]) / 2 for i in (0, 1)]
    hips = [(px["left_hip"][i] + px["right_hip"][i]) / 2 for i in (0, 1)]
    torso = math.hypot(shoulders[0] - hips[0], shoulders[1] - hips[1])
    if torso < 20:
        return None

    def cost(swap: bool) -> float | None:
        total, n = 0.0, 0
        for name in TORSO_JOINTS:
            if name not in joints:
                continue
            q = view.project(joints[name])
            ref = px[_other(name) if swap else name]
            if q is None:
                continue
            total += math.hypot(q[0] - ref[0], q[1] - ref[1])
            n += 1
        return total / n if n >= 3 else None

    straight, swapped = cost(False), cost(True)
    if straight is None or swapped is None:
        return None
    best = min(straight, swapped)
    if best > MAX_SWAP_COST_RATIO * torso:
        return None
    return swapped < straight


def _other(name: str) -> str:
    return name.replace("left", "L#").replace("right", "left").replace("L#", "right")


def fuse(view: ViewCamera, pose: dict, camera_center, joints: dict, smooth: dict | None = None,
         now_ms: float = 0.0) -> tuple[dict, dict]:
    """Corrected copy of the judging phone's stage-frame `joints`, and {joint: {shift_m, gap_m, angle_deg, sigma_m}}
    for the ones that moved. Joints that fail any check come back untouched, except that a shift applied a moment ago eases
    out. `smooth` (kept by the caller, one dict per judging phone) holds each joint's last applied shift {name: (shift, ms)}."""
    if smooth is None:
        smooth = {}
    swap = choose_swap(view, pose, joints)
    out, info = dict(joints), {}
    for name in FUSION_JOINTS:
        last = smooth.get(name)
        if last is not None and now_ms - last[1] > SMOOTH_HOLD_MS:
            smooth.pop(name, None)
    if swap is None:
        _ease_out(smooth, camera_center, joints, out, info, now_ms, FUSION_JOINTS)
        return out, info
    Cv = view.C
    for name in FUSION_JOINTS:
        P = joints.get(name)
        ref = pose.get(_other(name) if swap else name)
        solved = None
        if P is not None and ref is not None and ref[2] >= MIN_VISIBILITY:
            solved = _solve(view, ref, camera_center, P, Cv)
        if solved is None:
            _ease_out(smooth, camera_center, joints, out, info, now_ms, (name,))
            continue
        u, shift, gap, angle, sigma = solved
        weight = JUDGE_PRIOR_M ** 2 / (JUDGE_PRIOR_M ** 2 + sigma ** 2)
        target = weight * shift
        last = smooth.get(name)
        applied = target if last is None else last[0] + SMOOTH_ALPHA * (target - last[0])
        moved = [P[i] + applied * u[i] for i in range(3)]
        if moved[2] < MIN_FLOOR_Z_M:
            smooth.pop(name, None)
            continue
        smooth[name] = (applied, now_ms)
        out[name] = [round(moved[0], 4), round(moved[1], 4), moved[2]]
        info[name] = {"shift_m": round(applied, 4), "gap_m": round(gap, 4), "angle_deg": round(angle, 1),
                      "sigma_m": round(sigma, 4)}
    return out, info


def _solve(view: ViewCamera, ref, camera_center, P, Cv):
    """(unit judging ray, shift along it, gap, angle, sigma) for one joint, or None when any check fails."""
    along = _sub(P, camera_center)
    depth = _norm(along)
    if depth < 0.3:
        return None
    u = [c / depth for c in along]
    w = view.ray(ref[0] * view.width, ref[1] * view.height)
    r = _sub(camera_center, Cv)
    b = _dot(u, w)
    den = 1.0 - b * b
    if den < math.sin(math.radians(MIN_ANGLE_DEG)) ** 2:
        return None
    s = (b * _dot(w, r) - _dot(u, r)) / den          # along the judging ray from its camera
    t = _dot(w, r) + s * b                           # along V's ray from V
    if s <= 0 or t <= 0:
        return None
    Q = [camera_center[i] + s * u[i] for i in range(3)]
    gap = _norm([Q[i] - (Cv[i] + t * w[i]) for i in range(3)])
    angle = math.degrees(math.asin(min(1.0, math.sqrt(den))))
    sigma = PIXEL_NOISE_PX * _norm(_sub(P, Cv)) / view.fx / math.sqrt(den)
    shift = s - depth
    if gap > MAX_GAP_M or abs(shift) > MAX_SHIFT_M or sigma > MAX_SIGMA_M:
        return None
    return u, shift, gap, angle, sigma


def _ease_out(smooth, camera_center, joints, out, info, now_ms, names) -> None:
    """A joint that just failed the checks keeps most of its last shift and gives it up over a few frames."""
    for name in names:
        last = smooth.get(name)
        P = joints.get(name)
        if last is None:
            continue
        if P is None:
            smooth.pop(name, None)
            continue
        along = _sub(P, camera_center)
        depth = _norm(along)
        applied = last[0] * (1.0 - SMOOTH_ALPHA)
        if depth < 0.3 or abs(applied) < EASE_DONE_M:
            smooth.pop(name, None)
            continue
        u = [c / depth for c in along]
        moved = [P[i] + applied * u[i] for i in range(3)]
        if moved[2] < MIN_FLOOR_Z_M:
            smooth.pop(name, None)
            continue
        smooth[name] = (applied, last[1])           # keeps the time it was last really measured
        out[name] = [round(moved[0], 4), round(moved[1], 4), moved[2]]
        info[name] = {"shift_m": round(applied, 4), "gap_m": None, "angle_deg": None, "sigma_m": None}
