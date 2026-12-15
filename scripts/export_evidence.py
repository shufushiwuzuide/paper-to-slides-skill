#!/usr/bin/env python3
"""Export a page-level evidence map and speaker-notes bundle from a deck model.

Reads the filled deck-model.json and writes three files that make the deck
independently verifiable and presentable:
  * evidence-map.json  — structured per-slide claim -> {quote, locator, source}
  * evidence-map.md    — human-readable markdown version of the same mapping
  * speaker-notes.md   — one section per slide with non-repetitive notes prose

These are derived artifacts; the deck-model.json remains the semantic master.
"""
import argparse
import json
import os
import sys


def _ev(ev):
    if isinstance(ev, dict):
        return {"quote": ev.get("quote", ""), "locator": ev.get("locator", ""),
                "source": ev.get("source", "")}
    return {"quote": "", "locator": "", "source": ""}


def build(model):
    slides_out = []
    for i, s in enumerate(model.get("slides", []), start=1):
        claims = []
        for c in s.get("claims", []):
            claims.append({"text": c.get("text") or c.get("display") or "",
                           "kind": c.get("kind"),
                           "evidence": _ev(c.get("claim_evidence") or c.get("evidence"))})
        slides_out.append({
            "index": i,
            "role": s.get("role", ""),
            "title": s.get("title", ""),
            "claim": s.get("claim", ""),
            "evidence_strength": s.get("evidence_strength", ""),
            "evidence": _ev(s.get("claim_evidence")),
            "asset_refs": [a.get("id") for a in s.get("assets", []) if isinstance(a, dict) and a.get("id")],
            "claims": claims,
            "table": s.get("table") is not None,
            "notes": s.get("notes", {}),
            "qa": s.get("qa", []),
        })
    return {"slides": slides_out,
            "paper_citation": model.get("paper_citation", ""),
            "n_slides": len(slides_out)}


def to_md(data):
    lines = ["# Evidence map", ""]
    for s in data["slides"]:
        lines.append("## Slide %d — %s (%s)" % (s["index"], s["title"], s["role"]))
        lines.append("")
        if s["claim"]:
            lines.append("- **Claim**: %s" % s["claim"])
        if s["evidence_strength"]:
            lines.append("- **Strength**: %s" % s["evidence_strength"])
        ev = s["evidence"]
        if ev.get("quote"):
            lines.append("- **Evidence**: > %s" % ev["quote"])
            lines.append("  - locator: %s" % ev["locator"])
            lines.append("  - source: %s" % ev["source"])
        if s["asset_refs"]:
            lines.append("- **Assets**: %s" % ", ".join(s["asset_refs"]))
        for c in s["claims"]:
            cev = c["evidence"]
            if cev.get("quote"):
                lines.append("- %s (locator: %s)" % (c["text"], cev["locator"]))
            else:
                lines.append("- %s" % c["text"])
        lines.append("")
    return "\n".join(lines)


def notes_md(data):
    lines = ["# Speaker notes", ""]
    for s in data["slides"]:
        lines.append("## Slide %d — %s" % (s["index"], s["title"]))
        lines.append("")
        n = s["notes"] or {}
        wrote = False
        for key, label in (("transition", "Transition"), ("emphasis", "Emphasis"),
                           ("backup", "Backup"), ("limits", "Limits")):
            v = n.get(key)
            if v:
                lines.append("**%s**: %s" % (label, v))
                wrote = True
        if n.get("prose") and not wrote:
            lines.append(n["prose"])
        lines.append("")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("model")
    ap.add_argument("--outdir", required=True)
    args = ap.parse_args()

    with open(args.model, "r", encoding="utf-8-sig") as f:
        model = json.load(f)
    data = build(model)
    os.makedirs(args.outdir, exist_ok=True)

    out_json = os.path.join(args.outdir, "evidence-map.json")
    out_md = os.path.join(args.outdir, "evidence-map.md")
    out_notes = os.path.join(args.outdir, "speaker-notes.md")
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    with open(out_md, "w", encoding="utf-8") as f:
        f.write(to_md(data))
    with open(out_notes, "w", encoding="utf-8") as f:
        f.write(notes_md(data))

    print(json.dumps({"status": "ok", "n_slides": data["n_slides"],
                      "evidence_map": out_json, "notes": out_notes}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
