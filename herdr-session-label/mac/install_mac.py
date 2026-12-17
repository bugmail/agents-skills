"""macOS 용 설치: 세션 이름표 훅, 서브에이전트 트리 플러그인, 사이드바 행 설정. 여러 번 실행해도 같다."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess

SOURCE = Path(__file__).resolve().parent.parent
HOME = Path.home()
HERDR = shutil.which("herdr") or str(HOME / ".local/bin/herdr")
PYTHON = "/usr/bin/python3"
COLOR = "#e08a6b"


def backup(path):
    if path.exists():
        shutil.copy2(path, str(path) + ".bak")


def herdr(*arguments):
    result = subprocess.run([HERDR, *arguments], capture_output=True, encoding="utf-8")
    if result.returncode != 0:
        raise SystemExit("herdr %s 실패: %s%s" % (" ".join(arguments), result.stdout, result.stderr))
    return result.stdout


def install_hook():
    script = HOME / ".claude/hooks/herdr_session_label.py"
    script.parent.mkdir(parents=True, exist_ok=True)
    backup(script)
    shutil.copy2(SOURCE / "mac/herdr_session_label.py", script)
    settings = HOME / ".claude/settings.json"
    root = json.loads(settings.read_text(encoding="utf-8")) if settings.exists() else {}
    changed = False
    for event in ("SessionStart", "UserPromptSubmit", "Stop"):
        groups = root.setdefault("hooks", {}).setdefault(event, [])
        if any("herdr_session_label.py" in hook.get("command", "") for group in groups for hook in group.get("hooks", [])):
            continue
        groups.append({"hooks": [{"type": "command", "command": '%s "%s" --agent claude' % (PYTHON, script), "timeout": 10}]})
        changed = True
    if changed:
        backup(settings)
        settings.write_text(json.dumps(root, ensure_ascii=False, indent=2), encoding="utf-8")


def install_plugin():
    folder = HOME / ".local/share/herdr-subagent-tree"
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copy2(SOURCE / "subagent-tree/herdr_subagents.py", folder)
    manifest = (SOURCE / "subagent-tree/herdr-plugin.toml").read_text(encoding="utf-8")
    manifest = manifest.replace('["windows"]', '["macos"]').replace('"pythonw.exe"', '"%s"' % PYTHON)
    (folder / "herdr-plugin.toml").write_text(manifest, encoding="utf-8")
    herdr("plugin", "link", str(folder))


def install_rows():
    config = HOME / ".config/herdr/config.toml"
    text = config.read_text(encoding="utf-8") if config.exists() else ""
    tokens = ["label"] + ["sub%d" % index for index in range(1, 9)]
    row = 'claude = [["state_icon", "machine", "workspace", "tab"]%s]' % "".join(
        ', [{ token = "$%s", fg = "%s" }]' % (token, COLOR) for token in tokens)
    section = "[ui.sidebar.agents.rows_by_agent]"
    head, found, tail = text.partition(section)
    if found:
        body, rest = re.match(r"(.*?)(^\[.*|\Z)", tail, re.S | re.M).groups()
        body = re.sub(r"(?m)^claude[ \t]*=.*\n?", "", body)
        new = head + section + "\n" + row + "\n" + body.lstrip("\n") + rest
    else:
        new = text.rstrip() + "\n\n" + section + "\n" + row + "\n"
    if new != text:
        config.parent.mkdir(parents=True, exist_ok=True)
        backup(config)
        config.write_text(new, encoding="utf-8")
    if '"applied"' not in herdr("server", "reload-config"):
        raise SystemExit("herdr 설정을 다시 읽지 못했습니다")


if __name__ == "__main__":
    install_hook()
    install_plugin()
    install_rows()
    herdr("plugin", "action", "invoke", "martyn.subagent-tree.start")
    print("설치 완료")
