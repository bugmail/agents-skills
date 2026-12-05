#!/usr/bin/env bash
# 사용법:
#   ./install.sh                 # 사용자 전역: ~/.claude/skills + ~/.agents/skills
#   ./install.sh <프로젝트 경로>   # 프로젝트: <경로>/.claude/skills + <경로>/.agents/skills
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"

if [ $# -ge 1 ]; then
  claude_dir="$1/.claude/skills"; codex_dir="$1/.agents/skills"
else
  claude_dir="$HOME/.claude/skills"; codex_dir="$HOME/.agents/skills"
fi
mkdir -p "$claude_dir" "$codex_dir"

for d in "$here"/skills/claude/*/; do
  name="$(basename "$d")"; rm -rf "$claude_dir/$name"; cp -r "$d" "$claude_dir/$name"
done
for d in "$here"/skills/codex/*/; do
  name="$(basename "$d")"; rm -rf "$codex_dir/$name"; cp -r "$d" "$codex_dir/$name"
done

echo "Claude Code -> $claude_dir"
echo "Codex       -> $codex_dir"
echo "두 에이전트를 재시작하면 스킬이 로드됩니다."
