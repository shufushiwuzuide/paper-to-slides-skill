#!/usr/bin/env python3
"""Apply surgical edits to an existing .pptx deck and log a per-slide diff.

Edits are limited to slide-level content (titles, bullets, notes, pictures,
slide deletion). The master and layouts are never modified, so the template is
preserved and other slides are untouched. Every operation records
{before, after, reason} so multi-round iteration stays comparable and rollback
is possible.

Requires python-pptx (editing raw OOXML without it is not supported). Exit
non-zero if python-pptx is missing or an operation fails.

edit_plan.json format:
  {"operations": [
     {"op":"set_title","slide":1,"text":"...","reason":"..."},
     {"op":"set_points","slide":2,"points":["...","..."],"reason":"..."},
     {"op":"set_notes","slide":2,"notes":"...","reason":"..."},
     {"op":"add_picture","slide":3,"image":"fig.png","left":0.60,"top":0.18,
      "width":0.36,"reason":"..."},
     {"op":"delete_slide","slide":5,"reason":"..."}
  ]}
left/top/width are fractions of slide width/height (0..1); height auto from
image aspect ratio when omitted.
"""
import argparse
import json
import os
import subprocess
import sys
import time

BODY = 1
SUBTITLE = 3


def require_pptx():
    try:
        import pptx  # noqa: F401
        return
    except ImportError:
        pass
    try:
        subprocess.run([sys.executable, "-m", "pip", "install", "--quiet",
                        "python-pptx"], check=False, timeout=120)
        import pptx  # noqa: F401
        return
    except Exception:
        raise RuntimeError("python-pptx is required for deck editing and could not be installed")


def snapshot(slide):
    txts = []
    for sh in slide.shapes:
        if sh.has_text_frame:
            t = sh.text_frame.text.strip()
            if t:
                txts.append(t)
    return txts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", required=True)
    ap.add_argument("--plan", required=True)
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--change-log", default=None,
                    help="append change records to this JSONL file")
    args = ap.parse_args()

    require_pptx()
    from pptx import Presentation
    from pptx.util import Inches

    with open(args.plan, "r", encoding="utf-8-sig") as f:
        plan = json.load(f)
    ops = plan.get("operations") or []

    prs = Presentation(args.start)
    W, H = prs.slide_width, prs.slide_height
    edits = []
    slides = list(prs.slides)
    for op in ops:
        kind = op.get("op")
        if kind == "retitle":
            kind = "set_title"  # alias: retitle edits the title placeholder
        idx = int(op.get("slide", 0))
        reason = op.get("reason") or ""
        rec = {"op": kind, "slide": idx, "reason": reason, "before": None, "after": None}
        try:
            if kind == "delete_slide":
                if 1 <= idx <= len(slides):
                    rec["before"] = {"title": (slides[idx - 1].shapes.title.text
                                               if slides[idx - 1].shapes.title else "")}
                    rId = slides[idx - 1].element.getparent().index(
                        slides[idx - 1].element)
                    prs.slides._sldIdLst.remove(
                        prs.slides._sldIdLst[rId])
                    slides = list(prs.slides)
                    rec["after"] = None
                else:
                    rec["error"] = "slide index out of range"
                edits.append(rec)
                continue

            if not (1 <= idx <= len(slides)):
                rec["error"] = "slide index out of range"
                edits.append(rec)
                continue
            slide = slides[idx - 1]
            rec["before"] = snapshot(slide)

            if kind == "set_title":
                slide.shapes.title.text = op["text"]
            elif kind == "set_subtitle":
                for ph in slide.placeholders:
                    if ph.placeholder_format.type == SUBTITLE:
                        ph.text = op["text"]
                        break
            elif kind == "set_points":
                for ph in slide.placeholders:
                    if ph.placeholder_format.type == BODY:
                        ph.text_frame.text = "\n".join(op["points"])
                        ph.text_frame.word_wrap = True
                        break
            elif kind == "set_notes":
                slide.notes_slide.notes_text_frame.text = op["notes"]
            elif kind == "add_picture":
                left = int(op.get("left", 0.60) * W)
                top = int(op.get("top", 0.18) * H)
                width = int(op.get("width", 0.36) * W)
                if "height" in op:
                    height = int(op["height"] * H)
                    slide.shapes.add_picture(op["image"], left, top, width, height)
                else:
                    slide.shapes.add_picture(op["image"], left, top, width=width)
            elif kind == "replace_image":
                # replace an existing picture shape by name; keep its geometry
                target = op.get("shape_name")
                done = False
                for sh in slide.shapes:
                    if sh.shape_type == 13 and (target is None or sh.name == target):
                        pic = sh._element
                        left, top = sh.left, sh.top
                        w, h = sh.width, sh.height
                        sp = pic.getparent()
                        sp.remove(pic)
                        slide.shapes.add_picture(op["image"], left, top, width=w, height=h)
                        done = True
                        break
                if not done:
                    rec["error"] = "picture shape not found: %s" % target
                    edits.append(rec)
                    continue
            elif kind == "add_evidence_footer":
                box = slide.shapes.add_textbox(int(W * 0.05), int(H * 0.93),
                                               int(W * 0.90), int(H * 0.06))
                box.text_frame.text = op["text"]
            elif kind == "set_style":
                target = op.get("shape_name")
                applied = False
                for sh in slide.shapes:
                    if sh.has_text_frame and (target is None or sh.name == target):
                        for p in sh.text_frame.paragraphs:
                            for r in p.runs:
                                if "font_size_pt" in op:
                                    from pptx.util import Pt
                                    r.font.size = Pt(op["font_size_pt"])
                                if "font_name" in op:
                                    r.font.name = op["font_name"]
                                if "font_color" in op:
                                    from pptx.dml.color import RGBColor
                                    r.font.color.rgb = RGBColor.from_string(op["font_color"])
                        applied = True
                if not applied:
                    rec["error"] = "text shape not found: %s" % target
                    edits.append(rec)
                    continue
            else:
                rec["error"] = "unknown op: %s" % kind
                edits.append(rec)
                continue
            rec["after"] = snapshot(slide)
        except Exception as e:
            rec["error"] = str(e)
        edits.append(rec)

    prs.save(args.out)

    manifest = {
        "deck": args.out, "start": args.start, "engine": "python-pptx-edit",
        "n_operations": len(ops), "edits": edits,
    }
    with open(args.manifest, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    if args.change_log:
        with open(args.change_log, "a", encoding="utf-8") as f:
            for e in edits:
                e = dict(e)
                e["ts"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                f.write(json.dumps(e, ensure_ascii=False) + "\n")

    n_err = sum(1 for e in edits if e.get("error"))
    print(json.dumps({"status": "ok" if n_err == 0 else "partial",
                      "n_operations": len(ops), "n_errors": n_err,
                      "out": args.out}, ensure_ascii=False))
    return 0 if n_err == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
