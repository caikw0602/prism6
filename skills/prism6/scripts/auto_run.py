#!/usr/bin/env python3
"""Drive Prism6's agent loop. The active agent does research and review between calls."""

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile

from auto_report import CRITERIA, accepted, last_issues, render, rules
from fetch_fulltext import verified_fulltexts
from optimization import check_goal
from step_evidence_auditor import REPORTS, audit, get_targets, load_json, report_lines

FIRST = Path(REPORTS[1][0]).parent
SECOND = Path(REPORTS[2][0]).parent
LAST = Path(REPORTS[6][0]).parent
REVIEW = LAST / "06a_anti_stitch_audit.md"
MANIFEST = SECOND / "fulltexts/fulltext_manifest.json"
REQUIRED = (FIRST / "cite_whitelist.txt", FIRST / "references.bib")


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False)


def atomic(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as tmp:
        temp = Path(tmp.name)
        try:
            tmp.write(text)
            tmp.close()
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def useful(text):
    return (isinstance(text, str) and bool(re.search(r"\w", text))
            and text.strip().lower() not in ("无", "略", "合格", "通过", "待填", "待核", "同上",
                                             "不适用", "todo", "tbd", "pass", "ok", "n/a", "none"))


def explicit_confirmation(note):
    """Screen obvious non-approvals; the agent must still verify who said what."""
    if not isinstance(note, str):
        return False
    text = re.sub(r"\s+", "", note.casefold()).removeprefix("$prism6").strip("，。！,.!")
    text = re.sub(r"(?:后面|之后|后续)?(?:不用|无需|不必)再?(?:等我|等我确认|逐步确认|暂停|询问我|问我)$", "", text)
    text = re.sub(r"^第([一1])步(?:没有问题|没问题|无异议)[，,。]?(?=请?继续)", r"第\1步通过", text)
    if re.search(r"[?？]|没|否|别|不|未|待|等|停|拒|撤|取消|稍后|暂|如果|除非|再确认|先改|修改|请示|也许|吗|确认后再|之后再|请确认|若", text):
        return False
    return bool(re.fullmatch(r"ok|yes|approved|approve|好|可以", text) or re.search(
        r"批准|确认通过|同意|审核通过|^通过|^(?:我(?:已|已经)?)?确认(?:.*第?[一1]步|[，,]|$)|^第?[一1]步(?:已)?(?:通过|确认)|^继续(?:执行|第?[二2]步|自动|$)", text))


def evidence_files(wd, n):
    """Only include declared local artifacts within this project."""
    report = wd / REPORTS[n][0]
    if n < 5 or not report.is_file():
        return [], []
    paths, issues = [], []
    for line in report_lines(report.read_text(encoding="utf-8")):
        if not line.startswith("核验附件 "):
            continue
        name = line.removeprefix("核验附件 ").strip()
        path = (wd / name).resolve()
        if (Path(name).is_absolute() or not path.is_relative_to(wd)
                or path.is_relative_to(wd / "audits") or path in (report, wd / "auto_run_report.md", wd / "state.json")
                or not path.is_file() or not path.stat().st_size):
            issues.append(f"核验附件须是课题内有效的原始材料，检查 {name}")
        else:
            paths.append(path)
    return paths, issues


def fingerprint(wd, n, state):
    """Hash actual inputs, not timestamps, mutable progress notes or audit receipts."""
    files = [wd / REPORTS[n][0]]
    h = hashlib.sha256()
    if n > 1:
        previous = accepted(state, n - 1)
        h.update(dump([previous["fingerprint"], previous["review"]]).encode())
    if n == 1:
        manifest = wd / MANIFEST
        files += [wd / FIRST / "landscape_pool_verified.json", manifest, *(wd / p for p in REQUIRED)]
        rows = load_json(manifest, list, [])
        files.extend(verified_fulltexts(rows, manifest.parent).values())
        errors = []
        h.update(dump([get_targets(wd, errors), errors, datetime.now(timezone.utc).year]).encode())
    elif n == 2:
        files += sorted((wd / SECOND / "cards").glob("*.md"))
    elif n == 6:
        files += [wd / REVIEW, wd / LAST / "references.bib"]
    files += evidence_files(wd, n)[0]
    for p in files:
        h.update(str(p.relative_to(wd) if p.is_relative_to(wd) else p).encode())
        if p.is_file():
            digest = hashlib.sha256()
            with p.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(chunk)
            h.update(digest.digest())
        else:
            h.update(b"missing")
    return h.hexdigest()


def review_issues(wd, n, form, state):
    issues = []
    lines = report_lines((wd / REPORTS[n][0]).read_text(encoding="utf-8"))
    checks = form.get("checks")
    if not isinstance(checks, dict) or set(checks) != set(CRITERIA[n]):
        issues.append("须按本轮模板逐条评审全部标准")
        checks = {}
    for key, item in checks.items():
        if not isinstance(item, dict):
            issues.append(f"{key} 缺少评审")
            continue
        line = item.get("line")
        if item.get("passed") is not True:
            issues.append(f"{key} 未通过，{item.get('reason', '补查依据')}")
        if (type(line) is not int or not 1 <= line <= len(lines) or
                not useful(lines[line - 1]) or lines[line - 1].lstrip().startswith("#")):
            issues.append(f"{key} 缺少有效的报告正文行号")
        if not useful(item.get("reason")):
            issues.append(f"{key} 缺少具体判断理由")
    for key in ("summary", "counterevidence", "revision"):
        if not useful(form.get(key)):
            issues.append(f"补充 {key} 的实质内容")
    if n >= 5:
        prior = accepted(state, 5)["review"]["goal"] if n == 6 else None
        goal = form.get("goal")
        invalid = check_goal(goal, n, prior)
        issues.extend(invalid)
        if not invalid:
            label = goal_record(goal)
            if [line.strip() for line in lines if line.strip().startswith("100 倍优化目标 | ")] != [label]:
                issues.append(f"报告判定与提交内容不符，核实原始依据后对照这一行「{label}」")
            if goal["status"] in ("measured", "proven") and not any(
                    goal["evidence"] in line and line.strip() != label for line in lines):
                issues.append("实测或证明须在报告另附可定位的原始依据，与 evidence 一致")
            if goal["status"] == "measured" and not evidence_files(wd, n)[0]:
                issues.append("实测须在报告用“核验附件 相对路径”登记可复核的原始结果或脱敏摘录")
            if n == 6 and [s for s in independent_lines(wd) if s.startswith("100 倍优化目标 | ")] != [label]:
                issues.append("最终目标与独立审查的复算记录不符，须独立复核")
    if n == 6:
        name = form.get("independent")
        if (not useful(name) or re.search("self|自审|主笔|本人|未|没有|待审|暂无|缺失", name, re.I)
                or f"独立审查者 {name}" not in independent_lines(wd)):
            issues.append("须有独立审查者及其记录")
    return issues


def goal_record(goal):
    fields = ["100 倍优化目标", goal["decision"], goal["status"]]
    if goal["status"] != "unquantifiable":
        fields += [goal["direction"], str(goal["baseline"]), str(goal["target"])]
        if "value" in goal:
            fields.append(str(goal["value"]))
    return " | ".join(fields)


def independent_lines(wd):
    return [s.strip() for s in report_lines((wd / REVIEW).read_text(encoding="utf-8"))
            if not s.startswith(("    ", "\t"))]


def material_check(wd, n, state):
    receipt = audit(wd, n, False)
    errors = receipt["issues"]
    paths, missing = evidence_files(wd, n)
    receipt["evidence_files"] = [str(p.relative_to(wd)) for p in paths]
    errors.extend(missing)
    if n == 1:
        for p in REQUIRED:
            if not (wd / p).is_file() or not (wd / p).read_text(encoding="utf-8").strip():
                errors.append(f"缺少 {p.name} 或内容为空")
    if n == 6 and (wd / REVIEW).is_file():
        lines = independent_lines(wd)
        if [s for s in lines if s.startswith("审查版本 ")] != ["审查版本 " + accepted(state, 5)["fingerprint"]]:
            errors.append("独立审查未绑定当前第 5 步版本，须重新独立审查")
        if not any(useful(line) and not line.startswith(("#", "独立审查者 ", "审查版本 ", "100 倍优化目标 |")) and not re.search(
                r"\b(?:PASS|VETO_STITCHED|RESOLVED_SINGLE_MECHANISM)\b", line) for line in lines):
            errors.append("独立审查须写明具体理由")
        if state.get("veto") and not any(re.fullmatch(
                r"\s*(?:反拼凑判定[\s:：]*)?RESOLVED_SINGLE_MECHANISM\s*",
                line.replace("*", "").replace("`", "")) for line in lines):
            errors.append("上次拼凑否决须由独立审查者明确复核解除")
    receipt["passed"] = not errors
    atomic(wd / "audits" / f"step{n}_audit_receipt.json", dump(receipt))
    return receipt


def log(state, n, result, issues=(), **fields):
    event = dict(time=now(), step=n, result=result, issues=list(issues), **fields)
    state["history"].append(event)
    return event


def rollback(state, n, reason):
    for later in range(n, 7):
        state["accepted"].pop(str(later), None)
    if n == 1:
        state.pop("approval", None)
    state.pop("pending", None)
    state.pop("before_pause", None)
    state.pop("must_change", None)
    state.update(step=n, action="rollback")
    log(state, n, "退回", [reason])


def reconcile(wd, state):
    for n in range(1, 7):
        result = accepted(state, n)
        if not result:
            break
        if result["fingerprint"] != fingerprint(wd, n, state):
            rollback(state, n, f"第 {n} 步材料或口径变动，该步及后续旧结论失效")
            return True
    return False


def advance(wd, state, args):
    n, action = state["step"], state["action"]
    cmd = args.command
    if reconcile(wd, state) or cmd == "status":
        return
    if action == "complete":
        raise ValueError("本轮已完成，请查看运行报告")
    if cmd == "pause" and action != "paused" and useful(args.reason):
        state.update(before_pause=action, action="paused", reason=args.reason)
        log(state, n, "暂停", [args.reason])
        return
    if action == "paused" and cmd == "resume":
        state["action"] = state.pop("before_pause")
        log(state, n, "恢复")
        return
    if cmd == "approve" and action == "await_approval":
        fp = accepted(state, 1)["fingerprint"]
        if not explicit_confirmation(args.approval) or args.fingerprint != fp:
            raise ValueError("须提供针对当前版本的人工确认原话及匹配的 fingerprint")
        state["approval"] = log(state, 1, "人工确认", note=args.approval, fingerprint=fp)
        state.update(step=2, action="execute")
        return
    allowed = {"prepare": ("execute", "retry", "rollback", "review"), "submit": ("review",)}
    if args.step != n or action not in allowed.get(cmd, ()):
        raise ValueError("操作与当前状态或步号不符，先运行 status")
    if n > 1 and (not state.get("approval") or not all(accepted(state, i) for i in range(1, n))):
        raise ValueError("前置审核不完整，不能越步")
    fp = fingerprint(wd, n, state)
    result = material_check(wd, n, state)
    errors = list(result["issues"])
    if n == 6 and result.get("unresolved_veto"):
        log(state, 6, "独立否决", errors, audit=result, fingerprint=fp)
        rejected = accepted(state, 5)["fingerprint"]
        rollback(state, 5, "独立审查否决拼凑方案。重新推导并送独立复核")
        state.update(veto=True, must_change=rejected)
        return
    if state.get("must_change") == fp:
        errors.append("上轮实质审查未通过，须先修订材料再送审")
    form = {}
    if cmd == "submit" and not errors:
        if not args.review:
            raise ValueError("submit 需要 --review 指向本轮自审文件")
        form = load_json(Path(args.review), dict, errors)
        if fp != state.get("pending") or form.get("fingerprint") != fp or form.get("step") != n:
            errors.append("自审与当前材料版本不一致，请重新 prepare")
        elif not errors:
            errors += review_issues(wd, n, form, state)
            rejected = isinstance(form.get("checks"), dict) and any(
                isinstance(v, dict) and v.get("passed") is False for v in form["checks"].values())
            if rejected or any("不足 100 倍" in issue for issue in errors):
                state["must_change"] = fp
    if errors:
        log(state, n, "不合格", errors, audit=result, review=form, fingerprint=fp)
        state.pop("pending", None)
        state["action"] = "retry"
    elif cmd == "prepare":
        state.update(action="review", pending=fp)
    else:
        state.pop("pending", None)
        state.pop("must_change", None)
        state["accepted"][str(n)] = len(state["history"])
        log(state, n, "自审合格", audit=result, review=form, fingerprint=fp)
        if n == 1:
            state["action"] = "await_approval"
        elif n == 6:
            state.update(action="complete", veto=False)
        else:
            state.update(step=n + 1, action="execute")


def response(state):
    n, action = state["step"], state["action"]
    reply = dict(action=action, step=n, report="auto_run_report.md",
                 rules=rules(n, state["targets"]), criteria=CRITERIA[n])
    if n == 6:
        reply["reviewed_version"] = accepted(state, 5)["fingerprint"]
    if action == "review":
        template = dict(step=n, fingerprint=state["pending"], summary="", counterevidence="", revision="",
                        checks={k: dict(passed=None, line=None, reason="") for k in CRITERIA[n]})
        if n >= 5:
            template["goal"] = {k: "" for k in ("decision", "status", "metric", "baseline_ref",
                                                "constraints", "rationale", "test", "evidence")}
            if n == 5:
                template["goal"]["alternatives"] = []
            else:
                template["independent"] = ""
                reply["previous_goal"] = accepted(state, 5)["review"]["goal"]
        reply["review_template"] = template
    elif action == "await_approval":
        reply["fingerprint"] = accepted(state, 1)["fingerprint"]
    elif action in ("rollback", "retry"):
        reply["issues"] = last_issues(state)
    elif action == "paused":
        reply["reason"] = state["reason"]
    return reply


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work-dir", required=True, type=Path)
    parser.add_argument("command", choices=("status", "prepare", "submit", "approve", "pause", "resume"))
    parser.add_argument("--step", type=int, choices=range(1, 7))
    for key in ("review", "approval", "fingerprint", "reason"):
        parser.add_argument("--" + key)
    args = parser.parse_args()
    wd = args.work_dir.resolve()
    path = wd / "audits/auto_run.json"
    state = {"version": 1, "step": 1, "action": "execute", "started": now(), "history": [], "accepted": {}}
    try:
        if not wd.is_dir():
            raise ValueError("请指定已存在的课题目录")
        if path.exists():
            state = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(state, dict) or state.get("version") != 1:
                raise ValueError("无法识别进度，请保留并检查原文件")
        state["targets"] = get_targets(wd, [])
        advance(wd, state, args)
        state["updated"] = now()
        report = render(state)
        output = dump(response(state))
        atomic(path, dump(state))
        atomic(wd / "auto_run_report.md", report)
        print(output)
        return 0
    except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
        print(dump({"action": "error", "step": state.get("step") if isinstance(state, dict) else None,
                    "issues": [str(exc)]}))
        return 2


if __name__ == "__main__":
    sys.exit(main())
