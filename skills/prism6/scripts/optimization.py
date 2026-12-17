"""Validate and summarize the step 5–6 goal recorded in a Prism6 self-review."""

from fractions import Fraction
import math
import re

_DECISIONS = {"candidate": "预选", "confirm": "定案", "reject": "否决"}
_STATES = {"target": "仅目标，尚未证实", "estimate": "估算", "measured": "实测",
           "proven": "已证明", "unquantifiable": "无法量化"}
_TEXT = ("metric", "baseline_ref", "constraints", "rationale", "test", "evidence")
_EMPTY = re.compile(r"(?:\b(?:todo|tbd|fixme|placeholder)\b|\[citation needed\]|待填|待补|待定|待核)", re.I)


def _text(value):
    if not isinstance(value, str):
        return False
    value = value.strip()
    return (bool(re.search(r"\w", value)) and not _EMPTY.search(value)
            and value.lower() not in ("na", "n/a", "none", "null", "未知", "不适用", "无", "略"))


def _positive(value):
    if type(value) is int:
        return value > 0
    return type(value) is float and math.isfinite(value) and value > 0


def _factor(goal, field):
    # Compare decimal inputs exactly, including boundaries such as 0.29 -> 29.
    base, end = goal.get("baseline"), goal.get(field)
    direction = goal.get("direction")
    if not (_positive(base) and _positive(end) and direction in ("higher", "lower")):
        return None
    base, end = (Fraction(str(n)) if type(n) is float else Fraction(n) for n in (base, end))
    return end / base if direction == "higher" else base / end


def check_goal(goal, step, previous=None) -> list[str]:
    """Return structural and numeric failures. Scientific validity still needs review."""
    if type(step) is not int or step not in (5, 6) or not isinstance(goal, dict):
        return ["第 5、6 步须提供 goal 对象"]
    issues = [f"goal.{k} 须有具体内容" for k in _TEXT if not _text(goal.get(k))]
    decision, status = goal.get("decision"), goal.get("status")
    if decision not in ("reject", "candidate" if step == 5 else "confirm"):
        issues.append(f"goal.decision 不符合第 {step} 步")
    if not isinstance(status, str) or status not in _STATES:
        issues.append("goal.status 无效")
    elif status == "unquantifiable":
        if decision != "reject" or any(k in goal for k in ("baseline", "target", "value")):
            issues.append("无法量化时只允许 reject，不能填报倍率数值")
    else:
        target = _factor(goal, "target")
        if target is None:
            issues.append("goal.direction 须为 higher 或 lower，baseline、target 须为有限正数")
        elif target < 100:
            issues.append("goal.target 相对基线不足 100 倍")
        if status == "target":
            if "value" in goal:
                issues.append("仅目标时不能填报结果 value")
        else:
            actual = _factor(goal, "value")
            if actual is None:
                issues.append("goal.value 须为有限正数，且方向与基线须有效")
            elif actual < 100 and decision != "reject":
                issues.append("相对基线不足 100 倍，须否决当前方案")

    if step == 5:
        alternatives = goal.get("alternatives")
        if not isinstance(alternatives, list) or not 1 <= len(alternatives) <= 2:
            issues.append("goal.alternatives 须列出 1–2 个备选")
        else:
            for i, item in enumerate(alternatives):
                if not isinstance(item, dict) or not all(_text(item.get(k)) for k in ("name", "path", "risk")):
                    issues.append(f"goal.alternatives[{i}] 缺少有效的 name、path 或 risk")
    elif check_goal(previous, 5):
        issues.append("须提供通过格式与数值核验的第 5 步 goal 以供复核")
    else:
        for k in ("metric", "baseline_ref", "constraints", "direction", "baseline", "target"):
            if goal.get(k) != previous.get(k):
                issues.append(f"goal.{k} 与第 5 步不一致")
        if previous["decision"] == "reject" and decision == "confirm":
            issues.append("第 5 步已否决，须先重新预选")
    return issues


def _times(factor):
    if factor is None:
        return "无效"
    if factor < Fraction(1, 1000):
        return "<0.001 倍"
    # Truncate so a below-threshold value cannot round up to 100.
    whole, part = divmod(int(factor * 1000), 1000)
    return f"{whole}.{part:03}".rstrip("0").rstrip(".") + " 倍"


def describe_goal(goal) -> str:
    """Label targets and estimates separately from measured or proved results."""
    if not isinstance(goal, dict):
        return "目标记录无效"
    decision, status = goal.get("decision"), goal.get("status")
    if not isinstance(decision, str) or not isinstance(status, str):
        return "目标记录无效"
    if decision not in _DECISIONS or status not in _STATES:
        return "目标记录无效"
    try:
        parts = [_DECISIONS[decision], str(goal.get("metric", "未知指标")),
                 f"基线依据 {goal.get('baseline_ref', '缺失')}"]
        if status == "unquantifiable":
            return "｜".join(parts + [_STATES[status]])
        parts += [f"基线 {goal.get('baseline', '缺失')}",
                  f"目标 {goal.get('target', '缺失')}（{_times(_factor(goal, 'target'))}）"]
        if status == "target":
            parts.append(_STATES[status])
        else:
            parts.append(f"{_STATES[status]} {goal.get('value', '缺失')}（{_times(_factor(goal, 'value'))}）")
        return "｜".join(parts)
    except (ValueError, TypeError, OverflowError, RecursionError):
        return "目标记录无效"
