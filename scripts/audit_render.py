#!/usr/bin/env python3
"""audit_render.py - render the deck to real PDF/PNG and audit it.

Rendering prefers the platform tool from environment/resources.yaml
(office-renderer, then pdf-render-tool), falling back to soffice / pdftoppm /
PyMuPDF. If nothing can render, the PPTX is kept and the report says so honestly
- a PDF/PNG is never fabricated and render parity is never claimed.

Audit gates: page budget, time budget (speaker-note pacing vs duration),
deck opens, render parity (PDF pages == slides), PNG count, evidence map.
"""
from __future__ import annotations
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import toolchain  # noqa: E402


def pdf_page_count(pdf):
    for mod in ("pypdf", "pymupdf"):
        try:
            if mod == "pypdf":
                from pypdf import PdfReader
                return len(PdfReader(pdf).pages), "pypdf"
            import pymupdf as fitz  # type: ignore
            return len(fitz.open(pdf)), "pymupdf"
        except Exception:
            continue
    return None, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pptx", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--plan", default=None)
    ap.add_argument("--evidence-map", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--time-tolerance", type=float, default=0.25,
                    help="allowed relative deviation between note pacing and duration")
    args = ap.parse_args()
    os.makedirs(args.out_dir, exist_ok=True)

    plan = {}
    if args.plan and os.path.isfile(args.plan):
        with open(args.plan, encoding="utf-8-sig") as f:
            plan = json.load(f)
    slides = plan.get("slides") or []
    meta = plan.get("meta") or {}
    page_limit = meta.get("page_limit")
    duration = meta.get("duration_min")

    from pptx import Presentation
    prs = Presentation(args.pptx)
    n_slides = len(prs.slides)

    pdf, render_method, render_reason = toolchain.render_pdf(args.pptx, args.out_dir)
    pngs, png_method = [], None
    if pdf:
        pngs, png_method, _ = toolchain.pdf_to_pngs(pdf, args.out_dir, dpi=120)
    pdf_pages, page_counter = (pdf_page_count(pdf) if pdf else (None, None))

    checks = []
    fails = []
    warns = []

    def chk(code, ok, detail, warn_only=False):
        status = "pass" if ok else ("warn" if warn_only else "fail")
        checks.append({"check": code, "status": status, "detail": detail})
        if not ok:
            (warns if warn_only else fails).append(code)

    chk("page_budget", (page_limit is None) or n_slides <= page_limit,
        f"{n_slides} slides vs page_limit {page_limit}")
    chk("deck_opens", n_slides > 0, f"{n_slides} slides readable")

    # real time budget: sum of speaker-note pacing vs the fixed duration
    total_sec = 0
    paced = 0
    for s in slides:
        t = (s.get("notes") or {}).get("target_seconds")
        if isinstance(t, (int, float)) and t > 0:
            total_sec += t
            paced += 1
    if duration and paced:
        target = duration * 60.0
        dev = abs(total_sec - target) / target if target else 0
        chk("time_budget", dev <= args.time_tolerance,
            f"notes pace {total_sec:.0f}s over {paced} slides vs {target:.0f}s "
            f"({dev * 100:.0f}% off, tolerance {args.time_tolerance * 100:.0f}%)",
            warn_only=True)
    else:
        chk("time_budget", True, "no duration or no target_seconds; not scored", warn_only=True)

    chk("render_pdf", pdf is not None,
        f"pdf={os.path.basename(pdf) if pdf else None} via {render_method or render_reason}")
    chk("render_pngs", len(pngs) >= n_slides, f"{len(pngs)} pngs vs {n_slides} slides")
    if pdf and pdf_pages:
        chk("pdf_page_count", pdf_pages == n_slides,
            f"PDF pages {pdf_pages} ({page_counter}) vs slides {n_slides}")
    chk("evidence_map", args.evidence_map is None or os.path.isfile(args.evidence_map),
        "evidence_map.json present")

    report = {
        "status": "fail" if fails else ("pass_with_warnings" if warns else "pass"),
        "fail_count": len(fails),
        "warn_count": len(warns),
        "slides": n_slides,
        "pdf_pages": pdf_pages,
        "renderer": render_method,
        "render_reason": render_reason,
        "png_method": png_method,
        "pdf": pdf,
        "pngs": pngs,
        "notes_total_seconds": total_sec,
        "checks": checks,
        "fails": fails,
        "warns": warns,
    }
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
    with open(os.path.join(args.out_dir, "export_report.json"), "w", encoding="utf-8") as f:
        json.dump({"renderer": render_method, "png_method": png_method,
                   "pdf": pdf, "pdf_pages": pdf_pages, "png_count": len(pngs),
                   "reason": render_reason,
                   "status": "ok" if pdf else "failed",
                   "note": "page counts are read back from the produced PDF, not assumed"},
                  f, ensure_ascii=False, indent=2)
    print(json.dumps({k: report[k] for k in
                      ("status", "fail_count", "warn_count", "slides", "pdf_pages",
                       "renderer", "fails", "warns")}, ensure_ascii=False, indent=2))
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
