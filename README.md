# agents-skills

마틴의 에이전트 스킬 모음. **Claude Code**와 **Codex** 양쪽에서 쓸 수 있도록 에이전트별로 나눠 둔다.

| 스킬 | 설명 |
| --- | --- |
| martyn-mode | 작업 전 유용한 스킬을 자동 탐색·적용하고, 피드백을 가치관·프로세스로 정리해 `.agents/principles.md`에 누적 |
| martyn-harness | 큰 구현을 작업 묶음으로 나눠 Workflow 도구로 구현·리뷰·판정(스크립트 종료 코드)을 돌린다. 바로 쓰는 템플릿과 모의 시험, 느려지거나 잘못 통과하는 원인과 막는 법을 담는다. 직접 호출만(`/martyn-harness`, `$martyn-harness`) |
| martyn-why | 왜 그렇게 설계했는지를 코드 추측 대신 LlmWiki 기록·Perforce CL 이력·Slack 논의에서 찾아, 결론→결정의 흐름→근거→추론/미확인 순으로 답한다. 직접 호출만(`/martyn-why`, `$martyn-why`) |
| martyn-work | 작업 요청을 착수 전에 전문가 기준으로 다시 적고(범위·선행 조사·방법·검증 수단), 작업이 끝나면 검증 에이전트로 완료 조건을 하나씩 확인한다 (`/martyn-work`, `$martyn-work`) |

## 문서

- [docs/pstack-foundations.md](docs/pstack-foundations.md): 로렌 탄(pstack)의 사고방식·원칙 24개·진화 루프 정리, 나만의 스택을 시작하는 순서

## 구조

```
skills/
├── claude/martyn-mode/SKILL.md          # Claude Code용
├── codex/martyn-mode/
│   ├── SKILL.md                         # Codex용
│   └── agents/openai.yaml               # Codex 표시 이름·자동 호출 정책
├── claude/martyn-harness/{SKILL.md,template/}   # 본문이 같아 src 없이 직접 둔다. template/ 은 양쪽이 같은 파일이다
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

두 버전의 차이는 스킬을 찾는 위치와 호출 방식뿐이다.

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

1. `src/`의 파일을 고친다. 공통 내용은 `common.md`, 에이전트별 내용은 `*-head.md`.
2. `./scripts/build.sh`를 실행해 `skills/`를 다시 생성한다.
3. 커밋하고, 각 PC에서 `git pull && ./install.sh`.
