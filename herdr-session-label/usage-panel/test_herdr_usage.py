import unittest

import herdr_usage as usage


class UsageTest(unittest.TestCase):
    def test_claude(self):
        text = """You are currently using your subscription
Current session: 85% used · resets 3:30pm (Asia/Seoul)
Current week (all models): 3% used · day 3 of 7 · resets Dec 26, 12am (Asia/Seoul)
Current week (Fable): 0% used
  84%  Start fresh when you switch tasks"""
        buckets = usage.parse_claude(text)
        self.assertEqual(buckets, [("세션", 15, "15:30"), ("주간", 97, "12/26 00:00"), ("Fable", 100, "")])
        self.assertEqual(usage.segment("C", buckets, 12), "C ██░░░░░░░░░░ (15%)")
        self.assertEqual(usage.summary([("주간", 97, ""), ("Fable", 30, "")]), (97, ""))
        self.assertEqual(usage.segment("C", "수치 미제공", 12), "C (수치 미제공)")
        self.assertEqual(usage.claude_reset("tomorrow"), "tomorrow")

    def test_codex(self):
        result = {"rateLimits": {"primary": {"usedPercent": 40, "windowDurationMins": 300, "resetsAt": None},
                                 "secondary": {"usedPercent": 2, "windowDurationMins": 10080, "resetsAt": None}}}
        self.assertEqual(usage.parse_codex(result), [("5시간", 60, ""), ("주간", 98, "")])

    def test_antigravity(self):
        def result(*buckets):
            return {"command": {"data": {"groups": [{"name": "Gemini Models", "buckets": list(buckets)}]}}}
        self.assertEqual(usage.parse_antigravity(result({"remaining_fraction": 0.5})), [("Gemini", 50, "")])
        self.assertIn("미제공", usage.collect(lambda: usage.parse_antigravity(result())))
        self.assertEqual(usage.collect(lambda: usage.parse_antigravity(result({"other": 1}))), "모르는 수치 형식")


if __name__ == "__main__":
    unittest.main()
