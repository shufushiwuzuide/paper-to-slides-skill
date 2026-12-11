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


def _overlap_ratio(a, b):
    """Intersection area as a fraction of the smaller shape's area."""
    ax0, ay0, ax1, ay1 = a
    bx0, by0, bx1, by1 = b
    ix = max(0, min(ax1, bx1) - max(ax0, bx0))
    iy = max(0, min(ay1, by1) - max(ay0, by0))
    inter = ix * iy
    amin = max(1, (ax1 - ax0) * (ay1 - ay0))
    bmin = max(1, (bx1 - bx0) * (by1 - by0))
    return inter / min(amin, bmin)


def check_geometry(prs, tol=0.35):
    """Every shape inside the slide, and the title must not sit on top of the body."""
    sw, sh = prs.slide_width, prs.slide_height
    out_of_bounds, overlaps = [], []
    for i, slide in enumerate(prs.slides, 1):
        boxes = []
        for sh_shape in slide.shapes:
            try:
                if sh_shape.left is None or sh_shape.top is None:
                    continue
                x0, y0 = sh_shape.left, sh_shape.top
                x1, y1 = x0 + (sh_shape.width or 0), y0 + (sh_shape.height or 0)
            except Exception:
                continue
            # allow a 2% bleed for template decorations
            if x0 < -sw * 0.02 or y0 < -sh * 0.02 or x1 > sw * 1.02 or y1 > sh * 1.02:
                out_of_bounds.append({"slide": i, "shape": sh_shape.name,
                                      "box": [round(v / 914400, 2) for v in (x0, y0, x1, y1)]})
            boxes.append((sh_shape, (x0, y0, x1, y1)))
        # title vs body collision
        title_el = None
        try:
            if slide.shapes.title is not None:
                title_el = slide.shapes.title._element
        except Exception:
            title_el = None
        if title_el is not None:
            tbox = next((b for s2, b in boxes if s2._element is title_el), None)
            if tbox:
                for s2, b in boxes:
                    if s2._element is title_el:
                        continue
                    if not getattr(s2, "has_text_frame", False):
                        continue
                    if not s2.text_frame.text.strip():
                        continue
                    r = _overlap_ratio(tbox, b)
                    if r > tol:
                        overlaps.append({"slide": i, "title_overlaps": s2.name,
                                         "ratio": round(r, 2)})
    return out_of_bounds, overlaps


def check_template_integrity(prs, template_path):
    """Slides must inherit a layout that belongs to this template's masters, and the
    template's masters must survive (a deck rebuilt from blank pages would fail)."""
    if not template_path or not os.path.isfile(template_path):
        return {"checked": False, "reason": "no template given"}
    from pptx import Presentation
    tpl = Presentation(template_path)
    tpl_layout_ids = set()
    for m in tpl.slide_masters:
        for lay in m.slide_layouts:
            tpl_layout_ids.add(lay.name)
    used, missing = [], []
    for i, slide in enumerate(prs.slides, 1):
        name = slide.slide_layout.name if slide.slide_layout is not None else None
        used.append(name)
        if name not in tpl_layout_ids:
            missing.append({"slide": i, "layout": name})
    masters_kept = len(prs.slide_masters) == len(tpl.slide_masters)
    return {"checked": True, "layout_missing": missing, "masters_kept": masters_kept,
            "layouts_used": sorted(set(x for x in used if x))}


def check_density(slides, max_bullets=6, max_bullet_chars=90, max_title_chars=70):
    issues = []
    for i, s in enumerate(slides, 1):
        bullets = s.get("bullets") or []
        if len(bullets) > max_bullets:
            issues.append({"slide": i, "bullet_count": len(bullets)})
        for b in bullets:
            if len(b) > max_bullet_chars:
                issues.append({"slide": i, "bullet_chars": len(b), "text": b[:40]})
        title = s.get("title") or ""
        if len(title) > max_title_chars:
            issues.append({"slide": i, "title_chars": len(title)})
    return issues


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pptx", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--plan", default=None)
    ap.add_argument("--evidence-map", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--template", default=None, help="template the deck must inherit from")
    ap.add_argument("--expected-slides", type=int, default=None)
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

    # gate 3: geometry (out of bounds / title-body collision)
    oob, overlaps = check_geometry(prs)
    chk("geometry_bounds", not oob, f"{len(oob)} shapes outside the slide: {oob[:3]}")
    chk("geometry_no_title_overlap", not overlaps,
        f"title collides with body text on: {overlaps[:3]}")

    # gate 2: template integrity (layout inheritance + masters preserved)
    tinfo = check_template_integrity(prs, args.template)
    if tinfo.get("checked"):
        chk("template_layout_inherited", not tinfo["layout_missing"],
            f"layouts not in template: {tinfo['layout_missing'][:3]}")
        chk("template_masters_preserved", tinfo["masters_kept"],
            f"masters kept={tinfo['masters_kept']}")

    # gate 4: readability / density
    dense = check_density(slides)
    chk("density_readable", not dense, f"over-dense slides: {dense[:3]}", warn_only=True)

    if args.expected_slides is not None:
        chk("slide_count_matches_plan", n_slides == args.expected_slides,
            f"{n_slides} slides vs expected {args.expected_slides}")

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
        "template": tinfo,
        "geometry_out_of_bounds": oob,
        "geometry_overlaps": overlaps,
        "density_issues": dense,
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
