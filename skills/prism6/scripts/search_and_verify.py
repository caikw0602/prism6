#!/usr/bin/env python3
"""
Prism6 Step 1 Helper: Multi-Source Academic Search & Bibliographic Record Verifier.

Capabilities:
1. Batch search & lookup by titles, keywords, arXiv IDs, and DOIs across CrossRef, arXiv, and DBLP.
2. Programmatic zero-gray-zone verification of a candidate JSON paper list (`--verify-json`),
   producing:
     - landscape_pool_verified.json
     - rejected_unverified.json
     - cite_whitelist.txt
     - references.bib

Usage examples:
  python3 search_and_verify.py --queries "agentic memory LLM" "knowledge graph memory" --rows 15 --out /tmp/raw_candidates.json
  python3 search_and_verify.py --verify-json /tmp/raw_candidates.json --out-dir ./prism6_projects/agent_memory/step1_landscape_and_baselines
"""

import argparse
import difflib
import html
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

HEADERS = {"User-Agent": "Prism6-Verifier/1.0 (+https://github.com/caikw0602/prism6)"}
CITE_KEY = re.compile(r"[A-Z][A-Za-z]{1,24}(?:[0-9]{4}|ND)[a-z]*")
BIB_TYPES = {
    "journal-article": "article", "proceedings-article": "inproceedings",
    "book": "book", "monograph": "book", "edited-book": "book",
    "reference-book": "book", "book-chapter": "incollection",
    "reference-entry": "incollection", "proceedings": "proceedings",
}


def norm_title(t: str) -> str:
    t = html.unescape(t or "")
    t = re.sub(r"<[^>]+>", " ", t)
    t = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", t.lower())
    return re.sub(r"\s+", " ", t).strip()


def title_sim(a: str, b: str) -> float:
    na, nb = norm_title(a), norm_title(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    if min(len(na), len(nb)) >= 20 and (na in nb or nb in na):
        return max(0.88, difflib.SequenceMatcher(None, na, nb).ratio())
    return difflib.SequenceMatcher(None, na, nb).ratio()


def http_get(url: str, timeout: int = 15, retries: int = 2) -> tuple[int, str]:
    last_err = ""
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.status, resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as e:
            last_err = f"HTTP {e.code}"
            if e.code in (429, 500, 502, 503, 504) and attempt < retries:
                time.sleep(1.5 * (attempt + 1))
                continue
            return e.code, last_err
        except Exception as e:
            last_err = f"{type(e).__name__}: {e}"
            if attempt < retries:
                time.sleep(1.0 * (attempt + 1))
                continue
            return 0, last_err
    return 0, last_err


def clean_doi(doi: str | None) -> str:
    if not doi:
        return ""
    d = re.sub(r"^https?://(dx\.)?doi\.org/", "", doi.strip(), flags=re.I)
    d = re.sub(r"^doi:\s*", "", d, flags=re.I)
    return d.strip().rstrip(".")


def clean_arxiv(aid: str | None) -> str:
    if not aid:
        return ""
    m = re.search(r"(\d{4}\.\d{4,5}(?:v\d+)?)", aid.strip())
    if m:
        return re.sub(r"v\d+$", "", m.group(1))
    return ""


def search_query_multi(query: str, rows: int = 12) -> list[dict]:
    found = []
    # 1. CrossRef bibliographic search
    q_enc = urllib.parse.quote(query)
    st, body = http_get(f"https://api.crossref.org/works?query={q_enc}&rows={rows}", timeout=15)
    if st == 200:
        try:
            for msg in json.loads(body).get("message", {}).get("items", []):
                title = (msg.get("title") or [""])[0]
                if not title:
                    continue
                authors = [
                    f"{a.get('given', '')} {a.get('family', '')}".strip() or a.get("name", "")
                    for a in msg.get("author", [])[:12]
                ]
                year = None
                for k in ("published-print", "published-online", "issued", "created"):
                    parts = (msg.get(k) or {}).get("date-parts")
                    if parts and parts[0] and parts[0][0]:
                        year = int(parts[0][0])
                        break
                doi = msg.get("DOI", "")
                found.append({
                    "title": title,
                    "authors": [a for a in authors if a],
                    "year": year,
                    "venue": (msg.get("container-title") or [""])[0],
                    "doi": doi,
                    "arxiv_id": None,
                    "citation_count": msg.get("is-referenced-by-count"),
                    "url": f"https://doi.org/{doi}" if doi else "",
                    "query_origin": query,
                })
        except Exception:
            pass

    # 2. arXiv Atom API search
    st2, body2 = http_get(
        f"https://export.arxiv.org/api/query?search_query=all:{q_enc}&start=0&max_results={rows}",
        timeout=18,
    )
    if st2 == 200 and "<entry>" in body2:
        try:
            ns = {"a": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}
            root = ET.fromstring(body2)
            for ent in root.findall("a:entry", ns):
                id_txt = (ent.findtext("a:id", "", ns) or "").strip()
                aid = clean_arxiv(id_txt)
                title = re.sub(r"\s+", " ", (ent.findtext("a:title", "", ns) or "")).strip()
                pub = (ent.findtext("a:published", "", ns) or "")[:4]
                authors = [
                    (au.findtext("a:name", "", ns) or "").strip()
                    for au in ent.findall("a:author", ns)[:12]
                ]
                doi_el = ent.find("arxiv:doi", ns)
                doi_val = doi_el.text.strip() if doi_el is not None and doi_el.text else None
                summary = re.sub(r"\s+", " ", (ent.findtext("a:summary", "", ns) or "")).strip()
                if title and aid:
                    found.append({
                        "title": title,
                        "authors": [a for a in authors if a],
                        "year": int(pub) if pub.isdigit() else None,
                        "venue": "arXiv",
                        "doi": doi_val,
                        "arxiv_id": aid,
                        "abstract": summary[:1200],
                        "url": f"https://arxiv.org/abs/{aid}",
                        "query_origin": query,
                    })
        except Exception:
            pass

    # 3. DBLP search
    st3, body3 = http_get(
        f"https://dblp.org/search/publ/api?q={q_enc}&format=json&h={rows}", timeout=15
    )
    if st3 in (200, 202):
        try:
            for h in json.loads(body3).get("result", {}).get("hits", {}).get("hit", []):
                info = h.get("info", {})
                title = (info.get("title") or "").rstrip(".")
                if not title:
                    continue
                raw_a = (info.get("authors") or {}).get("author", [])
                if isinstance(raw_a, dict):
                    raw_a = [raw_a]
                authors = [a.get("text", "") if isinstance(a, dict) else str(a) for a in raw_a[:12]]
                ee = info.get("ee", "")
                if isinstance(ee, list):
                    ee = ee[0] if ee else ""
                yr = info.get("year", "")
                found.append({
                    "title": title,
                    "authors": authors,
                    "year": int(yr) if str(yr).isdigit() else None,
                    "venue": info.get("venue", ""),
                    "doi": clean_doi(info.get("doi")) or None,
                    "arxiv_id": clean_arxiv(str(ee) + " " + str(info.get("doi", ""))) or None,
                    "url": ee,
                    "query_origin": query,
                })
        except Exception:
            pass
    return found


def verify_crossref_doi(doi: str, claimed_title: str) -> dict | None:
    d = clean_doi(doi)
    if not d or not d.startswith("10."):
        return None
    st, body = http_get(f"https://api.crossref.org/works/{urllib.parse.quote(d, safe='')}", timeout=15)
    if st != 200:
        return None
    try:
        msg = json.loads(body).get("message", {})
        canon_title = (msg.get("title") or [""])[0]
        sim = title_sim(claimed_title or canon_title, canon_title)
        authors = [
            f"{a.get('given', '')} {a.get('family', '')}".strip() or a.get("name", "")
            for a in msg.get("author", [])[:12]
        ]
        year = None
        for k in ("published-print", "published-online", "issued", "created"):
            parts = (msg.get(k) or {}).get("date-parts")
            if parts and parts[0] and parts[0][0]:
                year = int(parts[0][0])
                break
        return {
            "method": "crossref_doi",
            "doi": msg.get("DOI", d),
            "canonical_title": canon_title,
            "canonical_authors": [a for a in authors if a],
            "canonical_year": year,
            "canonical_venue": (msg.get("container-title") or [""])[0],
            "canonical_type": msg.get("type"),
            "canonical_publisher": msg.get("publisher"),
            "citation_count": msg.get("is-referenced-by-count"),
            "title_similarity": round(sim, 3),
            "url": f"https://doi.org/{msg.get('DOI', d)}",
        }
    except Exception:
        return None


def verify_arxiv_id(arxiv_id: str, claimed_title: str) -> dict | None:
    aid = clean_arxiv(arxiv_id)
    if not aid:
        return None
    url = f"https://arxiv.org/abs/{aid}"
    st, body = http_get(url, timeout=15)
    if st != 200 or ("Article identifier" in body and "not recognized" in body):
        return None
    m_t = re.search(r'<meta\s+name="citation_title"\s+content="([^"]+)"', body, re.I)
    canon_title = html.unescape(m_t.group(1)).strip() if m_t else ""
    if not canon_title:
        return None
    authors = [
        html.unescape(a).strip()
        for a in re.findall(r'<meta\s+name="citation_author"\s+content="([^"]+)"', body, re.I)
    ][:12]
    m_d = re.search(r'<meta\s+name="citation_date"\s+content="(\d{4})', body, re.I)
    year = int(m_d.group(1)) if m_d else None
    m_doi = re.search(r'<meta\s+name="citation_doi"\s+content="([^"]+)"', body, re.I)
    doi = clean_doi(m_doi.group(1)) if m_doi else None
    sim = title_sim(claimed_title or canon_title, canon_title)
    return {
        "method": "arxiv_abs",
        "arxiv_id": aid,
        "doi": doi or None,
        "canonical_title": canon_title,
        "canonical_authors": authors,
        "canonical_year": year,
        "canonical_venue": "arXiv",
        "title_similarity": round(sim, 3),
        "url": url,
    }


def verify_paper(p: dict) -> dict:
    title = (p.get("title") or "").strip()
    doi = clean_doi(p.get("doi"))
    aid = clean_arxiv(p.get("arxiv_id") or p.get("url") or "")
    match = None

    if doi:
        cr = verify_crossref_doi(doi, title)
        if cr and cr["title_similarity"] >= 0.75:
            match = cr
    if aid:
        arx = verify_arxiv_id(aid, title)
        if arx and arx["title_similarity"] >= 0.75:
            if match:
                match["arxiv_id"] = arx["arxiv_id"]
            else:
                match = arx
                if arx.get("doi"):
                    cr2 = verify_crossref_doi(arx["doi"], arx["canonical_title"])
                    if cr2 and cr2["title_similarity"] >= 0.75:
                        cr2["arxiv_id"] = arx["arxiv_id"]
                        match = cr2

    # A DBLP title hit is only a lead. Verify the identifier with the primary source.
    if not match and title:
        q = urllib.parse.quote(title)
        st, body = http_get(f"https://dblp.org/search/publ/api?q={q}&format=json&h=3", timeout=12)
        if st in (200, 202):
            try:
                for h in json.loads(body).get("result", {}).get("hits", {}).get("hit", []):
                    info = h.get("info", {})
                    ct = (info.get("title") or "").rstrip(".")
                    sim = title_sim(title, ct)
                    if sim < 0.82:
                        continue
                    links = info.get("ee") or []
                    links = links if isinstance(links, list) else [links]
                    candidate_doi = clean_doi(info.get("doi")) or next(
                        (clean_doi(url) for url in links if clean_doi(url).startswith("10.")), "")
                    candidate_id = next((clean_arxiv(url) for url in links if "arxiv.org/" in url), "")
                    candidate = verify_crossref_doi(candidate_doi, title) if candidate_doi else None
                    if (not candidate or candidate["title_similarity"] < 0.82) and candidate_id:
                        candidate = verify_arxiv_id(candidate_id, title)
                    if candidate and candidate["title_similarity"] >= 0.82:
                        match = candidate
                        break
            except Exception:
                pass

    out = dict(p)
    if match:
        out["verification_status"] = "VERIFIED"
        out["verification_method"] = match["method"]
        out["canonical_title"] = match["canonical_title"]
        authors = match.get("canonical_authors") or p.get("authors") or []
        if isinstance(authors, str):
            authors = [authors]
        out["canonical_authors"] = [a.strip() for a in authors if isinstance(a, str) and a.strip()]
        year = str(match.get("canonical_year") or p.get("year") or "").strip()
        out["canonical_year"] = int(year) if re.fullmatch(r"[0-9]{4}", year) else None
        out["canonical_venue"] = match.get("canonical_venue") or ""
        out["canonical_type"] = match.get("canonical_type")
        out["canonical_publisher"] = match.get("canonical_publisher")
        out["verified_doi"] = match.get("doi")
        out["verified_arxiv_id"] = match.get("arxiv_id") or (aid if match["method"] == "arxiv_abs" else None)
        out["verified_url"] = match.get("url") or p.get("url", "")
        out["title_similarity"] = match["title_similarity"]
    else:
        out["verification_status"] = "REJECTED_UNVERIFIED"
    return out


def make_cite_key(p: dict, used: set[str]) -> str:
    authors = p.get("canonical_authors") or p.get("authors") or ["Ref"]
    first = str((authors[0] if isinstance(authors, list) else authors) or "").strip() or "Ref"
    surname = first.split(",")[0].strip() if "," in first else first.strip().split()[-1]
    surname = re.sub(r"[^A-Za-z]", "", surname)[:25]
    surname = surname[:1].upper() + surname[1:] if len(surname) >= 2 else "Ref"
    year = str(p.get("canonical_year") or p.get("year") or "")
    if not re.fullmatch(r"[0-9]{4}", year):
        year = "ND"
    base = f"{surname}{year}"
    key = base
    idx = 0
    while key in used:
        idx += 1
        n, suffix = idx, ""
        while n:
            n, digit = divmod(n - 1, 26)
            suffix = chr(ord("a") + digit) + suffix
        key = base + suffix
    used.add(key)
    return key


def write_verified_bundle(candidates: list[dict], out_dir: Path):
    out_dir.mkdir(parents=True, exist_ok=True)
    # Deduplicate input candidates
    dedup = {}
    for p in candidates:
        k = clean_doi(p.get("doi")) or clean_arxiv(p.get("arxiv_id") or p.get("url") or "") or norm_title(p.get("title", ""))
        if k and k not in dedup:
            dedup[k] = p

    verified, rejected = [], []
    with ThreadPoolExecutor(max_workers=5) as ex:
        futs = [ex.submit(verify_paper, p) for p in dedup.values()]
        for f in futs:
            res = f.result()
            if res["verification_status"] == "VERIFIED":
                verified.append(res)
            else:
                rejected.append(res)

    # Deduplicate post-verification canonical records
    canon_map = {}
    for p in verified:
        ck = clean_doi(p.get("verified_doi")) or clean_arxiv(p.get("verified_arxiv_id")) or norm_title(p.get("canonical_title", ""))
        if ck not in canon_map:
            canon_map[ck] = p

    final_v = sorted(canon_map.values(), key=lambda x: (
        -(x.get("canonical_year") or 0), x.get("canonical_title", ""),
        x.get("verified_doi") or x.get("verified_arxiv_id") or ""))
    used_keys = set()
    for p in final_v:
        key = p.get("cite_key")
        if isinstance(key, str) and CITE_KEY.fullmatch(key) and key not in used_keys:
            used_keys.add(key)
        else:
            p.pop("cite_key", None)
    for p in final_v:
        if "cite_key" not in p:
            p["cite_key"] = make_cite_key(p, used_keys)

    (out_dir / "landscape_pool_verified.json").write_text(json.dumps(final_v, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "rejected_unverified.json").write_text(json.dumps(rejected, ensure_ascii=False, indent=2), encoding="utf-8")

    wl = [f"# Verified Citation Whitelist ({len(final_v)} papers — metadata matched against source records)"]
    bib = []
    for p in final_v:
        ident = p.get("verified_doi") or (f"arXiv:{p['verified_arxiv_id']}" if p.get("verified_arxiv_id") else p.get("verified_url", ""))
        venue = p.get("canonical_venue") or ""
        wl.append(f"[{p['cite_key']}] | {p.get('canonical_year') or ''} | {venue} | {p.get('canonical_title') or ''} | {ident}")
        authors = " and ".join(p.get("canonical_authors") or [])
        title = (p.get("canonical_title") or "").replace("{", "").replace("}", "")
        yr = p.get("canonical_year") or ""
        etype = BIB_TYPES.get(p.get("canonical_type"), "misc")
        entry = [f"@{etype}{{{p['cite_key']},", f"  title = {{{{{title}}}}},"]
        if authors:
            entry.append(f"  author = {{{authors}}},")
        if yr:
            entry.append(f"  year = {{{yr}}},")
        if etype == "article" and venue:
            entry.append(f"  journal = {{{venue}}},")
        elif etype in ("inproceedings", "incollection") and venue:
            entry.append(f"  booktitle = {{{venue}}},")
        elif etype == "misc" and p.get("verification_method") == "arxiv_abs":
            entry.append(f"  howpublished = {{arXiv preprint arXiv:{p['verified_arxiv_id']}}},")
        elif etype == "misc" and venue:
            entry.append(f"  howpublished = {{{venue}}},")
        if p.get("canonical_publisher") and etype in ("book", "incollection", "inproceedings", "proceedings"):
            entry.append(f"  publisher = {{{p['canonical_publisher']}}},")
        if p.get("verified_doi"):
            entry.append(f"  doi = {{{p['verified_doi']}}},")
        if p.get("verified_arxiv_id"):
            entry.append(f"  eprint = {{{p['verified_arxiv_id']}}},")
            entry.append("  archivePrefix = {arXiv},")
        if p.get("verified_url"):
            entry.append(f"  url = {{{p['verified_url']}}},")
        entry.append("}")
        bib.append("\n".join(entry))

    (out_dir / "cite_whitelist.txt").write_text("\n".join(wl) + "\n", encoding="utf-8")
    (out_dir / "references.bib").write_text("\n\n".join(bib) + "\n", encoding="utf-8")
    print(json.dumps({
        "input_candidates": len(dedup),
        "verified_count": len(final_v),
        "rejected_count": len(rejected),
        "out_dir": str(out_dir),
    }, ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--queries", nargs="*", default=[])
    ap.add_argument("--arxiv", nargs="*", default=[])
    ap.add_argument("--dois", nargs="*", default=[])
    ap.add_argument("--rows", type=int, default=12)
    ap.add_argument("--out", default="")
    ap.add_argument("--verify-json", default="")
    ap.add_argument("--out-dir", default="")
    args = ap.parse_args()

    collected = []
    if args.queries or args.arxiv or args.dois:
        with ThreadPoolExecutor(max_workers=5) as ex:
            futs = [ex.submit(search_query_multi, q, args.rows) for q in args.queries]
            for f in as_completed(futs):
                collected.extend(f.result())
        for aid in args.arxiv:
            collected.append({"arxiv_id": aid, "title": ""})
        for doi in args.dois:
            collected.append({"doi": doi, "title": ""})
        if args.out:
            Path(args.out).parent.mkdir(parents=True, exist_ok=True)
            Path(args.out).write_text(json.dumps(collected, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"Saved {len(collected)} raw search records to {args.out}")

    if args.verify_json or (collected and args.out_dir):
        src = json.loads(Path(args.verify_json).read_text(encoding="utf-8")) if args.verify_json else collected
        if isinstance(src, dict):
            src = src.get("papers") or src.get("items") or []
        write_verified_bundle(src, Path(args.out_dir or "."))


if __name__ == "__main__":
    main()
