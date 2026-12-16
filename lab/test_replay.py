import json
import tempfile
import unittest
from pathlib import Path

import foundation as f
from replay import replay


class ReplayTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.gold, self.traces, self.out = root / "g.jsonl", root / "t.jsonl", root / "report.json"
        _, db, _, cases, _ = f.build()
        self.cases = [c for c in cases if c["require_search"]][:2]
        self.runs = f.evaluate(self.cases, db, "fixed")
        f.write(root, self.gold.name, self.cases)
        f.write(root, self.traces.name, self.runs)

    def check(self):
        return replay(self.gold, self.traces, self.out)

    def test_regrade_without_copying_prompts(self):
        # 故意保留外部 success=True，但篡改第一道题的实际调用顺序。
        self.runs[0]["trace"]["calls"].reverse()
        f.write(self.traces.parent, self.traces.name, self.runs[::-1])
        summary = self.check()
        self.assertEqual(summary["exact"], 1)
        self.assertEqual(summary["success"], 0.5)
        body = self.out.read_text(encoding="utf-8")
        self.assertNotIn(self.cases[0]["input"]["question"], body)
        self.assertIn("db_must_precede_search", json.loads(body)["rows"][0]["reasons"])

    def test_empty_trace_counts_as_failure(self):
        self.runs[0]["trace"] = {}
        f.write(self.traces.parent, self.traces.name, self.runs)
        self.assertEqual(self.check()["success"], 0.5)

    def test_id_contract(self):
        for path, rows, error in (
            (self.traces, self.runs[:1], "缺题 1"),
            (self.traces, self.runs + [{"id": "extra", "trace": {}}], "多题 1"),
            (self.traces, self.runs * 2, "重复"),
            (self.gold, self.cases * 2, "重复"),
            (self.gold, [], "没有记录"),
        ):
            original = path.read_bytes()
            f.write(path.parent, path.name, rows)
            with self.assertRaisesRegex(ValueError, error):
                self.check()
            self.assertFalse(self.out.exists())
            path.write_bytes(original)

    def test_bad_input(self):
        for content, error in (('{"id":"a","id":"b"}', "重名"), ('{"id":"a"}', "trace"),
                               ('{"id":"x","trace":NaN}', "NaN"), ('not JSON', "第 1 行")):
            self.traces.write_text(content, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, error):
                self.check()
        f.write(self.traces.parent, self.traces.name, self.runs)
        self.cases[0]["require_search"] = "false"
        f.write(self.gold.parent, self.gold.name, self.cases)
        with self.assertRaisesRegex(ValueError, "require_search"):
            self.check()

    def test_inconsistent_gold(self):
        self.cases[0]["expected"] = "已取消"
        self.runs[0]["trace"]["answer"] = "已取消"
        f.write(self.gold.parent, self.gold.name, self.cases)
        f.write(self.traces.parent, self.traces.name, self.runs)
        with self.assertRaisesRegex(ValueError, "矛盾"):
            self.check()

    def test_no_clobber(self):
        self.check()
        for path in (self.gold, self.traces, self.out):
            old = path.read_bytes()
            with self.assertRaisesRegex(ValueError, "已存在"):
                replay(self.gold, self.traces, path)
            self.assertEqual(path.read_bytes(), old)


if __name__ == "__main__":
    unittest.main()
