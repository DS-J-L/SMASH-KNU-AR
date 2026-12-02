"""duo: V's 2D pose sharpens the judging phone's wrist/ankle depth (backend/view_fusion.py), synthetic input only."""
import math
import time

import pytest
from fastapi.testclient import TestClient

from backend.server import create_app
from backend.settings import load_settings
from backend.test_wide3d import parse_view_calibration
from backend.view_fusion import ViewCamera, choose_swap, fuse, parse_view_pose
from tests.test_duo3d import connect, view_calib
from tests.test_wide3d import KEY, calib, receive_until

VIEW = ViewCamera(parse_view_calibration(view_calib(), 2.0))
JUDGE = [1.0, -2.0, 1.0]       # C1's camera centre in the stage frame (calib("C1"): marker frame (0,-2,1), marker at x=1)
TORSO = {"left_shoulder": [0.7, 0.7, 1.4], "right_shoulder": [0.9, 0.7, 1.4],
         "left_hip": [0.72, 0.7, 0.9], "right_hip": [0.88, 0.7, 0.9]}
WRIST_TRUE = [0.8, 1.0, 1.2]    # reaching toward V (+Y)


def ray_point(depth):
    u = [WRIST_TRUE[i] - JUDGE[i] for i in range(3)]
    n = math.sqrt(sum(c * c for c in u))
    return [JUDGE[i] + u[i] / n * depth for i in range(3)], n


def pose_of(points, swap=False, visibility=0.95):
    out = {}
    for name, p in points.items():
        q = VIEW.project(p)
        key = name.replace("left", "L#").replace("right", "left").replace("L#", "right") if swap else name
        out[key] = (q[0] / VIEW.width, q[1] / VIEW.height, visibility)
    return out


def test_wrist_the_judging_phone_sees_too_near_moves_along_its_own_ray_to_where_v_sees_it():
    estimate, true_depth = ray_point(0.0)
    estimate, _ = ray_point(true_depth - 0.3)                        # judge: 0.3 m short
    joints = {**TORSO, "right_wrist": estimate}
    pose = pose_of({**TORSO, "right_wrist": WRIST_TRUE})
    fused, info = fuse(VIEW, pose, JUDGE, joints)
    assert info["right_wrist"]["shift_m"] == pytest.approx(0.3, abs=0.05) and info["right_wrist"]["gap_m"] < 0.02
    assert math.dist(fused["right_wrist"], WRIST_TRUE) < 0.06 < math.dist(estimate, WRIST_TRUE)
    # Only the distance changes: the corrected point stays on the judging phone's ray.
    d1 = [fused["right_wrist"][i] - JUDGE[i] for i in range(3)]
    d0 = [estimate[i] - JUDGE[i] for i in range(3)]
    cos = sum(a * b for a, b in zip(d0, d1)) / math.hypot(*d0) / math.hypot(*d1)
    assert cos > 0.999999
    assert fused["left_hip"] == joints["left_hip"]                    # only wrists/ankles are corrected


def test_left_and_right_are_matched_even_when_v_names_them_the_other_way():
    estimate, depth = ray_point(0.0)
    estimate, _ = ray_point(depth - 0.3)
    joints = {**TORSO, "right_wrist": estimate}
    pose = pose_of({**TORSO, "right_wrist": WRIST_TRUE}, swap=True)
    assert choose_swap(VIEW, pose, joints) is True
    _, info = fuse(VIEW, pose, JUDGE, joints)
    assert info["right_wrist"]["shift_m"] == pytest.approx(0.3, abs=0.05)


def test_no_correction_when_v_does_not_agree_or_does_not_see_or_the_rays_do_not_meet():
    estimate, depth = ray_point(0.0)
    estimate, _ = ray_point(depth - 0.3)
    joints = {**TORSO, "right_wrist": estimate}
    good = pose_of({**TORSO, "right_wrist": WRIST_TRUE})
    # hidden joint
    low = {**good, "right_wrist": (*good["right_wrist"][:2], 0.2)}
    assert fuse(VIEW, low, JUDGE, joints)[1] == {}
    # V's wrist far from any point of the judging ray (another person / misread): rays do not meet
    off = {**good, "right_wrist": (good["right_wrist"][0] + 0.12, good["right_wrist"][1] - 0.1, 0.95)}
    assert fuse(VIEW, off, JUDGE, joints)[1] == {}
    # torso does not line up with the judging phone's torso: V is looking at somebody else
    elsewhere = {n: (x + 0.3, y, v) for n, (x, y, v) in good.items()}
    assert choose_swap(VIEW, elsewhere, joints) is None and fuse(VIEW, elsewhere, JUDGE, joints)[1] == {}
    # a joint on the line between the judging phone and V: both rays run along it, the distance is undetermined
    on_line = [JUDGE[i] + 0.5 * (VIEW.C[i] - JUDGE[i]) for i in range(3)]
    q = VIEW.project(on_line)
    assert fuse(VIEW, {**good, "right_wrist": (q[0] / VIEW.width, q[1] / VIEW.height, 0.95)}, JUDGE,
                {**TORSO, "right_wrist": on_line})[1] == {}


def test_view_pose_message_is_validated():
    ok = parse_view_pose({"joints": {"right_wrist": [0.5, 0.4, 0.9], "nose": [0.1, 0.1, 1], "left_hip": [3.0, 0.5, 1]}})
    assert ok == {"right_wrist": (0.5, 0.4, 0.9)}          # unknown joint dropped, far outside the frame dropped
    for bad in ({}, {"joints": []}, {"joints": {"right_wrist": [0.5, 0.4]}}, {"joints": {"right_wrist": [0.5, "x", 1]}},
                {"joints": {"right_wrist": [0.5, float("nan"), 1]}}):
        with pytest.raises(ValueError):
            parse_view_pose(bad)


@pytest.fixture
def client():
    with TestClient(create_app(load_settings(access_key=KEY))) as c:
        yield c


def pose_message(points):
    return {"type": "duo_view_pose",
            "joints": {n: [x, y, v] for n, (x, y, v) in pose_of(points).items()}}


def judging_frame(wrist_stage):
    to_marker = lambda p: [p[0] - 1.0, p[1], p[2]]            # C1's marker is at stage x = 1.0
    joints = {n: to_marker(p) for n, p in TORSO.items()}
    joints["right_wrist"] = to_marker(wrist_stage)
    return {"type": "mono3d_frame", "valid": True, "anchor_m": [-0.2, 0.7, 0], "joints": joints}


def test_the_server_corrects_the_judged_wrist_from_the_pose_the_pc_sends_and_the_switch_turns_it_off(client):
    estimate, depth = ray_point(0.0)
    estimate, _ = ray_point(depth - 0.3)
    with connect(client, "viewer") as pc, connect(client, "phone", "V") as v, connect(client, "phone", "C1") as c1:
        receive_until(pc, "multi3d_model_state")
        receive_until(v, "mono3d_status", lambda m: m.get("markers"))
        v.send_json(view_calib())
        c1.send_json(calib("C1"))
        receive_until(c1, "mono3d_status", lambda m: m.get("markers"))
        status = receive_until(pc, "wide3d_status", lambda m: m["view"] and m["view"]["calibrated"])
        assert status["view"]["depth_fusion"]["enabled"] is True and status["view"]["depth_fusion"]["pose_age_ms"] is None
        # judging phone C1 calibration in the fixture is marker-frame (0,-2,1) -> stage (1,-2,1), as JUDGE
        pc.send_json(pose_message({**TORSO, "right_wrist": WRIST_TRUE}))
        time.sleep(0.05)
        c1.send_json(judging_frame(estimate))
        shown = receive_until(pc, "wide3d_frame", lambda m: m["camera_id"] == "C1")
        assert shown["view_depth"]["right_wrist"]["shift_m"] == pytest.approx(0.3, abs=0.06)
        assert math.dist(shown["joints"]["right_wrist"], WRIST_TRUE) < 0.08
        assert shown["joints"]["left_hip"] == pytest.approx(TORSO["left_hip"])
        # Off: the judging phone's own estimate again, and no marker in the frame.
        pc.send_json({"type": "duo_view_depth", "enabled": False})
        receive_until(pc, "wide3d_status", lambda m: m["view"]["depth_fusion"]["enabled"] is False)
        pc.send_json(pose_message({**TORSO, "right_wrist": WRIST_TRUE}))
        time.sleep(0.05)
        c1.send_json(judging_frame(estimate))
        plain = receive_until(pc, "wide3d_frame", lambda m: m["camera_id"] == "C1")
        assert "view_depth" not in plain and plain["joints"]["right_wrist"] == pytest.approx(estimate, abs=1e-3)
        # A stale pose is never used.
        pc.send_json({"type": "duo_view_depth", "enabled": True})
        receive_until(pc, "wide3d_status", lambda m: m["view"]["depth_fusion"]["enabled"] is True)
        pc.send_json(pose_message({**TORSO, "right_wrist": WRIST_TRUE}))
        time.sleep(0.4)
        c1.send_json(judging_frame(estimate))
        stale = receive_until(pc, "wide3d_frame", lambda m: m["camera_id"] == "C1")
        assert "view_depth" not in stale


def test_a_bad_pose_message_is_refused_and_only_a_viewer_may_send_it(client):
    with connect(client, "viewer") as pc, connect(client, "phone", "V") as v:
        receive_until(pc, "multi3d_model_state")
        pc.send_json({"type": "duo_view_pose", "joints": {"right_wrist": [0.5]}})
        assert receive_until(pc, "error")["code"] == "bad_message"
        v.send_json({"type": "duo_view_pose", "joints": {}})
        assert receive_until(v, "error")["code"] == "unsupported_message"


def test_a_resting_hand_does_not_jump_between_frames_and_a_failed_frame_eases_out_instead_of_snapping():
    """2026-12-03: raw shifts amplified a 1 cm wobble of the judging phone into 8+ cm per-frame jumps (a fast swing to the
    model: the building broke by itself). The shift is low-passed, and a frame that fails the checks gives it up gradually."""
    import random
    from backend.view_fusion import SMOOTH_HOLD_MS
    rng = random.Random(3)
    estimate, depth = ray_point(0.0)
    estimate, _ = ray_point(depth - 0.3)
    pose = pose_of({**TORSO, "right_wrist": WRIST_TRUE})
    smooth, previous, jumps = {}, None, []
    for i in range(300):
        joints = {**TORSO, "right_wrist": [c + rng.gauss(0, 0.01) for c in estimate]}
        out, info = fuse(VIEW, pose, JUDGE, joints, smooth, i * 33.0)
        assert "right_wrist" in info
        if previous:
            jumps.append(math.dist(out["right_wrist"], previous))
        previous = out["right_wrist"]
    assert max(jumps) < 0.08                                       # the model's "fast" move size (OVERLAP_MIN_MOVE_M)
    # Next frame V loses the wrist: the shift fades, it does not drop to zero at once.
    lost = {n: v for n, v in pose.items() if n != "right_wrist"}
    joints = {**TORSO, "right_wrist": estimate}
    first, info1 = fuse(VIEW, lost, JUDGE, joints, smooth, 300 * 33.0)
    assert 0 < abs(info1["right_wrist"]["shift_m"]) < 0.3
    assert 0 < math.dist(first["right_wrist"], estimate) < 0.3
    # Long after the last real measurement the joint is the judging phone's own value again.
    later, info2 = fuse(VIEW, lost, JUDGE, joints, smooth, 300 * 33.0 + SMOOTH_HOLD_MS + 50)
    assert info2 == {} and later["right_wrist"] == estimate
