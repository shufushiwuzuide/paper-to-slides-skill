#!/usr/bin/env python3
"""Validate a deck model (source-bound-academic-presentation/1.0) before build.

Checks structure, evidence presence, verbatim-number conventions, and that the
speaker notes do not repeat the slide title/claim/bullets. Exit 0 = model passes;
non-zero = at least one error. The JSON report lists errors and warnings.
"""
import argparse
import json
import re
import sys

SCHEMA = "source-bound-academic-presentation/1.0"
NUMBER_RE = re.compile(r"[0-9][0-9,]*(\.[0-9]+)?([eE][+-]?[0-9]+)?")
FIGREF_RE = re.compile(r"(?:Fig(?:ure)?\.?\s*(\d+[a-zA-Z]?)|图\s*(\d+[a-zA-Z]?))", re.IGNORECASE)
TBLREF_RE = re.compile(r"(?:Table\.?\s*(\d+[a-zA-Z]?)|表\s*(\d+[a-zA-Z]?))", re.IGNORECASE)


def has_number(s):
    return bool(NUMBER_RE.search(s or ""))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("model")
    ap.add_argument("--out", required=True)
    ap.add_argument("--paper", default=None, help="paper.json from parse_paper.py for figure/table citation cross-check")
    args = ap.parse_args()

    with open(args.model, "r", encoding="utf-8-sig") as f:
        m = json.load(f)

    errors, warnings = [], []
    paper = None
    if args.paper:
        try:
            with open(args.paper, "r", encoding="utf-8-sig") as f:
                paper = json.load(f)
        except Exception as e:
            warnings.append("paper not readable for citation cross-check: %s" % e)
            paper = None
    fig_ids = {str(f.get("id")) for f in (paper or {}).get("figures", []) if f.get("id")} if paper else None
    tbl_ids = {str(t.get("id")) for t in (paper or {}).get("tables", []) if t.get("id")} if paper else None
    if m.get("schema") != SCHEMA:
        errors.append("schema must be %s, got %s" % (SCHEMA, m.get("schema")))
    if not m.get("title"):
        errors.append("missing deck title")
    goal = m.get("goal")
    if not (isinstance(goal, dict) and goal.get("statement")):
        warnings.append("goal.statement not filled (recommended for audience-bound talks)")
    audience = m.get("audience")
    if not (isinstance(audience, dict) and audience.get("type")):
        warnings.append("audience.type not filled (recommended for audience-bound talks)")
    arc = m.get("narrative_arc")
    if arc is not None and (not isinstance(arc, list) or not arc):
        errors.append("narrative_arc must be a non-empty list when present")
    slides = m.get("slides")
    if not isinstance(slides, list) or not slides:
        errors.append("slides must be a non-empty list")

    for s in slides or []:
        sid = s.get("id", "?")
        if not s.get("id"):
            errors.append("slide missing id")
        if not s.get("role"):
            errors.append("%s: missing role" % sid)
        if not s.get("title"):
            errors.append("%s: missing title" % sid)
        if not s.get("claim"):
            errors.append("%s: missing claim" % sid)
        if s.get("evidence_strength") not in ("strong", "moderate", "weak"):
            warnings.append("%s: evidence_strength not set (strong/moderate/weak)" % sid)

        # per-page and appendix Q&A
        for q in (s.get("qa") or []) + (m.get("qa_appendix") or []):
            qid = q.get("qid", "?")
            if not q.get("question"):
                errors.append("%s: qa %s missing question" % (sid, qid))
            if not q.get("answer"):
                errors.append("%s: qa %s missing answer" % (sid, qid))
            ev = q.get("evidence")
            if ev is not None and not (isinstance(ev, dict) and ev.get("quote") and ev.get("locator") and ev.get("source")):
                errors.append("%s: qa %s evidence missing quote/locator/source" % (sid, qid))

        # evidence for the primary claim
        ce = s.get("claim_evidence")
        if not (isinstance(ce, dict) and ce.get("quote") and ce.get("locator") and ce.get("source")):
            errors.append("%s: claim_evidence missing quote/locator/source" % sid)

        # supporting claims
        for c in s.get("claims") or []:
            eid = c.get("eid", "?")
            if not c.get("text") and not c.get("display"):
                errors.append("%s/%s: supporting claim has no text/display" % (sid, eid))
            if c.get("kind") == "quantitative":
                if not c.get("display"):
                    errors.append("%s/%s: quantitative claim missing verbatim display" % (sid, eid))
                if c.get("display") and not has_number(c["display"]):
                    errors.append("%s/%s: quantitative display has no number" % (sid, eid))
            ev = c.get("evidence")
            if not (isinstance(ev, dict) and ev.get("quote") and ev.get("locator") and ev.get("source")):
                errors.append("%s/%s: supporting claim missing evidence" % (sid, eid))

        # table rows need verbatim cells + evidence
        tbl = s.get("table")
        if tbl:
            if not tbl.get("columns"):
                errors.append("%s: table missing columns" % sid)
            for r in tbl.get("rows") or []:
                if not r.get("cells"):
                    errors.append("%s: table row missing cells" % sid)
                if not r.get("evidence"):
                    errors.append("%s: table row missing evidence" % sid)

        # asset references must resolve
        assets = {a.get("id") for a in s.get("assets") or [] if a.get("id")}
        for ref in s.get("asset_refs") or []:
            if ref not in assets:
                errors.append("%s: dangling asset_ref %s" % (sid, ref))

        # notes must not repeat title/claim/bullets verbatim
        notes = s.get("notes") or {}
        note_text = " ".join(str(notes.get(k) or "") for k in ("transition", "emphasis", "backup", "limits"))
        for label, field in (("title", s.get("title")), ("claim", s.get("claim"))):
            if field and field.strip() and field.strip() in note_text:
                errors.append("%s: notes repeat %s verbatim" % (sid, label))
        for c in s.get("claims") or []:
            t = c.get("text") or ""
            if t.strip() and t.strip() in note_text:
                errors.append("%s: notes repeat a supporting claim verbatim" % sid)
        if not note_text.strip():
            warnings.append("%s: notes empty" % sid)

        # figure/table citation cross-check against the parsed paper
        if fig_ids is not None or tbl_ids is not None:
            cited_text = " ".join([
                str((s.get("claim_evidence") or {}).get("locator") or ""),
                str(s.get("claim") or ""),
                " ".join(str((c.get("evidence") or {}).get("locator") or "") for c in (s.get("claims") or [])),
            ])
            for m in FIGREF_RE.finditer(cited_text):
                n = m.group(1) or m.group(2)
                if n and fig_ids is not None and n not in fig_ids:
                    warnings.append("%s: cites Fig %s not found in paper figure list" % (sid, n))
            for m in TBLREF_RE.finditer(cited_text):
                n = m.group(1) or m.group(2)
                if n and tbl_ids is not None and n not in tbl_ids:
                    warnings.append("%s: cites Table %s not found in paper table list" % (sid, n))

    report = {"status": "pass" if not errors else "fail",
              "errors": errors, "warnings": warnings,
              "n_slides": len(slides or [])}
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps({"status": report["status"], "n_errors": len(errors),
                      "n_warnings": len(warnings), "out": args.out}, ensure_ascii=False))
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
