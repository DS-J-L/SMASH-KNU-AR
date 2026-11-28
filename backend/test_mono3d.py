"""Test-only relay for the single-camera approximate 3D page (/test/mono3d/).

    /ws/test/mono3d?role=phone   phone -> server: mono3d_calib, mono3d_frame, mono3d_jpeg
    /ws/test/mono3d?role=viewer  server -> PC: the same messages + mono3d_status

One phone at a time (a new phone replaces the old one). The legacy viewer receives the relay;
the optional model=it1 viewer also judges the phone's approximate wrist coordinates (no triangulation).
Frames and JPEGs are latest-only per viewer, so a slow PC skips
stale ones instead of lagging. Values are `source: mono_approx`, never multi-view 3D. Nothing is
stored on disk unless the PC starts a recorded session (duo_session_start/stop/save, backend/pck_recorder.py,
docs/MONO3D_TEST.md). WebRTC (2026-11-28): rtc_signal {to, data} is relayed between a PC viewer and the phone so the
phone's video goes straight to the PC; the server never sees that video. Protected by the normal access key (the page is not public).
"""

from __future__ import annotations

import json
import logging
import math
import time
import asyncio
import uuid

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from starlette.websockets import WebSocketState

from .connections import Peer
from .pck_recorder import PckRecorder, SESSION_COMMANDS, add_session_routes, run_session_command

MAX_MESSAGE_BYTES = 512 * 1024
PHONE_TYPES = frozenset({"mono3d_calib", "mono3d_frame", "mono3d_jpeg"})
CLOSE_SUPERSEDED = 4001
CLOSE_BAD_REQUEST = 4400
log = logging.getLogger("smash.mono3d")



def new_mono_model():
    from .building_scenes import MONO_DEFAULT_SCENE
    from .fragment_test import FragmentTest
    from .model_strike import Placement
    return mono_model(FragmentTest(Placement(scale=1.0),MONO_DEFAULT_SCENE))


def mono_model(model):
    """1-camera defaults (2026-11-22, user): a hit breaks what it touches; no whole-building blast, no support collapse.
    Scene changes keep whatever the PC sets afterwards (model_command copies these)."""
    model.approximate=True;model.blast_enabled=False;model.collapse=False
    return model

class Mono3dRelay:
    def __init__(self) -> None:
        self.phone: Peer | None = None
        self.viewers: set[Peer] = set()
        self.last: dict[str, dict] = {}   # latest calib / frame / jpeg for late viewers
        self.model_viewers: set[Peer] = set()
        self.model = None
        self.recorder = PckRecorder()          # user-test session files (only while the PC has a session running)
        self.raw_calib: dict | None = None     # the phone's mono3d_calib as received (written at session start)
        self.recording_told = False            # what the phone was last told about a running session
        self.rtc_ids: dict[str, Peer] = {}     # viewer id -> viewer, for WebRTC signalling with the phone

    def sync_recording(self) -> None:
        """Tells the phone when a session starts or ends (it then sends stills even over WebRTC)."""
        now = self.recorder.recording()
        if now != self.recording_told:
            self.recording_told = now
            self.broadcast_status()

    def model_state(self, state=None):
        if self.model:
            packet={"type":"mono3d_model_state","source":"mono_approx","timing":"server_arrival",
                    "model_test":state or self.model.snapshot()}
            for viewer in self.model_viewers:
                if packet['model_test'].get('event'):viewer.send(packet)
                else:viewer.send_video('model_state',packet)
            if self.phone:
                self.phone.send_video('model_state',packet)

    def update_model(self, message):
        """Judges the phone's frame; returns the model state (its `event` is a hit/break) or None without a model."""
        if not self.model:return None
        joints={}
        raw=message.get('joints') if message.get('valid') is True else None
        if isinstance(raw,dict):
            for name in ('left_wrist','right_wrist','left_ankle','right_ankle','left_hip','right_hip'):
                p=raw.get(name)
                if isinstance(p,list) and len(p)==3 and all(isinstance(v,(int,float)) and math.isfinite(v) and abs(v)<=100 for v in p):
                    joints[name]={'p':p}
        # Python 3.12 on Windows uses a 15.6 ms tick for monotonic(); separate
        # frames can otherwise share a timestamp and be rejected as a zero-time path.
        state=self.model.update(joints,time.perf_counter()*1000)
        self.model_state(state)
        return state

    def status(self) -> dict:
        return {"type": "mono3d_status", "phone_connected": self.phone is not None, "viewers": len(self.viewers),
                "recording": self.recorder.active is not None,
                "judging": bool(self.model_viewers)}   # a PC judges the hits: the phone plays hit feedback only when it says so

    def broadcast_status(self) -> None:
        message = self.status()
        for peer in (*self.viewers, *([self.phone] if self.phone else [])):
            peer.send(message)

    def forward(self, message: dict) -> None:
        kind = message["type"]
        self.last[kind] = message
        for viewer in self.viewers:
            if kind == "mono3d_calib":
                viewer.send(message)
            else:
                viewer.send_video(kind, message)


def now_ms() -> float:
    return time.perf_counter() * 1000.0       # the stage hubs' clock: one `server_ms` for every recorded file


def mono3d_router() -> APIRouter:
    router = APIRouter()
    relay = Mono3dRelay()
    add_session_routes(router, "/api/test/mono3d/pck", relay.recorder)

    async def session_command(peer: Peer, m: dict) -> None:
        """PC -> server: start / stop / name the recorded user-test session; every PC gets the new state."""
        info = {"layout": "mono", "cameras": ["C0"], "input_mode": "live"}
        packet = await run_session_command(relay.recorder, m, info, now_ms(), {"C0": relay.raw_calib} if relay.raw_calib else {})
        if packet is None:
            return
        if packet["state"] == "error":
            peer.send(packet)
            return
        for viewer in relay.viewers:
            viewer.send(packet)
        relay.sync_recording()

    def relay_rtc(peer: Peer, sender: str, m: dict) -> None:
        """WebRTC signalling only (offer/answer/ICE, a few kB): viewer <-> phone. The video itself never passes here."""
        to, data = m.get("to"), m.get("data")
        if not isinstance(data, dict) or not isinstance(to, str):
            raise ValueError("rtc_signal needs to and data")
        target = relay.rtc_ids.get(to) if sender == "C0" else (relay.phone if to == "C0" else None)
        if target is None:
            peer.send({"type": "rtc_signal_failed", "to": to, "reason": "not_connected"})
            return
        target.send({"type": "rtc_signal", "from": sender, "data": data})

    @router.get('/api/test/building-scenes')
    async def scenes(kind:str='zone',layout:str='duo',spacing:float=2.0):
        # zone: several-building stages (3 cameras); single: one building at a time (1 camera);
        # stage: wide/duo stage sets for that marker spacing (2026-11-20: one big building per set, see building_scenes).
        from .building_scenes import DUO_PREFIX, WIDE_PREFIX, WIDE_SPACING_RANGE_M, scene_list, single_scene_list, stage_scene_list
        if kind not in ('zone','single','stage'):raise HTTPException(status_code=400,detail='kind must be zone, single or stage')
        if kind=='stage':
            if layout not in ('wide','duo') or not WIDE_SPACING_RANGE_M[0]<=spacing<=WIDE_SPACING_RANGE_M[1]:
                raise HTTPException(status_code=400,detail='layout must be wide or duo, spacing within range')
            return stage_scene_list(DUO_PREFIX if layout=='duo' else WIDE_PREFIX,spacing)
        return single_scene_list() if kind=='single' else scene_list()

    @router.get('/api/test/building-scenes/{scene_id}')
    async def scene(scene_id:str):
        from .building_scenes import scene_spec
        from fastapi import HTTPException
        try:return await asyncio.to_thread(scene_spec,scene_id)
        except ValueError as exc:raise HTTPException(404,str(exc)) from exc

    @router.websocket("/ws/test/mono3d")
    async def mono3d_socket(websocket: WebSocket) -> None:
        role = websocket.query_params.get("role")
        await websocket.accept()
        peer = Peer(websocket, f"mono3d:{role}", queue_size=16).start()
        if role not in ("phone", "viewer"):
            peer.send({"type": "error", "code": "bad_role"})
            await peer.close(CLOSE_BAD_REQUEST, "bad_role")
            return

        if role == "viewer":
            relay.viewers.add(peer)
            peer.rtc_id = uuid.uuid4().hex[:12]
            relay.rtc_ids[peer.rtc_id] = peer
            if websocket.query_params.get('model')=='it1':
                from .fragment_test import FragmentTest
                if relay.model is None:
                    relay.model=new_mono_model();relay.model.depth_margin=0
                relay.model_viewers.add(peer)
            for kind in ("mono3d_calib", "mono3d_frame", "mono3d_jpeg"):
                if kind in relay.last:
                    peer.send(relay.last[kind])
            if peer in relay.model_viewers:
                relay.model_state()
                peer.send({"type": "rtc_hello", "id": peer.rtc_id})
                peer.send({"type": "duo_session", **relay.recorder.status()})
        else:
            old, relay.phone = relay.phone, peer
            relay.raw_calib = None
            if relay.model is None:
                from .fragment_test import FragmentTest
                relay.model=await asyncio.to_thread(new_mono_model)
            relay.last.clear()
            if relay.model:relay.model.clear_tracking()
            if old is not None:
                old.send({"type": "error", "code": "superseded"})
                await old.close(CLOSE_SUPERSEDED, "superseded")
            relay.model_state()
            log.info("mono3d phone connected")
        relay.broadcast_status()

        try:
            while True:
                text = await websocket.receive_text()
                if role == "viewer":
                    if peer in relay.model_viewers:
                        try:
                            if len(text.encode('utf-8'))>MAX_MESSAGE_BYTES:raise ValueError('message too large')
                            message=json.loads(text)
                            if not isinstance(message,dict):raise ValueError('object expected')
                            if message.get('type') in SESSION_COMMANDS:
                                await session_command(peer,message);continue
                            if message.get('type')=='rtc_signal':
                                relay_rtc(peer,peer.rtc_id,message);continue
                            from .fragment_test import model_command
                            relay.model=await asyncio.to_thread(model_command,relay.model,message)
                            if message.get('type')=='multi3d_model_scene':relay.model.guard_spawn()   # new building: body hits ignored briefly
                            event=relay.model.pending_event;relay.model.pending_event=None
                            relay.model_state(relay.model.snapshot(event))
                        except (TypeError,ValueError,OverflowError) as exc:
                            peer.send({'type':'error','code':'bad_message','detail':str(exc)[:200]})
                    continue
                if relay.phone is not peer:
                    continue                      # viewers only listen; a replaced phone is ignored
                if len(text.encode("utf-8")) > MAX_MESSAGE_BYTES:
                    peer.send({"type": "error", "code": "message_too_large"})
                    continue
                try:
                    message = json.loads(text)
                except json.JSONDecodeError:
                    peer.send({"type": "error", "code": "invalid_json"})
                    continue
                kind = message.get("type") if isinstance(message, dict) else None
                if kind == "rtc_signal":
                    try:
                        relay_rtc(peer, "C0", message)
                    except ValueError as exc:
                        peer.send({"type": "error", "code": "bad_message", "detail": str(exc)[:200]})
                    continue
                if not isinstance(kind, str) or kind not in PHONE_TYPES:
                    peer.send({"type": "error", "code": "unsupported_message"})
                    continue
                received = dict(message)           # what the session files keep: the phone's message as it came
                if kind == "mono3d_jpeg":
                    data = message.get("data")
                    relay.recorder.jpeg("C0", message.get("t_ms"), data if isinstance(data, str) else "", now_ms())
                    if message.get("record_only") is True:
                        relay.sync_recording()   # a still for the session only: not shown on the PC, never queued for it
                        continue
                message["source"] = "mono_approx"
                if kind=='mono3d_calib' and relay.model:
                    reference=message.get('body',{}).get('model_reference') if isinstance(message.get('body'),dict) else None
                    if reference:
                        from .fragment_test import apply_body_reference
                        try:relay.model=apply_body_reference(relay.model,reference)
                        except ValueError:
                            peer.send({'type':'error','code':'invalid_body_reference'});continue
                        relay.model_state()
                    old=relay.last.get(kind,{})
                    if (old.get('camera')!=message.get('camera') or old.get('image')!=message.get('image')
                            or old.get('body')!=message.get('body')):
                        relay.model.clear_tracking()
                if kind == "mono3d_calib":
                    relay.raw_calib = received
                    relay.recorder.calib("C0", received, now_ms())
                relay.forward(message)
                if kind=='mono3d_frame':
                    state=relay.update_model(message)
                    event=state.get("event") if isinstance(state,dict) else None
                    if event and event.get("joint") and relay.phone is not None:   # 2026-11-29: the phone's sound follows the server's judgement
                        relay.phone.send({"type":"mono3d_hit","joint":event["joint"],"event_id":event.get("event_id")})
                    t_rec=now_ms()
                    relay.recorder.joints("C0", True, received, t_rec)     # one phone: always the judging one
                    if isinstance(state,dict) and state.get("event"):
                        relay.recorder.event(state["event"], state.get("score"), t_rec)
        except WebSocketDisconnect:
            pass
        except RuntimeError:
            if websocket.application_state is not WebSocketState.DISCONNECTED:
                raise
        finally:
            if role == "viewer":
                relay.viewers.discard(peer)
                relay.model_viewers.discard(peer)
                relay.broadcast_status()
                relay.rtc_ids.pop(getattr(peer, "rtc_id", None), None)
                if relay.phone is not None:
                    relay.phone.send({"type": "rtc_signal", "from": peer.rtc_id, "data": {"type": "bye"}})
            elif relay.phone is peer:
                relay.phone = None
                if relay.model:relay.model.clear_tracking()
                for viewer in relay.viewers:
                    viewer.send({"type": "mono3d_phone_left"})
                log.info("mono3d phone disconnected")
            relay.broadcast_status()
            await peer.stop()

    return router
