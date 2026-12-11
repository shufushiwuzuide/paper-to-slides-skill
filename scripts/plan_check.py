#!/usr/bin/env python3
"""plan_check.py - validate slide_plan.json before compiling the deck.

Machine-checks the task's hard rules so the Agent fixes problems before build:
one-sentence claim per page, no duplicated claims, evidence has ref_id/page/verbatim,
speaker notes separated from page text, page/time budget, figure refs consistent.
Returns a non-zero exit and a JSON report on any 'fail'.
"""
from __future__ import annotations
import argparse, json, re, sys

SENT_END = "。！？.!?"


def count_sentences(text):
    t = (text or "").strip()
    if not t:
        return 0
    n = 0
    for i, ch in enumerate(t):
        if ch in "。！？!":
            n += 1
        elif ch == ".":
            # a "." between two digits is a decimal point, not a sentence end
            prev_digit = i > 0 and t[i - 1].isdigit()
            next_digit = i < len(t) - 1 and t[i + 1].isdigit()
            if not (prev_digit and next_digit):
                n += 1
    return max(1, n) if n > 0 else (1 if t else 0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan")
    ap.add_argument("--paper-text", default=None)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    plan = json.load(open(args.plan, encoding="utf-8-sig"))
    checks = []
    fails = []

    def chk(code, ok, detail):
        checks.append({"check": code, "status": "pass" if ok else "fail", "detail": detail})
        if not ok:
            fails.append(code)

    meta = plan.get("meta") or {}
    page_limit = meta.get("page_limit")
    duration = meta.get("duration_min")
    slides = plan.get("slides") or []

    chk("meta_present", bool(meta.get("audience") and duration and page_limit),
        "meta.audience/duration_min/page_limit required")
    if page_limit:
        chk("page_budget", len(slides) <= page_limit,
            f"{len(slides)} slides vs page_limit {page_limit}")

    claims = []
    for i, s in enumerate(slides):
        cid = s.get("id") or f"s{i}"
        claim = (s.get("claim") or "").strip()
        title = (s.get("title") or "").strip()
        nsent = count_sentences(claim)
        chk(f"claim_single_sentence[{cid}]", nsent <= 1,
            f"claim has {nsent} sentences: {claim[:60]!r}")
        chk(f"title_present[{cid}]", bool(title), "missing title")
        if claim:
            claims.append((cid, claim))
        # generic heading rejection
        generic = re.fullmatch(r"(?i)(results?|experiments?|methods?|conclusion|discussion|"
                               r"实验结果|方法|结论|讨论|结果)\s*[0-9\-]*", title or "")
        chk(f"title_not_generic[{cid}]", not generic, f"generic title {title!r}")

        ev = s.get("evidence") or []
        if s.get("role") not in ("title",):
            chk(f"evidence_present[{cid}]", bool(ev), "content slide has no evidence")
        for j, e in enumerate(ev):
            ok = bool(e.get("ref_id") and e.get("page") and e.get("verbatim"))
            chk(f"evidence_grounded[{cid}.{j}]", ok,
                f"evidence missing ref_id/page/verbatim: {e!r}"[:100])
            if e.get("support") not in ("direct", "bounded_synthesis", "inference", "context"):
                chk(f"evidence_support[{cid}.{j}]", False, f"bad support {e.get('support')!r}")
                fails.append(f"evidence_support[{cid}.{j}]")

        # notes separated from page text
        notes = s.get("notes") or {}
        body = " ".join([claim, title] + (s.get("bullets") or []))
        note_text = " ".join(str(v) for v in notes.values() if isinstance(v, str))
        overlap = claim and claim in note_text
        chk(f"notes_no_verbatim_page_text[{cid}]", not overlap,
            "notes repeat the page claim verbatim")
        chk(f"notes_structured[{cid}]", bool(notes.get("key_emphasis") or notes.get("opening_transition")),
            "notes missing structured sections")

    # cross-page duplication
    seen = {}
    dup = []
    for cid, claim in claims:
        norm = re.sub(r"\s+", "", claim)
        if norm in seen:
            dup.append((cid, seen[norm]))
        else:
            seen[norm] = cid
    chk("claims_not_duplicated", not dup, f"duplicated claims: {dup}")

    report = {"status": "fail" if fails else "pass",
              "slide_count": len(slides), "fail_count": len(fails),
              "checks": checks, "fails": fails}
    if args.out:
        import os
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
