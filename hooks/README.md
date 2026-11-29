# hooks/

훅 설정을 둔다. **스킬과 `CLAUDE.md` 는 "읽고 따르는" 층이고, 훅은 "안 읽어도 막히는" 층이다.**
그 점이 나머지 둘과 다르다 — 에이전트가 규칙을 안 읽어도, 읽고 무시해도 작동한다.

2026-09-22 한 세션에서 텍스트 규칙 위반이 다섯 번 났고, 막은 것은 하나도 없었다.
사용자가 지적하거나 에이전트가 자진 신고했다. 이 폴더가 그 자리를 메운다.

## 무엇이 있는가

| 파일 | 역할 |
|---|---|
| `guard.py` | `PreToolUse` 훅 (Bash · PowerShell · Agent). 네 규칙을 코드로 막는다 |
| `test_guard.py` | 자가 테스트. 막을 것이 막히고 **멀쩡한 것이 통과하는지** 본다. CI 가 돌린다 |
| `skill_usage.py` | `PostToolUse` 훅 (Skill). 스킬을 쓸 때마다 `<스킬>/기록/사용.md` 에 횟수·일자를 적는다 |
| `test_skill_usage.py` | 그 자가 테스트. 임시 폴더에서만 쓴다. CI 가 돌린다 |
| `collab_check.py` | `SessionStart` · `UserPromptSubmit` 훅. 다른 PC 세션과 중계로 일을 나눌 때 이 세션의 중계 이름, 열린 세션, 안 읽은 받은편지함을 보인다 |
| `test_collab_check.py` | 그 자가 테스트. 임시 폴더의 가짜 중계로만 돈다. CI 가 돌린다 |
| `settings.fragment.json` | 설치처 `.claude/settings.json` 에 합칠 조각 — `permissions.deny` + `hooks` |

**`skill_usage.py` — "매 사용 시 기록" 규칙을 훅이 대신 지킨다.** 사람과 모델은 안 지켰다
(한 세션에 쓴 스킬 6개 중 갱신 1개, 2026-09-23 실측). `SKILL.md` 를 고치면 설치기가 매번
"변경됨" 으로 잡아 병합 소음이 나므로, 설치기 비교에서 빠지는 **`기록/`** 에 적는다.
`SKILL.md` 의 "이력" 절(업데이트 횟수·일자)은 본문을 고칠 때만 사람이 갱신한다.
플러그인 스킬(이름에 `:`)과 "## 이력" 절이 없는 폴더는 건드리지 않는다. 실패해도 스킬 호출을 막지 않는다.

**`collab_check.py` — 다른 PC 세션의 요청이 엉뚱한 프로세스로 가는 것을 짚는다.** PC 사이 중계(`pc_relay`)는
받는 세션을 이름으로 고른다. 세션이 다시 켜지거나 갈라지면(fork) 이름이 바뀌어, 상대가 옛 이름으로 보낸 요청이
사용자가 보지 않는 옛 프로세스로 가고 지금 대화에 안 들어온다(한 저녁에 네 건). 받은편지함 파일은 남으므로
훅이 그것을 보인다. 시작 때는 협업 규칙 한 줄(사용자가 쓰는 세션 관리자에 열린 세션에만 협업 요청)과
이 세션의 중계 이름, 이 PC 의 열린 세션, 24시간 안 받은편지함을 보이고, 사용자가 말할 때는 새 파일이 왔거나
이름이 바뀌었을 때만 한두 줄을 낸다. 지시하지 않고 사실만 보인다. 중계 폴더(`PC_RELAY_DIR`, 기본 `~/.pc-relay`)가
없는 PC 에서는 아무것도 출력하지 않는다. 상태는 중계 폴더의 `hook_state/` 에 프로젝트마다 따로 둔다.

**`guard.py` 의 세 규칙**

```
R1  삭제 금지          rm / rmdir / del / Remove-Item / git clean / git rm / shutil.rmtree …
                       세그먼트(; & | 줄바꿈)의 첫 낱말로 판단한다 — "echo 'rm -rf'" 는 안 막힌다
R2  전역 설치 금지      install.sh / install.ps1 을 -Project 없이 "실행" 하면 막는다.
                       설치처를 -ClaudeDir / CLAUDE_SKILLS_DIR 로 돌려 놓았으면 허용 (시험용 길).
                       cat / bash -n / grep 같은 "언급" 은 실행이 아니다
R3  전역 CLAUDE.md 보호  ~/.claude/CLAUDE.md 에 셸로 쓰면 막는다 (>, cp, Set-Content …).
                       리다이렉트가 그 경로를 직접 가리키거나 세그먼트 첫 낱말이 쓰기 동사일 때만 —
                       명령 어딘가의 '>' 한 글자는 증거가 아니다 (커밋 메시지를 막은 적이 있다).
                       프로젝트 루트의 CLAUDE.md 와 harness-CLAUDE.md 는 대상이 아니다
R4  codex:* 서브에이전트 금지  Agent 도구의 subagent_type 이 codex: 로 시작하면 막는다.
                       codex:codex-rescue 는 Codex 가 아니라 Claude 래퍼이고, 실측 3/3 회
                       Codex 를 부르지 않은 채 자기가 일했다. Codex 위임은 codex-delegate 스킬로만
```

훅 매처는 `Bash|PowerShell|Agent` 다. R1~R3 는 명령 문자열을, R4 는 `subagent_type` 을 본다.

**오탐이 미탐보다 위험하다.** 가드가 멀쩡한 명령을 막기 시작하면 사람이 훅을 꺼 버리고,
그러면 아무것도 안 막힌다. 그래서 판단이 안 되면 통과시키고, 테스트의 절반이 "통과해야 하는 것"이다.

## 어떻게 설치되는가

설치기가 `guard.py` · `test_guard.py` · `settings.fragment.json` 을 **`<설치처>/.claude/hooks/`** 로
복사한다 (프로젝트 설치면 `<project>/.claude/hooks/`, 전역이면 `~/.claude/hooks/` — 전역일 때는
조각 안의 훅 경로도 `$HOME/.claude/hooks` 로 바꿔 준다).
`CLAUDE.md` 조각과 같은 원칙이다 — 파일을 떨구고, **사용자 설정 파일은 건드리지 않는다.**

`settings.json` 에 합치는 것은 사람이 한다. 설치 끝에 안내가 나온다.

```jsonc
// <project>/.claude/settings.json  ← settings.fragment.json 의 내용을 합친다
{
  "permissions": { "deny": [ "Bash(rm *)", ... ] },
  "hooks": { "PreToolUse": [ { "matcher": "Bash|PowerShell", "hooks": [
      { "type": "command", "command": "python \"$CLAUDE_PROJECT_DIR/.claude/hooks/guard.py\"" }
  ] } ] }
}
```

- `permissions.deny` 는 **접두 매칭**이라 `cd x && rm` 같은 복합 명령을 못 잡는다.
  본 검사는 `guard.py` 가 하고, deny 는 이중 방어다.
- 훅 명령은 Git Bash 로 실행된다(Windows 포함). `python` 이 PATH 에 있어야 한다.
- 합친 뒤 `/hooks` 를 한 번 열거나 세션을 다시 시작해야 반영된다.

**확인**: 훅이 걸린 세션에서 `rm x` 같은 명령을 내 보면 `[agent-harness guard] R1 …` 로 막힌다.

## 고칠 때

- 규칙을 더하면 `test_guard.py` 에 **막히는 케이스와 통과하는 케이스를 둘 다** 넣는다.
- 🔴 이 폴더의 파이썬 파일은 정규식과 백슬래시 경로가 많다. **백슬래시를 접는 경로(셸 히어독 등)로
  고치지 마라.** 이 레포에서 `"\t"` 가 탭이 된 사고가 세 번 있었다. `test_guard.py` 가 리터럴 탭을 검사한다.
- 올리는 절차는 `skills/_core/harness-repo` 를 따른다. 경로가 들어가면 대명사로 적는다.
