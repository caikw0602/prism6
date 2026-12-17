#!/usr/bin/env python3
"""Check per-step evidence. A receipt checks artifacts, not scientific validity.

python3 step_evidence_auditor.py --work-dir ./prism6_projects/my_topic --step 1
Use --legacy only to inspect pre-revision work without certifying new sections.
"""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
import re

from fetch_fulltext import verified_fulltexts
from search_and_verify import CITE_KEY

KEY_PAT = re.compile(r"\b" + CITE_KEY.pattern + r"\b")
PLACEHOLDER_PAT = re.compile(r"\b(?:TODO|TBD|FIXME|PLACEHOLDER)\b|\[citation needed\]", re.I)
REPORTS = {
    1: ("step1_landscape_and_baselines/01_target_papers_and_baselines.md",
        "target_and_baselines_doc", 0, ("问题演化史",)),
    2: ("step2_fulltext_and_review/02_deep_chinese_review.md",
        "deep_review_doc", 18000, ("统一概念与证据",)),
    3: ("step3_problems_and_deadlock/03_common_contributions_and_must_solve_deadlock.md",
        "step3_doc", 2500, ("科学目标与问题诊断", "指标与真实目标")),
    4: ("step4_law_taxonomy/04_underlying_law_taxonomy_and_comparison.md",
        "step4_doc", 3500, ("方法关系", "统一解释及其边界")),
    5: ("step5_dimensional_leap/05_higher_dimensional_breakthrough.md",
        "step5_doc", 3000, ("目标与核心机制", "后续研究问题")),
    6: ("step6_top_venue_blueprint/06b_top_venue_research_blueprint_and_poc.md",
        "blueprint_doc", 4000, ("分层验证", "理论到证据的对应关系", "继续与停止条件")),
}


def count_cjk(text: str) -> int:
    return len(re.findall(r"[\u4e00-\u9fff]", text))


def load_json(path, expected, issues):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, expected):
            return data
        issues.append(f"{path.name} 顶层类型应为 {expected.__name__}")
    except (OSError, ValueError) as exc:
        issues.append(f"{path.name} 读取失败 {exc}")
    return expected()


def get_targets(wd, issues):
    targets = {"recent_min": 100, "focus_min": 18}
    state = wd / "state.json"
    if not state.exists():
        return targets
    overrides = load_json(state, dict, issues).get("evidence_targets", {})
    if overrides == {}:
        return targets
    if (not isinstance(overrides, dict) or not isinstance(overrides.get("reason"), str)
            or not overrides["reason"].strip() or set(overrides) - {*targets, "reason"}
            or not set(targets).intersection(overrides)
            or any(type(overrides[k]) is not int or overrides[k] <= 0 for k in targets if k in overrides)):
        issues.append("evidence_targets 需注明用户指定范围和理由，数量须为正整数。")
        return targets
    targets.update(overrides)
    return targets


def verified_pool(path, issues):
    result = {}
    identifiers = set()
    for item in load_json(path, list, issues):
        if not isinstance(item, dict):
            issues.append("文献库含非题录数据")
            continue
        key = item.get("cite_key")
        if (not isinstance(key, str) or not CITE_KEY.fullmatch(key) or key in result
                or item.get("verification_status") != "VERIFIED"
                or not item.get("canonical_title") or not item.get("verification_method")
                or not (item.get("verified_url") or item.get("verified_doi") or item.get("verified_arxiv_id"))):
            issues.append(f"引文键重复、格式不符或验真凭据缺失 {key!r}")
            continue
        if item.get("verification_method") == "manual_official" and not (
                item.get("verified_url") and str(item.get("verification_evidence") or "").strip()):
            issues.append(f"人工核验缺少可追溯出处或凭据 {key}")
            continue
        ids = {(k, str(item[k]).strip().casefold()) for k in
               ("verified_doi", "verified_arxiv_id") if item.get(k)}
        if not ids:
            ids.add(("verified_url", str(item["verified_url"]).strip()))
        if ids & identifiers:
            issues.append(f"重复的文献标识 {key}")
            continue
        identifiers.update(ids)
        result[key] = item
    if not result:
        issues.append("验真文献库缺失或为空")
    return result


def audit_markdown(path, valid_keys, issues):
    info = {"exists": path.is_file(), "path": str(path)}
    if not info["exists"]:
        issues.append(f"缺少 {path.name}")
        return info, ""
    txt = path.read_text(encoding="utf-8")
    if not txt.strip():
        issues.append(f"{path.name} 为空")
    groups = re.findall(r"\[([^\[\]\n]+)\](?!\()", txt)
    cited = {k for group in groups for k in KEY_PAT.findall(group)}
    unknown = sorted(cited - valid_keys)
    placeholders = PLACEHOLDER_PAT.findall(txt)
    info.update(bytes=path.stat().st_size, cjk_chars=count_cjk(txt),
                heading_count=len(re.findall(r"^#{1,3}[ \t]+.+$", txt, re.M)),
                valid_citations_used=len(cited & valid_keys),
                unknown_citation_keys=unknown, placeholder_hits=placeholders[:15])
    if unknown:
        issues.append(f"{path.name} 未验真引文 {unknown}")
    if placeholders:
        issues.append(f"{path.name} 仍有占位内容 {placeholders[:5]}")
    return info, txt


def report_lines(text):
    """Keep original line positions while ignoring comments and fenced examples."""
    clean = re.sub(r"<!--.*?(?:-->|\Z)", lambda m: "\n" * m.group().count("\n"), text, flags=re.S)
    lines = clean.splitlines()
    fence = None
    for i, line in enumerate(lines):
        marker = re.match(r"^\s*(`{3,}|~{3,})", line)
        if marker:
            if not fence:
                fence = marker[1]
            elif marker[1].startswith(fence):
                fence = None
            lines[i] = ""
        elif fence:
            lines[i] = ""
    return lines


def check_sections(text, required, issues):
    # Locate the evidence for a human reviewer. Do not score research by keywords.
    lines = report_lines(text)
    headings = []
    for i, line in enumerate(lines):
        if m := re.match(r"^(#{1,6})\s+(.+)$", line):
            headings.append((i, len(m[1]), m[2].strip()))
    found = {}
    for name in required:
        for index, (start, level, title) in enumerate(headings):
            if not (2 <= level <= 4 and title == name):
                continue
            end = next((i for i, size, _ in headings[index + 1:] if size <= level), len(lines))
            body = [s for s in lines[start + 1:end] if not s.lstrip().startswith("#")]
            if any(re.fullmatch(r"\s*\|?\s*:?-{2,}:?\s*(?:\|\s*:?-{2,}:?\s*)+\|?\s*", s)
                   for s in body):
                body = [s for i, s in enumerate(body) if i + 1 == len(body)
                        or not re.match(r"^\s*\|?\s*:?-{2,}", body[i+1])]
            content = "".join(body).strip(" \t|*-。")
            if content not in ("待填", "待补", "待核", "无", "不适用", "略") and re.search(r"\w", content):
                found[name] = {"start_line": start + 1, "end_line": end}
                break
        if name not in found:
            issues.append(f"审核小节缺少正文或标题不匹配「{name}」")
    return found


def audit(wd, step, legacy):
    now = datetime.now(timezone.utc)
    issues = []
    targets = get_targets(wd, issues)
    pool = verified_pool(wd / "step1_landscape_and_baselines/landscape_pool_verified.json", issues)
    keys = set(pool)
    evidence = {
        "step": step, "timestamp_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "work_dir": str(wd), "verified_pool_size": len(keys),
        "method_version": "legacy" if legacy else "2",
        "evidence_targets": targets,
        "scope": "仅核对旧版材料，不代表已通过新增方法审核" if legacy else "材料和小节定位检查，科学判断与用户批准须另行完成",
    }
    report, label, minimum, sections = REPORTS[step]
    info, txt = audit_markdown(wd / report, keys, issues)
    evidence[label] = info
    if info.get("cjk_chars", 0) < minimum:
        issues.append(f"第 {step} 步报告少于 {minimum} 个中文字符")
    evidence["method_sections"] = {} if legacy else check_sections(txt, sections, issues)
    if step >= 5 and not legacy:
        visible = "\n".join(report_lines(txt))
        if not re.search(r"(?<![\d.])100\s*(?:倍|[xX×])", visible):
            issues.append("主报告缺少 100 倍优化目标及判断")

    if step == 1:
        cutoff = now.year - 2
        recent = sum(1 for item in pool.values()
                     if type(y := item.get("canonical_year")) is int and cutoff <= y <= now.year)
        evidence.update(recent_3yr_cutoff=cutoff, recent_3yr_verified_count=recent)
        if recent < targets["recent_min"]:
            issues.append(f"近三年验真文献 {recent} 篇，要求至少 {targets['recent_min']} 篇")
    if step in (1, 2):
        manifest = wd / "step2_fulltext_and_review/fulltexts/fulltext_manifest.json"
        rows = load_json(manifest, list, issues)
        fulltexts = verified_fulltexts(
            [row for row in rows if isinstance(row, dict) and isinstance(row.get("key"), str)
             and row["key"] in keys], manifest.parent)
        evidence["fulltext_precheck_count"] = len(fulltexts)
        evidence["fulltext_keys"] = sorted(fulltexts)
        if len(fulltexts) < targets["focus_min"]:
            issues.append(f"可查且不重复的重点全文 {len(fulltexts)} 篇，要求至少 {targets['focus_min']} 篇")
    if step == 2:
        cards = []
        covered = set()
        for card in sorted((wd / "step2_fulltext_and_review/cards").glob("*.md")):
            stat, _ = audit_markdown(card, keys, issues)
            cards.append({"file": card.name, "bytes": stat["bytes"], "cjk_chars": stat["cjk_chars"]})
            key = re.sub(r"^P\d+_", "", card.stem)
            if key not in fulltexts or key in covered:
                issues.append(f"提取卡与已核实全文不匹配或重复 {card.name}")
            elif stat["cjk_chars"] < 1200:
                issues.append(f"{card.name} 少于 1200 个中文字符")
            else:
                covered.add(key)
        evidence.update(lossless_cards_count=len(covered), lossless_cards=cards)
        if len(covered) < targets["focus_min"]:
            issues.append(f"与全文对应的提取卡仅 {len(covered)} 张，要求至少 {targets['focus_min']} 张")
    if step == 6:
        folder = wd / "step6_top_venue_blueprint"
        review, body = audit_markdown(folder / "06a_anti_stitch_audit.md", keys, issues)
        evidence["anti_stitch_audit_exists"] = review["exists"]
        evidence["anti_stitch_doc"] = review
        body = "\n".join(line for line in report_lines(body) if not line.startswith(("    ", "\t")))
        body = body.replace("*", "").replace("`", "")
        verdicts = re.findall(
            r"(?m)^[ \t]*(?:反拼凑判定[ \t:：]*)?(VETO_STITCHED|RESOLVED_SINGLE_MECHANISM|PASS|FAIL)[ \t]*$",
            body)
        evidence["anti_stitch_verdict"] = verdicts[-1] if verdicts else None
        veto = body.rfind("VETO_STITCHED")
        resolved = list(re.finditer(r"(?m)^[ \t]*(?:反拼凑判定[ \t:：]*)?RESOLVED_SINGLE_MECHANISM[ \t]*$", body))
        evidence["unresolved_veto"] = veto >= 0 and (not resolved or resolved[-1].start() < veto)
        if evidence["unresolved_veto"]:
            issues.append("独立审查存在尚未解决的拼凑否决")
        if not legacy and evidence["anti_stitch_verdict"] not in ("PASS", "RESOLVED_SINGLE_MECHANISM"):
            issues.append("独立审查缺少单独一行的反拼凑通过判定")
        bib = folder / "references.bib"
        if not legacy and (not bib.is_file() or not bib.read_text(encoding="utf-8").strip()):
            issues.append("缺少第 6 步可复核书目 references.bib")
    evidence.update(issues=issues, passed=not issues)
    return evidence


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work-dir", required=True)
    parser.add_argument("--step", type=int, choices=range(1, 7), required=True)
    parser.add_argument("--legacy", action="store_true", help="仅复核旧版材料，不核验新增小节")
    args = parser.parse_args()
    wd = Path(args.work_dir).resolve()
    evidence = audit(wd, args.step, args.legacy)
    audits_dir = wd / "audits"
    audits_dir.mkdir(parents=True, exist_ok=True)
    suffix = "_legacy" if args.legacy else ""
    output = audits_dir / f"step{args.step}_audit_receipt{suffix}.json"
    data = json.dumps(evidence, ensure_ascii=False, indent=2)
    output.write_text(data, encoding="utf-8")
    print(data)
    return 0 if evidence["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
