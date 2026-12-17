"""Shared criteria for the agent's review form and the human-readable run report."""

from optimization import describe_goal
from step_evidence_auditor import REPORTS

NAMES = ("", "问题演化与对照", "全文精读与知识重建", "关键科学问题",
         "机制与竞争解释", "方案预选", "独立复核与定案")
CRITERIA = {
    1: {
        "scope": "界定对象、科学目标、条件、检索范围、版本去重与遗漏，关键历史转折有原始出处。",
        "sources": "逐篇核实身份、地位、相关性和全文位置。默认重点 18–20 篇，近期占比至少 80%，含至少 2 篇反证或公平评测。披露经同意的范围变更。",
        "baseline": "简单强对照、主流和前沿三档选择合理，比较条件一致，列明不可比项与关键缺口。",
    },
    2: {
        "coverage": "逐篇证据卡覆盖确认的重点全文，关键主张、数据和限制能追溯至原文页、节或图表。",
        "concepts": "统一定义可以还原至少两项代表工作的原义，解释同名异义、分歧和不可合并之处。",
        "synthesis": "综述区分原作、重述与假设，比较三档路线及反证、资源、适用边界，未用摘要替代全文。",
    },
    3: {
        "gap": "用证据划出已解范围，从冲突、定义、理论、非必要假设、未知边界诊断缺口，说明重要后果。",
        "endpoint": "分开真实目标与判据，给出指标达标但目标失败的反例，或证明直接等价。",
        "question": "主问题有明确条件、最强替代解释、判别证据和撤回条件。证据不足时有依据地收窄或撤回。",
    },
    4: {
        "mechanism": "按底层规律归类，在可比条件下对照效果、开销、失效和创新程度。",
        "relations": "用原始证据辨明等价、包含、条件依赖或不可比，交代关系成立方向。",
        "predictions": "至少两条路线检验解释与边界，给出新情形的区分预测或反例，明确如何修订第 3 步判断。",
    },
    5: {
        "principle": "分开科学目标、问题与工具，核心机制可推出必要环节、独有预测及失效条件。",
        "selection": "同条件比较一个主案与 1–2 个不同备选，每案给出相对最强可比基线的 100 倍优化路径、依据、代价与瓶颈。",
        "decision": "有可验证的百倍路径才预选。无可信路径须重构或有据否决。说明反例、失败后保留的知识与下一问。",
    },
    6: {
        "independent": "独立审查完成减法测试、跨术语前例核查及领域评审。未解决的拼凑否决必须退回第 5 步。",
        "verification": "逐条对应原理、实现和证据，分层检验可靠性、效率及推广。最小判别验证含公平对照、反证和预定停止条件。",
        "decision": "沿用第 5 步的口径独立复算 100 倍目标并检查代价，区分目标、估算、实测与证明，分别决定问题、机制及方法的去留。",
    },
}
ACTIONS = {"execute": "执行", "review": "待自审", "await_approval": "等待第 1 步人工确认",
           "retry": "不合格，重做本步", "rollback": "退回重做", "paused": "阻塞暂停", "complete": "已完成"}


def rules(n, targets):
    _, _, minimum, sections = REPORTS[n]
    items = ["主报告与引文通过材料核验", "有效小节含" + "、".join(sections)]
    if minimum:
        items.append(f"正文至少 {minimum} 个中文字符")
    if n == 1:
        items += [f"近三年验真 ≥ {targets['recent_min']} 篇", "白名单、书目齐备，须人工确认"]
    if n <= 2:
        items.append(f"可核实且不重复的重点全文 ≥ {targets['focus_min']} 篇")
    if n == 2:
        items.append(f"匹配提取卡 ≥ {targets['focus_min']} 张，每张至少 1200 个中文字符")
    if n >= 5:
        items.append("核验 100 倍目标、路径、比较口径和决策")
    if n == 6:
        items.append("独立审查有通过或复核解除判定，书目齐备")
    return "，".join(items) + "。"


def accepted(state, step):
    index = state["accepted"].get(str(step))
    return state["history"][index] if index is not None else None


def plain(value):
    return str(value).replace("\n", " ").replace("|", "｜")


def last_issues(state):
    return next((e["issues"] for e in reversed(state["history"])
                 if e["issues"] and e["result"] != "暂停"), [])


def render(state):
    status, step = state["action"], state["step"]
    out = ["# Prism6 自动运行报告", "",
           f"**{ACTIONS[status]}** · 第 {step} 步 · 开始 {state['started']} · 更新 {state['updated']}（UTC）", "",
           "合格表示完成了规定的核验与审查。方案可以被否决，研究效果须另有实测或证明。"]
    if state.get("approval"):
        a = state["approval"]
        out += ["", f"第 1 步人工确认于 {a['time']}，版本 `{a['fingerprint'][:12]}`，意见为“{plain(a['note']).rstrip('。')}”。"]
    if status == "paused":
        out += ["", "阻塞与恢复条件　" + plain(state["reason"])]
    if status in ("retry", "rollback"):
        out += ["", "待解决　" + plain("；".join(last_issues(state)))]
    if state["targets"].get("reason"):
        out += ["", "范围调整依据　" + plain(state["targets"]["reason"])]
    out += ["", "| 步骤 | 当前结论 | 审核轮次 | 本步发现 |", "|---|---|---:|---|"]
    for n in CRITERIA:
        result = accepted(state, n)
        attempts = [e for e in state["history"] if e["step"] == n and "audit" in e]
        label = ("待人工确认" if n == 1 and not state.get("approval") else "合格") if result else (
            ACTIONS[status] if n == step else "待重新核验" if attempts else "未执行")
        finding = plain(result["review"]["summary"]) if result else "—"
        out.append(f"| {n} {NAMES[n]} | {label} | {len(attempts)} | {finding} |")
    for n, criteria in CRITERIA.items():
        result = accepted(state, n)
        review = result["review"] if result else {}
        out += ["", f"## 第 {n} 步　{NAMES[n]}", "", rules(n, state["targets"]), ""]
        if result:
            receipt = result["audit"]
            report, label, _, _ = REPORTS[n]
            numbers = [f"报告 {receipt[label]['cjk_chars']} 个中文字符",
                       f"验真库 {receipt['verified_pool_size']} 篇"]
            for key, title in (("recent_3yr_verified_count", "近三年"), ("fulltext_precheck_count", "全文"),
                               ("lossless_cards_count", "提取卡")):
                if key in receipt:
                    numbers.append(f"{title} {receipt[key]}")
            out += [f"[主报告]({report}) · [核验回执](audits/step{n}_audit_receipt.json) · " + "，".join(numbers), ""]
        for key, rule in criteria.items():
            out.append(f"- {rule}")
            if result:
                item = review["checks"][key]
                out.append(f"  - 合格依据　[第 {item['line']} 行]({report}#L{item['line']})　{plain(item['reason'])}")
        if result:
            out += ["", "最强反证及边界　" + plain(review["counterevidence"])]
            if n == 6:
                out += ["", f"独立复核　{plain(review['independent'])} · "
                        "[审查原文](step6_top_venue_blueprint/06a_anti_stitch_audit.md)"]
            if n >= 5:
                goal = review["goal"]
                out += ["", "**100 倍优化目标**　" + plain(describe_goal(goal)), "",
                        "同等条件　" + plain(goal["constraints"]), "",
                        "路径与依据　" + plain(goal["rationale"]) + "　" + plain(goal["evidence"]), "",
                        "检验办法　" + plain(goal["test"])]
                if receipt.get("evidence_files"):
                    out += ["", "核验附件　" + "、".join(f"`{p}`" for p in receipt["evidence_files"])]
                if n == 5:
                    for alt in goal["alternatives"]:
                        out += ["", f"备选 {plain(alt['name'])}　{plain(alt['path']).rstrip('。')}，风险为{plain(alt['risk']).rstrip('。')}。"]
    out += ["", "## 逐轮记录", "", "退回后，以重新核验通过的版本为准。时间均为 UTC。", ""]
    for i, event in enumerate(state["history"], 1):
        revision = event.get("review", {}).get("revision", "")
        detail = "；".join(event["issues"]) or event.get("note", "")
        version = " · " + event["fingerprint"][:12] if event.get("fingerprint") else ""
        out.append(f"{i}. {event['time']} · 第 {event['step']} 步 · {event['result']}{version}　"
                   f"{plain(detail)} {plain(revision)}".rstrip())
    return "\n".join(out + ["", "[完整记录与历次核验数据](audits/auto_run.json)", ""])
