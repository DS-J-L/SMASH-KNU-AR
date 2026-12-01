"""duo stage: every building stands long side along the marker row and facade toward V (2026-11-30), synthetic only."""
import math

import pytest
from fastapi.testclient import TestClient

from backend.building_scenes import (DUO_PREFIX, WIDE_PREFIX, footprint, orientation, parse_wide_scene, scene_spec, stage_sets, stage_size,
                                     wide_scene_id)
from backend.model_strike import _rotate
from backend.server import create_app
from backend.settings import load_settings
from tests.test_duo3d import connect, view_calib
from tests.test_wide3d import KEY, receive_until

SETS = stage_sets(2, 2.0)


def spec_of(set_id, back=False, spacing=2.0):
    return scene_spec(wide_scene_id(set_id, spacing, None, DUO_PREFIX, back))


def placed_extent(spec):
    """Axis-aligned extent of the colliders as the server places them (three_y_up: x width, y height, z depth)."""
    lo, hi = [1e9] * 3, [-1e9] * 3
    for f in spec["colliders"]["fragments"]:
        v, o = f["vertices_m"], f["rest_position_m"]
        for i in range(0, len(v), 3):
            r = _rotate(f["rest_quaternion_xyzw"], v[i:i + 3])
            for k in range(3):
                lo[k], hi[k] = min(lo[k], r[k] + o[k]), max(hi[k], r[k] + o[k])
    return lo, hi


def test_every_duo_building_has_its_long_side_along_the_row_centred_on_the_marker_line():
    for g in SETS:
        s = spec_of(g["id"])
        lo, hi = placed_extent(s)
        width, height, depth = (hi[k] - lo[k] for k in range(3))
        assert width >= depth - 1e-6, g["id"]                                    # long side along X
        assert (width, height, depth) == pytest.approx(tuple(s["dimensions_m"]), abs=1e-6)
        assert width <= 2.0 + 1e-6 and depth <= 1.5 + 1e-6
        assert (lo[0] + hi[0]) / 2 == pytest.approx(0, abs=1e-6) and (lo[2] + hi[2]) / 2 == pytest.approx(0, abs=1e-6)
        assert lo[1] == pytest.approx(0, abs=1e-3)                                # still stands on the floor
        assert s["wide"]["oriented"] is True and s["wide"]["facing"] == "front"


def test_a_building_deeper_than_wide_is_turned_so_its_long_side_runs_along_the_row():
    deep = [g for g in SETS if stage_size(g["packages"][0])[0] < stage_size(g["packages"][0])[2]]
    assert len(deep) >= 5                                                        # the old boxes: 7 buildings were deeper than wide
    for g in deep:
        lo, hi = placed_extent(spec_of(g["id"]))
        assert hi[0] - lo[0] > hi[2] - lo[2], g["id"]


def test_long_side_and_short_side_come_from_the_minimum_area_rectangle():
    _, long, short, _, _ = footprint("knu-it1-v3")
    assert long > 3 * short and long == pytest.approx(2.81, abs=0.1)             # IT1: 2.81 m x 0.63 m in its package
    assert abs(orientation("knu-it1-v3")["yaw_rad"]) < math.radians(5)           # already along X: hardly any turn


def test_the_facade_follows_the_camera_side_and_back_is_half_a_turn():
    for g in SETS:
        front = orientation(g["packages"][0], False)["yaw_rad"]
        back = orientation(g["packages"][0], True)["yaw_rad"]
        assert math.cos(front) >= -1e-9 and math.cos(back) <= 1e-9
        assert abs(math.remainder(back - front, 2 * math.pi)) == pytest.approx(math.pi, abs=1e-9)
        a, b = placed_extent(spec_of(g["id"], False)), placed_extent(spec_of(g["id"], True))
        assert b[0] == pytest.approx(a[0], abs=1e-6) and b[1] == pytest.approx(a[1], abs=1e-6)   # same box, facade reversed
        assert spec_of(g["id"], True)["wide"]["facing"] == "back"


def test_scene_ids_carry_the_camera_side_only_on_the_duo_stage():
    g = SETS[0]
    plain, back = wide_scene_id(g["id"], 2.0, None, DUO_PREFIX), wide_scene_id(g["id"], 2.0, None, DUO_PREFIX, True)
    assert back == plain + ":b" and parse_wide_scene(back) == parse_wide_scene(plain)
    with pytest.raises(ValueError):
        scene_spec(wide_scene_id(g["id"], 1.5, None, WIDE_PREFIX, True))        # the wide stage keeps its boxes


def test_the_render_entry_and_the_baked_colliders_describe_the_same_turn():
    s = spec_of(SETS[5]["id"])
    entry = s["render"][0]
    assert entry["yaw_rad"] == orientation(SETS[5]["packages"][0])["yaw_rad"] and len(entry["center"]) == 3
    f = s["colliders"]["fragments"][0]
    half = entry["yaw_rad"] / 2
    assert f["rest_quaternion_xyzw"] == pytest.approx([0, math.sin(half), 0, math.cos(half)], abs=1e-9)


@pytest.fixture
def client():
    with TestClient(create_app(load_settings(access_key=KEY))) as c:
        yield c


def stage_scene(pc):
    return receive_until(pc, "multi3d_model_state")["model_test"]["scene_id"]


def test_buildings_turn_to_the_side_the_view_phone_stands_on(client):
    # View phone on the +Y side (view_calib(): C = (0, 3.3, 1.6)): every building faces +Y.
    with connect(client, "viewer") as pc, connect(client, "phone", "V") as v:
        first = receive_until(pc, "multi3d_model_state")["model_test"]
        assert not first["scene_id"].endswith(":b")                              # no view phone yet: facade toward -Y
        v.send_json(view_calib())
        turned = receive_until(pc, "multi3d_model_state", lambda m: m["model_test"]["scene_id"].endswith(":b"))["model_test"]
        assert turned["stage"]["zone_id"] == first["stage"]["zone_id"] and turned["stage"]["spacing_m"] == first["stage"]["spacing_m"]
        # Solving again on the same side keeps the same building (no rebuild back and forth).
        v.send_json(view_calib())
        receive_until(pc, "wide3d_status", lambda m: m["view"]["calibrated"])
        with connect(client, "viewer") as late:
            assert stage_scene(late).endswith(":b")
        # It moves to the other side: the facade turns back.
        far = view_calib()
        far["camera"] = {**far["camera"], "C": [0, -3.3, 1.6]}
        v.send_json(far)
        receive_until(pc, "multi3d_model_state", lambda m: not m["model_test"]["scene_id"].endswith(":b"))
        with connect(client, "viewer") as late:
            assert not stage_scene(late).endswith(":b")
