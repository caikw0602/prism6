"""Exercise the automation CLI across process restarts using only synthetic evidence."""

import json
import subprocess
import sys
import unittest

import test_prism6 as base


class AutoRunTests(unittest.TestCase):
    def setUp(self):
        # Reuse only the fixture helpers, without inheriting the auditor test suite.
        self.data = data = base.EvidenceTests()
        self.addCleanup(data.doCleanups)
        data.setUp()
        self.root = data.root
        data.literature()
        keys = [row["cite_key"] for row in data.rows]
        self.whitelist = data.pool.parent / "cite_whitelist.txt"
        base.write(self.whitelist, "\n".join(keys) + "\n")
        bib = "".join(f"@misc{{{key}, title={{Synthetic {key}}}}}\n" for key in keys)
        base.write(data.pool.parent / "references.bib", bib)
        base.write(data.bib, bib)
        for step in range(1, 7):
            data.report(step)
            if step >= 5:
                self.append(step, "100 倍优化目标。表1在同等质量和预算下以单次耗时为准，"
                                  "对照 A 为 1000 毫秒，目标为 10 毫秒，尚未实测。")
                self.append(step, "100 倍优化目标 | " + ("candidate" if step == 5 else "confirm")
                            + " | target | lower | 1000 | 10")
        base.write(data.review, "反拼凑判定 PASS\n独立复核发现，取消重复计算消除机制后，"
                                "无法推出延迟降低的预测。对照与候选的信息权限相同。\n")

    def append(self, step, text):
        with self.data.reports[step].open("a", encoding="utf-8") as report:
            report.write(f"\n{text}\n")

    def cli(self, action, *args, expected=None):
        cmd = [sys.executable, "-B", str(base.SCRIPTS / "auto_run.py"),
               "--work-dir", str(self.root), action, *map(str, args)]
        run = subprocess.run(cmd, cwd=self.root, capture_output=True, encoding="utf-8", timeout=20)
        try:
            result = json.loads(run.stdout)
        except ValueError:
            self.fail(f"{action} did not return JSON: {run.stderr} {run.stdout}")
        actual = (result["action"], result["step"])
        if expected is not None:
            self.assertEqual(run.returncode, 0, run.stderr + run.stdout)
            self.assertEqual(actual, expected, result)
        return result

    def prepare(self, step):
        result = self.cli("prepare", "--step", step, expected=("review", step))
        review = result["review_template"]
        self.assertEqual(review["step"], step)
        self.assertTrue(review["fingerprint"])
        self.assertTrue(review["checks"])
        for name in review["checks"]:
            review["checks"][name] = dict(passed=True, line=2,
                                          reason=f"{name} 依据正文两条引文核对了对照范围。")
        review.update(summary=f"第 {step} 步核对了同一预算下的比较条件。",
                      counterevidence="取消复用时仍可能由缓存带来加速。",
                      revision="已补充关闭缓存的对照条件。")
        if step >= 5:
            review["goal"] = dict(decision="candidate" if step == 5 else "confirm",
                                  status="target", metric="单次耗时（毫秒）", baseline_ref="同预算对照 A",
                                  constraints="同等输出质量", rationale="消除重复计算",
                                  test="关闭缓存复测单次延迟", evidence="表1对照数据",
                                  direction="lower", baseline=1000, target=10)
            if step == 5:
                review["goal"]["alternatives"] = [
                    dict(name="方案 B", path="减少读写", risk="增加峰值内存")]
            else:
                review["independent"] = "critic-b"
        return review

    def submit(self, review, expected):
        path = self.root / "review.json"
        base.write(path, review)
        return self.cli("submit", "--step", review["step"], "--review", path, expected=expected)

    def through(self, stop):
        pending = self.submit(self.prepare(1), ("await_approval", 1))
        self.cli("approve", "--approval", "我已核对第 1 步，批准按此材料继续。",
                 "--fingerprint", pending["fingerprint"], expected=("execute", 2))
        for step in range(2, stop + 1):
            if step == 6:
                self.bind_review()
            expected = ("complete", 6) if step == 6 else ("execute", step + 1)
            self.submit(self.prepare(step), expected)

    def bind_review(self):
        version = self.cli("status")["reviewed_version"]
        with self.data.review.open("a", encoding="utf-8") as out:
            out.write(f"\n审查版本 {version}\n独立审查者 critic-b\n"
                      "100 倍优化目标 | confirm | target | lower | 1000 | 10\n")

    def test_requires_approval_for_the_reviewed_version(self):
        self.cli("status", expected=("execute", 1))
        pending = self.submit(self.prepare(1), ("await_approval", 1))
        skipped = self.cli("prepare", "--step", 2)
        self.assertNotEqual(skipped["action"], "review")
        self.cli("status", expected=("await_approval", 1))
        self.cli("approve", "--approval", "同意继续", "--fingerprint", "0" * 64)
        for text in ("我不同意通过，先停止，不要进入第2步", "请等我确认", "可以通过吗？", "未批准", "如果我同意就继续"):
            self.cli("approve", "--approval", text, "--fingerprint", pending["fingerprint"])
        still_pending = self.cli("status", expected=("await_approval", 1))
        self.assertEqual(still_pending["fingerprint"], pending["fingerprint"])
        self.cli("approve", "--approval", "通过", "--fingerprint", pending["fingerprint"], expected=("execute", 2))

    def test_retry_failed_audit_and_failed_review(self):
        original = self.whitelist.read_bytes()
        base.write(self.whitelist, "")
        self.cli("prepare", "--step", 1, expected=("retry", 1))
        self.whitelist.write_bytes(original)
        review = self.prepare(1)
        check = next(iter(review["checks"].values()))
        check.update(passed=False, reason="对照缺少同等预算的说明。")
        self.submit(review, ("retry", 1))
        self.append(1, "已明确对照与候选模型使用相同的计算预算。")
        self.submit(self.prepare(1), ("await_approval", 1))

    def test_heading_does_not_count_as_review_evidence(self):
        review = self.prepare(1)
        next(iter(review["checks"].values()))["line"] = 1
        self.submit(review, ("retry", 1))

    def test_editing_step_one_invalidates_approval(self):
        pending = self.submit(self.prepare(1), ("await_approval", 1))
        self.cli("approve", "--approval", "确认第 1 步，继续。",
                 "--fingerprint", pending["fingerprint"], expected=("execute", 2))
        self.append(1, "改用不同对照，重做下游分析。")
        self.cli("status", expected=("rollback", 1))
        revised = self.submit(self.prepare(1), ("await_approval", 1))
        self.assertNotEqual(revised["fingerprint"], pending["fingerprint"])
        self.cli("approve", "--approval", "确认第 1 步，继续。",
                 "--fingerprint", pending["fingerprint"])
        self.cli("status", expected=("await_approval", 1))

    def test_pause_resume_and_upstream_edit(self):
        self.through(3)
        self.cli("pause", "--reason", "需要核对对照材料", expected=("paused", 4))
        self.cli("status", expected=("paused", 4))
        self.cli("resume", expected=("execute", 4))
        self.append(2, "修改第 2 步原始结论的适用范围。")
        self.cli("status", expected=("rollback", 2))
        self.submit(self.prepare(2), ("execute", 3))

    def test_veto_rolls_back_until_revised_and_independently_resolved(self):
        self.through(5)
        veto = "VETO_STITCHED\n移除声称的核心机制后预测不变，缓存与读写改造仍各自起作用。\n"
        base.write(self.data.review, veto)
        self.cli("prepare", "--step", 6, expected=("rollback", 5))
        self.append(5, "移除缓存与读写改造，仅保留对重复计算的消除，并重新推导延迟。")
        self.submit(self.prepare(5), ("execute", 6))
        base.write(self.data.review, veto + "独立重审发现去掉复用将使预测失效，"
                   "两项无关改造均已删除。\nRESOLVED_SINGLE_MECHANISM\n")
        self.bind_review()
        self.submit(self.prepare(6), ("complete", 6))

    def test_old_independent_review_cannot_be_replayed(self):
        self.through(6)
        self.append(5, "候选方案已更换，独立审查必须重新执行。")
        self.cli("status", expected=("rollback", 5))
        self.submit(self.prepare(5), ("execute", 6))
        self.cli("prepare", "--step", 6, expected=("retry", 6))

    def test_no_silent_downgrade_or_unverified_result(self):
        self.through(5)
        self.bind_review()
        review = self.prepare(6)
        review["goal"].update(status="proven", value=0.01)
        self.submit(review, ("retry", 6))
        review = self.prepare(6)
        review["goal"].update(status="measured", value=1000)
        self.submit(review, ("retry", 6))
        self.cli("prepare", "--step", 6, expected=("retry", 6))
        self.cli("pause", "--reason", "补查测量记录", expected=("paused", 6))
        resumed = self.cli("resume", expected=("retry", 6))
        self.assertTrue(resumed["issues"])

    def test_six_steps_persist_state_and_report_an_unverified_target(self):
        self.through(6)
        self.cli("status", expected=("complete", 6))
        state_path = self.root / "audits" / "auto_run.json"
        state = json.loads(state_path.read_text(encoding="utf-8"))
        self.assertEqual(set(state["accepted"]), set("123456"))
        report = (self.root / "auto_run_report.md").read_text(encoding="utf-8")
        self.assertIn("100 倍", report)
        self.assertIn("尚未证实", report)
        self.assertIn("critic-b", report)
        self.assertIn("我已核对第 1 步，批准按此材料继续。", report)
        for step in range(1, 7):
            self.assertIn(f"第 {step} 步核对了同一预算下的比较条件。", report)
            receipt = f"audits/step{step}_audit_receipt.json"
            self.assertIn(f"]({receipt})", report)
            self.assertTrue((self.root / receipt).is_file())

    def test_retry_then_report_a_50x_result_without_claiming_success(self):
        pending = self.submit(self.prepare(1), ("await_approval", 1))
        approval = ("$prism6 我确认 prism6_projects/nav_recovery/ 当前版本的第 1 步选文、范围和对照。"
                    "请按自动化模式继续第 2–6 步。")
        self.cli("approve", "--approval", approval, "--fingerprint", pending["fingerprint"], expected=("execute", 2))
        review = self.prepare(2)
        review["checks"]["coverage"].update(passed=False, reason="关键结论缺少页码")
        self.submit(review, ("retry", 2))
        self.cli("prepare", "--step", 2, expected=("retry", 2))
        self.append(2, "已回查第 8 页表 2 的原始结果。")
        for n in range(2, 6):
            self.submit(self.prepare(n), ("execute", n + 1))
        self.bind_review()
        for path in (self.data.reports[6], self.data.review):
            text = path.read_text(encoding="utf-8")
            base.write(path, text.replace("confirm | target | lower | 1000 | 10",
                                          "reject | measured | lower | 1000 | 10 | 20")
                       .replace("尚未实测", "合成结果见表 3") + "表 3 同条件测得 20 毫秒。\n")
        base.write(self.root / "timing.csv", "baseline,candidate\n1000,20\n")
        self.append(6, "核验附件 timing.csv")
        review = self.prepare(6)
        review["goal"].update(status="measured", value=20, decision="reject", evidence="表 3 同条件测得 20 毫秒")
        review["summary"] = "目标未达，否决方案，保留问题。"
        self.submit(review, ("complete", 6))
        text = (self.root / "auto_run_report.md").read_text(encoding="utf-8")
        for required in ("关键结论缺少页码", "50 倍", "否决方案", "第 6 步", "独立审查"):
            self.assertIn(required, text)
        base.write(self.root / "timing.csv", "baseline,candidate\n1000,50\n")
        self.cli("status", expected=("rollback", 6))

    def test_confirm_and_continue_phrases(self):
        pending = self.submit(self.prepare(1), ("await_approval", 1))
        self.cli("approve", "--approval", "确认第 1 步，继续执行，后面不用等我。",
                 "--fingerprint", pending["fingerprint"], expected=("execute", 2))


if __name__ == "__main__":
    unittest.main()
