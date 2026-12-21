# agents-skills

마틴의 에이전트 스킬 모음. **Claude Code**와 **Codex** 양쪽에서 쓸 수 있도록 에이전트별로 나눠 둔다.

| 스킬 | 설명 |
| --- | --- |
| martyn-mode | 작업 전 유용한 스킬을 자동 탐색·적용하고, 피드백을 가치관·프로세스로 정리해 `.agents/principles.md`에 누적 |
| martyn-harness | 큰 구현을 묶음으로 나눠 구현·리뷰·검증한다. Claude Code는 Workflow를 사용하고 Codex는 계획 검사 후 허용된 범위에서 서브에이전트에 위임하거나 직접 진행한다. 직접 호출만(`/martyn-harness`, `$martyn-harness`) |
| martyn-why | 왜 그렇게 설계했는지를 코드 추측 대신 LlmWiki 기록·Perforce CL 이력·Slack 논의에서 찾아, 결론→결정의 흐름→근거→추론/미확인 순으로 답한다. 직접 호출만(`/martyn-why`, `$martyn-why`) |
| martyn-work | 작업 요청을 착수 전에 전문가 기준으로 다시 적고(범위·선행 조사·방법·검증 수단), 구현까지 요청한 경우 완료 조건을 하나씩 검증한다 (`/martyn-work`, `$martyn-work`) |

## 도구

| 폴더 | 설명 |
| --- | --- |
| [herdr-session-label](herdr-session-label/README.md) | herdr 에이전트 탭에 세션 이름(✻ Claude, ⬢ Codex, ✦ Antigravity)과 실행 중인 서브에이전트의 모델·추론 정도·타입을 트리로 표시하고, Codex 세션 복구 참조를 맞춘다. Windows 에서는 터미널 창 맨 아래에 LLM별 남은 사용량 띠도 띄운다. Windows·macOS. 스킬이 아니라서 `install.sh`·`install.ps1` 로는 설치되지 않고, 폴더 안의 설치 스크립트를 쓴다 |

## 문서

- [docs/pstack-foundations.md](docs/pstack-foundations.md): 로렌 탄(pstack)의 사고방식·원칙 24개·진화 루프 정리, 나만의 스택을 시작하는 순서

## 구조

```
skills/
├── claude/martyn-mode/SKILL.md          # Claude Code용
├── codex/martyn-mode/
│   ├── SKILL.md                         # Codex용
│   └── agents/openai.yaml               # Codex 표시 이름·자동 호출 정책
├── claude/martyn-harness/{SKILL.md,template/}   # Claude Workflow 전용 템플릿
├── codex/martyn-harness/{SKILL.md,template/,agents/openai.yaml}
├── claude/martyn-why/SKILL.md
├── codex/martyn-why/{SKILL.md,agents/openai.yaml}
├── claude/martyn-work/SKILL.md
└── codex/martyn-work/{SKILL.md,agents/openai.yaml}
src/                                     # 원본 (여기를 고친다)
├── common.md                            # 두 에이전트 공통 본문 (2~4절)
├── claude-head.md / codex-head.md       # 에이전트별 머리말 + 1절(스킬 탐색)
scripts/build.sh                         # src → skills 생성
install.sh / install.ps1                 # 설치
```

Codex용 하네스는 [계획 예시](skills/codex/martyn-harness/template/plan.json)와 [실행 절차](skills/codex/martyn-harness/SKILL.md)를 제공한다. Node.js로 계획을 점검하려면 저장소 루트에서 `node skills/codex/martyn-harness/template/dryrun.mjs --plan <계획 파일>`을 실행한다.

| | Claude Code | Codex |
| --- | --- | --- |
| 전역 설치 위치 | `~/.claude/skills/` | `~/.agents/skills/` |
| 프로젝트 설치 위치 | `.claude/skills/` | `.agents/skills/` (현재 폴더~저장소 루트) |
| 직접 호출 | `/martyn-mode` | `$martyn-mode` 또는 `/skills` |
| 항상 켜두기 | `CLAUDE.md` | `AGENTS.md` |

원칙 누적 파일 `.agents/principles.md`는 **두 에이전트가 공유**한다. Claude Code에서 받은 피드백으로 만든 원칙을 Codex도 그대로 따른다.

## 설치

```bash
git clone https://github.com/bugmail/agents-skills
cd agents-skills
./install.sh                    # 전역 설치 (macOS/Linux/Git Bash)
./install.sh /path/to/project   # 특정 프로젝트에만
```

설치 스크립트는 같은 이름의 스킬 폴더를 지우고 새로 복사한다. 그 폴더에 따로 넣어 둔 파일(예: `martyn-harness/reference/`)은 먼저 옮겨 둔다.

```powershell
.\install.ps1                       # 전역 설치 (Windows)
.\install.ps1 -Project D:\MyGame    # 특정 프로젝트에만
```

설치 후 두 에이전트를 재시작한다.

## 항상 켜두기

`CLAUDE.md`(Claude Code)와 `AGENTS.md`(Codex)에 각각 한 줄씩 넣는다. 내용은 같다.

```markdown
- 사소하지 않은 작업은 시작 전에 martyn-mode 스킬을 적용하고, 피드백을 받으면 martyn-mode 3절 절차를 따른다.
```

## 스킬 수정

1. `martyn-mode`는 `src/common.md`와 해당 `src/*-head.md`를 수정한 뒤 `./scripts/build.sh`로 다시 생성한다.
2. 나머지 스킬은 `skills/claude/` 또는 `skills/codex/` 아래에서 직접 수정한다. Codex 하네스 자체 시험은 `node skills/codex/martyn-harness/template/dryrun.mjs`로 실행한다.
3. 커밋하고, 각 PC에서 `git pull && ./install.sh`.
