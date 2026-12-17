"""Resolve Codex's actual Herdr client pane instead of the app-server's inherited pane."""
import argparse
import concurrent.futures
import contextlib
import json
import os
from pathlib import Path, PureWindowsPath
import subprocess
import sys
import time
import uuid


def normalize_id(value):
    try:
        return str(uuid.UUID(str(value)))
    except (ValueError, TypeError, AttributeError):
        return None


def thread_names(index_file):
    result = {}
    try:
        with index_file.open(encoding="utf-8-sig") as stream:
            for line in stream:
                try:
                    item = json.loads(line)
                    session_id = normalize_id(item.get("id"))
                    if session_id:
                        result[session_id] = (item.get("thread_name") or "").strip()
                except (ValueError, TypeError, AttributeError):
                    continue
    except OSError:
        pass
    return result


def codex_clients(process_info):
    result = []
    for process in process_info.get("foreground_processes", []):
        name = PureWindowsPath(process.get("name") or process.get("argv0") or "").name.lower()
        argv = process.get("argv") or []
        if name not in ("codex", "codex.exe") or "app-server" in argv:
            continue
        if not isinstance(process.get("pid"), int):
            continue
        explicit_id = None
        for position, argument in enumerate(argv[:-1]):
            if argument == "resume":
                explicit_id = normalize_id(argv[position + 1])
                break
        result.append((process["pid"], explicit_id))
    return result


def title_matches(pane, name):
    title = pane.get("terminal_title_stripped") or ""
    return bool(name) and (title == name or title.rpartition(" | ")[0] == name)


def resolve_pane(session_id, names, panes, process_infos):
    """Return only an unambiguous live client. Never use inherited HERDR_PANE_ID."""
    session_id = normalize_id(session_id)
    if session_id is None:
        return None, "invalid session ID"
    explicit = []
    by_title = []
    name = names.get(session_id, "")
    unique_name = bool(name) and sum(value == name for value in names.values()) == 1
    unknown_title_pane = False
    for pane in panes:
        pane_id = pane.get("pane_id")
        terminal_id = pane.get("terminal_id")
        if not pane_id or not terminal_id:
            continue
        info = process_infos.get(pane_id)
        if info is None:
            if unique_name and title_matches(pane, name):
                unknown_title_pane = True
            continue
        clients = codex_clients(info)
        live_title_ids = {thread_id for thread_id, thread_name in names.items() if title_matches(pane, thread_name)}
        for pid, explicit_id in clients:
            # A TUI can later switch tasks without changing its launch argv. A
            # conflicting known live title is not enough evidence to overwrite a reference.
            if explicit_id == session_id and (not live_title_ids or session_id in live_title_ids):
                explicit.append({"pane_id": pane_id, "terminal_id": terminal_id, "pid": pid, "method": "resume-id", "name": name, "title": pane.get("terminal_title_stripped")})
        if unique_name and title_matches(pane, name) and len(clients) == 1 and clients[0][1] in (None, session_id):
            by_title.append({"pane_id": pane_id, "terminal_id": terminal_id, "pid": clients[0][0], "method": "unique-title", "name": name})
    if len(explicit) == 1:
        return explicit[0], None
    if len(explicit) > 1:
        return None, "multiple clients explicitly resumed the same session"
    if unique_name and not unknown_title_pane and len(by_title) == 1:
        return by_title[0], None
    if not unique_name:
        return None, "thread title missing or shared by multiple sessions"
    return None, "no unique live Codex pane with matching title"


def resolve_all(names, panes, process_infos):
    """Map live clients without assuming the inherited pane or focused pane is the caller."""
    candidates = set()
    titles = {name for name in names.values() if name}
    for pane in panes:
        clients = codex_clients(process_infos.get(pane.get("pane_id")) or {})
        if not clients:
            continue
        candidates.update(explicit for _, explicit in clients if explicit)
        title = pane.get("terminal_title_stripped") or ""
        possible_titles = {title, title.rpartition(" | ")[0]} & titles
        candidates.update(session_id for session_id, name in names.items() if name in possible_titles)
    matches = []
    skipped = []
    for session_id in sorted(candidates):
        match, reason = resolve_pane(session_id, names, panes, process_infos)
        if match:
            matches.append({"session_id": session_id, **match})
        else:
            skipped.append({"session_id": session_id, "reason": reason})
    result = []
    for match in matches:
        same_pane = [other for other in matches if other["pane_id"] == match["pane_id"]]
        if len(same_pane) == 1 or (match["method"] == "resume-id" and sum(other["method"] == "resume-id" for other in same_pane) == 1):
            result.append(match)
        else:
            skipped.append({"session_id": match["session_id"], "reason": "pane has ambiguous thread titles"})
    return result, skipped


class Herdr:
    def __init__(self, executable):
        self.executable = executable

    def call(self, *arguments):
        result = subprocess.run([self.executable, *arguments], capture_output=True, encoding="utf-8", errors="replace", timeout=1.5, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if result.returncode:
            raise RuntimeError(result.stderr.strip()[:300] or f"herdr exit {result.returncode}")
        if not result.stdout.strip():
            if arguments[:2] in (("pane", "report-agent-session"), ("pane", "report-metadata")):
                # Herdr's successful report commands are intentionally silent.
                return {}
            raise RuntimeError("Herdr read command returned no JSON")
        data = json.loads(result.stdout)
        if data.get("error"):
            raise RuntimeError(str(data["error"])[:300])
        return data.get("result", {})

    def snapshot(self):
        panes = self.call("pane", "list").get("panes", [])
        infos = {}
        # Independent read-only queries avoid relying on a shared server's stale environment.
        def read(pane):
            try:
                return pane["pane_id"], self.call("pane", "process-info", "--pane", pane["pane_id"]).get("process_info")
            except (RuntimeError, OSError, ValueError, subprocess.TimeoutExpired):
                return pane["pane_id"], None
        # A very large workspace is queried in bounded batches. Failure is safe: retry on the next event.
        if len(panes) > 36:
            raise RuntimeError("too many panes for a bounded hook lookup")
        with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
            for pane_id, info in pool.map(read, panes):
                infos[pane_id] = info
        return panes, infos

    def confirm(self, match, session_id):
        pane = self.call("pane", "get", match["pane_id"]).get("pane", {})
        info = self.call("pane", "process-info", "--pane", match["pane_id"]).get("process_info", {})
        if pane.get("terminal_id") != match["terminal_id"]:
            return None
        clients = codex_clients(info)
        if match["method"] == "resume-id":
            return pane if (match["pid"], session_id) in clients and pane.get("terminal_title_stripped") == match.get("title") else None
        valid = title_matches(pane, match["name"]) and clients in ([(match["pid"], None)], [(match["pid"], session_id)])
        return pane if valid else None

    def report(self, match, session_id, mode, source=None):
        pane = self.confirm(match, session_id)
        if pane is None:
            raise RuntimeError("pane/process changed before report")
        pane_id = match["pane_id"]
        changed = []
        ref = pane.get("agent_session") or {}
        if mode in ("state", "both"):
            if ref.get("agent") != "codex" or normalize_id(ref.get("value")) != session_id:
                arguments = ["pane", "report-agent-session", pane_id, "--source", "herdr:codex", "--agent", "codex", "--seq", str(time.time_ns() // 100 + 621355968000000000), "--agent-session-id", session_id]
                if source in ("startup", "resume", "clear", "compact", "fork"):
                    arguments += ["--session-start-source", source]
                self.call(*arguments)
                pane = self.call("pane", "get", pane_id).get("pane", {})
                ref = pane.get("agent_session") or {}
                if ref.get("agent") != "codex" or normalize_id(ref.get("value")) != session_id:
                    raise RuntimeError("Herdr did not persist the reported session reference")
                changed.append("session")
        if mode in ("label", "both"):
            label = ("⬢ " + (match["name"] or session_id[:8]))[:80]
            if (pane.get("tokens") or {}).get("label") != label:
                self.call("pane", "report-metadata", pane_id, "--source", "user:session-name", "--token", "label=" + label)
                actual = self.call("pane", "get", pane_id).get("pane", {})
                if (actual.get("tokens") or {}).get("label") != label:
                    raise RuntimeError("Herdr did not persist the reported label")
                changed.append("label")
        return changed


def diagnose(session_id, index_file, herdr):
    names = thread_names(index_file)
    panes, infos = herdr.snapshot()
    match, reason = resolve_pane(session_id, names, panes, infos)
    return match, reason


@contextlib.contextmanager
def plugin_lock():
    """Serialize event invocations without a persistent watcher or stale lock file."""
    directory = os.environ.get("HERDR_PLUGIN_STATE_DIR")
    if not directory or os.name != "nt":
        yield True
        return
    import msvcrt
    path = Path(directory) / "sync.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as stream:
        if stream.tell() == 0:
            stream.write(b"\0")
            stream.flush()
        deadline = time.monotonic() + 3
        held = False
        while time.monotonic() < deadline:
            try:
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                held = True
                break
            except OSError:
                time.sleep(0.1)
        try:
            yield held
        finally:
            if held:
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)


def sync_live(index_file, herdr, report, mode):
    with plugin_lock() as acquired:
        if not acquired:
            return {"matches": [], "skipped": [{"reason": "another synchronization is in progress"}], "errors": [], "reported": report}
        names = thread_names(index_file)
        panes, infos = herdr.snapshot()
        matches, skipped = resolve_all(names, panes, infos)
        errors = []
        if report:
            for match in matches:
                try:
                    source = "resume" if match["method"] == "resume-id" else None
                    match["changes"] = herdr.report(match, match["session_id"], mode, source)
                except (RuntimeError, OSError, ValueError, subprocess.TimeoutExpired) as error:
                    errors.append({"pane_id": match["pane_id"], "reason": str(error)[:300]})
        return {"matches": matches, "skipped": skipped, "errors": errors, "reported": report}


def log_failure(session_id, reason):
    # Hook diagnostics must not emit an error to the Codex UI. Keep no prompt contents.
    try:
        directory = Path(__file__).resolve().parent / "hook-diagnostics"
        directory.mkdir(exist_ok=True)
        path = directory / f"{normalize_id(session_id) or 'unknown'}.json"
        temporary = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
        try:
            temporary.write_text(json.dumps({"session_id": session_id, "reason": str(reason)[:500], "time": time.time()}, ensure_ascii=False), encoding="utf-8")
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
    except OSError:
        pass


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--hook", action="store_true")
    parser.add_argument("--report", action="store_true", help="Report the resolved live pane; otherwise preview only")
    parser.add_argument("--session")
    parser.add_argument("--sync", action="store_true", help="Resolve all live Codex clients, not just the invoking thread")
    parser.add_argument("--mode", choices=("state", "label", "both"), default="both")
    args = parser.parse_args()
    session_id = args.session or os.environ.get("CODEX_THREAD_ID")
    source = None
    try:
        index_file = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "session_index.jsonl"
        herdr = Herdr(os.environ.get("HERDR_BIN_PATH") or "herdr")
        if args.sync:
            result = sync_live(index_file, herdr, args.report, args.mode)
            print(json.dumps(result, ensure_ascii=False))
            return 2 if result["errors"] else 0
        if args.hook:
            if os.environ.get("HERDR_ENV") != "1":
                return 0
            payload = json.load(sys.stdin)
            if payload.get("agent_id"):
                return 0
            session_id = payload.get("session_id")
            if not session_id or (os.environ.get("CODEX_THREAD_ID") and normalize_id(os.environ["CODEX_THREAD_ID"]) != normalize_id(session_id)):
                return 0
            if payload.get("hook_event_name") == "SessionStart":
                source = payload.get("source")
        session_id = normalize_id(session_id)
        if session_id is None:
            raise RuntimeError("missing or invalid session ID")
        match, reason = diagnose(session_id, index_file, herdr)
        if not match:
            raise RuntimeError(reason)
        if args.hook or args.report:
            herdr.report(match, session_id, args.mode, source)
        if not args.hook:
            print(json.dumps({"session_id": session_id, "match": match, "reported": args.report}, ensure_ascii=False))
        return 0
    except Exception as error:
        if args.hook:
            log_failure(session_id, error)
            return 0
        print(str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
