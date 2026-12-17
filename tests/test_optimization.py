"""Synthetic, offline checks for the goal carried from step 5 to step 6."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "prism6" / "scripts"))
try:
    from optimization import check_goal, describe_goal
finally:
    sys.path.pop(0)


def example(**updates):
    return dict({
        "decision": "candidate", "status": "target", "metric": "单项用时（秒）",
        "baseline_ref": "参照流程 A", "constraints": "相同设备及误差上限",
        "rationale": "缓存重复结果", "test": "对同一批任务交叉计时",
        "evidence": "独立操作计数表", "direction": "lower", "baseline": 29, "target": 0.29,
        "alternatives": [{"name": "批处理", "path": "合并相同输入", "risk": "内存增加"}],
    }, **updates)


class GoalTests(unittest.TestCase):
    def test_exact_threshold_both_directions(self):
        for direction, base, end in (("higher", 0.29, 29), ("lower", 29, 0.29)):
            goal = example(direction=direction, baseline=base, target=end)
            self.assertEqual(check_goal(goal, 5), [])
            self.assertIn("尚未证实", describe_goal(goal))
            self.assertTrue(check_goal(dict(goal, target=base), 5))
            for status in ("estimate", "measured", "proven"):
                final = dict(goal, decision="confirm", status=status, value=end)
                final.pop("alternatives")
                self.assertEqual(check_goal(final, 6, goal), [])
                self.assertIn("100 倍", describe_goal(final))
                below = dict(final, value=base)
                self.assertTrue(check_goal(below, 6, goal))
                self.assertEqual(check_goal(dict(below, decision="reject"), 6, goal), [])

    def test_display_cannot_round_a_miss_up_to_100(self):
        goal = example(direction="higher", baseline=1, target=200, status="measured",
                       value=99.999999, decision="reject")
        self.assertEqual(check_goal(goal, 5), [])
        self.assertNotIn("100 倍", describe_goal(goal))
        self.assertIn("实测", describe_goal(goal))

    def test_target_only_and_consistent_comparison(self):
        goal = example()
        final = dict(goal, decision="confirm")
        self.assertEqual(check_goal(final, 6, goal), [])
        self.assertTrue(check_goal(final, 6))
        self.assertTrue(check_goal(final, 6, dict(goal, decision="reject")))
        self.assertTrue(check_goal(dict(final, value=1), 6, goal))
        for field, change in (("baseline", 58), ("target", 0.01), ("direction", "higher"),
                              ("constraints", "放宽精度"), ("metric", "内存"), ("baseline_ref", "流程 B")):
            with self.subTest(field=field):
                self.assertTrue(check_goal(dict(final, **{field: change}), 6, goal))

    def test_unquantifiable_is_rejection_only(self):
        goal = example(decision="reject", status="unquantifiable")
        self.assertTrue(check_goal(goal, 5))
        for field in ("baseline", "direction", "target"):
            goal.pop(field)
        self.assertEqual(check_goal(goal, 5), [])
        self.assertEqual(check_goal(goal, 6, goal), [])
        self.assertTrue(check_goal(dict(goal, decision="candidate"), 5))
        self.assertNotIn("倍", describe_goal(goal))

    def test_invalid_fields(self):
        for field in ("baseline", "target", "value"):
            for bad in (True, 0, -1, "1", None, float("nan"), float("inf")):
                goal = example(status="measured", value=0.1)
                goal[field] = bad
                self.assertTrue(check_goal(goal, 5))
                self.assertIsInstance(describe_goal(goal), str)
        for field in ("metric", "baseline_ref", "constraints", "test", "evidence",
                      "rationale", "status", "decision", "direction"):
            for bad in ("", "TODO", "待填写", [], None):
                self.assertTrue(check_goal(example(**{field: bad}), 5))
        for bad in (None, True, "?", [], {}, {"decision": {}, "status": []}):
            self.assertTrue(check_goal(bad, 5))
            self.assertIsInstance(describe_goal(bad), str)

    def test_alternatives_and_decisions(self):
        option = example()["alternatives"][0]
        for bad in (None, [], [option] * 3, [None], [dict(option, risk="...")]):
            self.assertTrue(check_goal(example(alternatives=bad), 5))
        self.assertTrue(check_goal(example(decision="confirm"), 5))
        self.assertTrue(check_goal(example(), 6, example()))
        self.assertTrue(check_goal(example(), 3))


if __name__ == "__main__":
    unittest.main()
