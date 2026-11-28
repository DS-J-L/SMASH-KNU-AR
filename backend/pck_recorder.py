"""Test-only recording of one user-test session on the server (docs/PCK_DATA_REQUEST.md layout).

A session starts and stops from the PC page. While it runs, the stage hub hands over what it receives (judging phones'
JPEG frames and joint messages, calibration, the stage joints it computed, hit events); nothing is written without a
session. Files are written by one worker thread, so a slow disk never delays judging; a full queue drops the item and
counts it in meta.json. A stopped session waits in `_unsaved/` until the PC gives it a name; then it moves to
`<root>/<name>/` and can be listed and downloaded as a zip. Nothing is ever deleted here.

    <root>/<name>/
        meta.json        session_id, participant (the saved name), times, stop reason, counts, dropped
        calib.jsonl      {"camera", "server_ms", "msg": <mono3d_calib as received>} (current values first)
        frames/<camera>/<t_ms>.jpg    mono3d_jpeg as received (no drawing on it)
        frames.jsonl     {"camera", "file", "t_ms", "server_ms"}
        joints.jsonl     {"camera", "server_ms", "owner", "msg": <mono3d_frame as received>}
        stage_joints.jsonl  {"camera", "server_ms", "frame": <wide3d_frame the PC got: stage coordinates, owner, borrowed>}
        view_calib.jsonl {"server_ms", "msg": <wide3d_view_calib as received>}
        events.jsonl     {"server_ms", "event", "score"} (the model's hit/break events)
        markers.jsonl    {"server_ms", "label"} (session_start, session_stop)

`server_ms` is the stage hub's clock (time.perf_counter, milliseconds since the server process started), the same
clock for every file of a session.
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import json
import logging
import math
import os
import queue
import re
import tempfile
import threading
import time
import zipfile
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask

ROOT = Path(__file__).resolve().parents[1]
UNSAVED = "_unsaved"
QUEUE_MAX = 4000
MAX_SESSION_S = 180            # a session nobody stopped (PC closed) ends by itself
MAX_NAME_CHARS = 60
_BAD_NAME = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
_RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}
log = logging.getLogger("smash.pck")


def default_root() -> Path:
    return Path(os.environ.get("SMASH_PCK_DIR") or ROOT / "data" / "local" / "pck")


def safe_name(raw) -> str:
    """A folder name from what the user typed; empty when nothing usable is left."""
    name = _BAD_NAME.sub("_", str(raw or "")).strip()[:MAX_NAME_CHARS].strip().rstrip(". ")
    if not name or name.startswith("_"):
        return ""
    return name + "_" if name.lower().split(".")[0] in _RESERVED else name


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts).astimezone().isoformat(timespec="milliseconds")


class PckRecorder:
    def __init__(self, root: Path | None = None) -> None:
        self.root = Path(root) if root else default_root()
        self.active: dict | None = None        # the running session
        self.last: dict | None = None          # the newest stopped/saved session (can still be named)
        self._queue: queue.Queue = queue.Queue(maxsize=QUEUE_MAX)
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    # ---- worker thread ----
    def _ensure_thread(self) -> None:
        if self._thread is None or not self._thread.is_alive():
            self._thread = threading.Thread(target=self._work, name="pck-writer", daemon=True)
            self._thread.start()

    def _work(self) -> None:
        while True:
            item = self._queue.get()
            try:
                kind, session, path, payload = item
                if kind == "jsonl":
                    with open(path, "a", encoding="utf-8") as f:
                        f.write(json.dumps(payload, separators=(",", ":"), ensure_ascii=False) + "\n")
                elif kind == "jpg":
                    head = "data:image/jpeg;base64,"
                    if not payload.startswith(head):
                        raise ValueError("not a jpeg data url")
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(base64.b64decode(payload[len(head):], validate=True))
            except (OSError, ValueError, binascii.Error, TypeError) as exc:
                session["errors"] += 1
                log.warning("pck write failed: %s", exc)
            finally:
                self._queue.task_done()

    def _put(self, session: dict, kind: str, path: Path, payload, count_key: str) -> None:
        self._ensure_thread()
        try:
            self._queue.put_nowait((kind, session, path, payload))
            session["counts"][count_key] = session["counts"].get(count_key, 0) + 1
        except queue.Full:
            session["dropped"] += 1

    def flush(self) -> None:
        self._queue.join()

    # ---- the session ----
    def _check_limit(self) -> None:
        a = self.active
        if a is not None and time.monotonic() - a["t0"] > MAX_SESSION_S:
            self.stop("server_limit")

    def recording(self) -> bool:
        self._check_limit()
        return self.active is not None

    def start(self, hub_info: dict, now_ms: float, calibs: dict, view_calib: dict | None) -> dict:
        """Begins a session; one still running is closed first. `calibs` are the raw mono3d_calib now in force."""
        if self.active is not None:
            self.stop("restarted")
        stamp = datetime.now().strftime("session-%Y%m%d-%H%M%S")
        folder, n = self.root / UNSAVED / stamp, 1
        while folder.exists():
            n += 1
            folder = self.root / UNSAVED / f"{stamp}-{n}"
        folder.mkdir(parents=True)
        session = {"id": folder.name, "dir": folder, "t0": time.monotonic(), "wall0": time.time(), "ms0": now_ms,
                   "counts": {}, "dropped": 0, "errors": 0, "info": hub_info, "state": "recording", "last_jpeg": {},
                   "reason": None, "name": None, "wall1": None, "ms1": None}
        self.active = session
        self.last = None
        self._meta(session)
        self.marker("session_start", now_ms)
        for camera, msg in calibs.items():
            self.calib(camera, msg, now_ms)
        if view_calib is not None:
            self.view_calib(view_calib, now_ms)
        return self.status(session)

    def stop(self, reason: str, now_ms: float | None = None) -> dict | None:
        a = self.active
        if a is None:
            return None
        if now_ms is None:
            now_ms = time.perf_counter() * 1000.0       # the hubs' clock (server_ms), not time.monotonic: its tick is 15 ms on Windows
        self.marker("session_stop", now_ms, reason=reason)
        self.active = None
        self.flush()
        a.update(state="stopped", reason=reason, wall1=time.time(), ms1=now_ms)
        self._meta(a)
        self.last = a
        return self.status(a)

    def save(self, raw_name) -> dict:
        """Gives the newest stopped session its name (its folder). Naming it again renames it."""
        a = self.last
        if a is None or self.active is not None:
            raise ValueError("no_stopped_session")
        name = safe_name(raw_name)
        if not name:
            raise ValueError("bad_name")
        if a["dir"].name != name:
            target, n = self.root / name, 1
            while target.exists():
                n += 1
                target = self.root / f"{name}-{n}"
            a["dir"].rename(target)
            a["dir"] = target
        a.update(state="saved", name=a["dir"].name)
        self._meta(a)
        return self.status(a)

    def status(self, s: dict | None = None) -> dict:
        s = s or self.active or self.last
        if s is None:
            return {"state": "idle"}
        end = s["ms1"] if s["ms1"] is not None else None
        return {"state": s["state"], "session_id": s["id"], "name": s["name"], "stop_reason": s["reason"],
                "duration_ms": None if end is None else round(end - s["ms0"]),
                "counts": dict(s["counts"]), "dropped": s["dropped"], "errors": s["errors"]}

    def _meta(self, s: dict) -> None:
        end = s["ms1"]
        meta = {"session_id": s["dir"].name, "participant": s["name"], "recorded_id": s["id"], "state": s["state"],
                "started_at": _iso(s["wall0"]), "ended_at": _iso(s["wall1"]) if s["wall1"] else None,
                "stop_reason": s["reason"], "duration_ms": None if end is None else round(end - s["ms0"]),
                "server_ms_start": round(s["ms0"], 3), "server_ms_end": None if end is None else round(end, 3),
                "clock": "server_ms = time.perf_counter() * 1000 of the stage hub", "stage": s["info"],
                "counts": s["counts"], "dropped": s["dropped"], "write_errors": s["errors"]}
        (s["dir"] / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    # ---- what the stage hub records (all no-ops without a running session) ----
    def _row(self, filename: str, row: dict, key: str) -> None:
        if self.recording():
            self._put(self.active, "jsonl", self.active["dir"] / filename, row, key)

    def marker(self, label: str, now_ms: float, **extra) -> None:
        if self.active is not None:
            self._put(self.active, "jsonl", self.active["dir"] / "markers.jsonl",
                      {"server_ms": round(now_ms, 3), "label": label, **extra}, "markers")

    def calib(self, camera: str, msg: dict, now_ms: float) -> None:
        self._row("calib.jsonl", {"camera": camera, "server_ms": round(now_ms, 3), "msg": msg}, "calib")

    def view_calib(self, msg: dict, now_ms: float) -> None:
        self._row("view_calib.jsonl", {"server_ms": round(now_ms, 3), "msg": msg}, "view_calib")

    def joints(self, camera: str, owner: bool, msg: dict, now_ms: float) -> None:
        self._row("joints.jsonl", {"camera": camera, "server_ms": round(now_ms, 3), "owner": owner, "msg": msg}, "joints")

    def stage_joints(self, camera: str, frame: dict, now_ms: float) -> None:
        self._row("stage_joints.jsonl", {"camera": camera, "server_ms": round(now_ms, 3), "frame": frame}, "stage_joints")

    def event(self, event: dict, score, now_ms: float) -> None:
        self._row("events.jsonl", {"server_ms": round(now_ms, 3), "event": event, "score": score}, "events")

    def jpeg(self, camera: str, t_ms, data: str, now_ms: float, min_gap_ms: float = 0.0) -> None:
        """One still of `camera`; with `min_gap_ms`, a frame closer than that to the last kept one is not kept."""
        if not self.recording():
            return
        a = self.active
        last = a["last_jpeg"].get(camera)
        if min_gap_ms and last is not None and now_ms - last < min_gap_ms:
            return
        a["last_jpeg"][camera] = now_ms
        stamp = int(t_ms) if isinstance(t_ms, (int, float)) and not isinstance(t_ms, bool) and math.isfinite(t_ms) else int(now_ms)
        rel = f"frames/{camera}/{stamp}.jpg"
        self._put(a, "jpg", a["dir"] / rel, data, "frames")
        self._put(a, "jsonl", a["dir"] / "frames.jsonl",
                  {"camera": camera, "file": rel, "t_ms": t_ms, "server_ms": round(now_ms, 3)}, "frames_index")

    # ---- saved sessions ----
    def saved(self) -> list[dict]:
        out = []
        if not self.root.is_dir():
            return out
        for d in sorted(self.root.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
            if not d.is_dir() or d.name.startswith("_"):
                continue
            try:
                meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                meta = {}
            size = sum(f.stat().st_size for f in d.rglob("*") if f.is_file())
            out.append({"name": d.name, "started_at": meta.get("started_at"), "duration_ms": meta.get("duration_ms"),
                        "stop_reason": meta.get("stop_reason"), "size_bytes": size,
                        "frames": (meta.get("counts") or {}).get("frames", 0),
                        "dropped": meta.get("dropped", 0)})
        return out

    def folder(self, name: str) -> Path | None:
        """The saved session folder for a listed name, never a path the caller made up."""
        for item in self.saved():
            if item["name"] == name:
                return self.root / name
        return None

    @staticmethod
    def zip_to(folder: Path, target) -> None:
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
            for f in sorted(folder.rglob("*")):
                if f.is_file():
                    z.write(f, f"{folder.name}/{f.relative_to(folder).as_posix()}")


SESSION_COMMANDS = ("duo_session_start", "duo_session_stop", "duo_session_save", "duo_session_marker")
# Markers the PC may write into markers.jsonl (tools/pck_eval.py reads these): a directed motion starts / the directed part
# ends / the free part starts, or a reference point is held. Anything else is refused.
MARKER_FIXED = ("directed_start", "directed_end", "free_start")
_MARKER_NAME = re.compile(r"^(motion|point):[a-z0-9_]{1,40}$")


async def run_session_command(rec: PckRecorder, m: dict, info: dict, now_ms: float, calibs: dict,
                              view_calib: dict | None = None) -> dict:
    """One PC -> server session command (start / stop / name it) for any test hub; returns the `duo_session` packet.

    `info` describes the stage (written to meta.json), `calibs` are the raw mono3d_calib messages in force now."""
    kind = m["type"]
    if kind == "duo_session_marker":
        label = m.get("label")
        if not isinstance(label, str) or not (label in MARKER_FIXED or _MARKER_NAME.match(label)):
            return {"type": "duo_session", "state": "error", "code": "bad_marker"}
        seq = m.get("seq")
        rec.marker(label, now_ms, **({"seq": seq} if isinstance(seq, int) and not isinstance(seq, bool) else {}))
        return None                                    # a marker needs no answer (and nothing without a running session)
    try:
        if kind == "duo_session_start":
            if m.get("kind") in ("free", "directed"):   # which of the two sessions the PC started (meta.json)
                info = {**info, "session_kind": m["kind"]}
            guided = m.get("guided")                   # the PC's guided run (order, participant, times) goes into meta.json
            if isinstance(guided, dict) and len(json.dumps(guided)) <= 2000:
                info = {**info, "guided": guided}
            status = rec.start(info, now_ms, calibs, view_calib)
        elif kind == "duo_session_stop":
            reason = m.get("reason") if m.get("reason") in ("manual", "timeout") else "manual"
            status = await asyncio.to_thread(rec.stop, reason, now_ms) or rec.status()
        else:
            status = rec.save(m.get("name"))
    except (ValueError, OSError) as exc:
        return {"type": "duo_session", "state": "error", "code": str(exc)[:120]}
    return {"type": "duo_session", **status}


def add_session_routes(router: APIRouter, prefix: str, rec: PckRecorder) -> None:
    """GET <prefix>/sessions (saved sessions, newest first) and GET <prefix>/sessions/<name>.zip."""

    @router.get(f"{prefix}/sessions")
    def pck_sessions() -> dict:
        return {"sessions": rec.saved()}

    @router.get(prefix + "/sessions/{name}.zip")
    def pck_session_zip(name: str):
        folder = rec.folder(name)
        if folder is None:
            raise HTTPException(status_code=404, detail="no such saved session")
        tmp = tempfile.NamedTemporaryFile(suffix=".zip", delete=False)
        tmp.close()
        PckRecorder.zip_to(folder, tmp.name)
        return FileResponse(tmp.name, media_type="application/zip", filename=f"{name}.zip",
                            background=BackgroundTask(os.unlink, tmp.name))
