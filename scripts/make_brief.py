#!/usr/bin/env python3
"""Scaffold an audience- and duration-bound report brief from the case inputs.

Reads /input/case.json and task.md for the fixed audience, time, and slide-count
constraints, and emits a brief.json skeleton (goal / audience profile / narrative
arc / budget). The Agent then fills goal.statement and the audience concerns with
its own reading of the task and source; this script never invents those.

Exit non-zero if case.json cannot be read.
"""
import argparse
import json
import os
import re
import sys

AUDIENCE_TYPE_DEFAULT = "review"
ARC_DEFAULT = ["title", "context", "question", "method", "results", "limitations", "takeaway"]

AUDIENCE_HINTS = {
    "group_meeting": {"type": "group_meeting", "prior": "same-lab peers",
                      "concerns": ["progress", "next steps", "blockers"],
                      "background": 0.15, "terms": "minimal", "depth": "standard"},
    "thesis_defense": {"type": "thesis_defense", "prior": "expert committee",
                       "concerns": ["novelty", "contribution boundary", "rigor"],
                       "background": 0.2, "terms": "moderate", "depth": "deep"},
    "review": {"type": "review", "prior": "domain reviewers",
               "concerns": ["evidence strength", "controls", "limitations"],
               "background": 0.15, "terms": "moderate", "depth": "deep"},
    "peers": {"type": "peers", "prior": "peer researchers",
              "concerns": ["method soundness", "reproducibility"],
              "background": 0.1, "terms": "moderate", "depth": "standard"},
    "collaborators": {"type": "collaborators", "prior": "project partners",
                      "concerns": ["schedule risk", "interface", "dependencies"],
                      "background": 0.25, "terms": "minimal", "depth": "standard"},
}


def _guess_audience(text):
    if text is None:
        return AUDIENCE_TYPE_DEFAULT
    t = text.lower()
    for key in ("thesis_defense", "defense", "答辩"):
        if key in t:
            return "thesis_defense"
    for key in ("group_meeting", "group meeting", "组会"):
        if key in t:
            return "group_meeting"
    for key in ("review", "评审", "peer review"):
        if key in t:
            return "review"
    for key in ("collaborator", "合作"):
        if key in t:
            return "collaborators"
    for key in ("peer", "同行"):
        if key in t:
            return "peers"
    return AUDIENCE_TYPE_DEFAULT


def _num(text, patterns):
    if not text:
        return None
    for p in patterns:
        m = re.search(p, text, re.IGNORECASE)
        if m:
            try:
                return float(m.group(1))
            except Exception:
                continue
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--task", default=None)
    ap.add_argument("-o", "--out", required=True)
    args = ap.parse_args()

    case = {}
    if os.path.isfile(args.case):
        with open(args.case, "r", encoding="utf-8-sig") as f:
            case = json.load(f)
    else:
        print(json.dumps({"status": "error", "error": "case.json not found"}))
        return 2

    task_text = ""
    if args.task and os.path.isfile(args.task):
        with open(args.task, "r", encoding="utf-8-sig") as f:
            task_text = f.read()

    combined = json.dumps(case, ensure_ascii=False) + "\n" + task_text
    # constraints
    duration = _num(combined, [r"(\d+)\s*(?:min|minutes|分钟)", r"duration[^0-9]*(\d+)"])
    slide_limit = _num(combined, [r"(\d+)\s*(?:slides?|页)", r"max_slides[^0-9]*(\d+)"])
    if slide_limit is not None:
        slide_limit = int(slide_limit)

    audience_type = _guess_audience(combined)
    hint = AUDIENCE_HINTS.get(audience_type, AUDIENCE_HINTS[AUDIENCE_TYPE_DEFAULT])

    # explicit audience/duration/slide_limit fields in case.json take precedence
    for k in ("audience", "audience_type"):
        if isinstance(case.get(k), str):
            audience_type = case[k]
            hint = AUDIENCE_HINTS.get(audience_type, hint)
    if isinstance(case.get("duration_minutes"), (int, float)):
        duration = float(case["duration_minutes"])
    if isinstance(case.get("max_slides"), int):
        slide_limit = case["max_slides"]
    if isinstance(case.get("slide_limit"), int):
        slide_limit = case["slide_limit"]

    brief = {
        "goal": {
            "statement": "",  # Agent fills from its reading of the task
            "checkable": [],
            "conclusion_strength": "balanced",
        },
        "audience": {
            "type": audience_type,
            "prior_knowledge": hint["prior"],
            "concerns": list(hint["concerns"]),
            "likely_questions": [],
            "background_proportion": hint["background"],
            "term_explanation_scope": hint["terms"],
            "evidence_depth": hint["depth"],
        },
        "narrative_arc": list(ARC_DEFAULT),
        "duration_minutes": duration,
        "constraints": {"max_slides": slide_limit} if slide_limit else {},
        "_note": "skeleton from case/task; fill goal.statement, concerns, likely_questions, and per-slide claims with source-bound content. Not a case answer.",
    }

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(brief, f, ensure_ascii=False, indent=2)
    print(json.dumps({"status": "ok", "audience_type": audience_type,
                      "duration_minutes": duration, "max_slides": slide_limit,
                      "out": args.out}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
