#!/usr/bin/env python3
"""verify_evidence.py - independent evidence check before building the deck.

For every slide evidence entry, verifies (1) the cited page exists in the
extracted paper text, and (2) the verbatim quote actually appears in the paper
text (normalized: strip whitespace / citation brackets). Flags page_out_of_range
and quote_not_found so the Agent can fix citations before compiling. Does NOT
substitute for the LLM judge; it only catches mechanical citation slips.
"""
from __future__ import annotations
import argparse, json, os, re, sys


def norm(s):
    if s is None:
        return ""
    s = re.sub(r"\[\d+[,\-]?\d*\]", "", s)          # [4,10-29] citation markers
    s = re.sub(r"[（）()\[\]【】]", "", s)
    return re.sub(r"\s+", "", s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True)
    ap.add_argument("--paper-text", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    plan = json.load(open(args.plan, encoding="utf-8-sig"))
    pt = json.load(open(args.paper_text, encoding="utf-8-sig"))
    pages = pt.get("pages") or {}
    # full normalized corpus for quote search
    corpus = norm(pt.get("raw", "") or "")
    # also a page-keyed corpus for page-specific search
    page_corpus = {str(k): norm("\n".join(v)) for k, v in pages.items()}

    checks = []
    fails = []
    for i, s in enumerate(plan.get("slides") or []):
        cid = s.get("id") or f"s{i}"
        for j, e in enumerate(s.get("evidence") or []):
            code = f"{cid}.{j}"
            page = str(e.get("page") or "")
            quote = e.get("verbatim") or ""
            if not quote:
                checks.append({"check": f"evidence_quote_missing[{code}]", "status": "fail"})
                fails.append(f"evidence_quote_missing[{code}]")
                continue
            page_ok = (not page) or (page in page_corpus)
            if not page_ok:
                checks.append({"check": f"page_out_of_range[{code}]", "status": "fail",
                               "detail": f"page {page} not in extracted text"})
                fails.append(f"page_out_of_range[{code}]")
            nq = norm(quote)
            found_in_page = page in page_corpus and nq in page_corpus[page]
            found_anywhere = nq in corpus
            ok = found_in_page or (found_anywhere and page_ok)
            checks.append({"check": f"quote_found[{code}]", "status": "pass" if ok else "fail",
                           "detail": ("" if ok else
                                      f"quote not found on cited page {page} (found_anywhere={found_anywhere})")})
            if not ok:
                fails.append(f"quote_found[{code}]")

    report = {"status": "fail" if fails else "pass",
              "evidence_entries": len(checks),
              "fail_count": len(fails), "fails": fails, "checks": checks}
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps({"status": report["status"], "fail_count": len(fails),
                      "fails": fails[:20]}, ensure_ascii=False, indent=2))
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
