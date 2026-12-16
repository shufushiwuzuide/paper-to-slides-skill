#!/usr/bin/env python3
"""Write an early, honest result.json skeleton mirroring the case output_contract.

Saves the case id and the original contract fields without inventing artifacts,
so a partial but valid result exists even if a later step fails. write_result.py
later upgrades it with real artifacts.
"""
import argparse
import json
import os
import sys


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


def find_contract(case):
    if not isinstance(case, dict):
        return None, None
    for k in ("output_contract", "outputContract", "output", "output_schema", "outputSchema"):
        if k in case:
            return k, case[k]
    return None, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--work", default=None)
    ap.add_argument("--output", required=True)
    args = ap.parse_args()

    case = {}
    input_problem = None
    if not os.path.isfile(args.case):
        input_problem = f"input case file not found at {args.case}"
    else:
        try:
            with open(args.case, "r", encoding="utf-8-sig") as f:
                case = json.load(f)
        except (OSError, ValueError) as e:
            input_problem = f"case file {args.case} unreadable: {type(e).__name__}: {e}"

    case_id = find_case_id(case)
    key, contract = find_contract(case)

    result = {
        "case_id": case_id,
        "status": "pending",
        "sources": [{"kind": "case", "path": args.case}],
        "uncertainty": [],
        "change_records": [],
    }
    if contract is not None:
        result["output_contract"] = contract
        if isinstance(contract, dict):
            for name, spec in contract.items():
                if name not in result:
                    result[name] = spec
    # 三类不确定性分别说明：material_missing / cannot_judge / run_failed
    if input_problem:
        result["uncertainty"].append({"category": "material_missing", "note": input_problem})
    if case_id is None:
        result["uncertainty"].append(
            {"category": "material_missing",
             "note": "no explicit case_id/caseId/id in case.json; set case_id:null rather than fabricating one"})
        result["case_id"] = None

    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(json.dumps({"status": "ok", "case_id": case_id, "out": args.output},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
