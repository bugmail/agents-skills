# herdr-session-label

herdr agents 목록에 세션 이름과 실행 중인 서브에이전트를 표시한다.

- Claude Code: `✻ <세션명>` (주황)
- Codex: `⬢ <스레드명>` (청록) 및 정확한 Herdr native 세션 복구 참조
- Antigravity CLI(Gemini, `agy`): `✦ <대화 제목>` (파랑)
- 실행 중인 서브에이전트: 그 아래에 `├ <기호> <모델> <추론 정도> : <타입>` 트리 (Claude Code·Codex·Antigravity 공용)

```
● Local · WORK · Util
  ✻ 문서 정리
  ├ ✻ sonnet-5.5 medium : Explore
  └ ✻ opus-5.5 high : general-purpose
○ Local · WORK · Engine
  ⬢ 렌더링 최적화
```

기본 herdr 는 `claude` / `codex` 만 보여 줘서 여러 세션을 구분할 수 없다.

## 설치

`install.bat` 을 더블클릭한다. 끝.

macOS 는 이 폴더에서 `/usr/bin/python3 mac/install_mac.py` 를 실행한다(herdr 와 `herdr integration install claude` 가 먼저 되어 있어야 한다). Claude Code 만 설정한다.

- herdr 가 없으면 같이 설치한다(공식 `https://herdr.dev/install.ps1`, 인터넷 필요).
  - 설치 뒤 herdr 는 새로 연 터미널에서 `herdr` 로 실행한다.
- Codex 는 `%USERPROFILE%\.codex`(또는 `CODEX_HOME`)가 있거나 `codex` 명령이 있을 때만 설정한다. Herdr 0.9.5 및 Python 3.11 이상이 필요하다.
- 여러 번 실행해도 된다. 이미 있는 항목은 건너뛴다.
- 바꾸는 파일은 먼저 `.bak` 으로 백업한다.

## 하는 일

| 단계 | 대상 | 내용 |
|---|---|---|
| 0 | herdr 본체 | 없으면 공식 설치 스크립트 실행 (`%USERPROFILE%\.herdr`, 사용자 PATH 등록) |
| 1 | `%USERPROFILE%\.claude\hooks\herdr-session-label.ps1` | hook 스크립트 복사 (Claude·Codex 공용) |
| 2 | Claude Code | `herdr integration install claude`(없으면) + `%USERPROFILE%\.claude\settings.json` 에 hook 등록 |
| 3 | Codex | 기존 native integration 유지 + `martyn.codex-session-label` 로컬 Herdr 플러그인 연결 및 이전 Codex 훅 비활성화 |
| 4 | `%APPDATA%\herdr\config.toml` | `[ui.sidebar.agents.rows_by_agent]` 의 `claude`·`codex` 행을 `$label` 로, `herdr server reload-config` |

Claude hook 이벤트: `SessionStart` · `UserPromptSubmit` · `Stop`. Codex는 Herdr 서버의 `pane.agent_detected`, `pane.agent_status_changed`, `pane.focused` 이벤트 및 시작 시점에서 동기화한다.

## 동작 방식

- 이름 출처
  - Claude: transcript 의 마지막 `customTitle` (`/rename` 으로 정한 이름)
  - Codex: 실제 pane의 전경 `codex.exe`와 `resume <thread-id>`를 먼저 확인하고, 그 외에는 `~/.codex/session_index.jsonl`의 고유한 `thread_name`과 터미널 제목을 일치시킨다. 중복 제목, 확인 불가 pane, 다른 프로세스는 건너뛴다.
  - Claude에서 이름이 없으면 터미널 제목을 사용한다.
- 실제 pane에 `herdr pane report-metadata --token "label=<기호> <이름>"`을 보고한다. Codex는 `report-agent-session`도 보고하고 결과를 다시 읽는다. 공용 app-server의 `HERDR_PANE_ID`는 사용하지 않는다.
- 사이드바가 그 `$label` 토큰을 그린다.
  - herdr 설정은 `:` 같은 글자를 직접 쓸 수 없다(`unknown sidebar token`) — 그래서 토큰으로 넘긴다.
  - `herdr agent rename` 은 소문자·숫자·`-`·`_` 만 받아 한글/띄어쓰기 이름은 안 된다.

## 서브에이전트 트리 (`subagent-tree/`)

- 별도 herdr 플러그인 `martyn.subagent-tree` 다. `pythonw.exe`(Python 3)가 필요하다.
- 에이전트 상태가 바뀌면 감시 스크립트가 하나만 뜨고, 2초마다 실행 중인 서브에이전트를 `$sub1`~`$sub8` 로 보고한다. 일하는 에이전트와 서브에이전트가 없으면 10초쯤 뒤 스스로 끝난다.
- 출처: Claude 는 `projects/*/<세션>/subagents/` 의 meta·jsonl, Codex 는 `sessions/` 기록의 부모 세션 번호와 `turn_context`, Antigravity 는 `~/.gemini/antigravity-cli` 의 대화 DB(읽기 전용으로 연다). Antigravity 이름표도 이 감시 스크립트가 보고한다.
- 8줄을 넘으면 마지막 줄에 `외 N개` 로 적는다. Codex 의 자동 승인 검토(guardian)는 에이전트가 부른 것이 아니라서 뺀다.
- 추론 정도는 서브에이전트가 첫 응답을 한 뒤에 나온다. Claude 를 강제 종료하면 줄이 최대 20분 남을 수 있다.
- 시험: `subagent-tree` 폴더에서 `python -X utf8 -m unittest test_herdr_subagents`

## 함정 (고쳐 둔 것)

- Windows PowerShell 5.1 은 `$ErrorActionPreference = "Stop"` 에서 네이티브 stderr 를 종료 오류로 바꾼다.
  - herdr 서버가 꺼져 있으면 `reload-config` 가 stderr 를 내서 설치가 멈췄다 → herdr 호출만 Continue.
- hook 은 콘솔 코드페이지(CP949)로 herdr 출력을 읽어 한글 터미널 제목이 깨졌다.
  - → `[Console]::OutputEncoding = UTF8`.
- `.ps1` 은 UTF-8 BOM 으로 저장해야 5.1 이 한글을 바르게 읽는다(설치기가 BOM 으로 복사).

## Codex: Herdr 로컬 플러그인

`herdr-plugin.toml`은 Herdr 서버가 직접 실행하는 플러그인이다. `install-codex-plugin.ps1`은 Codex 전용 구버전 훅만 비활성화하고 plugin을 연결한다. Claude 설정 및 원본 native integration은 보존한다. 이미 열린 Codex 세션이 이전 훅을 캐시하면 해당 세션의 재개가 필요할 수 있다.

```powershell
herdr plugin list
herdr plugin action invoke martyn.codex-session-label.sync
```

플러그인은 새 사용자 세션에 에이전트를 시작하거나 창을 닫지 않는다. Herdr 0.9.5에서 `pane.updated`는 플러그인 이벤트로 지원되지 않으므로 이름 변경 후 상태/포커스 변화 또는 수동 `sync`를 사용한다. 제목이 중복되면 명시적으로 `codex resume <thread-id>`로 시작한 pane만 안전하게 연결한다. 현재 제목과 시작할 때의 `resume` ID가 충돌하면 둘 중 어느 쪽도 추정하지 않는다. 서버를 중지하지 않고 검증할 수 있다.

## 사용량 띠 (usage-panel)

herdr 가 떠 있는 Windows Terminal 창 맨 아래에 Claude·Codex·Antigravity(Gemini)의 남은 한도를 한 줄로 보여 준다. 5분마다 갱신한다.

```
Claude ███████████████████░ (97%)   Codex ███████████████████░ (97%)   Gemini (수치 미제공)
```

- herdr 플러그인으로는 사이드바에 칸을 넣을 수 없어, 터미널 창을 위아래로 나눠 띠를 연다. 창 전체 너비를 쓴다.
- 세션(5시간) 한도와 주간 한도 중 적게 남은 쪽을 보여 준다.
- 조회 명령: `claude -p /usage --safe-mode`, `codex app-server` 의 `account/rateLimits/read`, `agy usage --json`. 모델을 부르지 않고 인증 파일도 읽지 않는다.
- Antigravity 는 관리자가 한도를 관리하는 계정이면 수치를 주지 않아 「수치 미제공」으로 나온다.
- 열기: `herdr plugin action invoke martyn.usage-panel.open`. herdr 서버가 켜질 때는 자동으로 열린다. 서버를 둔 채 터미널 창만 닫았다 열었으면 이 명령으로 연다. 띠는 하나만 뜬다.
- 마지막에 쓴 터미널 창의 현재 탭을 나누므로, herdr 창을 앞에 두고 연다.
- 닫기: 띠를 누르고 `Ctrl+C`.
- Windows 전용이다(Windows Terminal 필요).

## 적용 확인

1. 새 Claude Code 세션을 연다.
2. `/rename 테스트` 후 메시지를 하나 보낸다.
3. 목록에 `✻ 테스트` 가 뜬다.

이미 열려 있던 세션은 다시 시작하거나 메시지를 하나 보내면 갱신된다.

## 되돌리기

- `settings.json.bak` · `hooks.json.bak` · `config.toml.bak` 을 원래 이름으로 되돌린다.
- `%USERPROFILE%\.claude\hooks\herdr-session-label.ps1` 을 지운다.
- `herdr plugin unlink martyn.usage-panel` 후 사용량 띠를 누르고 `Ctrl+C` 로 닫는다.
- `herdr plugin unlink martyn.subagent-tree` (Codex 를 설치했다면 `martyn.codex-session-label` 도)
- `herdr server reload-config`
