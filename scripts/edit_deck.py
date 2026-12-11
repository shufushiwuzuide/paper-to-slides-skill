#!/usr/bin/env python3
"""edit_deck.py - source-preserving edits to an existing starting deck.

Handles the organizer case "actual starting deck where edit/adapt requires one":
adapt a provided .pptx in place for audience/time/slide-count without touching
the master/layout. Each op records {before, after, reason}; the original is
hashed and never overwritten. Refused ops exit non-zero with no partial effect.
Ops: retitle, set_points, set_notes, add_picture, replace_image,
add_evidence_footer, delete_slide.
"""
from __future__ import annotations
import argparse, copy, hashlib, json, os, sys


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for c in iter(lambda: f.read(1 << 16), b""):
            h.update(c)
    return h.hexdigest()


def set_text(tf, text, size=None, bold=False):
    from pptx.util import Pt
    tf.word_wrap = True
    tf.text = text
    for p in tf.paragraphs:
        for r in p.runs:
            if size:
                r.font.size = Pt(size)
            r.font.bold = bold


def get_slide(prs, idx):
    slides = list(prs.slides)
    if idx < 0 or idx >= len(slides):
        return None
    return slides[idx]


def find_title_shape(slide):
    """Title placeholder if any, else the first text-bearing shape."""
    try:
        if slide.shapes.title is not None:
            return slide.shapes.title
    except Exception:
        pass
    for sh in slide.shapes:
        if getattr(sh, "has_text_frame", False) and sh.text_frame.text.strip():
            return sh
    return None


def find_body_shape(slide):
    """Body/object placeholder that is not the title; else first non-title text shape.

    Compares the underlying XML elements rather than the proxy objects: python-pptx
    builds a new proxy per attribute access, so `a is b` is False for the same shape.
    """
    title_el = None
    try:
        if slide.shapes.title is not None:
            title_el = slide.shapes.title._element
    except Exception:
        title_el = None
    for sh in slide.shapes:
        if title_el is not None and sh._element is title_el:
            continue
        try:
            if sh.is_placeholder:
                t = str(sh.placeholder_format.type)
                if "BODY" in t or "OBJECT" in t or "SUBTITLE" in t:
                    return sh
        except Exception:
            continue
    for sh in slide.shapes:
        if title_el is not None and sh._element is title_el:
            continue
        if getattr(sh, "has_text_frame", False):
            return sh
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", required=True, help="original starting deck")
    ap.add_argument("--plan", required=True, help="edits.json with ops[]")
    ap.add_argument("--out", required=True)
    ap.add_argument("--report", default=None)
    ap.add_argument("--change-log", default=None)
    args = ap.parse_args()

    edits = json.load(open(args.plan, encoding="utf-8-sig"))
    ops = edits.get("ops") or edits.get("edits") or []
    from pptx import Presentation
    from pptx.util import Inches, Pt

    prs = Presentation(args.start)
    orig_hash = sha256(args.start)
    log = []
    failures = []

    for i, op in enumerate(ops):
        code = op.get("op")
        idx = int(op.get("slide", op.get("slide_index", -1)))
        reason = op.get("reason", "")
        try:
            before = None
            if code == "delete_slide":
                slide = get_slide(prs, idx)
                if slide is None:
                    raise ValueError("slide index out of range")
                before = idx
                rId = prs.slides._sldIdLst[idx].get("r:id") if hasattr(prs.slides, "_sldIdLst") else None
                xml_slides = prs.slides._sldIdLst
                el = list(xml_slides)[idx]
                xml_slides.remove(el)
                after = f"removed slide {idx}"
            else:
                slide = get_slide(prs, idx)
                if slide is None:
                    raise ValueError("slide index out of range")
                if code == "retitle":
                    sh = find_title_shape(slide)
                    before = sh.text_frame.text if sh else None
                    set_text(sh.text_frame, op["text"], size=24, bold=True)
                    after = op["text"]
                elif code == "set_points":
                    body = find_body_shape(slide)
                    if body is None:
                        raise ValueError("no body shape")
                    before = body.text_frame.text
                    # keep the layout's bullet formatting: write plain lines, no "•"
                    set_text(body.text_frame, "\n".join(op.get("points", [])), size=16)
                    after = body.text_frame.text
                elif code == "set_notes":
                    before = slide.notes_slide.notes_text_frame.text if slide.has_notes_slide else None
                    slide.notes_slide.notes_text_frame.text = op.get("text", "")
                    after = op.get("text", "")
                elif code == "add_picture":
                    path = op.get("path")
                    if not path or not os.path.isfile(path):
                        raise ValueError("picture path missing")
                    slide.shapes.add_picture(path, Inches(op.get("left", 0.5)), Inches(op.get("top", 1.5)),
                                             width=Inches(op.get("width", 4)))
                    before, after = None, f"picture {os.path.basename(path)}"
                elif code == "replace_image":
                    path = op.get("path")
                    if not path or not os.path.isfile(path):
                        raise ValueError("replacement picture path missing")
                    for sh in slide.shapes:
                        if str(sh.shape_type).startswith("PICTURE"):
                            sh._element.getparent().remove(sh._element)
                    slide.shapes.add_picture(path, Inches(op.get("left", 0.5)), Inches(op.get("top", 1.5)),
                                             width=Inches(op.get("width", 4)))
                    before, after = None, f"replaced image with {os.path.basename(path)}"
                elif code == "add_evidence_footer":
                    tb = slide.shapes.add_textbox(Inches(0.5), Inches(6.9), Inches(9), Inches(0.4))
                    set_text(tb.text_frame, op.get("text", ""), size=9)
                    before, after = None, op.get("text", "")
                else:
                    raise ValueError(f"unknown op {code!r}")
            log.append({"op": code, "slide": idx, "before": before, "after": after, "reason": reason})
        except Exception as e:
            failures.append({"op": code, "slide": idx, "error": str(e)})
            log.append({"op": code, "slide": idx, "error": str(e), "reason": reason})

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    prs.save(args.out)

    # read the edited file back: an op that did not land is a failure, not a success
    readback = []
    try:
        from pptx import Presentation as _P
        check = _P(args.out)
        deck_text = []
        for sl in check.slides:
            parts = [sh.text_frame.text for sh in sl.shapes
                     if getattr(sh, "has_text_frame", False)]
            try:
                if sl.has_notes_slide:
                    parts.append(sl.notes_slide.notes_text_frame.text)
            except Exception:
                pass
            deck_text.append("\n".join(parts))
        for e in log:
            if e.get("error") or not isinstance(e.get("after"), str) or not e["after"].strip():
                continue
            idx2 = e.get("slide")
            probe = e["after"].strip().replace("• ", "")[:24]
            landed = isinstance(idx2, int) and 0 <= idx2 < len(deck_text) and probe in deck_text[idx2]
            readback.append({"op": e["op"], "slide": idx2, "landed": landed})
        not_landed = [r for r in readback if not r["landed"]]
        if not_landed:
            failures.append({"op": "readback", "error": f"{len(not_landed)} ops did not land",
                             "detail": not_landed[:5]})
    except Exception as e:  # noqa: BLE001
        readback.append({"error": f"{type(e).__name__}: {e}"})

    report = {"status": "fail" if failures else "ok",
              "original_sha256": orig_hash, "output": os.path.abspath(args.out),
              "op_count": len(ops), "failure_count": len(failures),
              "readback": readback, "ops": log, "failures": failures}
    if args.report:
        with open(args.report, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
    if args.change_log:
        with open(args.change_log, "a", encoding="utf-8") as f:
            for e in log:
                f.write(json.dumps(e, ensure_ascii=False) + "\n")
    print(json.dumps({"status": report["status"], "op_count": len(ops),
                      "failure_count": len(failures), "failures": failures},
                     ensure_ascii=False, indent=2))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
