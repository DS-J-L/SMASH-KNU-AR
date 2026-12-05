"""Process measures of the user test (issue #40 2.2; H2: time to break differs between directed motions).

Reads the saved sessions (backend/pck_recorder.py layout) and writes:

    <out>/process_motions.csv   one row per (participant, motion): window, first hit, hits, timeout, time to break
    <out>/process_sessions.csv  one row per session: kind, length, timeouts
    <out>/process.json          timeouts, means, and for H2 rm_anova + friedman + pairwise t (Holm) like pck_eval.py

Definitions (#40 2.2):
    time to break   from the motion:<id> marker to the directed_end that closes it (server_ms, seconds)
    timeout         no hit event inside the motion window; its time to break is recorded as the motion length (10 s)
    hits            hit events inside the window (a directed run blasts the building on the first hit). The window
                    also takes the LEAD_S (0.5 s) before the marker: the swing starts in the preparation countdown
                    and the marker reaches the server a little late, so a hit can come first (first_hit_s < 0)
    session length  meta.json duration_ms
The first hit's time after the motion marker is written too (first_hit_s): it skips the PC's reaction to the
break, so it is a check on the marker-based time, not a second H2 measure.

Usage:
    python tools/process_metrics.py data/local/pck_1207 --out data/results/process
    python tools/process_metrics.py data/local/pck --prefix M --out data/results/process

The statistics need pandas and pingouin (as pck_eval.py); without them the CSV files are still written.
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
from pathlib import Path

try:
    from tools.session_logs import MOTION_S, MOTIONS, load_session, session_dirs
except ImportError:                      # run as a script: tools/ is on sys.path
    from session_logs import MOTION_S, MOTIONS, load_session, session_dirs


def collect(root: Path, prefix: str = "") -> tuple[list[dict], list[dict]]:
    motions: list[dict] = []
    sessions: list[dict] = []
    for path in session_dirs(root):
        s = load_session(path)
        if prefix and not s.name.startswith(prefix):
            continue
        kind = s.kind
        duration = s.meta.get("duration_ms")
        row = {"participant": s.name, "session": path.name, "kind": kind,
               "duration_s": None if duration is None else round(duration / 1000.0, 3),
               "stop_reason": s.meta.get("stop_reason"), "n_motions": 0, "n_timeouts": 0, "n_incomplete": 0}
        if kind == "directed":
            seen = set()
            for w in s.windows():
                if w.motion in seen:
                    print(f"[warn] {s.name}: {w.motion} appears twice; the first one is used", file=sys.stderr)
                    continue
                seen.add(w.motion)
                if w.end_ms is None:
                    status, ttb = "incomplete", None
                    row["n_incomplete"] += 1
                elif w.broke:
                    status, ttb = "broke", round(min(w.window_s, MOTION_S), 3)
                else:
                    status, ttb = "timeout", MOTION_S
                    row["n_timeouts"] += 1
                row["n_motions"] += 1
                motions.append({"participant": s.name, "motion": w.motion, "seq": w.seq, "status": status,
                                "window_s": None if w.window_s is None else round(w.window_s, 3),
                                "first_hit_s": None if w.first_hit_s is None else round(w.first_hit_s, 3),
                                "hits": len(w.hits), "time_to_break_s": ttb})
        sessions.append(row)
    return motions, sessions


def describe(motions: list[dict]) -> dict:
    out = {"n_cells": len(motions), "timeouts": sum(r["status"] == "timeout" for r in motions),
           "incomplete": sum(r["status"] == "incomplete" for r in motions), "per_motion": {}}
    for m in MOTIONS:
        vals = [r["time_to_break_s"] for r in motions if r["motion"] == m and r["time_to_break_s"] is not None]
        out["per_motion"][m] = {
            "n": len(vals), "timeouts": sum(r["status"] == "timeout" for r in motions if r["motion"] == m),
            "mean_s": round(statistics.fmean(vals), 3) if vals else None,
            "sd_s": round(statistics.stdev(vals), 3) if len(vals) > 1 else None,
            "median_s": round(statistics.median(vals), 3) if vals else None,
            "hits_mean": round(statistics.fmean([r["hits"] for r in motions if r["motion"] == m]), 3)
            if any(r["motion"] == m for r in motions) else None}
    return out


def anova(motions: list[dict]) -> dict:
    """Repeated-measures ANOVA of time to break over the motions (participants with every motion only)."""
    try:
        import numpy as np
        import pandas as pd
        import pingouin as pg
    except ImportError as exc:
        return {"error": f"statistics skipped: {exc.name} is not installed (pip install pandas pingouin)"}
    df = pd.DataFrame([r for r in motions if r["time_to_break_s"] is not None])
    if df.empty:
        return {"error": "no data"}
    wide = df.pivot(index="participant", columns="motion", values="time_to_break_s")
    wide = wide.reindex(columns=[m for m in MOTIONS if m in wide.columns])
    full = wide.dropna()
    all_participants = sorted({r["participant"] for r in motions})
    result: dict = {"n_participants": int(len(full)), "motions": list(full.columns),
                    "dropped_incomplete": sorted(set(all_participants) - set(full.index)),
                    "means": {m: round(float(full[m].mean()), 3) for m in full.columns}}
    if len(full) < 2 or full.shape[1] < 2:
        result["error"] = "need at least 2 participants with every motion"
        return result
    long = full.reset_index().melt(id_vars="participant", var_name="motion", value_name="time_to_break_s")
    clean = lambda d: json.loads(d.to_json(orient="records"))
    kw = {"dv": "time_to_break_s", "within": "motion", "subject": "participant"}
    errors: dict[str, str] = {}
    try:
        result["rm_anova"] = clean(pg.rm_anova(long, correction=True, effsize="np2", **kw))
    except (ZeroDivisionError, ValueError, np.linalg.LinAlgError) as exc:
        errors["sphericity"] = f"{type(exc).__name__}: {exc}"
        result["rm_anova"] = clean(pg.rm_anova(long, correction=False, effsize="np2", **kw))
    for key, fn in (("friedman", lambda: pg.friedman(long, **kw)),
                    ("pairwise_t_holm", lambda: pg.pairwise_tests(long, padjust="holm", **kw))):
        try:
            result[key] = clean(fn())
        except (ZeroDivisionError, ValueError, np.linalg.LinAlgError) as exc:
            errors[key] = f"{type(exc).__name__}: {exc}"
    if errors:
        result["stat_errors"] = errors
    return result


def write_csv(path: Path, rows: list[dict], keys: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)


def run(root: Path, out: Path, prefix: str = "") -> dict:
    motions, sessions = collect(root, prefix)
    if not sessions:
        raise SystemExit(f"no saved sessions under {root}" + (f" starting with '{prefix}'" if prefix else ""))
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / "process_motions.csv", motions,
              ["participant", "motion", "seq", "status", "window_s", "first_hit_s", "hits", "time_to_break_s"])
    write_csv(out / "process_sessions.csv", sessions,
              ["participant", "session", "kind", "duration_s", "stop_reason", "n_motions", "n_timeouts", "n_incomplete"])
    result = {"measure": "time to break (s): motion marker -> directed_end; timeout = no hit, recorded as "
                         f"{MOTION_S:g} s",
              "sessions": [r["session"] for r in sessions], **describe(motions), **anova(motions)}
    (out / "process.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("root", type=Path, help="folder holding the saved session folders (data/local/pck_1207)")
    ap.add_argument("--out", type=Path, default=Path("data/results/process"))
    ap.add_argument("--prefix", default="", help="only sessions whose saved name starts with this (e.g. M)")
    a = ap.parse_args(argv)
    result = run(a.root, a.out, a.prefix)
    print(json.dumps({k: result.get(k) for k in ("n_cells", "timeouts", "incomplete", "n_participants",
                                                 "dropped_incomplete", "means", "error")},
                     ensure_ascii=False, indent=2))
    for r in result.get("rm_anova", []):
        print(f"RM-ANOVA F({r.get('ddof1')}, {r.get('ddof2')}) = {r.get('F'):.3f}, p = {r.get('p_unc'):.4f}")
    print(f"wrote {a.out}/process_motions.csv, process_sessions.csv, process.json")


if __name__ == "__main__":
    main()
