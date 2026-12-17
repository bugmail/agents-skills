"""herdr 사이드바에 "<기호> <세션명>" 을 (✻ claude, ⬢ codex) 띄운다 (config.toml 의 $label 토큰). macOS/Linux 판.

Windows 의 herdr-session-label.ps1 과 같은 일을 한다. 표준 라이브러리만 쓰고 Python 3.9 에서도 돈다.

세션명
  claude: transcript 의 마지막 customTitle(/rename)
  codex : $CODEX_HOME/session_index.jsonl 의 thread_name (session_id 기준)
  없으면 터미널 제목
"""
import json
import os
import re
import subprocess
import sys


def last_json_line(path, match):
    if not path or not os.path.isfile(path):
        return None
    hit = None
    try:
        with open(path, encoding="utf-8", errors="replace") as stream:
            for line in stream:
                if match in line:
                    hit = line
    except OSError:
        return None
    if hit is None:
        return None
    try:
        return json.loads(hit)
    except ValueError:
        return None


def run_herdr(herdr, *arguments):
    return subprocess.run([herdr, *arguments], capture_output=True, encoding="utf-8", errors="replace", timeout=5)


def main():
    agent = "claude"
    if "--agent" in sys.argv[1:-1]:
        agent = sys.argv[sys.argv.index("--agent") + 1]
    pane_id = os.environ.get("HERDR_PANE_ID", "").strip()
    if os.environ.get("HERDR_ENV") != "1" or not pane_id:
        return 0
    try:
        payload = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace"))
    except ValueError:
        return 0
    if not isinstance(payload, dict) or payload.get("agent_id"):
        return 0  # 서브에이전트 이벤트는 무시

    herdr = os.environ.get("HERDR_BIN_PATH") or "herdr"
    name = None
    if agent == "codex":
        codex_home = os.environ.get("CODEX_HOME") or os.path.join(os.path.expanduser("~"), ".codex")
        session_id = payload.get("session_id")
        if session_id:
            item = last_json_line(os.path.join(codex_home, "session_index.jsonl"), '"%s"' % session_id)
            name = (item or {}).get("thread_name")
    else:
        item = last_json_line(payload.get("transcript_path"), '"customTitle"')
        name = (item or {}).get("customTitle")

    if not (name or "").strip():
        try:
            result = run_herdr(herdr, "agent", "get", pane_id)
            name = json.loads(result.stdout)["result"]["agent"].get("terminal_title_stripped")
        except Exception:
            name = None
        # codex 제목은 "<스레드> | <프로젝트>" 형식
        if agent == "codex" and name:
            name = re.sub(r"\s+\|\s+[^|]*$", "", name)

    name = (name or "").strip()
    label = "%s %s" % ("⬢" if agent == "codex" else "✻", name or agent)
    try:
        run_herdr(herdr, "pane", "report-metadata", pane_id, "--source", "user:session-name", "--token", "label=" + label)
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)  # 훅은 Claude/Codex 화면에 오류를 내지 않는다
