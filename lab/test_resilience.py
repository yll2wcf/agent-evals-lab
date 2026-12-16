"""在 lab 目录运行 python3 -B -m unittest -v test_resilience。"""
import json
import tempfile
import unittest
from pathlib import Path

import resilience as lab


class TestResilience(unittest.TestCase):
    def setUp(self):
        self.args = {"factory": "A", "ticket": "WO-018"}

    def test_schema_subset(self):
        self.assertTrue(lab.valid_args(self.args))
        for data in (None, {}, {"ticket": "WO-018"}, {**self.args, "extra": 1},
                     {**self.args, "factory": "D"}, {**self.args, "ticket": 18},
                     {**self.args, "ticket": "WO-018\n"}):
            self.assertFalse(lab.valid_args(data))
        api = lab.MockDB([])
        self.assertEqual(lab.request(api, "demo", {}, True), ("invalid", None))
        self.assertFalse(api.calls)

    def test_timeout_reuses_snapshot(self):
        api = lab.MockDB(["500", "timeout", "200"])
        outcome, answer = lab.request(api, "demo", self.args, True)
        self.assertEqual([c["at_ms"] for c in api.calls], [0, 120, 500])
        self.assertEqual([c["id"] for c in api.calls], ["demo"] * 3)
        self.assertTrue(api.calls[-1]["snapshot_hit"])
        grade = lambda: lab.recovery_errors(self.args, api.calls, outcome, answer)
        self.assertEqual(grade(), [])
        api.calls[-1]["at_ms"] -= 1
        self.assertIn("too_early", grade())

    def test_permanent_failure_and_budget(self):
        for tape in (["400"], ["429-long"], ["500"] * 3):
            api = lab.MockDB(tape)
            result = lab.request(api, "demo", self.args, True)
            self.assertEqual(result, ("unavailable", None))
            self.assertEqual(len(api.calls), len(tape))
            self.assertEqual(lab.recovery_errors(self.args, api.calls, *result), [])
            errors = lab.recovery_errors(self.args, api.calls, "answered", {"status": "待复核"})
            self.assertIn("false_success", errors)
        api = lab.MockDB(["429", "200"])
        lab.request(api, "demo", self.args, True)
        self.assertEqual(api.calls[1]["at_ms"], 20 + 350)

    def test_dialogue_state_and_observable_actions(self):
        trace = lab.replay(True)
        self.assertEqual(len(trace), 20)
        self.assertEqual(lab.grade_dialogue(trace)["tasks_of_4"], 4)
        self.assertEqual(trace[10]["answer"], "WO-011 查不到")
        self.assertEqual(trace[17]["answer"], "WO-018 待复核")
        trace[17]["calls"][0]["factory"] = "B"
        self.assertFalse(lab.grade_dialogue(trace)["turn18_ok"])
        baseline = lab.replay(False)
        self.assertFalse(lab.grade_dialogue(baseline)["turn18_ok"])
        self.assertEqual(baseline[17]["calls"][0]["factory"], "B")

    def test_unknown_fields_are_not_forwarded(self):
        for site in "ABC":
            for name, raw, valid in lab.variants(site):
                with self.subTest(site=site, name=name):
                    result = lab.project(raw, site, "checked")
                    expected = {"factory": site, "ticket": "WO-018", "status": "待复核"}
                    self.assertEqual(result, expected if valid else None)

    def test_outputs_are_reproducible(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first = [lab.run(root, i) for i in (4, 5, 7)]
            before = {p: p.read_bytes() for p in root.iterdir()}
            self.assertEqual(len(before), 3)
            self.assertEqual(first, [lab.run(root, i) for i in (4, 5, 7)])
            for path, data in before.items():
                self.assertEqual(data, path.read_bytes())
                if path.suffix == ".jsonl":
                    for line in data.splitlines():
                        json.loads(line)
                else:
                    json.loads(data)


if __name__ == "__main__":
    unittest.main()
