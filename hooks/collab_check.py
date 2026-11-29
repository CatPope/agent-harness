#!/usr/bin/env python3
"""협업 점검 훅. 다른 PC 의 Claude 세션과 중계(pc_relay)로 일을 나눌 때 쓴다. 표준 라이브러리만.

    python collab_check.py start    SessionStart: 이 세션의 중계 이름, 이 PC 의 열린 세션, 안 읽은 받은편지함
    python collab_check.py prompt   UserPromptSubmit: 새 받은편지함 파일이 왔거나 이 세션 이름이 바뀌었을 때만 알린다

왜 있는가
- 중계는 받는 세션을 "이름" 으로 고른다. 세션이 다시 켜지거나 갈라지면(fork) 이름이 바뀌어,
  상대 PC 가 옛 이름으로 보낸 요청이 사용자가 보지 않는 옛 프로세스로 가고 지금 대화에 안 들어온다.
  한 저녁에 네 건이 이렇게 빠졌다. 받은편지함 파일은 남으므로 훅이 그것을 대신 짚는다.
- 사용자는 세션 관리자(예: Orca)에 보이는 세션만 쓴다. 협업 요청도 그 세션들에만 한다는 규칙을 시작 때 보인다.

하지 않는 것: 무엇을 하라고 지시하지 않는다. 사실만 보인다. 실패하면 조용히 끝낸다(세션을 막지 않는다).
중계 폴더가 없는 PC 에서는 아무것도 출력하지 않는다.

설정(환경 변수)
  PC_RELAY_DIR    중계 폴더. 기본 ~/.pc-relay (pc_relay.py, config.json, inbox/ 가 있는 곳)
  COLLAB_RULE     시작 때 보일 협업 규칙 한 줄. 기본값은 아래 RULE
"""
import glob
import hashlib
import json
import os
import sys
import time

RELAY = os.environ.get("PC_RELAY_DIR") or os.path.join(os.path.expanduser("~"), ".pc-relay")
INBOX = os.path.join(RELAY, "inbox")
RULE = os.environ.get("COLLAB_RULE") or (
    "협업 요청은 사용자가 쓰는 세션 관리자(예: Orca)에 열린 세션에만 한다. "
    "중계가 잠깐 띄우는 전달용 세션이나 그 밖의 세션은 협업 상대가 아니다.")
SHOW = 6


def state_path():
    proj = os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    key = hashlib.sha1(os.path.normcase(os.path.abspath(proj)).encode("utf-8")).hexdigest()[:12]
    return os.path.join(RELAY, "hook_state", "collab_%s.json" % key)


def load_state(p):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_state(p, s):
    try:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(s, f, ensure_ascii=False)
    except OSError:
        pass


def live_sessions():
    """(이 PC 의 열린 대화형 세션 [{name, sid, ...}], 실패 사유). pc_relay.live_sessions 를 빌려 쓴다."""
    try:
        sys.path.insert(0, RELAY)
        import pc_relay  # noqa: E402
        with open(os.path.join(RELAY, "config.json"), encoding="utf-8") as f:
            cfg = json.load(f)
        return pc_relay.live_sessions(cfg), ""
    except Exception as ex:  # noqa: BLE001
        return [], "중계 정보를 못 읽음: %s" % type(ex).__name__


def inbox_after(ts):
    out = []
    for p in sorted(glob.glob(os.path.join(INBOX, "*.md"))):
        m = os.path.getmtime(p)
        if m <= ts:
            continue
        first = ""
        try:
            with open(p, encoding="utf-8") as f:
                body = f.read().split("---", 2)[-1].strip()
            first = body.replace("\n", " ")[:90]
        except OSError:
            pass
        out.append((m, os.path.basename(p), first))
    return out


def report(mode, sid, now=None):
    """출력할 줄 목록. 상태 파일을 갱신한다."""
    now = time.time() if now is None else now
    sp = state_path()
    st = load_state(sp)
    live, err = live_sessions()
    mine = [s for s in live if s.get("sid") == sid]
    name = mine[0]["name"] if mine else ""
    seen = float(st.get("inbox_seen", 0))
    if mode == "start" and not seen:
        seen = now - 24 * 3600
    new = inbox_after(seen)
    lines = []
    old = st.get("name") or ""
    if mode == "start":
        lines.append("🤝 협업 점검 — " + RULE)
        if name:
            lines.append("- 이 세션의 중계 이름: 「%s」. 다른 PC 세션은 이 이름으로 보내야 이 세션이 받는다." % name)
        else:
            lines.append("- 이 세션은 중계 목록에 없다(등록 전이거나 중계 창구가 꺼짐). %s" % err)
        names = sorted({s["name"] for s in live})
        lines.append("- 이 PC 에 열린 세션: %s" % (", ".join(names) or "없음"))
        dup = [n for n in names if sum(1 for s in live if s["name"] == n) > 1]
        if dup:
            lines.append("- ⚠️ 같은 이름이 둘 이상: %s (중계는 가장 최근 것에 보낸다)" % ", ".join(dup))
        if old and name and old != name:
            lines.append("- ⚠️ 지난번 이름 「%s」 에서 바뀌었다. 상대 PC 는 옛 이름으로 보내면 못 받는다." % old)
    elif old and name and old != name:
        lines.append("🤝 이 세션의 중계 이름이 「%s」 → 「%s」 로 바뀌었다. 상대 PC 는 옛 이름으로 보내면 못 받는다." % (old, name))
    if new:
        lines.append(("- 받은편지함에 안 읽었을 수 있는 파일 %d개(옛 프로세스로 가서 대화에 안 들어왔을 수 있다):" if mode == "start"
                      else "🤝 받은편지함 새 파일 %d개(대화에 안 들어왔을 수 있다):") % len(new))
        for m, f, first in new[-SHOW:]:
            lines.append("  %s %s — %s" % (time.strftime("%m-%d %H:%M", time.localtime(m)), f, first))
        st["inbox_seen"] = max(m for m, _, _ in new)
    elif mode == "start":
        st["inbox_seen"] = now
    if name:
        st["name"] = name
    save_state(sp, st)
    return lines


def main():
    if not os.path.isdir(RELAY):
        return
    mode = sys.argv[1] if len(sys.argv) > 1 else "start"
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        hook = json.load(sys.stdin)
    except ValueError:
        hook = {}
    lines = report(mode, hook.get("session_id") or "")
    if lines:
        print("\n".join(lines))


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001  훅이 세션을 막지 않게
        pass
