#!/usr/bin/env python3
"""pack_result.py - assemble a contract-preserving /app/output/result.json.

Guarantees case_id + every output_contract field (expanded to top level) + honest
status + sources/uncertainty/change_records, with real artifact paths. A field
that cannot be answered is present but explicitly null WITH a reason.
"""
from __future__ import annotations
import argparse, datetime, hashlib, json, os, sys


def now_iso():
    return datetime.datetime.now(datetime.timezone.utc).astimezone().isoformat(timespec="seconds")


def sha256(path):
    try:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 16), b""):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return None


def load_json(path):
    with open(path, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def contract_keys(case):
    oc = case.get("output_contract") or case.get("outputContract")
    if isinstance(oc, dict):
        keys = [str(k) for k in oc.keys()]
    elif isinstance(oc, list):
        keys = [x if isinstance(x, str) else (x.get("name") or x.get("field") or x.get("key") or "?")
                for x in oc]
    else:
        keys = []
    seen, out = set(), []
    for k in keys:
        if k and k not in seen:
            seen.add(k); out.append(k)
    return out


def extract_case_id(case):
    for k in ("case_id", "caseId", "id", "caseID"):
        if isinstance(case.get(k), str) and case[k]:
            return case[k]
    for k, v in case.items():
        if isinstance(v, str) and v and k.lower().endswith(("_id", "id")):
            return v
    return None


def find_reason(result, field):
    nr = result.get("null_reasons") or {}
    return nr.get(field) if isinstance(nr, dict) else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--out", default="/app/output")
    ap.add_argument("--bootstrap", action="store_true",
                    help="write an early running skeleton (prepare phase)")
    ap.add_argument("--status", default=None,
                    help="final status: completed/completed_with_review/partial/failed")
    ap.add_argument("--pptx", default=None)
    ap.add_argument("--pdf", default=None)
    ap.add_argument("--evidence-map", default=None)
    ap.add_argument("--inheritance", default=None)
    ap.add_argument("--audit", default=None)
    ap.add_argument("--build-report", default=None)
    ap.add_argument("--version-log", default=None)
    ap.add_argument("--deviation", default=None)
    ap.add_argument("--plan", default=None)
    ap.add_argument("--paper-text", default=None,
                    help="ingest/paper_text.json; its degradation notes become uncertainty")
    ap.add_argument("--toolchain", default=None,
                    help="ingest/toolchain_report.json; records the tools actually used")
    ap.add_argument("--time-budget", default=None, help="audit_report.json for pacing notes")
    ap.add_argument("--paper", default=None, help="the paper file the deck was built from")
    ap.add_argument("--template", default=None, help="the .pptx template the deck inherits")
    ap.add_argument("--overrides", default=None,
                    help="JSON file with extra contract field values")
    args = ap.parse_args()

    case = {}
    input_problem = None
    if not os.path.isfile(args.case):
        input_problem = f"case not found at {args.case}"
    else:
        try:
            case = load_json(args.case)
            if not isinstance(case, dict):
                input_problem = "case is not a JSON object"; case = {}
        except (OSError, json.JSONDecodeError) as e:
            input_problem = f"case unreadable: {type(e).__name__}: {e}"

    keys = contract_keys(case)
    cid = extract_case_id(case)

    result = {"case_id": cid, "status": args.status or ("running" if args.bootstrap else "partial")}
    null_reasons = {}

    # map well-known contract fields to real artifacts
    mapping = {}
    if args.pptx:
        mapping.update({"deck": args.pptx, "presentation": args.pptx, "pptx": args.pptx,
                        "editable_presentation": args.pptx, "editable_deck": args.pptx,
                        "slides": args.pptx, "slide_deck": args.pptx, "演示文件": args.pptx})
    if args.pdf:
        mapping.update({"pdf": args.pdf, "preview_pdf": args.pdf, "rendered_preview": args.pdf,
                        "rendered_pdf": args.pdf, "preview": args.pdf,
                        "export_pdf": args.pdf, "导出件": args.pdf})
    if args.evidence_map:
        mapping.update({"evidence_map": args.evidence_map, "evidence_mapping": args.evidence_map,
                        "page_evidence_map": args.evidence_map, "slide_evidence": args.evidence_map,
                        "evidence": args.evidence_map, "证据映射": args.evidence_map,
                        "page_evidence": args.evidence_map})
    if args.inheritance:
        mapping.update({"inheritance_report": args.inheritance, "template_report": args.inheritance,
                        "template_inheritance": args.inheritance, "inheritance": args.inheritance,
                        "模板继承": args.inheritance})
    if args.audit:
        mapping.update({"audit_report": args.audit, "verification_report": args.audit,
                        "audit": args.audit, "审计": args.audit})
    if args.build_report:
        mapping.update({"build_report": args.build_report, "render_report": args.build_report})
    if args.deviation:
        mapping.update({"deviation_report": args.deviation})
    if args.plan:
        mapping.update({"slide_plan": args.plan, "deck_plan": args.plan, "outline": args.plan})

    def fuzzy(key):
        """Substring fallback so an unknown contract key still binds to a real file."""
        k = key.lower()
        if any(t in k for t in ("evidence", "证据", "trace")):
            return args.evidence_map
        if any(t in k for t in ("inherit", "template", "模板")):
            return args.inheritance
        if any(t in k for t in ("preview", "render", "export", "pdf", "png", "预览", "导出")):
            return args.pdf
        if any(t in k for t in ("deck", "present", "slide", "pptx", "editable", "演示", "文件")):
            return args.pptx
        if any(t in k for t in ("audit", "verify", "审计", "核验")):
            return args.audit
        if any(t in k for t in ("plan", "outline", "大纲")):
            return args.plan
        if "note" in k or "讲稿" in k:
            return args.pptx
        return None

    overrides = {}
    if args.overrides and os.path.isfile(args.overrides):
        try:
            overrides = load_json(args.overrides)
        except (OSError, json.JSONDecodeError):
            overrides = {}

    for k in keys:
        if k in overrides:
            result[k] = overrides[k]
        elif k in mapping:
            result[k] = mapping[k]
        elif fuzzy(k):
            result[k] = fuzzy(k)
        else:
            result[k] = None
            null_reasons[k] = "not a standard artifact field; fill from review if the case requires it"

    # sources = paper / template / case hashes (the inputs a reviewer must be able to match)
    srcs = [{"kind": "case", "path": os.path.abspath(args.case), "sha256": sha256(args.case)}]
    for kind, p in (("paper", args.paper), ("template", args.template),
                    ("pptx", args.pptx), ("pdf", args.pdf),
                    ("plan", args.plan), ("evidence_map", args.evidence_map)):
        if not p:
            continue
        if not os.path.isfile(p):
            result.setdefault("uncertainty", []).append(
                {"item": "source_missing", "reason": f"{kind} not found at {p}"})
            srcs.append({"kind": kind, "path": os.path.abspath(p), "sha256": None})
            continue
        srcs.append({"kind": kind, "path": os.path.abspath(p), "sha256": sha256(p)})
    result["sources"] = srcs
    result["uncertainty"] = []
    if input_problem:
        result["uncertainty"].append({"item": "input", "reason": input_problem})
        if result["status"] not in ("failed", "blocked"):
            result["status"] = "failed"

    # paper ingestion degradation (e.g. scanned PDF recovered by OCR, or not)
    if args.paper_text and os.path.isfile(args.paper_text):
        try:
            pt = load_json(args.paper_text)
            for d in (pt.get("degradation") or []):
                result["uncertainty"].append({"item": "paper_ingest",
                                              "reason": d.get("reason", str(d)),
                                              "kind": d.get("item")})
            result["paper_ingest_method"] = pt.get("method")
        except (OSError, json.JSONDecodeError):
            result["uncertainty"].append({"item": "paper_ingest",
                                          "reason": f"paper_text unreadable: {args.paper_text}"})

    # which tools were actually available (platform tools first, then fallbacks)
    if args.toolchain and os.path.isfile(args.toolchain):
        try:
            tc = load_json(args.toolchain)
            jobs = {k: (v.get("name"), v.get("kind")) for k, v in (tc.get("jobs") or {}).items()}
            result["toolchain"] = {"resources_yaml": tc.get("resources_yaml"),
                                   "declared_tools": tc.get("declared_tools"),
                                   "jobs": jobs}
            missing = [k for k, v in jobs.items() if v[0] is None]
            if missing:
                result["uncertainty"].append({"item": "toolchain",
                                              "reason": f"no backend for: {', '.join(missing)}"})
        except (OSError, json.JSONDecodeError):
            pass

    # audit findings: pacing deviation and any unavailable renderer
    if args.time_budget and os.path.isfile(args.time_budget):
        try:
            au = load_json(args.time_budget)
            for c in (au.get("checks") or []):
                if c.get("check") == "time_budget" and c.get("status") != "pass":
                    result["uncertainty"].append({"item": "time_budget",
                                                  "reason": c.get("detail")})
            if au.get("render_reason") or not au.get("pdf"):
                result["uncertainty"].append({
                    "item": "render",
                    "reason": f"PDF/PNG preview not produced: {au.get('render_reason') or 'no renderer'}",
                    "effect": "editable PPTX is delivered; page-count parity and font parity unverified"})
            if au.get("pdf_pages") and au.get("slides") and au["pdf_pages"] != au["slides"]:
                result["uncertainty"].append({
                    "item": "render", "reason": f"PDF pages {au['pdf_pages']} != slides {au['slides']}"})
        except (OSError, json.JSONDecodeError):
            pass
    result["null_reasons"] = null_reasons
    result["change_records"] = [{"time": now_iso(), "step": "pack_result",
                                 "action": "result.json assembled",
                                 "detail": {"contract_fields": keys,
                                            "status": result["status"],
                                            "input_problem": input_problem}}]
    if os.path.isdir(args.out):
        out_path = os.path.join(args.out, "result.json")
    else:
        out_path = args.out
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(json.dumps({"status": result["status"], "result": os.path.abspath(out_path),
                      "case_id": cid, "contract_fields": len(keys),
                      "filled": sum(1 for k in keys if result.get(k) is not None),
                      "input_problem": input_problem}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
