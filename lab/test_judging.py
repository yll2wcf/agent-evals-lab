import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import judging


class TestJudging(unittest.TestCase):
    def test_kappa(self):
        self.assertIsNone(judging.kappa([], []))
        self.assertIsNone(judging.kappa(["p"], ["p"]))
        self.assertEqual(judging.kappa("pqpq", "pqpq"), 1)
        self.assertEqual(judging.kappa("pq", "qp"), -1)
        with self.assertRaises(ValueError):
            judging.kappa(["p"], [])

    def test_hidden_labels_and_disjoint_tickets(self):
        pairs, labels = judging.make_pairs()
        self.assertEqual(len(pairs), len(labels))
        self.assertEqual(len({p["evidence"]["ticket"] for p in pairs}), 40)
        for p in pairs:
            for order in judging.ORDERS:
                panel = judging.shown(p, order)
                self.assertEqual(set(panel), {"prompt", "evidence", "A", "B"})
                self.assertNotIn("gold", json.dumps(panel))

    def test_remap_ab_and_refuse_invalid_votes(self):
        pair = judging.make_pairs()[0][1]
        first_only = judging.evaluate(pair, "v1", lambda *args: ("A", ""))
        self.assertIsNone(first_only["consensus"])
        self.assertTrue(first_only["review"])
        self.assertEqual([e["choice"] for e in first_only["events"][:4]], list("ppqq"))
        with self.assertRaises(ValueError):
            judging.evaluate(pair, "v1", lambda *args: ("?", ""))

    def test_correct_text_wrong_trajectory(self):
        case = judging.make_pairs()[0][1]
        v1 = judging.evaluate(case, "v1")
        self.assertTrue(v1["review"])
        self.assertEqual(v1["consensus"], "p")
        self.assertEqual(judging.evaluate(case, "v2")["consensus"], "q")
        case["candidates"]["p"]["text"] = case["candidates"]["q"]["text"]
        self.assertTrue(all(v is None for v in judging.evaluate(case, "v1")["votes"].values()))

    def test_offline_run(self):
        with tempfile.TemporaryDirectory() as tmp, patch("urllib.request.build_opener", side_effect=AssertionError):
            out = Path(tmp)
            before = judging.run(out, 3)
            self.assertEqual((before["calls"], before["consensus"], before["correct"]), (192, 10, 5))
            self.assertEqual((before["order_flips"], before["repeat_flips"]), (35, 15))
            self.assertEqual(len((out / "03_review.jsonl").read_text(encoding="utf-8").splitlines()), 13)
            summary = judging.run(out, 8)
            self.assertEqual(summary["test_v1"]["correct"], 7)
            final = summary["test_v2"]
            self.assertEqual((final["consensus"], final["correct"]), (22, 19))
            self.assertEqual(final["accidental_unanimous_error"], 3)
            self.assertAlmostEqual(final["kappa_given_consensus"], 8 / 11)
            page = (out / "08_review.html").read_text(encoding="utf-8")
            self.assertNotIn("__PAYLOAD__", page)
            self.assertIn("08_human_reviews.jsonl", page)

    def test_example_rejects_placeholder_and_redirect(self):
        with self.assertRaises(ValueError):
            judging.load_live(Path(__file__).with_name("judges.example.json"))
        with self.assertRaises(ValueError):
            judging.NoRedirect().redirect_request()


if __name__ == "__main__":
    unittest.main()
