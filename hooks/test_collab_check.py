#!/usr/bin/env python3
"""collab_check.py 자가 테스트. 표준 라이브러리만. 임시 폴더에 가짜 중계 폴더를 만들어서만 쓴다.

    python hooks/test_collab_check.py
"""
import io
import json
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
HOOK = os.path.join(HERE, "collab_check.py")

FAKE_RELAY = '''
import json, os
def live_sessions(cfg=None):
    with open(os.path.join(os.path.dirname(__file__), "live.json"), encoding="utf-8") as f:
        return json.load(f)
'''


def make_relay(root, live):
    os.makedirs(os.path.join(root, "inbox"), exist_ok=True)
    with io.open(os.path.join(root, "pc_relay.py"), "w", encoding="utf-8", newline="\n") as f:
        f.write(FAKE_RELAY)
    with io.open(os.path.join(root, "config.json"), "w", encoding="utf-8") as f:
        f.write("{}")
    set_live(root, live)


def set_live(root, live):
    with io.open(os.path.join(root, "live.json"), "w", encoding="utf-8") as f:
        json.dump(live, f, ensure_ascii=False)


def drop(root, name, text, mtime):
    p = os.path.join(root, "inbox", name)
    with io.open(p, "w", encoding="utf-8") as f:
        f.write("---\nfrom_pc: other\n---\n\n" + text)
    os.utime(p, (mtime, mtime))


def run(relay, proj, mode, sid):
    env = dict(os.environ, PC_RELAY_DIR=relay, CLAUDE_PROJECT_DIR=proj, PYTHONIOENCODING="utf-8")
    r = subprocess.run([sys.executable, "-B", HOOK, mode], input=json.dumps({"session_id": sid}).encode(),
                       capture_output=True, env=env, timeout=30)
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")
    return r.stdout.decode("utf-8")


def main():
    if hasattr(sys.stdout, "reconfigure"):     # CI 의 cp949 콘솔에서도 한글 출력이 깨지지 않게
        sys.stdout.reconfigure(encoding="utf-8")
    fails = 0

    def check(label, cond):
        nonlocal fails
        print(("  ok   " if cond else "  FAIL ") + label)
        fails += 0 if cond else 1

    with tempfile.TemporaryDirectory() as tmp:
        relay, proj = os.path.join(tmp, "relay"), os.path.join(tmp, "proj")
        os.makedirs(proj)
        # 중계 폴더가 없으면 아무것도 출력하지 않는다
        check("중계 폴더 없음 → 출력 없음", run(os.path.join(tmp, "none"), proj, "start", "s1") == "")

        make_relay(relay, [{"name": "작업 A", "sid": "s1"}])
        now = time.time()
        drop(relay, "old.md", "어제 온 것", now - 3 * 24 * 3600)
        drop(relay, "recent.md", "방금 온 요청 본문", now - 60)
        out = run(relay, proj, "start", "s1")
        check("start: 협업 규칙 줄", "협업 점검" in out)
        check("start: 이 세션 이름", "「작업 A」" in out)
        check("start: 24시간 안 파일만", "recent.md" in out and "old.md" not in out)

        check("prompt: 새 것 없으면 조용함", run(relay, proj, "prompt", "s1") == "")
        drop(relay, "new.md", "새 요청", time.time() + 1)
        out = run(relay, proj, "prompt", "s1")
        check("prompt: 새 파일 알림", "new.md" in out and "recent.md" not in out)
        check("prompt: 한 번 알린 것은 다시 안 알림", run(relay, proj, "prompt", "s1") == "")

        set_live(relay, [{"name": "작업 A (fork)", "sid": "s1"}])
        out = run(relay, proj, "prompt", "s1")
        check("prompt: 이름 바뀜 알림", "「작업 A」 → 「작업 A (fork)」" in out)

        set_live(relay, [{"name": "작업 B", "sid": "s9"}, {"name": "작업 B", "sid": "s8"}])
        out = run(relay, proj, "start", "s1")
        check("start: 목록에 없는 세션", "중계 목록에 없다" in out)
        check("start: 같은 이름 둘 경고", "같은 이름이 둘 이상" in out)

        # 다른 프로젝트는 상태를 따로 둔다
        proj2 = os.path.join(tmp, "proj2")
        os.makedirs(proj2)
        out = run(relay, proj2, "start", "s1")
        check("다른 프로젝트: 따로 셈", "recent.md" in out)

        # 중계 모듈이 깨져도 세션을 막지 않는다
        with io.open(os.path.join(relay, "pc_relay.py"), "w", encoding="utf-8") as f:
            f.write("raise RuntimeError('broken')\n")
        out = run(relay, proj, "start", "s1")
        check("중계 모듈 오류 → 종료 코드 0, 사유 표시", "못 읽음" in out)

    print("FAIL %d" % fails if fails else "all collab_check tests pass")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
