# agents-skills

개인 에이전트 스킬 모음 (Agent Skills 형식: `skills/<name>/SKILL.md`).

| 스킬 | 설명 |
| --- | --- |
| [martin-mode](skills/martin-mode/SKILL.md) | 작업 전 유용한 스킬을 자동 탐색·적용하고, 피드백을 가치관·프로세스로 정리해 `.agents/principles.md`에 누적 |

## 설치

- Claude Code (프로젝트): `cp -r skills/martin-mode <project>/.claude/skills/`
- Claude Code (전역): `cp -r skills/martin-mode ~/.claude/skills/`
- 기타 에이전트: `npx skills add bugmail/agents-skills`

항상 켜두려면 프로젝트 CLAUDE.md / AGENTS.md에 추가:

```markdown
- 사소하지 않은 작업은 시작 전에 martin-mode 스킬을 적용하고, 피드백을 받으면 martin-mode 3절 절차를 따른다.
```
