"""Check saved user-test sessions right after recording them (issue #40: rehearsal R00, then M01~M10 on the day).

For each session it prints what the analysis will need and whether it is there:
    meta.json      saved name, stop reason, dropped / write errors
    directed run   motion order vs the screen number (session-guide.js guideOrder), 5 motions each closed by
                   directed_end, a hit (= the building broke) inside each motion or a full-length timeout,
                   judging-phone photos per motion (tools/pck_eval.py --min-images, #40 4.4: 3)
    free run       free_start marker, length, photos per phone

Usage:
    python tools/session_check.py data/local/pck/R00
    python tools/session_check.py data/local/pck/M03 --screen-number 15
    python tools/session_check.py data/local/pck            # every saved session

Standard library only. Exit code 1 when a check FAILs (WARN does not fail).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

try:
    from tools.session_logs import (LEAD_S, MOTION_S, MOTIONS, SCREEN_NUMBERS, Session, guide_order, load_session,
                                    session_dirs)
except ImportError:                      # run as a script: tools/ is on sys.path
    from session_logs import (LEAD_S, MOTION_S, MOTIONS, SCREEN_NUMBERS, Session, guide_order, load_session,
                              session_dirs)

LABEL = {"left_hand": "왼손", "right_hand": "오른손", "left_foot": "왼발", "right_foot": "오른발", "both_hands": "양손"}
JUDGING_CAMERAS = ("C0", "C1")


class Report:
    def __init__(self, name: str):
        self.name, self.lines, self.fails, self.warns = name, [], 0, 0

    def ok(self, text: str) -> None:
        self.lines.append(f"  OK    {text}")

    def warn(self, text: str) -> None:
        self.warns += 1
        self.lines.append(f"  WARN  {text}")

    def fail(self, text: str) -> None:
        self.fails += 1
        self.lines.append(f"  FAIL  {text}")

    def info(self, text: str) -> None:
        self.lines.append(f"        {text}")


def order_text(ids) -> str:
    return " → ".join(LABEL.get(i, i) for i in ids)


def check_meta(s: Session, r: Report) -> None:
    m = s.meta
    if m.get("state") == "saved":
        r.ok(f"저장됨: 이름 '{m.get('participant')}'")
    else:
        r.fail(f"저장 상태가 '{m.get('state')}'입니다 (이름을 붙여 저장해야 분석에 들어갑니다)")
    if s.path.name != (m.get("participant") or s.path.name):
        r.warn(f"폴더 이름 '{s.path.name}'과 저장 이름이 다릅니다")
    if "-" in s.path.name and s.path.name.rsplit("-", 1)[-1].isdigit():
        r.warn(f"이름 끝에 '-{s.path.name.rsplit('-', 1)[-1]}'가 붙었습니다: 같은 이름이 이미 있었습니다")
    duration = m.get("duration_ms")
    r.info(f"길이 {duration / 1000:.1f}초, 종료 사유 {m.get('stop_reason')}" if duration is not None else "길이 없음")
    if m.get("dropped"):
        r.warn(f"서버가 버린 항목 {m['dropped']}개 (디스크·대기열이 밀림)")
    if m.get("write_errors"):
        r.fail(f"쓰기 오류 {m['write_errors']}개")


def check_directed(s: Session, r: Report, screen_number: int | None, min_images: int) -> None:
    g = s.guided
    shown = g.get("order")
    number = g.get("participant")
    if screen_number is not None and number is not None and int(number) != screen_number:
        r.fail(f"화면 입력 번호가 {number}입니다 (번호표: {screen_number})")
    if number is not None:
        expected = guide_order(int(number), bool(g.get("shuffle", True)))
        if shown and list(shown) != expected:
            r.fail(f"화면 순서 {order_text(shown)}가 번호 {number}의 계산 순서 {order_text(expected)}와 다릅니다")
        elif shown:
            r.ok(f"화면 번호 {number}, 순서 섞기 {'켬' if g.get('shuffle', True) else '끔'}: {order_text(shown)}")
        if not g.get("shuffle", True):
            r.fail("순서 섞기가 꺼져 있습니다 (#40 번호표는 켬이 전제)")
        elif int(number) not in SCREEN_NUMBERS:
            r.warn(f"번호 {number}는 번호표의 번호({', '.join(map(str, SCREEN_NUMBERS))})가 아닙니다")
    else:
        r.warn("meta.json에 화면 번호·순서(stage.guided)가 없습니다: 순서를 확인할 수 없습니다")

    if s.marker_ms("directed_start") is None:
        r.fail("directed_start 마커가 없습니다")
    windows = s.windows()
    seen = [w.motion for w in windows]
    if not windows:
        r.fail("motion:<동작> 마커가 하나도 없습니다: pck_eval.py가 사진에 동작을 붙일 수 없습니다")
        return
    if sorted(seen) != sorted(MOTIONS):
        r.fail(f"동작 표시가 5개 동작과 다릅니다: {order_text(seen)}")
    elif shown and seen != list(shown):
        r.fail(f"기록된 동작 순서 {order_text(seen)}가 화면 순서와 다릅니다")
    else:
        r.ok(f"동작 표시 5개: {order_text(seen)}")

    r.info(f"동작 시작 마커 앞 {LEAD_S:g}초의 타격과 사진도 그 동작으로 셉니다 (첫 타격이 음수면 마커보다 먼저 맞은 것)")
    r.info(f"{'동작':<6} {'길이(초)':>8} {'첫 타격(초)':>10} {'타격':>4}  결과   판정 폰 사진 (C0 / C1)")
    thin = []
    for w in windows:
        photos = s.frames_by_camera(w.scan_start_ms, w.end_ms, judging_only=True)   # includes LEAD_S before the marker
        judging = sum(photos.get(c, 0) for c in JUDGING_CAMERAS)
        if w.end_ms is None:
            result = "끝나지 않음"
            r.fail(f"{LABEL.get(w.motion, w.motion)}: directed_end 없이 세션이 끝났습니다")
        elif w.broke:
            result = "부서짐"
        else:
            result = "시간 초과"
        r.info(f"{LABEL.get(w.motion, w.motion):<6} {w.window_s if w.window_s is not None else float('nan'):>8.2f} "
               f"{w.first_hit_s if w.first_hit_s is not None else float('nan'):>10.2f} {len(w.hits):>4}  "
               f"{result:<6} {judging:>3}  ({photos.get('C0', 0)} / {photos.get('C1', 0)})")
        if w.end_ms is not None and w.broke and w.full_length:
            r.warn(f"{LABEL.get(w.motion, w.motion)}: 타격이 있었는데 {MOTION_S:.0f}초를 다 채웠습니다 "
                   "(건물이 부서짐으로 처리되지 않았을 수 있습니다)")
        if w.end_ms is not None and not w.broke and not w.full_length:
            r.warn(f"{LABEL.get(w.motion, w.motion)}: 타격 이벤트 없이 {w.window_s:.1f}초 만에 끝났습니다 "
                   "(동작 시작 마커가 늦게 찍혔거나 이벤트가 빠졌을 수 있습니다)")
        if len(w.hits) > 1:
            r.info(f"        {LABEL.get(w.motion, w.motion)}: 동작 구간 안 타격 {len(w.hits)}회")
        if judging < min_images:
            thin.append(f"{LABEL.get(w.motion, w.motion)} {judging}장")
    if thin:
        r.warn(f"판정 폰 사진이 {min_images}장 미만인 동작: {', '.join(thin)} "
               "(이 참가자는 PCK ANOVA에서 빠집니다, #40 4.4)")
    else:
        r.ok(f"모든 동작에 판정 폰 사진 {min_images}장 이상")
    broke = sum(w.broke for w in windows)
    r.info(f"부서짐 {broke}개, 시간 초과 {sum(1 for w in windows if w.end_ms is not None and not w.broke)}개")


def check_free(s: Session, r: Report, free_s: float) -> None:
    start = s.marker_ms("free_start") or s.marker_ms("session_start")
    stop = s.marker_ms("session_stop")
    if s.marker_ms("free_start") is None:
        r.warn("free_start 마커가 없습니다 (session_start부터 셉니다)")
    if start is None:
        r.fail("자유 동작 시작 시각이 없습니다")
        return
    length = None if stop is None else (stop - start) / 1000.0
    if length is not None:
        (r.ok if length >= free_s - 2 else r.warn)(f"자유 동작 {length:.1f}초 (목표 {free_s:.0f}초)")
    photos = s.frames_by_camera(start, stop, judging_only=True)
    judging = sum(photos.get(c, 0) for c in JUDGING_CAMERAS)
    (r.ok if judging else r.fail)(f"판정 폰 사진 {judging}장 (C0 {photos.get('C0', 0)} / C1 {photos.get('C1', 0)})")


def check(path: Path, screen_number: int | None = None, min_images: int = 3, free_s: float = 60.0) -> Report:
    s = load_session(path)
    r = Report(f"{s.name} ({path})")
    check_meta(s, r)
    kind = s.kind
    r.info(f"세션 종류: {kind}")
    if kind == "directed":
        check_directed(s, r, screen_number, min_images)
    elif kind == "free":
        check_free(s, r, free_s)
    else:
        r.fail("지정 동작인지 자유 동작인지 알 수 없습니다 (session_kind도 마커도 없음)")
    if not s.frames:
        r.fail("저장된 사진(frames.jsonl)이 없습니다")
    return r


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("path", type=Path, help="a saved session folder, or the folder holding them (data/local/pck)")
    ap.add_argument("--screen-number", type=int, help="the number the operator typed (from the #40 number sheet)")
    ap.add_argument("--min-images", type=int, default=3, help="photos a motion needs for the PCK ANOVA (#40: 3)")
    ap.add_argument("--free-s", type=float, default=60.0, help="planned length of the free session")
    a = ap.parse_args(argv)
    paths = session_dirs(a.path)
    if not paths:
        print(f"no saved session under {a.path}", file=sys.stderr)
        return 1
    fails = 0
    for p in paths:
        r = check(p, a.screen_number, a.min_images, a.free_s)
        verdict = "FAIL" if r.fails else "WARN" if r.warns else "OK"
        print(f"[{verdict}] {r.name}")
        print("\n".join(r.lines))
        fails += r.fails
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
