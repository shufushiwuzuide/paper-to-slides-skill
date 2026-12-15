#!/usr/bin/env python3
"""Assemble /app/output/result.json from the run's artifacts.

Result carries case_id, every field of the case's output_contract (echoed or
filled from computed artifacts), an honest status, sources, uncertainty, change
records, and the page-level presentation/evidence map.
"""
import argparse
import json
import os
import sys


def load(path):
    if path and os.path.isfile(path):
        with open(path, "r", encoding="utf-8-sig") as f:
            return json.load(f)
    return None


def load_jsonl(path):
    out = []
    if path and os.path.isfile(path):
        with open(path, "r", encoding="utf-8-sig") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        out.append(json.loads(line))
                    except Exception:
                        continue
    return out


def find_case_id(case):
    if not isinstance(case, dict):
        return None
    for k in ("case_id", "caseId", "id"):
        if isinstance(case.get(k), str):
            return case[k]
    if isinstance(case.get("case"), dict):
        for k in ("case_id", "caseId", "id"):
            if isinstance(case["case"].get(k), str):
                return case["case"][k]
    return None


def find_output_contract(case):
    if not isinstance(case, dict):
        return None, None
    for k in ("output_contract", "outputContract", "output", "output_schema", "outputSchema"):
        if k in case:
            return k, case[k]
    return None, None


def infer_contract_value(name, result):
    n = name.lower()
    if any(k in n for k in ("deck", "pptx", "slidefile", "slide_file", "presentation_file", "editable")):
        return result["deliverables"]["editable_deck"]
    if "evidence" in n:
        return result["deliverables"]["evidence_map"]
    if any(k in n for k in ("pdf", "preview", "render")):
        return result["deliverables"]["rendered_pdf"] or result["render"]
    if "manifest" in n:
        return {"path": (result["deliverables"]["evidence_map"] or {}).get("path")}
    if n in ("status", "state"):
        return result["status"]
    if "page" in n or "slide" in n:
        return result["presentation"]["pages"]
    if "case" in n and "id" in n:
        return result["case_id"]
    return None


def status_of(deck, pdf, limitations, verify):
    if not deck:
        return "failed"
    if verify and verify.get("status") == "fail":
        return "partial"
    if limitations or not pdf:
        return "partial"
    return "complete"


def uncertainty_items(deck, paper, contract_key, limitations, verify, null_reasons):
    """The task requires material_missing / cannot_judge / run_failed to be stated
    separately, so a flat string list is not enough."""
    items = []
    if not deck:
        items.append({"category": "run_failed", "note": "no editable deck produced"})
    if paper and not paper.get("figures"):
        items.append({"category": "material_missing",
                      "note": "no figure captions detected in source text"})
    if contract_key is None:
        items.append({"category": "cannot_judge",
                      "note": "no output_contract found in case.json; standard fields only"})
    for lim in limitations:
        cat = "run_failed" if any(k in str(lim).lower()
                                  for k in ("render", "verification", "export")) else "cannot_judge"
        items.append({"category": cat, "note": lim})
    if verify and verify.get("status") == "fail":
        items.append({"category": "run_failed",
                      "note": "verification failed: %d failing checks" % verify.get("failures")})
    for reason in (null_reasons or {}).values():
        items.append({"category": "cannot_judge", "note": reason})
    return items


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--model", default=None)
    ap.add_argument("--manifest", default=None)
    ap.add_argument("--paper", default=None)
    ap.add_argument("--render", default=None)
    ap.add_argument("--verify", default=None)
    ap.add_argument("--check", default=None)
    ap.add_argument("--change", default=None)
    ap.add_argument("--deck", default=None)
    ap.add_argument("--pdf", default=None)
    ap.add_argument("-o", "--out", required=True)
    args = ap.parse_args()

    case = load(args.case) or {}
    model = load(args.model) or {}
    manifest = load(args.manifest) or {}
    paper = load(args.paper) or {}
    render = load(args.render) or {}
    verify = load(args.verify) or {}
    check = load(args.check) or {}
    changes = load_jsonl(args.change)

    case_id = find_case_id(case)
    contract_key, contract = find_output_contract(case)

    deck = args.deck or (manifest.get("deck") if manifest else None)
    pdf = args.pdf or (render.get("pdf") if render else None)
    limitations = list(manifest.get("limitations") or [])
    if render.get("warnings"):
        limitations.extend("render: " + w for w in render["warnings"])
    if verify.get("status") == "fail":
        limitations.append("verification failed: %d failing checks" % verify.get("failures"))

    pages = manifest.get("pages") or model.get("slides") or []
    previews = render.get("previews") or []

    result = {
        "case_id": case_id,
        "status": status_of(deck, pdf, limitations, verify),
        "sources": [
            {"kind": "case", "path": args.case},
            {"kind": "paper", "path": (paper.get("source") if paper else None)},
            {"kind": "template_or_start", "path": (manifest.get("template") or (manifest.get("start") if manifest else None))},
            {"kind": "deck_model", "path": args.model},
        ],
        "uncertainty": [],
        "change_records": changes or [],
        "deliverables": {
            "editable_deck": ({"path": deck, "format": "pptx", "slide_count": len(pages)} if deck else None),
            "rendered_pdf": ({"path": pdf, "pages": render.get("pdf_pages")} if pdf else None),
            "previews": previews,
            "evidence_map": ({"path": args.manifest, "pages": pages} if args.manifest else None),
            "deck_model": ({"path": args.model, "schema": model.get("schema")} if args.model else None),
            "verification": ({"path": args.verify, "status": verify.get("status"),
                              "failures": verify.get("failures")} if args.verify else None),
            "model_check": ({"path": args.check, "status": check.get("status"),
                             "n_errors": len(check.get("errors") or [])} if args.check else None),
            "render_report": ({"path": args.render, "fonts": render.get("fonts"),
                               "warnings": render.get("warnings")} if args.render else None),
        },
        "presentation": {
            "title": model.get("title") or (paper.get("title") if paper else None),
            "goal": model.get("goal"),
            "audience": model.get("audience"),
            "duration_minutes": model.get("duration_minutes"),
            "narrative_arc": model.get("narrative_arc"),
            "qa_appendix": model.get("qa_appendix"),
            "pages": pages,
        },
        "render": render,
        "verification": verify,
        "limitations": limitations,
    }

    result["output_contract"] = contract
    null_reasons = {}
    if isinstance(contract, dict):
        for name, spec in contract.items():
            if name in ("case_id",) or name in result:
                continue
            value = infer_contract_value(name, result)
            if value is not None:
                result[name] = value
            else:
                result[name] = None
                null_reasons[name] = "output_contract field '%s' not mapped to a computed artifact" % name
    elif isinstance(contract, list):
        for name in contract:
            if isinstance(name, str) and name != "case_id" and name not in result:
                value = infer_contract_value(name, result)
                result[name] = value if value is not None else None
                if value is None:
                    null_reasons[name] = "output_contract field '%s' not mapped to a computed artifact" % name
    if null_reasons:
        result["null_reasons"] = null_reasons
    result["uncertainty"] = uncertainty_items(deck, paper, contract_key, limitations, verify, null_reasons)

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(json.dumps({"status": result["status"], "case_id": case_id,
                      "n_pages": len(pages), "out": args.out}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
