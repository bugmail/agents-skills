import unittest
from herdr_codex_pane import resolve_all, resolve_pane, Herdr
from disable_legacy_codex_hooks import legacy_keys, disable
import tomllib
from unittest.mock import patch
from types import SimpleNamespace

A = "01a239b9-d056-7c93-a9de-4ce64aaafa41"
B = "01a23a8a-ac81-7a51-bc91-90bfd810e7a5"


def pane(pane_id, title, session=None):
    return {"pane_id": pane_id, "terminal_id": "terminal-" + pane_id, "terminal_title_stripped": title, "agent_session": {"agent": "codex", "value": session} if session else None}


def process(pid, *argv, name="codex.exe"):
    return {"foreground_processes": [{"pid": pid, "name": name, "argv": [name, *argv]}]}


class IdentityTests(unittest.TestCase):
    def test_stale_inherited_pane_ignored(self):
        panes = [pane("p11", "PowerShell", A), pane("p13", "PC 관리 | WORK"), pane("p14", "Nair Test | WORK")]
        infos = {"p11": process(100, name="powershell.exe"), "p13": process(101), "p14": process(102)}
        matches, skipped = resolve_all({A: "PC 관리", B: "Nair Test"}, panes, infos)
        self.assertEqual({m["pane_id"]: m["session_id"] for m in matches}, {"p13": A, "p14": B})
        self.assertEqual(skipped, [])

    def test_explicit_resume_works_before_title_arrives(self):
        match, reason = resolve_pane(A, {A: "Name", B: "Other"}, [pane("p1", "PowerShell")], {"p1": process(1, "resume", A)})
        self.assertEqual(match["method"], "resume-id")
        self.assertIsNone(reason)

    def test_conflicting_live_title_and_resume_are_not_guessed(self):
        matches, skipped = resolve_all({A: "Name", B: "Other"}, [pane("p1", "Other | WORK")], {"p1": process(1, "resume", A)})
        self.assertEqual(matches, [])
        self.assertEqual(len(skipped), 2)

    def test_duplicate_thread_name_is_not_guessed(self):
        match, reason = resolve_pane(A, {A: "Same", B: "Same"}, [pane("p1", "Same | WORK")], {"p1": process(1)})
        self.assertIsNone(match)
        self.assertIn("shared", reason)

    def test_duplicate_pane_title_is_not_guessed(self):
        match, _ = resolve_pane(A, {A: "Same"}, [pane("p1", "Same | WORK"), pane("p2", "Same | WORK")], {"p1": process(1), "p2": process(2)})
        self.assertIsNone(match)

    def test_inaccessible_matching_pane_blocks_title_guess(self):
        match, _ = resolve_pane(A, {A: "Same"}, [pane("p1", "Same | WORK"), pane("p2", "Same | WORK")], {"p1": process(1), "p2": None})
        self.assertIsNone(match)

    def test_other_resume_not_overwritten(self):
        match, _ = resolve_pane(A, {A: "Name", B: "Other"}, [pane("p1", "Name | WORK")], {"p1": process(1, "resume", B)})
        self.assertIsNone(match)

    def test_app_server_is_not_client(self):
        match, _ = resolve_pane(A, {A: "Name"}, [pane("p1", "Name | WORK")], {"p1": process(1, "app-server")})
        self.assertIsNone(match)

    def test_ambiguous_suffix_is_not_guessed(self):
        matches, skipped = resolve_all({A: "Name", B: "Name | WORK"}, [pane("p1", "Name | WORK")], {"p1": process(1)})
        self.assertEqual(matches, [])
        self.assertEqual(len(skipped), 2)

    def test_idempotent_report(self):
        class FakeHerdr(Herdr):
            def __init__(self):
                self.calls = []
            def call(self, *args):
                self.calls.append(args)
                if args[:2] == ("pane", "get"):
                    state = pane("p1", "Name | WORK", A)
                    state["tokens"] = {"label": "⬢ Name"}
                    return {"pane": state}
                if args[:2] == ("pane", "process-info"):
                    return {"process_info": process(1)}
                raise AssertionError(f"Unexpected write: {args}")
        herdr = FakeHerdr()
        match = {"pane_id": "p1", "terminal_id": "terminal-p1", "pid": 1, "method": "unique-title", "name": "Name"}
        self.assertEqual(herdr.report(match, A, "both"), [])

    def test_disable_only_legacy_codex_hooks(self):
        hooks_path = r"C:\Users\test\.codex\hooks.json"
        hooks = {"hooks": {"SessionStart": [{"hooks": [{"command": r'powershell -File "C:\Users\test\.codex\herdr-agent-state.ps1" session'}]},
                                             {"hooks": [{"command": r'powershell -File "C:\Users\test\.claude\hooks\herdr-session-label.ps1" -Agent codex'}]},
                                             {"hooks": [{"command": "wiki --hook"}]}],
                           "Stop": [{"hooks": [{"command": r'powershell -File "C:\Users\test\.claude\hooks\herdr-session-label.ps1" -Agent codex'}]}]}}
        keys = legacy_keys(hooks_path, hooks)
        self.assertEqual(len(keys), 3)
        text = f"[hooks.state.'{keys[0]}']\ntrusted_hash = \"original\"\n\n[features]\nhooks = true\n"
        updated = disable(text, keys)
        state = tomllib.loads(updated)["hooks"]["state"]
        self.assertEqual(state[keys[0]]["trusted_hash"], "original")
        self.assertTrue(all(state[key]["enabled"] is False for key in keys))
        self.assertEqual(disable(updated, keys), updated)

    def test_silent_write_success_and_empty_read_rejected(self):
        herdr = Herdr("herdr.exe")
        with patch("herdr_codex_pane.subprocess.run", return_value=SimpleNamespace(returncode=0, stdout="", stderr="")):
            self.assertEqual(herdr.call("pane", "report-agent-session", "p1"), {})
            self.assertEqual(herdr.call("pane", "report-metadata", "p1"), {})
            with self.assertRaises(RuntimeError):
                herdr.call("pane", "get", "p1")


if __name__ == "__main__":
    unittest.main()
