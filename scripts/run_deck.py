#!/usr/bin/env python3
"""One-command orchestrator: deck-model.json -> complete /app/output.

Runs check -> build -> verify -> render (best-effort) -> result in one process,
so the Agent does not have to chain many commands. Every step is best-effort:
a failing render/verify degrades to an honest partial result instead of leaving
the output directory empty. Always writes result.json.

Usage:
  python run_deck.py --model deck-model.json --case case.json \
    [--template template.pptx] [--paper paper.json] \
    [--start starting-deck.pptx] [--out /app/output]
"""
import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable


def run(args, ok_codes=(0,)):
    try:
        p = subprocess.run([PY] + args, capture_output=True, text=True, timeout=300)
    except Exception as e:
        return {"ok": False, "code": None, "stdout": "", "stderr": str(e)}
    return {"ok": p.returncode in ok_codes, "code": p.returncode,
            "stdout": (p.stdout or "")[-2000:], "stderr": (p.stderr or "")[-2000:]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--case", required=True)
    ap.add_argument("--paper", default=None)
    ap.add_argument("--template", default=None)
    ap.add_argument("--start", default=None, help="starting deck to adapt instead of a blank template")
    ap.add_argument("--out", default="/app/output")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--expected-slides", default=None)
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    os.makedirs(args.work, exist_ok=True)
    template = args.template or args.start
    steps = {}
    limitations = []

    # 1. model check (best-effort; errors do not block building)
    check_args = [os.path.join(HERE, "check_deck.py"), args.model,
                  "--out", os.path.join(args.work, "model-check.json")]
    if args.paper and os.path.isfile(args.paper):
        check_args += ["--paper", args.paper]
    r = run(check_args, ok_codes=(0, 1))
    steps["check"] = r["ok"]
    if not r["ok"]:
        limitations.append("model check failed: %s" % r["stderr"][-400:])

    # 2. build the deck (fallback to minimal valid pptx if python-pptx missing)
    deck = os.path.join(args.out, "presentation.pptx")
    manifest = os.path.join(args.out, "slide_manifest.json")
    build_args = [os.path.join(HERE, "build_deck.py"), args.model,
                  "-o", deck, "--manifest", manifest]
    if template:
        build_args += ["--template", template]
    r = run(build_args, ok_codes=(0,))
    steps["build"] = r["ok"]
    if not r["ok"]:
        limitations.append("build failed: %s" % r["stderr"][-400:])

    # 3. read-back verification
    r = run([os.path.join(HERE, "verify_deck.py"), args.model, deck,
             "--out", os.path.join(args.out, "verification.json")], ok_codes=(0, 1))
    steps["verify"] = r["ok"]
    if not r["ok"]:
        limitations.append("verify failed")

    # 4. render (best-effort: soffice/pdftoppm may be unavailable)
    pdf = None
    r = run([os.path.join(HERE, "render_check.py"), "--deck", deck,
             "--out", os.path.join(args.out, "rendered"),
             "--report", os.path.join(args.out, "render_report.json")], ok_codes=(0, 1))
    steps["render"] = r["ok"]
    if r["ok"]:
        pdf = os.path.join(args.out, "rendered", "presentation.pdf")
    else:
        limitations.append("render unavailable: %s" % r["stderr"][-200:])

    # 5. assemble result.json (always succeeds)
    n = None
    try:
        with open(args.model, "r", encoding="utf-8-sig") as f:
            model = json.load(f)
        n = len(model.get("slides") or [])
    except Exception:
        pass
    r = run([os.path.join(HERE, "write_result.py"), "--case", args.case,
             "--model", args.model, "--manifest", manifest,
             "--render", os.path.join(args.out, "render_report.json"),
             "--verify", os.path.join(args.out, "verification.json"),
             "--check", os.path.join(args.work, "model-check.json"),
             "--deck", deck, "--pdf", pdf,
             "-o", os.path.join(args.out, "result.json")], ok_codes=(0,))
    steps["result"] = r["ok"]

    # 6. result contract check (baseline + output_contract + artifact paths)
    r = run([os.path.join(HERE, "check_result.py"), "--result",
             os.path.join(args.out, "result.json"), "--case", args.case,
             "--base", args.out], ok_codes=(0, 1))
    steps["result_check"] = r["ok"]
    if not r["ok"]:
        limitations.append("result contract check failed: %s" % r["stdout"][-400:])

    summary = {"status": "complete" if all(steps.get(k) for k in ("build", "result")) else "partial",
               "steps": steps, "limitations": limitations,
               "deck": deck if os.path.isfile(deck) else None,
               "result": os.path.join(args.out, "result.json"),
               "n_slides": n}
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
