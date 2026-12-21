"""Claude·Codex·Antigravity 의 남은 사용량을 herdr 가 떠 있는 Windows Terminal 창 맨 아래 띠에 표시한다.

인증 파일은 읽지 않는다. 각 CLI 의 사용량 명령만 부르며 모델 호출이 없어 토큰을 쓰지 않는다.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import json
import msvcrt
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

POLL_SECONDS = 5 * 60
QUERY_TIMEOUT = 60
STRIP_SIZE = "0.05"  # 창 높이 중 띠의 비율
LOCK_PATH = os.path.join(tempfile.gettempdir(), "herdr-usage-strip.lock")
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def run(command, *arguments, timeout=QUERY_TIMEOUT, stdin=""):
    path = shutil.which(command)
    if not path:
        raise RuntimeError("설치 안 됨")
    # 임시 폴더에서 불러 프로젝트 설정의 영향을 받지 않는다
    return subprocess.run([path, *arguments], input=stdin, capture_output=True, encoding="utf-8", errors="replace",
                          timeout=timeout, cwd=tempfile.gettempdir(), creationflags=NO_WINDOW)


# 각 조회는 [(이름, 남은 %, 초기화 시각 문자열)] 을 돌려준다.

def parse_claude(text):
    buckets = []
    for name, used, rest in re.findall(r"^Current (.+?): (\d+)% used(.*)$", text, re.M):
        model = re.search(r"\((.+)\)", name)
        label = "세션" if name.startswith("session") else "주간" if not model or model[1] == "all models" else model[1]
        reset = re.search(r"resets (.+?)(?: \(|$)", rest)
        buckets.append((label, 100 - int(used), claude_reset(reset[1]) if reset else ""))
    return buckets


def claude_reset(text):
    """'Dec 26, 3am' → '12/26 03:00'. 모르는 꼴이면 원문을 그대로 둔다."""
    match = re.fullmatch(r"(?:([A-Z][a-z]{2}) (\d+)(?:,| at) )?(\d+)(?::(\d+))?(am|pm)", text)
    if not match:
        return text
    month, day, hour, minute, half = match.groups()
    clock = f"{int(hour) % 12 + (12 if half == 'pm' else 0):02}:{int(minute or 0):02}"
    if not month:
        return clock
    months = "JanFebMarAprMayJunJulAugSepOctNovDec"
    return f"{months.index(month) // 3 + 1}/{day} {clock}"


def query_claude():
    # --safe-mode: 훅·플러그인·MCP 를 띄우지 않는다
    result = run("claude", "-p", "/usage", "--output-format", "json", "--safe-mode", "--no-session-persistence")
    return parse_claude(json.loads(result.stdout)["result"])


def parse_codex(result):
    buckets = []
    limits = result.get("rateLimitsByLimitId") or {"codex": result["rateLimits"]}
    for limit_id, limit in limits.items():
        for window in (limit.get("primary"), limit.get("secondary")):
            if not window:
                continue
            minutes = window.get("windowDurationMins") or 0
            label = "주간" if minutes == 10080 else f"{minutes // 60}시간" if minutes else "한도"
            if limit_id != "codex":
                label = f"{limit.get('limitName') or limit_id} {label}"
            reset = window.get("resetsAt")
            buckets.append((label, round(100 - window["usedPercent"]),
                            datetime.fromtimestamp(reset).strftime("%m/%d %H:%M") if reset else ""))
    return buckets


def query_codex():
    path = shutil.which("codex")
    if not path:
        raise RuntimeError("설치 안 됨")
    process = subprocess.Popen([path, "app-server"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL, encoding="utf-8", errors="replace",
                               cwd=tempfile.gettempdir(), creationflags=NO_WINDOW)

    def send(message):
        process.stdin.write(json.dumps(message) + "\n")
        process.stdin.flush()

    def ask():
        send({"id": 1, "method": "initialize", "params": {"clientInfo": {"name": "herdr-usage-panel", "version": "0.1.0"}}})
        for line in process.stdout:
            message = json.loads(line)
            if message.get("id") == 1:
                send({"method": "initialized"})
                send({"id": 2, "method": "account/rateLimits/read"})
            elif message.get("id") == 2:
                if "error" in message:
                    raise RuntimeError(message["error"].get("message", "조회 실패"))
                return parse_codex(message["result"])
        raise RuntimeError("응답 없음")

    with ThreadPoolExecutor(1) as pool:
        future = pool.submit(ask)
        try:
            return future.result(QUERY_TIMEOUT)
        finally:
            process.stdin.close()  # 입력이 닫히면 app-server 가 스스로 끝난다
            try:
                process.wait(5)
            except subprocess.TimeoutExpired:
                process.kill()


def parse_antigravity(result):
    buckets = []
    for group in result["command"]["data"]["groups"]:
        for bucket in group.get("buckets") or []:
            # shortcut: 이 PC 계정은 buckets 가 비어 있어 필드 이름을 실행 파일의 문자열로 추정했다. 수치가 나오는 계정에서 확인할 것
            if "remaining_fraction" in bucket:
                remaining = bucket["remaining_fraction"] * 100
            elif "remaining_percentage" in bucket:
                remaining = bucket["remaining_percentage"]
            else:
                raise RuntimeError("모르는 수치 형식")
            label = bucket.get("name") or bucket.get("display_name") or group["name"].replace(" Models", "")
            buckets.append((label, round(remaining), str(bucket.get("reset_time") or "")))
    if not buckets:
        raise RuntimeError("수치 미제공")
    return buckets


def query_antigravity():
    return parse_antigravity(json.loads(run("agy", "usage", "--json").stdout))


PROVIDERS = [("Claude", "224;138;107", query_claude), ("Codex", "95;201;180", query_codex),
             ("Gemini", "124;172;248", query_antigravity)]


def collect(query):
    try:
        return query() or "수치 없음"
    except subprocess.TimeoutExpired:
        return "응답 시간 초과"
    except RuntimeError as error:
        return str(error)
    except (OSError, ValueError, KeyError, TypeError):
        return "조회 실패"


def summary(usage):
    """띠에 쓸 (남은 %, 안내문). 세션·주간 한도 중 적게 남은 쪽을 쓴다. 모델별 한도는 뺀다."""
    if isinstance(usage, str):
        return None, usage
    main = [bucket for bucket in usage if bucket[0] in ("세션", "주간") or "시간" in bucket[0]]
    return max(0, min(100, min(left for _, left, _ in main or usage))), ""


def segment(name, usage, bar_width):
    remaining, note = summary(usage)
    if remaining is None:
        return f"{name} ({note})"
    filled = round(remaining / 100 * bar_width)
    return f"{name} {'█' * filled}{'░' * (bar_width - filled)} ({remaining}%)"


def strip_line(usages, columns):
    bar_width = max(5, min(20, (columns - 60) // len(PROVIDERS)))
    return "   ".join(f"\x1b[38;2;{color}m{segment(name, usage, bar_width)}\x1b[0m"
                      for (name, color, _), usage in zip(PROVIDERS, usages))


def acquire_lock():
    """띠는 하나만 띄운다. 이미 떠 있으면 None."""
    lock = open(LOCK_PATH, "a")
    lock.seek(0)
    try:
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        lock.close()
        return None
    return lock


def open_strip():
    lock = acquire_lock()
    if not lock:
        return
    lock.close()
    # shortcut: 마지막에 쓴 터미널 창(-w 0)의 현재 탭을 나눈다. 다른 창이 앞이면 거기에 열리니, 그때는 닫고 herdr 를 앞에 두고 다시 연다
    subprocess.run([shutil.which("wt") or "wt", "-w", "0", "split-pane", "-H", "--size", STRIP_SIZE,
                    "-d", os.path.dirname(os.path.abspath(__file__)),
                    os.path.join(os.path.dirname(sys.executable), "python.exe"), "-X", "utf8", "herdr_usage.py",
                    ";", "move-focus", "up"], timeout=30, creationflags=NO_WINDOW)


def watch():
    lock = acquire_lock()
    if not lock:
        return
    usages = ["조회 중"] * len(PROVIDERS)
    next_poll = 0
    drawn = None
    with ThreadPoolExecutor() as pool:
        while True:
            # 커서 숨김(?25l), 줄바꿈 끔(?7l): 창이 좁으면 넘치는 부분만 잘린다
            line = strip_line(usages, os.get_terminal_size().columns)
            if line != drawn:
                print(f"\x1b[?25l\x1b[?7l\x1b[2J\x1b[H {line}", end="", flush=True)
                drawn = line
            if time.monotonic() >= next_poll:
                usages = list(pool.map(collect, [query for _, _, query in PROVIDERS]))
                next_poll = time.monotonic() + POLL_SECONDS
            else:
                time.sleep(1)


if __name__ == "__main__":
    try:
        open_strip() if sys.argv[1:] == ["open"] else watch()
    except KeyboardInterrupt:
        pass  # 정상 종료 코드로 끝나야 터미널이 띠를 닫는다
