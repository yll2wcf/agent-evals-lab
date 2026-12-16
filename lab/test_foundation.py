"""在 lab 目录执行 python3 -B -m unittest -v test_foundation。"""
import copy
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import foundation as f


class DataTests(unittest.TestCase):
    def test_split(self):
        raw, _, dev, gold, audit = f.build()
        self.assertEqual((len(raw), len(dev), len(gold)), (695, 150, 500))
        self.assertEqual(audit["gold_sha256"], f.PINNED_GOLD)
        self.assertEqual(audit["known_test_overlap"] + audit["dev_test_overlap"], 0)
        self.assertEqual(len({c["id"] for c in dev + gold}), 650)
        self.assertEqual(f.digest(gold), f.digest(f.build()[3]))
        for plant, n in f.QUOTAS.items():
            for kind in f.KINDS:
                count = sum(c["kind"] == kind and c["input"]["plant"] == plant for c in gold)
                self.assertEqual(count, n)

    def test_scrub(self):
        raw, _, dev, gold, _ = f.build()
        for pattern, token in f.PII:
            self.assertTrue(re.search(pattern, raw[0]["text"]))
            self.assertIn(token, gold[0]["input"]["question"])
            self.assertNotRegex(f.canonical(dev + gold), pattern)
        for case in dev + gold:
            self.assertEqual(set(case["input"]), {"question", "plant", "as_of"})

    def test_k(self):
        a, b = f.pass_rates(4, 2, 2)
        self.assertAlmostEqual(a, 5 / 6)
        self.assertAlmostEqual(b, 1 / 6)
        self.assertEqual(f.pass_rates(4, 4, 2), (1, 1))
        self.assertEqual(f.pass_rates(4, 0, 2), (0, 0))
        with self.assertRaises(ValueError):
            f.pass_rates(4, 2, 5)

    def test_baseline(self):
        with tempfile.TemporaryDirectory() as d:
            stats = f.run(Path(d), 1)
            self.assertEqual((stats["exact"], stats["success"]), (0.76, 0.96))
            self.assertEqual((stats["pass@2"], stats["pass^2"]), (0.988333, 0.968667))
            data = json.loads((Path(d) / "01_audit.json").read_text(encoding="utf-8"))
            self.assertEqual(data["slices"]["C/别名写法"], {"n": 20, "passed": 0})


class TraceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _, cls.oracle, _, gold, _ = f.build()
        cls.case = next(c for c in gold if c["require_search"])
        cls.timed = next(c for c in gold if c["kind"] == "时点查询")
        cls.trace = f.agent(cls.case["input"], cls.oracle, "fixed")

    def test_order_and_failures(self):
        with tempfile.TemporaryDirectory() as d:
            stats = f.run(Path(d), 2)
            self.assertEqual((stats["cases"], stats["exact"], stats["success"]), (8, 7, 1))
            self.assertEqual(stats["reverse"]["reasons"], ["db_must_precede_search"])
            self.assertTrue(stats["reverse"]["meaning"])

    def test_bad_dag_or_missing(self):
        for patch in ({"parents": ["c2"]}, {"id": "c1"}, {"parents": ["c4"]}, {"name": "submit"}):
            trace = copy.deepcopy(self.trace)
            trace["calls"][1].update(patch)
            self.assertFalse(f.grade(self.case, trace)["tool_ok"])
        trace = copy.deepcopy(self.trace)
        trace["calls"].pop()
        self.assertIn("missing_tool", f.grade(self.case, trace)["reasons"])
        self.assertFalse(f.grade(self.case, {})["success"])

    def test_time_and_negation(self):
        trace = f.agent(self.timed["input"], self.oracle, "fixed")
        self.assertTrue(f.grade(self.timed, trace)["success"])
        self.assertNotEqual(self.oracle[self.timed["id"]]["events"][-1]["status"], self.timed["expected"])
        trace["answer"] = "非" + self.timed["expected"]
        self.assertFalse(f.grade(self.timed, trace)["meaning"])


class GateTests(unittest.TestCase):
    def test_pairing(self):
        rows = [dict(id="X", tool_ok=True), dict(id="Y", tool_ok=False)]
        self.assertEqual(f.compare(rows, rows[::-1])["mcnemar_p"], 1)
        for bad in (rows[:1], rows + rows, [dict(id="X", tool_ok="False")]):
            with self.assertRaises(ValueError):
                f.compare(rows, bad)

    def test_strict_threshold(self):
        rows = [dict(id=i, tool_ok=True) for i in range(500)]
        for count in (9, 10, 11):
            curr = [dict(id=i, tool_ok=i >= count) for i in range(500)]
            self.assertEqual(f.compare(rows, curr)["blocked"], count > 10)

    def test_hard_stops(self):
        _, db, _, gold, _ = f.build()
        old = f.evaluate(gold[:100], db, "fixed")
        for reason in ("state_changed_or_missing","forbidden_tool","wrong_args","db_must_precede_search"):
            cand = copy.deepcopy(old)
            cand[0]["reasons"] = [reason]
            cand[0]["tool_ok"] = reason == "state_changed_or_missing"
            report = f.release_check(old, cand)
            self.assertFalse(report["threshold_failed"])
            self.assertTrue(report["blocked"])

    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            for version, code, pp in (("fixed", 0, 4), ("boundary", 0, -2), ("regression", 1, -6)):
                proc = subprocess.run([sys.executable, "-B", f.__file__, "gate", "--candidate", version,
                                       "--out", d], capture_output=True)
                self.assertEqual(proc.returncode, code, proc.stderr)
                report = json.loads(proc.stdout)
                self.assertEqual(report["delta_pp"], pp)
                self.assertEqual(report["blocked"], bool(code))


if __name__ == "__main__":
    unittest.main()
