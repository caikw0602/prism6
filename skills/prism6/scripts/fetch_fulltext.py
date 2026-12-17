#!/usr/bin/env python3
"""
Prism6 Step 1 & Step 2 Helper: True Full-Text Section & Formula Fetcher.

Refuses to fake full-text reading from 150-word abstracts!
Fetches real full-text content with exact section structure and inline LaTeX math via:
  1. Local PDF (`--pdf`) -> `pdftotext` full extraction;
  2. arXiv Official HTML (`https://arxiv.org/html/<id>`) or ar5iv HTML (`https://ar5iv.labs.arxiv.org/html/<id>`)
     with `<annotation encoding="application/x-tex">` math formula recovery;
  3. arXiv Official PDF fallback (`https://arxiv.org/pdf/<id>.pdf`) -> `pdftotext` extraction.

Outputs:
  - `<out_dir>/<cite_key_or_id>.md` (full extracted text with section headings & formulas)
  - `<out_dir>/fulltext_manifest.json` (concrete verifiable proof: method, bytes, chars,
    equation count, and extracted section outline for human audit!)

Usage:
  python3 fetch_fulltext.py --arxiv 2610.30755 2502.14802 --out-dir ./step2_fulltext_and_review/fulltexts
  python3 fetch_fulltext.py --pdf /path/to/paper.pdf --key MyPaper2026 --out-dir ./fulltexts
"""

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from tempfile import NamedTemporaryFile

try:
    from lxml import html as lhtml
    HAS_LXML = True
except Exception:
    HAS_LXML = False

HEADERS = {"User-Agent": "Prism6-FullText/1.0 (+https://github.com/caikw0602/prism6)"}


def verified_fulltexts(items, manifest_dir: Path) -> dict[str, Path]:
    """Count a readable artifact at most once per key and per content digest."""
    accepted = ("FULLTEXT_HTML_WITH_LATEX", "FULLTEXT_PDF_EXTRACTED",
                "FULLTEXT_LOCAL_PDF", "FULLTEXT_MANUAL_VERIFIED")
    manifest_dir = manifest_dir.resolve()
    verified = {}
    hashes = set()
    for item in items:
        if not isinstance(item, dict) or item.get("status") not in accepted:
            continue
        key, filename, size = item.get("key"), item.get("file_path"), item.get("bytes")
        if not isinstance(key, str) or not key.strip() or key in verified:
            continue
        if not isinstance(filename, str) or not filename.strip() or type(size) is not int or size <= 0:
            continue
        if item["status"] == "FULLTEXT_MANUAL_VERIFIED":
            if not all(isinstance(item.get(k), str) and item[k].strip() for k in ("source_url", "method")):
                continue
            sections = item.get("sections_preview")
            if not isinstance(sections, list) or not any(isinstance(s, str) and s.strip() for s in sections):
                continue
        try:
            path = Path(filename)
            if not path.is_absolute():
                # Older manifests included the output directory relative to the run's cwd.
                candidates = [manifest_dir / path, path]
                candidates.extend(d.parent / path for d in (manifest_dir, *manifest_dir.parents)
                                  if path.parts and d.name == path.parts[0])
                path = next((p for p in candidates if p.is_file()), None)
            if not path or not path.is_file() or path.stat().st_size != size:
                continue
            path = path.resolve()
            content = path.read_bytes()
        except (OSError, ValueError, RuntimeError):
            continue
        if len(content) != size or not content.strip():
            continue
        digest = hashlib.sha256(content).digest()
        if digest not in hashes:
            verified[key] = path
            hashes.add(digest)
    return verified


def find_pdftotext() -> str | None:
    p = shutil.which("pdftotext")
    if p:
        return p
    for cand in ("/opt/homebrew/bin/pdftotext", "/usr/local/bin/pdftotext", "/usr/bin/pdftotext"):
        if Path(cand).exists():
            return cand
    return None


def http_fetch_bytes(url: str, timeout: int = 25) -> tuple[int, bytes]:
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, b""
    except Exception:
        return 0, b""


def html_to_scientific_markdown(raw_html: str) -> tuple[str, list[str], int]:
    """Extract clean full-text Markdown from arXiv/ar5iv HTML while preserving LaTeX equations."""
    if not HAS_LXML:
        # Clean regex fallback if lxml unavailable
        txt = re.sub(r"<script[^>]*>.*?</script>", " ", raw_html, flags=re.S | re.I)
        txt = re.sub(r"<style[^>]*>.*?</style>", " ", txt, flags=re.S | re.I)
        headings = [re.sub(r"<[^>]+>", "", h).strip() for h in re.findall(r"<h[1-4][^>]*>(.*?)</h[1-4]>", txt, flags=re.S | re.I)]
        plain = re.sub(r"<[^>]+>", " ", txt)
        plain = re.sub(r"[ \t]+", " ", plain)
        plain = re.sub(r"\n{3,}", "\n\n", plain)
        return plain.strip(), [h for h in headings if h][:40], 0

    doc = lhtml.fromstring(raw_html)
    for bad in doc.xpath("//script | //style | //nav | //header | //footer"):
        bad.getparent().remove(bad)

    # Replace <math> tags with their exact LaTeX annotation!
    eq_count = 0
    for math_el in doc.xpath("//math"):
        tex_nodes = math_el.xpath(".//*[local-name()='annotation' and @encoding='application/x-tex']")
        tex = tex_nodes[0].text.strip() if (tex_nodes and tex_nodes[0].text) else (math_el.get("alttext") or "").strip()
        if tex:
            eq_count += 1
            display = math_el.get("display") == "block"
            rep = f"\n$$\n{tex}\n$$\n" if display else f" ${tex}$ "
            span = lhtml.Element("span")
            span.text = rep
            parent = math_el.getparent()
            if parent is not None:
                if math_el.tail:
                    span.tail = math_el.tail
                parent.replace(math_el, span)

    root_nodes = doc.xpath("//article") or doc.xpath("//main") or [doc]
    root = root_nodes[0]

    lines = []
    sections = []
    for el in root.iter():
        tag = el.tag if isinstance(el.tag, str) else ""
        if tag in ("h1", "h2", "h3", "h4"):
            htxt = re.sub(r"\s+", " ", el.text_content()).strip()
            if htxt:
                lvl = int(tag[1])
                sections.append(htxt)
                lines.append(f"\n{'#' * lvl} {htxt}\n")
        elif tag in ("p", "li", "figcaption"):
            ptxt = re.sub(r"[ \t]+", " ", el.text_content()).strip()
            if ptxt and len(ptxt) > 2:
                prefix = "- " if tag == "li" else ""
                lines.append(f"{prefix}{ptxt}\n")
        elif tag == "tr":
            cells = [re.sub(r"\s+", " ", c.text_content()).strip() for c in el.xpath("./th | ./td")]
            if any(cells):
                lines.append("| " + " | ".join(cells) + " |")

    md = "\n".join(lines)
    md = re.sub(r"\n{3,}", "\n\n", md).strip()
    return md, sections[:60], eq_count


def extract_pdf_text(pdf_path: Path) -> tuple[str, list[str]]:
    pdftotext_bin = find_pdftotext()
    if not pdftotext_bin:
        return "", []
    proc = subprocess.run(
        [pdftotext_bin, str(pdf_path), "-"],
        capture_output=True,
        text=True,
        timeout=60,
    )
    if proc.returncode != 0:
        return "", []
    text = proc.stdout
    # Heuristic academic section header detector
    sec_pat = re.compile(
        r"^(?:(?:\d+(?:\.\d+){0,2}|[IVX]+\.)\s+[A-Z][A-Za-z0-9\s\-:,/()]{2,80}|Abstract|Introduction|Related Work|Methodology|Methods|Experiments|Evaluation|Discussion|Limitations|Conclusion|References)\s*$",
        re.M,
    )
    secs = [m.group(0).strip() for m in sec_pat.finditer(text)]
    return text, secs[:60]


def fetch_one_arxiv(arxiv_id: str, key: str, out_dir: Path) -> dict:
    out_dir = out_dir.resolve()
    aid = re.sub(r"v\d+$", "", re.sub(r"^arXiv:", "", arxiv_id.strip(), flags=re.I))
    safe_key = re.sub(r"[^A-Za-z0-9_.\-]", "_", key or aid)
    out_md = out_dir / f"{safe_key}.md"

    # 1. Try official arXiv HTML, then ar5iv HTML
    for label, url in (
        ("arxiv_html", f"https://arxiv.org/html/{aid}"),
        ("ar5iv_html", f"https://ar5iv.labs.arxiv.org/html/{aid}"),
    ):
        st, raw = http_fetch_bytes(url, timeout=25)
        if st == 200 and len(raw) > 15000:
            html_str = raw.decode("utf-8", errors="replace")
            if "<article" in html_str or "ltx_document" in html_str:
                md, secs, eqs = html_to_scientific_markdown(html_str)
                if len(md) >= 8000:
                    out_md.write_text(md, encoding="utf-8")
                    return {
                        "key": safe_key,
                        "arxiv_id": aid,
                        "status": "FULLTEXT_HTML_WITH_LATEX",
                        "source_url": url,
                        "method": label,
                        "file_path": str(out_md),
                        "bytes": out_md.stat().st_size,
                        "chars": len(md),
                        "equations_recovered": eqs,
                        "section_count": len(secs),
                        "sections_preview": secs[:25],
                    }

    # 2. Fallback: official arXiv PDF + pdftotext
    pdf_dir = out_dir / "pdfs"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = pdf_dir / f"{safe_key}.pdf"
    pdf_url = f"https://arxiv.org/pdf/{aid}.pdf"
    st_pdf, pdf_bytes = http_fetch_bytes(pdf_url, timeout=35)
    if st_pdf == 200 and pdf_bytes[:4] == b"%PDF":
        pdf_path.write_bytes(pdf_bytes)
        txt, secs = extract_pdf_text(pdf_path)
        if len(txt) >= 6000:
            out_md.write_text(txt, encoding="utf-8")
            return {
                "key": safe_key,
                "arxiv_id": aid,
                "status": "FULLTEXT_PDF_EXTRACTED",
                "source_url": pdf_url,
                "method": "arxiv_pdf_pdftotext",
                "file_path": str(out_md),
                "pdf_path": str(pdf_path),
                "bytes": out_md.stat().st_size,
                "chars": len(txt),
                "equations_recovered": 0,
                "section_count": len(secs),
                "sections_preview": secs[:25],
            }

    return {
        "key": safe_key,
        "arxiv_id": aid,
        "status": "FULLTEXT_UNAVAILABLE_FALLBACK_NEEDED",
        "note": "Use an authorized institutional copy or supply a local PDF with --pdf and --key.",
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--arxiv", nargs="*", default=[], help="arXiv IDs (e.g. 2610.30755 or Key=2610.30755)")
    ap.add_argument("--pdf", default="", help="Local PDF path")
    ap.add_argument("--key", default="", help="CiteKey label for --pdf")
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args()

    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = out_dir / "fulltext_manifest.json"
    existing = {}
    if manifest_path.exists():
        try:
            records = json.loads(manifest_path.read_text(encoding="utf-8"))
            if not isinstance(records, list):
                raise ValueError("expected a list of records")
            for item in records:
                key = item.get("key") if isinstance(item, dict) else None
                if not isinstance(key, str) or not key.strip() or key in existing:
                    raise ValueError("missing, invalid or duplicate key")
                existing[key] = item
        except (OSError, ValueError) as exc:
            ap.error(f"Cannot load {manifest_path}. Repair the existing manifest before retrying. {exc}")

    if args.pdf:
        p = Path(args.pdf).resolve()
        safe_key = re.sub(r"[^A-Za-z0-9_.\-]", "_", args.key or p.stem)
        txt, secs = extract_pdf_text(p)
        out_md = out_dir / f"{safe_key}.md"
        out_md.write_text(txt, encoding="utf-8")
        existing[safe_key] = {
            "key": safe_key,
            "status": "FULLTEXT_LOCAL_PDF" if len(txt) >= 4000 else "SHORT_OR_SCANNED_PDF",
            "source_url": str(p),
            "method": "local_pdf_pdftotext",
            "file_path": str(out_md),
            "bytes": out_md.stat().st_size,
            "chars": len(txt),
            "section_count": len(secs),
            "sections_preview": secs[:25],
        }

    tasks = []
    for spec in args.arxiv:
        if "=" in spec:
            k, aid = spec.split("=", 1)
        else:
            k, aid = spec, spec
        tasks.append((aid, k))

    if tasks:
        with ThreadPoolExecutor(max_workers=4) as ex:
            futs = [ex.submit(fetch_one_arxiv, aid, k, out_dir) for aid, k in tasks]
            for f in as_completed(futs):
                res = f.result()
                existing[res["key"]] = res

    final_list = list(existing.values())
    with NamedTemporaryFile("w", encoding="utf-8", dir=out_dir, delete=False) as tmp:
        temp_path = Path(tmp.name)
        try:
            json.dump(final_list, tmp, ensure_ascii=False, indent=2)
            tmp.close()
            temp_path.replace(manifest_path)
        finally:
            temp_path.unlink(missing_ok=True)
    ok_cnt = len(verified_fulltexts(final_list, out_dir))
    print(json.dumps({
        "total_records": len(final_list),
        "fulltext_verified_count": ok_cnt,
        "manifest": str(manifest_path),
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
