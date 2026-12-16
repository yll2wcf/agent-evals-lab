import tempfile
import unittest
from pathlib import Path
import operations as ops
import specialists as sp


class AppliedTests(unittest.TestCase):
    def test_no_feasible(self):
        self.assertIsNone(ops.eligible([dict(n=500, success=474, micro_yuan=9)]))
        self.assertEqual(len(ops.pareto([dict(n=2, success=1, micro_yuan=10),dict(n=2, success=1, micro_yuan=8)])),1)

    def test_incompatible_cohorts(self):
        with self.assertRaises(ValueError):
            ops.pareto([dict(n=100, success=95, micro_yuan=100), dict(n=1000, success=500, micro_yuan=80)])

    def test_frontier(self):
        with tempfile.TemporaryDirectory() as temp:
            info = ops.finance(Path(temp))
            self.assertEqual(info["min_cost_at_95"], "S-guide")
            self.assertEqual(info["min_tokens_at_95"], "Router")
            self.assertEqual(info["pareto"], ["S-short","S-guide","Router"])

    def test_chart_stable_across_math_libraries(self):
        from unittest.mock import patch
        import math
        points = [dict(plan="S-guide", micro_yuan=316020, n=500, success=480)]
        reference = ops.chart(points)
        log10 = math.log10
        with patch("operations.math.log10", side_effect=lambda x: math.nextafter(log10(x), math.inf)):
            self.assertEqual(reference, ops.chart(points))

    def test_shadow(self):
        with tempfile.TemporaryDirectory() as temp:
            report = ops.shadow(Path(temp))
            self.assertTrue(report["alert"])
            self.assertEqual(report["n"],1000)
        self.assertEqual(ops.monitor([])["decision"],"insufficient")
        self.assertFalse(ops.monitor([dict(base_ok=True,shadow_ok=True)]*160)["alert"])
        self.assertTrue(ops.sampled("x",100))
        self.assertFalse(ops.sampled("x",0))

    def test_grammar(self):
        for bad in ["pass","", "assert visible(1440,10) == True","assert visible(1,1) == 1",
                    "assert visible(True,1) == True","assert visible(1,1) != False"]:
            with self.assertRaises(ValueError):
                sp.parse_tests(bad)
        self.assertTrue(sp.execute_suite("assert visible(0,0) == True")["valid"])

    def test_domain(self):
        with tempfile.TemporaryDirectory() as temp:
            info=sp.domain(Path(temp))
            self.assertEqual(info["killed"], dict(easy=1,boundary=3,bad_label=None))
            self.assertEqual(info["sql_ok"],dict(early=False,correct=True,wrong_scope=False))

    def test_framework(self):
        with tempfile.TemporaryDirectory() as temp:
            data = sp.framework(Path(temp))
            self.assertEqual(data, dict(no_exception=4,task_ok=2,n=6,missed=["node_only","typo"]))
