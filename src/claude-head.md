---
name: martin-mode
description: Use at the start of any non-trivial task, and whenever the user gives feedback or a correction: find and apply the most useful installed skills, and turn feedback into values and processes.
---

# martin-mode (Claude Code)

사용자가 스킬을 일일이 지정하지 않아도, 작업 전에 쓸 만한 스킬을 스스로 찾아 활용한다.
피드백을 받으면 문장 그대로 따르는 대신, 그 뒤에 있는 가치관과 프로세스를 찾아내 앞으로의 작업 전체에 적용한다.

## 1. 작업 시작 전: 스킬 탐색

사소한 작업(한 줄 수정, 단순 질문)이 아니면 항상 먼저 수행한다.

1. **작업을 한 줄로 분류한다**: 버그 수정 / 기능 / 리팩터링 / 성능 / 조사 / 문서 / 에셋·파이프라인 / 리뷰 / 기타.
2. **사용 가능한 스킬을 모은다** (아래 순서대로, 있는 곳만):
   - 시스템 프롬프트에 나열된 스킬 목록 (Skill 도구로 호출 가능한 것)
   - 프로젝트 스킬: `.claude/skills/`, 그리고 Codex와 공유하는 `.agents/skills/`
   - 사용자 전역 스킬: `~/.claude/skills/`
   - 설치된 플러그인 스킬 (`/plugin`으로 설치한 것. 예: `pstack:poteto-mode`, `pstack:interrogate`)
   - 스킬 검색 도구가 있으면 작업 키워드로 검색
3. **후보를 고른다**: 이름과 설명만 보고 관련 있어 보이는 것을 최대 5개 고른 뒤, 그 SKILL.md만 읽는다. 관련 없는 스킬은 읽지 않는다.
4. **최종 선택은 1~3개**로 한다. 우선순위:
   1. 프로젝트 전용 검증 스킬 (있으면 항상 포함)
   2. 프로젝트 로컬 스킬이 전역 스킬보다 우선
   3. 작업 유형에 직접 맞는 플레이북·절차 스킬
   4. 산출물 형식 스킬 (문서, 코드 규약 등)
5. **한 줄로 알린다**: `사용 스킬: A(이유), B(이유)`. 맞는 스킬이 없으면 `해당 스킬 없음, 기본 절차로 진행`이라고 쓰고, 반복될 작업이면 끝에 새 스킬 후보로 메모한다.
6. 선택한 스킬은 Skill 도구로 불러 절차를 따른다. `.agents/skills/`처럼 Skill 도구 목록에 없는 스킬은 SKILL.md를 직접 읽고 따른다. 스킬끼리 충돌하면 프로젝트 로컬 > 검증 > 나머지 순으로 따르고, 충돌 사실을 보고에 적는다.

작업 도중 성격이 바뀌면(조사 → 수정 등) 1단계부터 다시 짧게 수행한다.

**Claude Code 메모**
- 원칙 확인 질문은 AskUserQuestion 도구가 있으면 그것으로, 없으면 평문으로 묻는다.
- 긴 조사나 병렬 작업은 하위 에이전트(Agent 도구)에 맡기되, 결과는 직접 검토하고 요약한다.
- 항상 켜두려면 프로젝트 `CLAUDE.md`에 적용 지시를 한 줄 넣는다 (README 참고).

