"""1-camera test relay /ws/test/mono3d: the same recorded user-test session and WebRTC signalling as the duo stage."""
import base64
import io
import json
import zipfile

import pytest
from fastapi.testclient import TestClient

from backend.server import create_app
from backend.settings import load_settings

KEY = "s3cret"
JPEG = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xff\xe0mono-jpeg\xff\xd9").decode()
SESSIONS = "/api/test/mono3d/pck/sessions"
CALIB = {"type": "mono3d_calib", "image": {"width": 640, "height": 480}, "K": {"fx": 500, "fy": 500, "cx": 320, "cy": 240},
         "camera": {"R": [1, 0, 0, 0, 0, -1, 0, 1, 0], "t": [0, 1, 2], "C": [0, -2, 1]}, "marker_side_m": 0.2}


@pytest.fixture
def pck_root(tmp_path, monkeypatch):
    monkeypatch.setenv("SMASH_PCK_DIR", str(tmp_path / "pck"))
    return tmp_path / "pck"


@pytest.fixture
def client(pck_root):
    with TestClient(create_app(load_settings(access_key=KEY))) as c:
        yield c


def viewer(client):
    return client.websocket_connect(f"/ws/test/mono3d?role=viewer&model=it1&key={KEY}")


def phone(client):
    return client.websocket_connect(f"/ws/test/mono3d?role=phone&key={KEY}")


def receive_until(ws, kind, check=lambda m: True, limit=60):
    for _ in range(limit):
        message = ws.receive_json()
        if message["type"] == kind and check(message):
            return message
    raise AssertionError(f"{kind} not received")


def lines(path):
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]


def frame(x=0.1):
    return {"type": "mono3d_frame", "t_ms": 5, "valid": True, "anchor_m": [0, 0.3, 0],
            "joints": {"left_hip": [-0.1, 0.3, 0.9], "right_hip": [0.1, 0.3, 0.9], "right_wrist": [x, 0.1, 1.0]}}


def test_nothing_is_written_without_a_session(client, pck_root):
    with viewer(client) as v, phone(client) as p:
        receive_until(v, "duo_session")
        p.send_json(CALIB)
        receive_until(v, "mono3d_calib")
        p.send_json(frame())
        receive_until(v, "mono3d_frame")
        p.send_json({"type": "mono3d_jpeg", "t_ms": 5, "data": JPEG})
        receive_until(v, "mono3d_jpeg")
    assert not pck_root.exists()


def test_session_records_the_phone_then_is_named_listed_and_downloaded(client, pck_root):
    with viewer(client) as v, phone(client) as p:
        assert receive_until(v, "duo_session")["state"] == "idle"
        p.send_json(CALIB)
        receive_until(v, "mono3d_calib")                            # in force before the session starts

        v.send_json({"type": "duo_session_start"})
        assert receive_until(v, "duo_session", lambda m: m["state"] == "recording")["session_id"].startswith("session-")
        p.send_json(frame())
        receive_until(v, "mono3d_frame")
        p.send_json({"type": "mono3d_jpeg", "t_ms": 1234, "data": JPEG})
        receive_until(v, "mono3d_jpeg")
        v.send_json({"type": "duo_session_stop", "reason": "timeout"})
        stopped = receive_until(v, "duo_session", lambda m: m["state"] == "stopped")
        assert stopped["stop_reason"] == "timeout" and stopped["counts"]["frames"] == 1 and stopped["counts"]["joints"] == 1
        v.send_json({"type": "duo_session_save", "name": "P01 1대"})
        assert receive_until(v, "duo_session", lambda m: m["state"] == "saved")["name"] == "P01 1대"

    folder = pck_root / "P01 1대"
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    assert meta["stage"]["layout"] == "mono" and meta["stage"]["cameras"] == ["C0"] and meta["stop_reason"] == "timeout"
    assert lines(folder / "calib.jsonl")[0] == {"camera": "C0", "server_ms": pytest.approx(lines(folder / "calib.jsonl")[0]["server_ms"]),
                                                "msg": CALIB}                                  # as received, no `source`
    joints = lines(folder / "joints.jsonl")
    assert len(joints) == 1 and joints[0]["camera"] == "C0" and joints[0]["owner"] is True
    assert joints[0]["msg"]["joints"]["right_wrist"] == [0.1, 0.1, 1.0] and "source" not in joints[0]["msg"]
    assert lines(folder / "frames.jsonl")[0]["file"] == "frames/C0/1234.jpg"
    assert (folder / "frames/C0/1234.jpg").read_bytes() == b"\xff\xd8\xff\xe0mono-jpeg\xff\xd9"
    assert not (folder / "stage_joints.jsonl").exists()                                       # one phone: nothing is joined

    listed = client.get(SESSIONS + "?key=" + KEY).json()["sessions"]
    assert [s["name"] for s in listed] == ["P01 1대"] and listed[0]["frames"] == 1
    answer = client.get(SESSIONS + "/P01%201%EB%8C%80.zip?key=" + KEY)
    assert answer.status_code == 200 and answer.headers["content-type"] == "application/zip"
    assert "P01 1대/joints.jsonl" in zipfile.ZipFile(io.BytesIO(answer.content)).namelist()
    assert client.get(SESSIONS + "/nobody.zip?key=" + KEY).status_code == 404
    client.cookies.clear()                                                                      # the key cookie is kept by the client
    assert client.get(SESSIONS).status_code == 401 and client.get(SESSIONS + "/P01%201%EB%8C%80.zip").status_code == 401


def test_hit_events_are_recorded(client, pck_root):
    """A path through the default building's wrist box breaks pieces; the model's event lands in events.jsonl."""
    from test_fragment_test import approach
    from tests.test_mono3d_relay import mono_judge
    a, b, _ = approach(mono_judge())
    with viewer(client) as v, phone(client) as p:
        receive_until(v, "duo_session")
        v.send_json({"type": "duo_session_start"})
        receive_until(v, "duo_session", lambda m: m["state"] == "recording")
        for point in (a, b):
            p.send_json({"type": "mono3d_frame", "valid": True, "joints": {"right_wrist": point}})
        receive_until(v, "mono3d_model_state", lambda m: m["model_test"].get("event"))
        v.send_json({"type": "duo_session_stop"})
        receive_until(v, "duo_session", lambda m: m["state"] == "stopped")
        v.send_json({"type": "duo_session_save", "name": "hit"})
        receive_until(v, "duo_session", lambda m: m["state"] == "saved")
    events = lines(pck_root / "hit" / "events.jsonl")
    assert len(events) == 1 and events[0]["event"]["kind"] and isinstance(events[0]["server_ms"], float)
    assert len(lines(pck_root / "hit" / "joints.jsonl")) == 2


def test_phone_is_told_to_send_stills_which_are_kept_but_never_shown(client, pck_root):
    with viewer(client) as v, phone(client) as p:
        receive_until(v, "duo_session")
        assert receive_until(p, "mono3d_status")["recording"] is False
        p.send_json({"type": "mono3d_jpeg", "record_only": True, "t_ms": 1, "data": JPEG})      # no session: dropped
        p.send_json({"type": "mono3d_jpeg", "t_ms": 2, "data": JPEG})
        assert receive_until(v, "mono3d_jpeg")["t_ms"] == 2                                     # the PC got only the shown one

        v.send_json({"type": "duo_session_start"})
        receive_until(v, "duo_session", lambda m: m["state"] == "recording")
        receive_until(p, "mono3d_status", lambda m: m["recording"] is True)                     # told to send stills
        for t in (10, 20):
            p.send_json({"type": "mono3d_jpeg", "record_only": True, "t_ms": t, "data": JPEG})
        p.send_json({"type": "mono3d_jpeg", "t_ms": 30, "data": JPEG})
        assert receive_until(v, "mono3d_jpeg")["t_ms"] == 30                                    # never 10 / 20
        v.send_json({"type": "duo_session_stop"})
        stopped = receive_until(v, "duo_session", lambda m: m["state"] == "stopped")
        assert stopped["counts"]["frames"] == 3 and stopped["dropped"] == 0
        receive_until(p, "mono3d_status", lambda m: m["recording"] is False)                    # and told to stop


def test_webrtc_signalling_is_relayed_between_the_pc_and_the_phone(client):
    with viewer(client) as v, phone(client) as p:
        rid = receive_until(v, "rtc_hello")["id"]
        v.send_json({"type": "rtc_signal", "to": "C0", "data": {"type": "offer", "sdp": "x"}})
        got = receive_until(p, "rtc_signal")
        assert got["from"] == rid and got["data"] == {"type": "offer", "sdp": "x"}
        p.send_json({"type": "rtc_signal", "to": rid, "data": {"type": "answer", "sdp": "y"}})
        got = receive_until(v, "rtc_signal")
        assert got["from"] == "C0" and got["data"]["type"] == "answer"
        p.send_json({"type": "rtc_signal", "to": "nobody", "data": {"type": "ice"}})            # an unknown PC
        assert receive_until(p, "rtc_signal_failed")["reason"] == "not_connected"
        v.send_json({"type": "rtc_signal", "to": "C1", "data": {"type": "offer"}})              # there is no other phone
        assert receive_until(v, "rtc_signal_failed")["to"] == "C1"
    with phone(client) as p2, viewer(client) as v2:                                              # a PC leaving ends its link
        rid2 = receive_until(v2, "rtc_hello")["id"]
        v2.close()
        assert receive_until(p2, "rtc_signal", lambda m: m["from"] == rid2)["data"] == {"type": "bye"}


def test_motion_markers_work_on_the_one_camera_relay_too(client, pck_root):
    with viewer(client) as v:
        receive_until(v, "duo_session")
        v.send_json({"type": "duo_session_start", "guided": {"participant": 1}})
        receive_until(v, "duo_session", lambda m: m["state"] == "recording")
        v.send_json({"type": "duo_session_marker", "label": "motion:both_hands", "seq": 4})
        v.send_json({"type": "duo_session_marker", "label": "bogus"})
        assert receive_until(v, "duo_session")["code"] == "bad_marker"
        v.send_json({"type": "duo_session_stop"})
        receive_until(v, "duo_session", lambda m: m["state"] == "stopped")
        v.send_json({"type": "duo_session_save", "name": "m"})
        receive_until(v, "duo_session", lambda m: m["state"] == "saved")
    assert [m["label"] for m in lines(pck_root / "m" / "markers.jsonl")] == ["session_start", "motion:both_hands", "session_stop"]
    assert json.loads((pck_root / "m" / "meta.json").read_text(encoding="utf-8"))["stage"]["guided"] == {"participant": 1}


def swing(x):
    return {"type": "mono3d_frame", "t_ms": 5, "valid": True, "anchor_m": [0, 1.5, 0],
            "joints": {"left_hip": [-0.1, 1.5, 0.9], "right_hip": [0.1, 1.5, 0.9], "right_wrist": [x, 0.0, 0.3]}}


def test_the_phone_is_told_which_hits_the_server_judged_and_when_it_judges(client):
    with phone(client) as p:
        assert receive_until(p, "mono3d_status")["judging"] is False          # no PC: the phone judges for itself
        with viewer(client) as v:
            assert receive_until(p, "mono3d_status", lambda m: m["judging"])["judging"] is True
            p.send_json(CALIB)
            p.send_json(swing(1.2))                                           # outside the building: nothing
            p.send_json(swing(0.0))                                           # a fast swing into it: the server's hit
            hit = receive_until(p, "mono3d_hit")
            assert hit["joint"] == "right_wrist" and hit["event_id"]
        assert receive_until(p, "mono3d_status", lambda m: not m["judging"])["judging"] is False   # PC left: back to its own rule
