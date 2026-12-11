#!/usr/bin/env python3
"""run.py - single entry point for the paper-to-academic-PPT skill.

  prepare:  python run.py prepare --case /input/case.json --out /app/output
            writes an honest result.json skeleton + probe.json + version_log.json.
  build:    python run.py build --case /input/case.json --out /app/output
              --plan /app/work/slide_plan.json [--paper P --template T]
            runs paper_ingest -> template_inspect -> plan_check -> build_deck
            -> audit_render -> pack_result in one process.

The Agent authors /app/work/slide_plan.json between the two phases and reruns
the same build command after corrections.
"""
from __future__ import annotations
import argparse, json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def py(): return sys.executable


def load_json(p):
    with open(p, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def probe_case(case_path):
    """Detect paper/template/figure candidate paths from case.json."""
    if not os.path.isfile(case_path):
        return {}, f"case not found: {case_path}"
    case = load_json(case_path)
    cand = {"paper": None, "template": None, "figures_dir": None, "case_id": None}
    for k in ("case_id", "caseId", "id", "caseID"):
        if isinstance(case.get(k), str) and case[k]:
            cand["case_id"] = case[k]
    # scan case dict for path-like values
    def scan(node):
        if isinstance(node, dict):
            for k, v in node.items():
                if isinstance(v, str) and v and any(x in k.lower() for x in
                                                    ("paper", "pdf", "template", "ppt", "deck", "figure", "fig")):
                    if v.lower().endswith((".pdf", ".docx", ".txt", ".md", ".tex")) and not cand["paper"]:
                        cand["paper"] = v
                    elif v.lower().endswith((".pptx", ".potx")) and not cand["template"]:
                        cand["template"] = v
                scan(v)
        elif isinstance(node, list):
            for x in node:
                scan(x)
    scan(case)
    # also look for files in /input
    if not cand["paper"] or not cand["template"]:
        for d in ("/input", "."):
            if not os.path.isdir(d):
                continue
            for root, _, files in os.walk(d):
                for f in files:
                    low = f.lower()
                    if not cand["paper"] and low.endswith((".pdf", ".docx", ".tex", ".md", ".txt")):
                        cand["paper"] = os.path.join(root, f)
                    if not cand["template"] and low.endswith((".pptx", ".potx")):
                        cand["template"] = os.path.join(root, f)
    return cand, None


def prepare(args):
    os.makedirs(args.out, exist_ok=True)
    cand, problem = probe_case(args.case)
    case = load_json(args.case) if os.path.isfile(args.case) else {}
    # record the tools the platform actually declares/provides (task: environment/resources.yaml)
    try:
        import toolchain
        tools = toolchain.probe_all()
    except Exception as e:  # noqa: BLE001
        tools = {"error": f"{type(e).__name__}: {e}"}
    with open(os.path.join(args.out, "toolchain_probe.json"), "w", encoding="utf-8") as f:
        json.dump(tools, f, ensure_ascii=False, indent=2)
    keys = []
    oc = case.get("output_contract") or case.get("outputContract")
    if isinstance(oc, dict):
        keys = list(oc.keys())
    elif isinstance(oc, list):
        keys = [x if isinstance(x, str) else (x.get("name") or "?") for x in oc]
    cid = cand.get("case_id") or (case.get("case_id") or case.get("id"))

    result = {"case_id": cid, "status": "running"}
    nr = {}
    for k in keys:
        result[k] = None; nr[k] = "not yet produced; fill slide_plan.json then run build"
    result["sources"] = []
    result["uncertainty"] = []
    if problem:
        result["uncertainty"].append({"item": "input", "reason": problem})
    if isinstance(tools, dict):
        declared = tools.get("declared_tools") or []
        missing = [k for k, v in (tools.get("jobs") or {}).items() if not v.get("name")]
        result["declared_platform_tools"] = declared
        if not tools.get("resources_yaml"):
            result["uncertainty"].append({"item": "environment",
                                          "reason": "environment/resources.yaml not found; used local fallbacks"})
        if missing:
            result["uncertainty"].append({"item": "toolchain",
                                          "reason": f"no backend yet for: {', '.join(missing)}"})
    result["null_reasons"] = nr
    result["change_records"] = [{"time": __import__("datetime").datetime.now(
        __import__("datetime").timezone.utc).astimezone().isoformat(timespec="seconds"),
        "step": "prepare", "action": "run.py prepare"}]
    with open(os.path.join(args.out, "result.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    with open(os.path.join(args.out, "case_probe.json"), "w", encoding="utf-8") as f:
        json.dump({"candidates": cand, "contract_fields": keys, "problem": problem}, f,
                  ensure_ascii=False, indent=2)
    with open(os.path.join(args.out, "version_log.json"), "w", encoding="utf-8") as f:
        json.dump({"status": "prepared", "steps": []}, f, ensure_ascii=False, indent=2)
    print(json.dumps({"status": "prepared", "candidates": cand,
                      "contract_fields": keys, "problem": problem}, ensure_ascii=False, indent=2))
    return 0


def build(args):
    os.makedirs(args.out, exist_ok=True)
    os.makedirs(args.work, exist_ok=True)
    cand, problem = probe_case(args.case)
    paper = args.paper or cand.get("paper")
    template = args.template or cand.get("template")
    plan = args.plan
    steps = {}

    def step(name, cmd):
        r = run(cmd)
        steps[name] = r.returncode
        if r.returncode != 0:
            print(json.dumps({"status": "failed", "step": name, "detail": r.stderr[-600:]},
                             ensure_ascii=False, indent=2))
            return None, r
        return r, None

    if not plan or not os.path.isfile(plan):
        print(json.dumps({"status": "error", "reason": "slide_plan.json not found; author it first"},
                         ensure_ascii=False))
        return 2

    # 1. ingest paper
    ingest_dir = os.path.join(args.work, "ingest")
    r, e = step("paper_ingest", [py(), os.path.join(HERE, "paper_ingest.py"),
                                 "--input", paper, "--out-dir", ingest_dir]) if paper else (None, None)
    paper_text = os.path.join(ingest_dir, "paper_text.json") if paper else None

    # 2. template inspect
    tprof = os.path.join(args.work, "template_profile.json")
    if template:
        r, e = step("template_inspect", [py(), os.path.join(HERE, "template_inspect.py"),
                                         "--template", template, "--out", tprof])
        if e:
            tprof = None

    # 3. plan check
    r, e = step("plan_check", [py(), os.path.join(HERE, "plan_check.py"), plan,
                               "--out", os.path.join(args.work, "plan_check.json")])
    if e:
        return 1

    # 3.5 evidence verification (warn-only; report still written)
    if paper_text and os.path.isfile(paper_text):
        step("verify_evidence", [py(), os.path.join(HERE, "verify_evidence.py"),
                                 "--plan", plan, "--paper-text", paper_text,
                                 "--out", os.path.join(args.out, "evidence_verify_report.json")])

    # 4. build deck
    deck = os.path.join(args.out, "deck.pptx")
    emap = os.path.join(args.out, "evidence_map.json")
    inh = os.path.join(args.out, "inheritance_report.json")
    brep = os.path.join(args.out, "build_report.json")
    cmd = [py(), os.path.join(HERE, "build_deck.py"), "--plan", plan, "--out", deck,
           "--evidence-map-out", emap, "--inheritance-out", inh, "--build-report-out", brep]
    if template:
        cmd += ["--template", template]
    r, e = step("build_deck", cmd)
    if e:
        return 1

    # 4.5 read-back verification (the deck must actually carry the planned content)
    vrep = os.path.join(args.out, "verification.json")
    step("verify_deck", [py(), os.path.join(HERE, "verify_deck.py"),
                         "--plan", plan, "--pptx", deck, "--out", vrep])

    # 5. audit + render
    arep = os.path.join(args.out, "audit_report.json")
    r, e = step("audit_render", [py(), os.path.join(HERE, "audit_render.py"),
                                 "--pptx", deck, "--out-dir", args.out,
                                 "--plan", plan, "--evidence-map", emap, "--out", arep,
                                 "--template", template or "",
                                 "--expected-slides", str(len((load_json(plan) or {}).get("slides") or []))])
    # audit fail is not fatal (render may be unavailable)

    # 6. pack result
    pdf = os.path.join(args.out, "deck.pdf")
    status = "completed" if (os.path.isfile(deck) and os.path.isfile(pdf)) else \
             ("partial" if os.path.isfile(deck) else "failed")
    cmd = [py(), os.path.join(HERE, "pack_result.py"), "--case", args.case, "--out", args.out,
           "--status", status, "--pptx", deck,
           "--evidence-map", emap, "--inheritance", inh, "--audit", arep,
           "--build-report", brep, "--plan", plan,
           "--version-log", os.path.join(args.out, "version_log.json"),
           "--paper-text", paper_text or "",
           "--toolchain", os.path.join(ingest_dir, "toolchain_report.json"),
           "--time-budget", arep,
           "--paper", paper or "", "--template", template or ""]
    if os.path.isfile(pdf):
        cmd += ["--pdf", pdf]
    r, e = step("pack_result", cmd)

    # write version log
    vlog = {"status": "completed" if status == "completed" else "completed_with_review",
            "steps": steps, "problem": problem}
    with open(os.path.join(args.out, "version_log.json"), "w", encoding="utf-8") as f:
        json.dump(vlog, f, ensure_ascii=False, indent=2)

    print(json.dumps({"status": status, "steps": steps, "deck": deck,
                      "pdf": pdf if os.path.isfile(pdf) else None,
                      "problem": problem}, ensure_ascii=False, indent=2))
    return 0


def edit(args):
    """Source-preserving edit of an existing starting deck (edit/adapt case)."""
    os.makedirs(args.out, exist_ok=True)
    r = run([py(), os.path.join(HERE, "edit_deck.py"),
             "--start", args.start, "--plan", args.plan, "--out", args.deck,
             "--report", os.path.join(args.out, "edit_report.json"),
             "--change-log", os.path.join(args.out, "change_log.jsonl")])
    # render the edited deck too
    run([py(), os.path.join(HERE, "audit_render.py"),
         "--pptx", args.deck, "--out-dir", args.out,
         "--out", os.path.join(args.out, "audit_report.json")])
    print(json.dumps({"status": "ok" if r.returncode == 0 else "edit_failed",
                      "deck": args.deck,
                      "report": os.path.join(args.out, "edit_report.json")},
                     ensure_ascii=False, indent=2))
    return r.returncode


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prepare"); p.add_argument("--case", default="/input/case.json")
    p.add_argument("--out", default="/app/output")
    b = sub.add_parser("build"); b.add_argument("--case", default="/input/case.json")
    b.add_argument("--out", default="/app/output"); b.add_argument("--work", default="/app/work")
    b.add_argument("--plan", required=True)
    b.add_argument("--paper", default=None); b.add_argument("--template", default=None)
    e = sub.add_parser("edit"); e.add_argument("--start", required=True)
    e.add_argument("--plan", required=True)
    e.add_argument("--out", default="/app/output")
    e.add_argument("--deck", default=None)
    args = ap.parse_args()
    if args.cmd == "prepare":
        sys.exit(prepare(args))
    if args.cmd == "edit":
        if not args.deck:
            args.deck = os.path.join(args.out, "deck.pptx")
        sys.exit(edit(args))
    sys.exit(build(args))


if __name__ == "__main__":
    main()
