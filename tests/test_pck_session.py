"""Test-only recording of a user-test session on the duo stage: start/stop/name from the PC, list and download."""
import base64
import io
import json
import zipfile

import pytest
from fastapi.testclient import TestClient

from backend.server import create_app
from backend.settings import load_settings
from tests.test_duo3d import connect, view_calib
from tests.test_wide3d import KEY, calib, frame, receive_until

JPEG = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xff\xe0test-jpeg\xff\xd9").decode()
SESSIONS = "/api/test/duo3d/pck/sessions"


@pytest.fixture
def pck_root(tmp_path, monkeypatch):
    monkeypatch.setenv("SMASH_PCK_DIR", str(tmp_path / "pck"))
    return tmp_path / "pck"


@pytest.fixture
def client(pck_root):
    with TestClient(create_app(load_settings(access_key=KEY))) as c:
        yield c


def lines(path):
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]


def feed(ws_v, c0, c1, t=1000):
    """One judged frame and one JPEG from each judging phone, waited for on the PC so the server has handled them."""
    c0.send_json(frame(-1.0, wrist=[-1.0, 0.1, 1.0]))
    receive_until(ws_v, "wide3d_frame", lambda m: m["camera_id"] == "C0")
    c1.send_json(frame(1.0))
    receive_until(ws_v, "wide3d_frame", lambda m: m["camera_id"] == "C1")
    for camera, ws in (("C0", c0), ("C1", c1)):
        ws.send_json({"type": "mono3d_jpeg", "t_ms": t, "data": JPEG})
        receive_until(ws_v, "multi3d_jpeg", lambda m, c=camera: m["camera_id"] == c)


def test_nothing_is_written_without_a_session(client, pck_root):
    with connect(client, "viewer") as v, connect(client, "phone", "C0") as c0:
        c0.send_json(calib("C0"))
        receive_until(v, "multi3d_calib")
        c0.send_json(frame(-1.0))
        receive_until(v, "wide3d_frame")
        c0.send_json({"type": "mono3d_jpeg", "t_ms": 5, "data": JPEG})
        receive_until(v, "multi3d_jpeg")
    assert not pck_root.exists()


def test_session_records_then_is_named_listed_and_downloaded(client, pck_root):
    with connect(client, "viewer") as v, connect(client, "phone", "C0") as c0, connect(client, "phone", "C1") as c1:
        assert receive_until(v, "duo_session")["state"] == "idle"
        c0.send_json(calib("C0"))
        receive_until(v, "multi3d_calib")
        c1.send_json(calib("C1"))
        receive_until(v, "multi3d_calib", lambda m: m["camera_id"] == "C1")

        v.send_json({"type": "duo_session_start"})
        started = receive_until(v, "duo_session", lambda m: m["state"] == "recording")
        assert started["session_id"].startswith("session-")
        feed(v, c0, c1, t=1234)
        c0.send_json(calib("C0"))                           # a new calibration during the session is written too
        receive_until(v, "multi3d_calib")

        v.send_json({"type": "duo_session_stop", "reason": "timeout"})
        stopped = receive_until(v, "duo_session", lambda m: m["state"] == "stopped")
        assert stopped["stop_reason"] == "timeout" and stopped["dropped"] == 0 and stopped["errors"] == 0
        assert stopped["counts"]["frames"] == 2 and stopped["counts"]["joints"] == 2

        assert client.get(SESSIONS + "?key=" + KEY).json() == {"sessions": []}      # not named yet: not listed
        v.send_json({"type": "duo_session_save", "name": "P01 지정/동작"})
        saved = receive_until(v, "duo_session", lambda m: m["state"] == "saved")
        assert saved["name"] == "P01 지정_동작"

    folder = pck_root / "P01 지정_동작"
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    assert meta["participant"] == "P01 지정_동작" and meta["state"] == "saved" and meta["stop_reason"] == "timeout"
    assert meta["stage"]["layout"] == "duo" and meta["counts"]["frames"] == 2 and meta["duration_ms"] >= 0
    assert [r["label"] for r in lines(folder / "markers.jsonl")] == ["session_start", "session_stop"]
    assert lines(folder / "markers.jsonl")[1]["reason"] == "timeout"
    # calibration in force at the start (both phones) plus the one received later, as received
    assert [(r["camera"], r["msg"]["marker_id"]) for r in lines(folder / "calib.jsonl")] == [("C0", 0), ("C1", 1), ("C0", 0)]
    assert lines(folder / "calib.jsonl")[0]["msg"] == calib("C0")
    joints = lines(folder / "joints.jsonl")
    assert [r["camera"] for r in joints] == ["C0", "C1"] and all(isinstance(r["server_ms"], float) for r in joints)
    assert joints[0]["msg"]["joints"]["right_wrist"] == [-1.0, 0.1, 1.0]       # the phone's own marker coordinates
    assert {r["owner"] for r in joints} <= {True, False} and sum(r["owner"] for r in joints) == 1
    stage = lines(folder / "stage_joints.jsonl")
    assert [r["camera"] for r in stage] == ["C0", "C1"] and stage[0]["frame"]["type"] == "wide3d_frame"
    assert {r["file"] for r in lines(folder / "frames.jsonl")} == {"frames/C0/1234.jpg", "frames/C1/1234.jpg"}
    assert (folder / "frames/C0/1234.jpg").read_bytes() == b"\xff\xd8\xff\xe0test-jpeg\xff\xd9"

    listed = client.get(SESSIONS + "?key=" + KEY).json()["sessions"]
    assert [s["name"] for s in listed] == ["P01 지정_동작"] and listed[0]["frames"] == 2 and listed[0]["size_bytes"] > 0
    answer = client.get(SESSIONS + "/P01%20%EC%A7%80%EC%A0%95_%EB%8F%99%EC%9E%91.zip?key=" + KEY)
    assert answer.status_code == 200 and answer.headers["content-type"] == "application/zip"
    names = zipfile.ZipFile(io.BytesIO(answer.content)).namelist()
    assert "P01 지정_동작/meta.json" in names and "P01 지정_동작/frames/C1/1234.jpg" in names


def test_names_must_be_usable_unique_and_only_a_stopped_session_can_be_named(client, pck_root):
    with connect(client, "viewer") as v:
        receive_until(v, "duo_session")
        v.send_json({"type": "duo_session_save", "name": "x"})                      # nothing stopped yet
        assert receive_until(v, "duo_session")["state"] == "error"
        v.send_json({"type": "duo_session_start"})
        receive_until(v, "duo_session", lambda m: m["state"] == "recording")
        v.send_json({"type": "duo_session_save", "name": "x"})                      # still recording
        assert receive_until(v, "duo_session")["state"] == "error"
        v.send_json({"type": "duo_session_stop"})
        receive_until(v, "duo_session", lambda m: m["state"] == "stopped")
        for bad in ("", "   ", "_hidden", None, "///"):
            v.send_json({"type": "duo_session_save", "name": bad})
            answer = receive_until(v, "duo_session")
            assert answer["state"] in ("error", "saved")
            if answer["state"] == "saved":                                          # "///" becomes "___"
                assert bad == "///" and answer["name"] == "___"
        v.send_json({"type": "duo_session_save", "name": "P02"})
        assert receive_until(v, "duo_session", lambda m: m["state"] == "saved")["name"] == "P02"   # naming again renames
        assert not (pck_root / "___").exists() and (pck_root / "P02").is_dir()
        v.send_json({"type": "duo_session_start"})
        receive_until(v, "duo_session", lambda m: m["state"] == "recording")
        v.send_json({"type": "duo_session_stop"})
        receive_until(v, "duo_session", lambda m: m["state"] == "stopped")
        v.send_json({"type": "duo_session_save", "name": "P02"})                    # the name is taken: nothing is overwritten
        assert receive_until(v, "duo_session", lambda m: m["state"] == "saved")["name"] == "P02-2"
    assert sorted(s["name"] for s in client.get(SESSIONS + "?key=" + KEY).json()["sessions"]) == ["P02", "P02-2"]


def test_downloads_need_the_key_and_only_listed_names(client, pck_root):
    assert client.get(SESSIONS).status_code == 401
    assert client.get(SESSIONS + "/P01.zip").status_code == 401
    assert client.get(SESSIONS + "/nobody.zip?key=" + KEY).status_code == 404
    assert client.get(SESSIONS + "/..%2F..%2Fmeta.zip?key=" + KEY).status_code == 404
    assert client.get(SESSIONS + "/_unsaved.zip?key=" + KEY).status_code == 404


def test_a_session_nobody_stops_ends_by_itself(client, pck_root, monkeypatch):
    import backend.pck_recorder as recorder
    monkeypatch.setattr(recorder, "MAX_SESSION_S", 0.0)
    with connect(client, "viewer") as v, connect(client, "phone", "C0") as c0:
        receive_until(v, "duo_session")
        v.send_json({"type": "duo_session_start"})
        receive_until(v, "duo_session", lambda m: m["state"] == "recording")
        c0.send_json(calib("C0"))
        receive_until(v, "multi3d_calib")
        c0.send_json(frame(-1.0))
        receive_until(v, "wide3d_frame")
        v.send_json({"type": "duo_session_stop"})
        stopped = receive_until(v, "duo_session", lambda m: m["state"] == "stopped")
        assert stopped["stop_reason"] == "server_limit"                              # not the PC's later stop


def test_view_phone_calibration_and_frames_are_recorded_too(client, pck_root):
    with connect(client, "viewer") as v, connect(client, "phone", "V") as view:
        receive_until(v, "duo_session")
        v.send_json({"type": "duo_session_start"})
        receive_until(v, "duo_session", lambda m: m["state"] == "recording")
        view.send_json(view_calib())
        receive_until(v, "multi3d_calib", lambda m: m["camera_id"] == "V")
        view.send_json({"type": "mono3d_jpeg", "t_ms": 77, "data": JPEG})
        receive_until(v, "multi3d_jpeg", lambda m: m["camera_id"] == "V")
        v.send_json({"type": "duo_session_stop"})
        receive_until(v, "duo_session", lambda m: m["state"] == "stopped")
        v.send_json({"type": "duo_session_save", "name": "view"})
        receive_until(v, "duo_session", lambda m: m["state"] == "saved")
    folder = pck_root / "view"
    assert lines(folder / "view_calib.jsonl")[0]["msg"]["marker_ids"] == [0, 1]
    assert (folder / "frames/V/77.jpg").is_file()


def test_view_phone_is_told_to_send_stills_and_they_are_kept_but_never_shown(client, pck_root, monkeypatch):
    import backend.test_wide3d as stage
    monkeypatch.setattr(stage, "VIEW_RECORD_GAP_MS", 60000.0)        # one kept still, whatever the speed of the test
    with connect(client, "viewer") as v, connect(client, "phone", "V") as view:
        receive_until(v, "duo_session")
        assert receive_until(view, "mono3d_status")["recording"] is False
        view.send_json({"type": "mono3d_jpeg", "record_only": True, "t_ms": 1, "data": JPEG})     # no session: dropped
        view.send_json({"type": "mono3d_jpeg", "t_ms": 2, "data": JPEG})
        assert receive_until(v, "multi3d_jpeg", lambda m: m["camera_id"] == "V")["t_ms"] == 2      # shown ones still relay

        v.send_json({"type": "duo_session_start"})
        receive_until(v, "duo_session", lambda m: m["state"] == "recording")
        receive_until(view, "mono3d_status", lambda m: m["recording"] is True)                      # V is told to send stills
        for t in (10, 20, 30):
            view.send_json({"type": "mono3d_jpeg", "record_only": True, "t_ms": t, "data": JPEG})
        view.send_json({"type": "mono3d_jpeg", "t_ms": 40, "data": JPEG})
        shown = receive_until(v, "multi3d_jpeg", lambda m: m["camera_id"] == "V")
        assert shown["t_ms"] == 40                                                                  # the PC never got 10/20/30
        v.send_json({"type": "duo_session_stop"})
        stopped = receive_until(v, "duo_session", lambda m: m["state"] == "stopped")
        assert stopped["counts"]["frames"] == 1 and stopped["dropped"] == 0
        receive_until(view, "mono3d_status", lambda m: m["recording"] is False)                     # and told to stop
        v.send_json({"type": "duo_session_save", "name": "vstill"})
        receive_until(v, "duo_session", lambda m: m["state"] == "saved")
    assert [p.name for p in (pck_root / "vstill" / "frames" / "V").iterdir()] == ["10.jpg"]


def test_the_pc_writes_motion_markers_and_the_guided_plan_into_the_session(client, pck_root):
    plan = {"participant": 3, "order": ["right_hand", "left_foot"], "prep_s": 5}
    with connect(client, "viewer") as v:
        receive_until(v, "duo_session")
        v.send_json({"type": "duo_session_marker", "label": "motion:left_hand", "seq": 0})        # no session: nothing written
        v.send_json({"type": "duo_session_start", "kind": "directed", "guided": plan})
        receive_until(v, "duo_session", lambda m: m["state"] == "recording")
        for label, seq in (("directed_start", None), ("motion:right_hand", 0), ("directed_end", 0), ("motion:left_foot", 1), ("free_start", 2)):
            v.send_json({"type": "duo_session_marker", "label": label, **({"seq": seq} if seq is not None else {})})
        for bad in ("motion:", "Motion:x", "session_stop", "point:A B", "x" * 80, None, 5):         # refused, session goes on
            v.send_json({"type": "duo_session_marker", "label": bad})
            assert receive_until(v, "duo_session")["code"] == "bad_marker"
        v.send_json({"type": "duo_session_marker", "label": "point:p1"})
        v.send_json({"type": "duo_session_stop", "reason": "timeout"})
        receive_until(v, "duo_session", lambda m: m["state"] == "stopped")
        v.send_json({"type": "duo_session_save", "name": "guided"})
        receive_until(v, "duo_session", lambda m: m["state"] == "saved")
    folder = pck_root / "guided"
    marks = lines(folder / "markers.jsonl")
    assert [m["label"] for m in marks] == ["session_start", "directed_start", "motion:right_hand", "directed_end", "motion:left_foot",
                                           "free_start", "point:p1", "session_stop"]
    assert [m.get("seq") for m in marks[2:6]] == [0, 0, 1, 2] and all(isinstance(m["server_ms"], float) for m in marks)
    assert marks == sorted(marks, key=lambda m: m["server_ms"])
    stage = json.loads((folder / "meta.json").read_text(encoding="utf-8"))["stage"]
    assert stage["guided"] == plan and stage["session_kind"] == "directed"


def test_the_directed_preparation_guard_is_set_by_the_pc_and_validated():
    from backend.fragment_test import FragmentTest, model_command
    from backend.model_strike import Placement
    model = FragmentTest(Placement(0, 0, 0, .6), "it1")
    assert model.spawn_guard_ms() == 0
    model_command(model, {"type": "multi3d_model_guard", "ms": 5000})
    assert 4500 < model.spawn_guard_ms() <= 5000
    assert model.snapshot()["spawn_guard_ms"] > 0
    model_command(model, {"type": "multi3d_model_guard", "ms": 0})
    assert model.spawn_guard_ms() == 0
    for bad in (-1, 30001, None, "5", float("nan"), True):
        with pytest.raises(ValueError):
            model_command(model, {"type": "multi3d_model_guard", "ms": bad})
