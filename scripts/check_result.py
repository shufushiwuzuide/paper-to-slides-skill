#!/usr/bin/env python3
"""Validate result.json against the case output contract before finishing.

Enforces: (1) the always-on baseline fields case_id / status / sources /
uncertainty are present; (2) every field of the case's output_contract appears
at top level, filled or explicitly null with a reason (null_reasons); (3) any
artifact path claimed in result.json actually exists on disk. Exit 0 = pass.
"""
import argparse
import json
import os
import sys

BASELINE = ["case_id", "status", "sources", "uncertainty"]


def load(path):
    with open(path, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def contract_fields(case):
    if not case:
        return []
    oc = case.get("output_contract") or case.get("outputContract")
    if isinstance(oc, dict):
        return list(oc.keys())
    if isinstance(oc, list):
        return [x if isinstance(x, str) else x.get("name", "?") for x in oc]
    return []


def reason_for(result, field):
    nr = result.get("null_reasons") or {}
    if isinstance(nr, dict) and field in nr:
        return nr[field]
    v = result.get(field)
    if isinstance(v, dict) and (v.get("reason") or v.get("status") in ("null", "missing", "gap")):
        return v.get("reason") or v.get("status")
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--result", required=True)
    ap.add_argument("--case", default=None)
    ap.add_argument("--base", default=None, help="root for resolving relative artifact paths")
    args = ap.parse_args()

    if not os.path.isfile(args.result):
        print(json.dumps({"status": "error", "reason": "result.json not found"})); return 2
    result = load(args.result)
    case = load(args.case) if args.case and os.path.isfile(args.case) else None

    errors = []
    for f in BASELINE:
        if f not in result:
            errors.append("missing baseline field: %s" % f)
        elif result[f] is None and not reason_for(result, f):
            errors.append("baseline field %s is null without a reason" % f)

    fields = contract_fields(case)
    filled = nulled = 0
    for field in fields:
        if field not in result:
            errors.append("contract field absent: %s" % field)
        elif result[field] is None:
            if reason_for(result, field):
                nulled += 1
            else:
                errors.append("contract field %s is null without a reason" % field)
        else:
            filled += 1

    bases = [os.path.dirname(os.path.abspath(args.result))]
    if args.base:
        bases.append(os.path.abspath(args.base))
    bases.append(os.getcwd())

    def walk(node, path):
        if isinstance(node, dict):
            for k, v in node.items():
                if k in ("path", "pptx", "pdf", "deck", "file", "svg", "png") and \
                        isinstance(v, str) and ("\\" in v or "/" in v or
                                                v.endswith((".pptx", ".pdf", ".png", ".md", ".svg", ".json"))):
                    if v and not any(os.path.exists(v if os.path.isabs(v) else os.path.join(b, v)) for b in bases):
                        errors.append("artifact path does not exist: %s (%s)" % (v, path))
                else:
                    walk(v, path + "." + str(k))
        elif isinstance(node, list):
            for i, v in enumerate(node):
                walk(v, "%s[%d]" % (path, i))
    walk(result, "$")

    coverage = (filled + nulled) / len(fields) if fields else 1.0
    report = {"status": "pass" if not errors else "fail", "contract_fields": len(fields),
              "filled": filled, "nulled_with_reason": nulled, "coverage": round(coverage, 3),
              "errors": errors}
    print(json.dumps(report, ensure_ascii=False))
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
