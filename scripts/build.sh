#!/usr/bin/env bash
# src/ 의 공통 본문 + 에이전트별 머리말로 Claude Code / Codex 스킬을 생성한다.
# martyn-mode만 생성한다. 다른 스킬은 skills/ 아래에서 직접 수정한다.
set -euo pipefail
cd "$(dirname "$0")/.."

for skill in martyn-mode; do
  for agent in claude codex; do
    out="skills/$agent/$skill"
    mkdir -p "$out"
    cat "src/$agent-head.md" src/common.md > "$out/SKILL.md"
  done
  mkdir -p "skills/codex/$skill/agents"
  cat > "skills/codex/$skill/agents/openai.yaml" <<'EOF'
interface:
  display_name: "Martyn Mode"
  short_description: "작업 전 스킬 자동 탐색 + 피드백을 가치관·프로세스로 정리"
policy:
  allow_implicit_invocation: true
EOF
done
echo "built: $(find skills -name SKILL.md | sort | tr '\n' ' ')"
