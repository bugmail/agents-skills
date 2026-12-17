import json
import os
from pathlib import Path
import tempfile
import time
import unittest

import herdr_subagents as tree


def write(path, *rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as stream:
        stream.writelines(json.dumps(row) + "\n" for row in rows)


class SubagentTreeTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        tree.CLAUDE_PROJECTS = Path(folder.name) / "projects"
        tree.CODEX_SESSIONS = Path(folder.name) / "sessions"
        self.claude = tree.CLAUDE_PROJECTS / "D--WORK" / "session" / "subagents"
        self.codex = tree.CODEX_SESSIONS / time.strftime("%Y/%m/%d")
        self.subagents = tree.Subagents()

    def rows(self, agent):
        return tree.tree_rows(self.subagents.running(agent, "session"))

    def meta(self, name, folder=None, **values):
        path = (folder or self.claude) / f"agent-{name}.meta.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"agentType": "Explore", "model": "claude-opus-5-5", **values}), encoding="utf-8")
        return path

    def test_claude_nested_then_finished(self):
        self.meta("a")
        time.sleep(0.02)
        self.meta("b", parentAgentId="a", agentType="web-fetch")
        self.assertEqual(self.rows("claude"), ["└ ✻ opus-5.5 : Explore", "\u2800 └ ✻ opus-5.5 : web-fetch"])
        write(self.claude / "agent-b.jsonl", {"type": "assistant", "effort": "high", "message": {"model": "claude-haiku-4-5-20251001"}})
        self.assertEqual(self.rows("claude")[1], "\u2800 └ ✻ haiku-4.5 high : web-fetch")
        self.meta("a", finished=True)
        self.assertEqual(self.rows("claude"), ["└ ✻ haiku-4.5 high : web-fetch"])
        self.meta("b", stoppedByUser=True)
        self.assertEqual(self.rows("claude"), [])

    def test_silent_agent_is_not_running(self):
        path = self.meta("a")
        os.utime(path, (time.time() - tree.SILENT_SECONDS - 5,) * 2)
        self.assertEqual(self.rows("claude"), [])

    def test_workflow_agent_ends_with_journal_result(self):
        folder = self.claude / "workflows" / "wf_1"
        self.meta("a", folder, model="opus")
        write(folder / "journal.jsonl", {"type": "started", "agentId": "a"})
        self.assertEqual(self.rows("claude"), ["└ ✻ opus : Explore"])
        write(folder / "journal.jsonl", {"type": "result", "agentId": "a"})
        self.assertEqual(self.rows("claude"), [])

    def test_codex_turns_and_guardian(self):
        def child(name, thread_source, source):
            path = self.codex / f"rollout-{name}.jsonl"
            write(path, {"type": "session_meta", "payload": {"id": name, "session_id": "session", "parent_thread_id": "session", "thread_source": thread_source, "source": source}})
            return path

        child("g", "guardian_review", {"subagent": {"other": "guardian"}})
        path = child("c", "subagent", {"subagent": {"thread_spawn": {"agent_role": "explorer"}}})
        write(path, {"type": "event_msg", "payload": {"type": "turn_aborted"}}, {"type": "event_msg", "payload": {"type": "task_started"}},
              {"type": "turn_context", "payload": {"model": "gpt-6.3-astra", "effort": "medium"}})
        self.assertEqual(self.rows("codex"), ["└ ⬢ gpt-6.3-astra medium : explorer"])
        write(path, {"type": "event_msg", "payload": {"type": "task_complete"}})
        self.assertEqual(self.rows("codex"), [])

    def test_overflow_is_counted(self):
        for index in range(11):
            self.meta(f"a{index:02}")
        rows = self.rows("claude")
        self.assertEqual((len(rows), rows[-1]), (8, "└ 외 4개"))


if __name__ == "__main__":
    unittest.main()
