"""herdr 사이드바 에이전트 행 아래에 실행 중인 서브에이전트를 트리로 보고한다 ($sub1 ~ $sub8 토큰)."""
import calendar
from contextlib import closing
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import tempfile
import time

if os.name == "nt":
    import msvcrt
else:
    import fcntl

ROW_COUNT = 8
POLL_SECONDS = 2
TTL_MS = 20000  # 감시가 죽어도 행이 저절로 사라진다
REFRESH_SECONDS = 8
IDLE_POLLS_BEFORE_EXIT = 5
# shortcut: Claude 가 강제 종료되면 끝 표시가 안 남아 기록이 이만큼 조용할 때 끝난 것으로 본다. 유령 행이 거슬리면 프로세스 시작 시각과 비교한다.
SILENT_SECONDS = 20 * 60

HERDR = os.environ.get("HERDR_BIN_PATH") or "herdr"
CLAUDE_PROJECTS = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "projects"
ANTIGRAVITY = Path.home() / ".gemini" / "antigravity-cli"
CODEX_SESSIONS = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "sessions"


class JsonLines:
    """이어 쓰이는 JSONL 을 새로 붙은 줄만 읽는다. 아직 덜 쓰인 마지막 줄은 다음에 읽는다."""

    def __init__(self, path):
        self.path = path
        self.offset = 0

    def read(self):
        with open(self.path, "rb") as stream:
            stream.seek(self.offset)
            data = stream.read()
        data = data[: data.rfind(b"\n") + 1]
        self.offset += len(data)
        for line in data.splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict):
                yield row


def short_model(model):
    model = re.sub(r"^claude-|-\d{8}$|\[.*\]$", "", model or "")
    return re.sub(r"-(\d+)-(\d+)$", r"-\1.\2", model)


def created(path):
    stat = path.stat()
    return getattr(stat, "st_birthtime", stat.st_ctime)  # macOS 의 st_ctime 은 만든 시각이 아니다


class ClaudeSubagent:
    icon = "✻"

    def __init__(self, meta_path):
        self.meta_path = meta_path
        self.log = JsonLines(meta_path.with_name(meta_path.name.replace(".meta.json", ".jsonl")))
        self.id = meta_path.name[len("agent-"):-len(".meta.json")]
        self.started = created(meta_path)
        self.model = self.effort = ""

    def refresh(self, workflow_done):
        meta = json.loads(self.meta_path.read_text(encoding="utf-8"))
        self.type = meta.get("agentType") or "agent"
        self.parent = meta.get("parentAgentId")
        last_write = self.meta_path.stat().st_mtime
        if self.log.path.exists():
            last_write = max(last_write, self.log.path.stat().st_mtime)
        self.running = (
            not meta.get("finished")
            and not meta.get("stoppedByUser")
            and self.id not in workflow_done
            and time.time() - last_write < SILENT_SECONDS
        )
        if not self.running:
            return
        if self.log.path.exists():
            for row in self.log.read():
                if row.get("type") == "assistant":
                    model = (row.get("message") or {}).get("model") or ""
                    self.model = model if model != "<synthetic>" else self.model
                    self.effort = row.get("effort") or self.effort
        self.model = self.model or meta.get("model") or ""


class CodexSubagent:
    icon = "⬢"

    def __init__(self, path, meta):
        self.log = JsonLines(path)
        self.id = meta.get("id")
        self.root = meta.get("session_id")
        source = meta.get("source")
        spawn = (source.get("subagent") if isinstance(source, dict) else None) or {}
        spawn = (spawn.get("thread_spawn") if isinstance(spawn, dict) else None) or {}
        self.type = spawn.get("agent_role") or "default"
        self.parent = meta.get("parent_thread_id")
        self.started = created(path)
        self.model = self.effort = ""
        self.turn_open = True

    def refresh(self):
        for row in self.log.read():
            payload = row.get("payload") or {}
            if row.get("type") == "turn_context":
                self.model = payload.get("model") or self.model
                self.effort = payload.get("effort") or self.effort
            elif row.get("type") == "event_msg":
                if payload.get("type") == "task_started":
                    self.turn_open = True
                elif payload.get("type") in ("task_complete", "turn_aborted"):
                    self.turn_open = False
        self.running = self.turn_open and time.time() - self.log.path.stat().st_mtime < SILENT_SECONDS


def protobuf_field(data, number):
    """길이가 앞에 붙은 protobuf 칸에서 number 번째 칸의 마지막 값을 돌려준다."""
    def varint(index):
        value = shift = 0
        while True:
            byte = data[index]
            value |= (byte & 127) << shift
            index, shift = index + 1, shift + 7
            if byte < 128:
                return value, index

    index, found = 0, b""
    while index < len(data):
        key, index = varint(index)
        kind = key & 7
        if kind == 0:
            _, index = varint(index)
            continue
        if kind == 2:
            size, index = varint(index)
        elif kind in (1, 5):
            size = 8 if kind == 1 else 4
        else:
            raise ValueError("알 수 없는 protobuf 형식")
        if kind == 2 and key >> 3 == number:
            found = data[index:index + size]
        index += size
    return found


def open_read_only(path):
    return closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=1))


class AntigravitySubagent:
    icon = "✦"

    def __init__(self, conversation_id):
        self.id = conversation_id
        self.path = ANTIGRAVITY / "conversations" / (conversation_id + ".db")
        self.started = created(self.path)
        self.model = self.effort = ""

    def refresh(self, row):
        self.type = row["agent_name"] or "agent"
        self.parent = row["parent_conversation_id"]
        # 시각은 UTC 이고 소수점 자릿수가 일정하지 않아 초까지만 읽는다.
        last_write = calendar.timegm(time.strptime(row["last_modified_time"][:19], "%Y-%m-%d %H:%M:%S"))
        # status 는 백그라운드 명령을 기다리는 동안에도 IDLE 이라서 not_fully_idle 로 본다.
        self.running = bool(row["not_fully_idle"]) and not row["killed"] and time.time() - last_write < SILENT_SECONDS
        if self.running and not self.model:
            with open_read_only(self.path) as database:
                generation = database.execute("SELECT data FROM gen_metadata ORDER BY idx DESC LIMIT 1").fetchone()
            if generation:
                detail = protobuf_field(generation[0], 1)
                self.model = protobuf_field(detail, 19).decode("utf-8", "replace")
                effort = re.search(r"\((\w+)\)$", protobuf_field(detail, 21).decode("utf-8", "replace"))  # 예: Gemini 4 Hydrogen (High)
                self.effort = effort[1].lower() if effort else ""


class Subagents:
    """세션 기록에서 실행 중인 서브에이전트를 찾는다. 오래 조용한 파일은 열지 않는다."""

    def __init__(self):
        self.claude = {}
        self.codex = {}
        self.antigravity = {}
        self.journals = {}

    def running(self, agent, session_id):
        find = {"claude": self.claude_agents, "codex": self.codex_agents, "agy": self.antigravity_agents}[agent]
        found = find(session_id)
        return [item for item in found if item.running]

    def claude_agents(self, session_id):
        for meta_path in CLAUDE_PROJECTS.glob(f"*/{session_id}/subagents/**/agent-*.meta.json"):
            try:
                item = self.claude.get(meta_path)
                if item is None:
                    log_path = meta_path.with_name(meta_path.name.replace(".meta.json", ".jsonl"))
                    newest = max(path.stat().st_mtime for path in (meta_path, log_path) if path.exists())
                    if time.time() - newest > SILENT_SECONDS:
                        continue
                    item = self.claude[meta_path] = ClaudeSubagent(meta_path)
                item.refresh(self.workflow_done(meta_path.parent))
            except (OSError, ValueError):
                continue  # 쓰는 중이거나 막 지워진 파일은 다음 차례에 본다
            yield item

    def workflow_done(self, folder):
        """워크플로 에이전트는 meta 에 끝 표시가 없고 journal.jsonl 에 결과가 남는다."""
        if folder.parent.name != "workflows" or not (folder / "journal.jsonl").exists():
            return ()
        journal, done = self.journals.setdefault(folder, (JsonLines(folder / "journal.jsonl"), set()))
        for row in journal.read():
            if row.get("type") == "started":
                done.discard(row.get("agentId"))
            elif row.get("agentId"):
                done.add(row["agentId"])
        return done

    def codex_agents(self, session_id):
        # 날짜 폴더는 시작한 날 기준이라 자정을 넘긴 경우까지 최근 이틀을 본다.
        for day in (0, 1):
            folder = CODEX_SESSIONS / time.strftime("%Y/%m/%d", time.localtime(time.time() - day * 86400))
            for path in folder.glob("rollout-*.jsonl"):
                try:
                    if path not in self.codex:
                        self.codex[path] = self.open_codex(path)
                    item = self.codex[path]
                    if item is None or item.root != session_id:
                        continue
                    item.refresh()
                except (OSError, ValueError, KeyError):
                    continue
                yield item

    def antigravity_rows(self, session_id):
        """최상위 대화와 그 아래 대화들. herdr 는 서브에이전트의 번호를 알려 주기도 해서 부모를 따라 올라간다."""
        try:
            with open_read_only(ANTIGRAVITY / "conversation_summaries.db") as database:
                database.row_factory = sqlite3.Row
                rows = {row["conversation_id"]: row for row in database.execute(
                    "SELECT conversation_id, title, not_fully_idle, agent_name, parent_conversation_id, killed, last_modified_time FROM conversation_summaries")}
        except sqlite3.Error:
            return None, []

        def root(conversation_id):
            seen = set()
            while conversation_id in rows and conversation_id not in seen:
                seen.add(conversation_id)
                parent = rows[conversation_id]["parent_conversation_id"]
                if not parent:
                    break
                conversation_id = parent
            return conversation_id

        top = root(session_id)
        return rows.get(top), [row for key, row in rows.items() if key != top and root(key) == top]

    def antigravity_agents(self, session_id):
        for row in self.antigravity_rows(session_id)[1]:
            conversation_id = row["conversation_id"]
            try:
                if conversation_id not in self.antigravity:
                    self.antigravity[conversation_id] = AntigravitySubagent(conversation_id)
                item = self.antigravity[conversation_id]
                item.refresh(row)
            except (OSError, ValueError, IndexError, sqlite3.Error):
                continue
            yield item

    def antigravity_label(self, session_id):
        top = self.antigravity_rows(session_id)[0]
        return "✦ " + ((top["title"] if top else "") or "antigravity")

    @staticmethod
    def open_codex(path):
        with open(path, encoding="utf-8") as stream:
            meta = json.loads(stream.readline())["payload"]
        # 자동 승인 검토(guardian_review)는 에이전트가 부른 것이 아니라서 뺀다.
        return CodexSubagent(path, meta) if meta.get("thread_source") == "subagent" else None


def tree_rows(items):
    """부모·자식 관계대로 줄을 만든다. 부모가 이미 끝났으면 맨 위에 붙인다."""
    items = sorted(items, key=lambda item: (item.started, item.id))
    ids = {item.id for item in items}
    children = {}
    for item in items:
        children.setdefault(item.parent if item.parent in ids else None, []).append(item)
    rows = []

    def visit(parent, indent):
        group = children.get(parent, [])
        for position, item in enumerate(group):
            last = position == len(group) - 1
            detail = " ".join(part for part in (item.icon, short_model(item.model), item.effort, ":", item.type) if part)
            rows.append(f"{indent}{'└' if last else '├'} {detail}")
            # herdr 가 앞쪽 공백을 잘라내므로 빈 들여쓰기는 점자 공백(U+2800)으로 채운다.
            visit(item.id, indent + ("\u2800 " if last else "│ "))

    visit(None, "")
    if len(rows) > ROW_COUNT:
        rows[ROW_COUNT - 1:] = [f"└ 외 {len(rows) - ROW_COUNT + 1}개"]
    return rows


def herdr(*arguments):
    return subprocess.run(
        [HERDR, *arguments], capture_output=True, encoding="utf-8", errors="replace",
        timeout=10, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def report(pane_id, rows):
    arguments = ["pane", "report-metadata", pane_id, "--source", "martyn:subagent-tree", "--ttl-ms", str(TTL_MS)]
    for index in range(ROW_COUNT):
        arguments += ["--token", f"sub{index + 1}={rows[index]}"] if index < len(rows) else ["--clear-token", f"sub{index + 1}"]
    return herdr(*arguments).returncode == 0


def watch():
    subagents = Subagents()
    reported = {}
    idle_polls = 0
    while idle_polls < IDLE_POLLS_BEFORE_EXIT:
        listing = herdr("agent", "list")
        if listing.returncode != 0:
            return  # herdr 서버가 꺼졌다
        busy = False
        for pane in json.loads(listing.stdout)["result"]["agents"]:
            session_id = (pane.get("agent_session") or {}).get("value")
            if pane.get("agent") not in ("claude", "codex", "agy") or not session_id:
                continue
            rows = tree_rows(subagents.running(pane["agent"], session_id))
            if pane["agent"] == "agy":  # Claude·Codex 이름표는 각자의 훅과 플러그인이 보고한다
                label = subagents.antigravity_label(session_id)
                if (pane.get("tokens") or {}).get("label") != label[:80]:
                    herdr("pane", "report-metadata", pane["pane_id"], "--source", "user:session-name", "--token", "label=" + label)
            busy = busy or bool(rows) or pane.get("agent_status") == "working"
            old_rows, old_time = reported.get(pane["pane_id"], ([], 0))
            if rows != old_rows or (rows and time.time() - old_time > REFRESH_SECONDS):
                if report(pane["pane_id"], rows):
                    reported[pane["pane_id"]] = (rows, time.time())
        idle_polls = 0 if busy else idle_polls + 1
        time.sleep(POLL_SECONDS)


def main():
    state = Path(os.environ.get("HERDR_PLUGIN_STATE_DIR") or tempfile.gettempdir())
    state.mkdir(parents=True, exist_ok=True)
    with open(state / "herdr_subagents.lock", "a+b") as lock:
        lock.seek(0)
        try:
            if os.name == "nt":
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return  # 이미 다른 감시가 돌고 있다
        watch()


if __name__ == "__main__":
    sys.exit(main())
