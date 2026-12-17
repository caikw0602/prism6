"""Offline regression tests for PRISM6. All artifacts are synthetic fixtures."""

import io
import json
import subprocess
import sys
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "prism6" / "scripts"
sys.path.insert(0, str(SCRIPTS))
try:
    import fetch_fulltext as fetch
    import search_and_verify as search
    import step_evidence_auditor as auditor
finally:
    sys.path.pop(0)


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    text = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)
    path.write_text(text, encoding="utf-8")


def record(key, year):
    return dict(cite_key=key, canonical_year=year, canonical_title=f"Sample {key}",
                verification_status="VERIFIED", verification_method="manual_official",
                verified_url=f"https://example.invalid/{key}",
                verification_evidence="Synthetic catalog record " + key)


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.reports = {step: self.root / spec[0] for step, spec in auditor.REPORTS.items()}
        self.pool = self.reports[1].parent / "landscape_pool_verified.json"
        self.manifest = self.reports[2].parent / "fulltexts" / "fulltext_manifest.json"
        self.cards = self.reports[2].parent / "cards"
        self.review = self.reports[6].parent / "06a_anti_stitch_audit.md"
        self.bib = self.reports[6].parent / "references.bib"
        self.year = datetime.now(timezone.utc).year
        self.rows = [record("Sample1880", 1880), record("RefND", None)]
        write(self.pool, self.rows)

    def report(self, step):
        # Padding tests the mechanical length threshold only.
        _, _, minimum, headings = auditor.REPORTS[step]
        body = "".join(f"## {h}\n合成材料用于核验。 [Sample1880, RefND]\n" for h in headings)
        if step >= 5:
            body += "合成案例的 100 倍优化目标尚未实测。\n"
        write(self.reports[step], body + "\n" + "测" * minimum)

    def literature(self):
        used = set()
        keys = [search.make_cite_key({"year": self.year}, used) for _ in range(100)]
        self.rows.extend(record(key, self.year) for key in keys)
        write(self.pool, self.rows)
        manifest = []
        for i, key in enumerate(keys[:18], 1):
            path = self.manifest.parent / f"{key}.md"
            write(path, f"合成全文编号 {i}\n")
            manifest.append(dict(key=key, file_path=path.name, bytes=path.stat().st_size,
                                 status="FULLTEXT_LOCAL_PDF"))
            write(self.cards / f"P{i:02}_{key}.md", f"[{key}]\n" + "测" * 1200)
        write(self.manifest, manifest)
        return manifest

    def cli(self, step, *, success=True, legacy=False):
        cmd = [sys.executable, "-B", str(SCRIPTS / "step_evidence_auditor.py"),
               "--work-dir", str(self.root), "--step", str(step)]
        if legacy:
            cmd.append("--legacy")
        run = subprocess.run(cmd, cwd=self.root, capture_output=True, encoding="utf-8", timeout=20)
        self.assertEqual(run.returncode, 0 if success else 1, run.stderr + run.stdout)
        suffix = "_legacy" if legacy else ""
        path = self.root / "audits" / f"step{step}_audit_receipt{suffix}.json"
        receipt = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(receipt, json.loads(run.stdout))
        self.assertEqual(receipt["passed"], success)
        self.assertEqual(bool(receipt["issues"]), not success)
        return receipt

    def test_all_six_steps_via_cli(self):
        self.literature()
        write(self.review, "反拼凑判定 PASS\n")
        write(self.bib, "@misc{Sample1880, title={Synthetic fixture}, year={1880}}")
        for step in range(1, 7):
            with self.subTest(step=step):
                self.report(step)
                result = self.cli(step)
                self.assertEqual(result["step"], step)
                self.assertEqual(set(result["method_sections"]), set(auditor.REPORTS[step][3]))
                self.assertEqual(result[auditor.REPORTS[step][1]]["valid_citations_used"], 2)
                if step == 1:
                    self.assertEqual(result["recent_3yr_verified_count"], 100)
                if step == 2:
                    self.assertEqual(result["lossless_cards_count"], 18)

    def test_unverified_missing_or_reused_text_does_not_qualify(self):
        self.report(1)
        self.report(2)
        rows = self.literature()
        rows[0]["status"] = "FULLTEXT_UNAVAILABLE_FALLBACK_NEEDED"
        rows[1]["file_path"] = "missing.md"
        rows[2]["bytes"] += 1
        rows[3]["file_path"] = rows[4]["file_path"]
        duplicate = self.manifest.parent / "copy.md"
        duplicate.write_bytes((self.manifest.parent / rows[5]["file_path"]).read_bytes())
        rows[6]["file_path"] = duplicate.name
        write(self.manifest, rows)
        for step in (1, 2):
            result = auditor.audit(self.root, step, False)
            self.assertFalse(result["passed"])
            self.assertEqual(result["fulltext_precheck_count"], 13)
        self.assertEqual(result["lossless_cards_count"], 13)

    def test_duplicate_card_cannot_cover_missing_paper(self):
        self.report(2)
        rows = self.literature()
        first = self.cards / f"P01_{rows[0]['key']}.md"
        first.rename(self.cards / f"P01_{rows[1]['key']}.md")
        result = auditor.audit(self.root, 2, False)
        self.assertFalse(result["passed"])
        self.assertEqual(result["lossless_cards_count"], 17)

    def test_bad_manifest_is_preserved_on_retry(self):
        cmd = [sys.executable, "-B", str(SCRIPTS / "fetch_fulltext.py"),
               "--out-dir", str(self.manifest.parent)]
        for item in ('[{"key":', {}, [None], [{"key": "Old"}, {"key": "Old"}]):
            with self.subTest(item=item):
                write(self.manifest, item)
                original = self.manifest.read_bytes()
                run = subprocess.run(cmd, capture_output=True, timeout=20)
                self.assertNotEqual(run.returncode, 0)
                self.assertEqual(original, self.manifest.read_bytes())
        write(self.manifest, [{"key": "Old"}])
        subprocess.run(cmd, check=True, capture_output=True, timeout=20)
        self.assertEqual(json.loads(self.manifest.read_text(encoding="utf-8")), [{"key": "Old"}])

    def test_time_window_and_explicit_scope(self):
        self.report(1)
        recent = f"Recent{self.year - 2}"
        self.rows.extend([record(recent, self.year - 2), record(f"Older{self.year - 3}", self.year - 3),
                          record(f"Future{self.year + 1}", self.year + 1)])
        write(self.pool, self.rows)
        path = self.manifest.parent / "one.md"
        write(path, "合成校验材料")
        item = dict(key=recent, status="FULLTEXT_MANUAL_VERIFIED", method="catalog",
                    source_url="https://example.invalid/one", sections_preview=["摘要", "方法"],
                    file_path=str(path), bytes=path.stat().st_size)
        write(self.manifest, [item])
        targets = {"recent_min": 1, "focus_min": 1}
        for reason, expected in [("", False), ("Requested pilot scope", True)]:
            write(self.root / "state.json", {"evidence_targets": dict(targets, reason=reason)})
            result = auditor.audit(self.root, 1, False)
            self.assertEqual(result["recent_3yr_verified_count"], 1)
            self.assertEqual(result["passed"], expected, result["issues"])
        for field in ("method", "source_url", "sections_preview"):
            self.assertFalse(fetch.verified_fulltexts([dict(item, **{field: None})], path.parent))

    def test_duplicate_identifier_and_unsubstantiated_record(self):
        self.report(3)
        a, b = self.rows
        for rows in ([dict(a, verified_doi="10.0000/ABC"), dict(b, verified_doi="10.0000/abc")],
                     [a, dict(b, verification_evidence="")],
                     [a, dict(b, verification_status="REJECTED_UNVERIFIED")]):
            write(self.pool, rows)
            self.assertFalse(auditor.audit(self.root, 3, False)["passed"])

    def test_empty_or_hidden_sections_cannot_pass_as_evidence(self):
        self.report(4)
        report = self.reports[4]
        original = report.read_text(encoding="utf-8")
        name = auditor.REPORTS[4][3][0]
        _, next_heading = original.split("\n## ", 1)
        for body in ("", "<!-- hidden -->", "~~~\nexample\n~~~", "| A | B |\n|---|---|", "待填"):
            with self.subTest(body=body):
                write(report, f"## {name}\n{body}\n## {next_heading}")
                result = auditor.audit(self.root, 4, False)
                self.assertFalse(result["passed"])
                self.assertNotIn(name, result["method_sections"])

    def test_unknown_old_key_and_placeholders_fail_independently(self):
        self.report(5)
        path = self.reports[5]
        base = path.read_text(encoding="utf-8")
        for extra in ("[Missing1877aa]", "[citation needed]", "TODO"):
            write(path, base + "\n" + extra)
            self.assertFalse(auditor.audit(self.root, 5, False)["passed"])

    def test_legacy_check_does_not_replace_current_receipt(self):
        write(self.reports[3], "[Sample1880]\n" + "测" * 2500)
        current = self.cli(3, success=False)
        legacy = self.cli(3, legacy=True)
        self.assertEqual(legacy["method_version"], "legacy")
        self.assertEqual(legacy["method_sections"], {})
        receipt = self.root / "audits" / "step3_audit_receipt.json"
        self.assertEqual(json.loads(receipt.read_text(encoding="utf-8")), current)

    def test_veto_requires_resolution_and_bibliography(self):
        self.report(6)
        write(self.review, "PASS")
        self.assertFalse(auditor.audit(self.root, 6, False)["passed"])
        write(self.bib, "@misc{Sample1880, title={Synthetic}}")
        for text, ok in [("No verdict", False), ("VETO_STITCHED\nPASS", False),
                         ("反拼凑判定 PASS\n反拼凑判定 FAIL", False),
                         ("VETO_STITCHED\nRESOLVED_SINGLE_MECHANISM", True),
                         ("RESOLVED_SINGLE_MECHANISM\nVETO_STITCHED", False)]:
            with self.subTest(verdict=text):
                write(self.review, text)
                self.assertEqual(auditor.audit(self.root, 6, False)["passed"], ok)

    def test_hidden_verdict_cannot_pass_or_resolve_veto(self):
        self.report(6)
        write(self.bib, "@misc{Sample1880, title={Synthetic}}")
        for body in ("<!--\nPASS\n-->", "~~~\n反拼凑判定 PASS\n~~~", "    PASS",
                     "VETO_STITCHED\n<!-- RESOLVED_SINGLE_MECHANISM -->\nPASS"):
            with self.subTest(body=body):
                write(self.review, body)
                self.assertFalse(auditor.audit(self.root, 6, False)["passed"])

    def test_citation_suffixes_remain_auditable_after_z(self):
        used = set()
        keys = [search.make_cite_key({"authors": ["作者"], "year": 1880}, used)
                for _ in range(29)]
        self.assertEqual(keys[-3:], ["Ref1880z", "Ref1880aa", "Ref1880ab"])
        self.assertEqual(auditor.KEY_PAT.findall(" ".join(keys)), keys)

    def test_title_only_match_requires_primary_confirmation(self):
        hit = {"title": "Example title", "doi": "10.0000/example"}
        payload = json.dumps({"result": {"hits": {"hit": [{"info": hit}]}}})
        article = {"title": [hit["title"]], "type": "journal-article",
                   "container-title": ["Sample"], "DOI": hit["doi"]}
        with patch.object(search, "http_get", side_effect=[
            (200, payload), (404, ""), (200, payload), (200, json.dumps({"message": article}))
        ]):
            candidate = {"title": hit["title"]}
            self.assertEqual(search.verify_paper(candidate)["verification_status"], "REJECTED_UNVERIFIED")
            with redirect_stdout(io.StringIO()):
                search.write_verified_bundle([candidate], self.root)
        bib = (self.root / "references.bib").read_text(encoding="utf-8")
        self.assertIn("@article{", bib)
        self.assertIn("journal = {Sample}", bib)


if __name__ == "__main__":
    unittest.main()
