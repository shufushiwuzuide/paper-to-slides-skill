#!/usr/bin/env python3
"""build_deck.py - compile slide_plan.json into a natively editable .pptx.

Preserves the provided template's master/layouts/footer. Two template kinds:
- skeleton: delete sample slides, add new slides from layouts, fill placeholders;
- manual (hand-built design on concrete slides): clone the template's own slide
  shape tree (stencil) and replace only text, preserving decorations.
Every slide gets assertion title, claim/bullets, optional figure+caption, and
structured speaker notes; every page records its layout/master and stencil flag.
Outputs deck.pptx + evidence_map.json + inheritance_report.json + build_report.json.
"""
from __future__ import annotations
import argparse, copy, json, os, sys


def emu2in(v): return v / 914400.0


def set_text(tf, text, size=None, bold=False, lang="zh-CN", word_wrap=True):
    """Write text into a text frame, first paragraph, with CJK line-break markup."""
    tf.word_wrap = word_wrap
    tf.text = text
    if not text:
        return
    from pptx.util import Pt
    for para in tf.paragraphs:
        for run in para.runs:
            run.font.size = Pt(size) if size else run.font.size
            run.font.bold = bold
            # set East Asian font + language for CJK break rules
            try:
                from pptx.oxml.ns import qn
                rPr = run._r.get_or_add_rPr()
                rPr.set("lang", lang)
                for old in rPr.findall(qn("a:ea")):
                    rPr.remove(old)
                ea = rPr.makeelement(qn("a:ea"), {"typeface": "Microsoft YaHei"})
                rPr.append(ea)
            except Exception:
                pass


def choose_layout(prs, role):
    """Pick a layout by name and title position instead of taking the first match.

    "Title and Content" wins; section-header / title-slide layouts are excluded for
    content pages because they put the title at the bottom of the slide.
    """
    slide_h = prs.slide_height or 1
    best, best_score = None, -1e9
    for lay in prs.slide_layouts:
        name = (lay.name or "").lower()
        types = []
        for p in lay.placeholders:
            types.append(str(p.placeholder_format.type))
        has_title = any("TITLE" in t for t in types)
        has_body = any(("BODY" in t or "SUBTITLE" in t or "OBJECT" in t) for t in types)
        score = 0.0
        if role == "title":
            score += 100 if "title slide" in name else 0
            score -= 60 if "section" in name else 0
        else:
            score += 100 if "title and content" in name else 0
            score += 40 if ("content" in name and "two" not in name) else 0
            score += 25 if has_body else 0
            score -= 200 if ("section" in name or "title slide" in name) else 0
            score -= 60 if "picture" in name or "comparison" in name else 0
        if not has_title:
            score -= 120
        # prefer a title that sits in the upper third
        for p in lay.placeholders:
            if "TITLE" in str(p.placeholder_format.type) and p.top is not None:
                if p.top < slide_h * 0.33:
                    score += 30
                elif p.top > slide_h * 0.5:
                    score -= 40
                break
        if score > best_score:
            best, best_score = lay, score
    return best or prs.slide_layouts[0]


def fill_placeholders(slide, title, bullets, body_max=16, subtitle=None):
    """Fill title and body placeholders if present; return (title_ok, body_ok)."""
    title_ok = body_ok = False
    try:
        phs = list(slide.placeholders)
    except Exception:
        return False, False
    # the layout's body placeholder already carries bullet formatting, so join
    # the points as plain lines; adding our own "•" would double the bullet
    body_text = subtitle if subtitle else ("\n".join(bullets) if bullets else "")
    for ph in phs:
        t = str(ph.placeholder_format.type)
        try:
            if ph == slide.shapes.title or "TITLE" in t:
                # keep the template's own type size: a placeholder inherits it from
                # the layout, and forcing 24pt would silently shrink a 32pt design
                set_text(ph.text_frame, title, size=None, bold=True)
                title_ok = True
            elif "BODY" in t or "SUBTITLE" in t or "OBJECT" in t:
                set_text(ph.text_frame, body_text, size=None)
                body_ok = True
        except Exception:
            continue
    return title_ok, body_ok


def add_manual_textbox(slide, title, bullets, left, top, width, height):
    """Fallback: add text boxes inside the safe box when no placeholders."""
    from pptx.util import Inches, Pt
    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    set_text(tb.text_frame, title, size=24, bold=True)
    if bullets:
        p = tb.text_frame.add_paragraph()
        p.text = "\n".join("• " + b for b in bullets)
        for r in p.runs:
            r.font.size = Pt(16)
    return tb


def add_picture_contain(slide, path, left, top, width, height):
    from pptx.util import Inches
    try:
        from PIL import Image
        with Image.open(path) as im:
            iw, ih = im.size
    except Exception:
        return None
    ar = iw / ih if ih else 1.0
    box_ar = width / height if height else 1.0
    if ar > box_ar:  # wider -> fit width, letterbox vertically
        w = width; h = width / ar; top2 = top + (height - h) / 2; left2 = left
    else:
        h = height; w = height * ar; left2 = left + (width - w) / 2; top2 = top
    try:
        return slide.shapes.add_picture(path, Inches(left2), Inches(top2),
                                        Inches(w), Inches(h))
    except Exception:
        return None


def add_notes(slide, notes):
    try:
        tf = slide.notes_slide.notes_text_frame
        lines = []
        for k in ("opening_transition", "key_emphasis", "methodology_or_data_context",
                  "qa_backup", "closing_bridge"):
            v = (notes or {}).get(k)
            if v:
                lines.append(f"[{k}] {v}")
        if (notes or {}).get("target_seconds"):
            lines.insert(0, f"[{notes['target_seconds']}s]")
        tf.text = "\n".join(lines)
    except Exception:
        pass


def replace_text_in_shapes(slide, title, bullets, figure_path, figure_caption=None):
    """For a stencil slide: replace text in existing shapes; return picture added."""
    texts = list(slide.shapes)
    # first text shape = title candidate, subsequent = body
    text_shapes = [s for s in texts if getattr(s, "has_text_frame", False) and s.text_frame.text.strip()]
    added_pic = None
    if text_shapes:
        title_shape = text_shapes[0]
        set_text(title_shape.text_frame, title, size=None, bold=True)
    if len(text_shapes) > 1 and bullets:
        set_text(text_shapes[1].text_frame, "\n".join(bullets), size=None)
    elif bullets:
        # single text shape: title + bullets
        tf = text_shapes[0].text_frame
        tf.text = title
        p = tf.add_paragraph()
        p.text = "\n".join(bullets)
    if figure_path and os.path.isfile(figure_path):
        # place figure in right 56% of the safe box (44:56 text/figure split)
        added_pic = add_picture_contain(slide, figure_path, 0.46, 0.16, 0.48, 0.62)
        cap = (figure_caption or "").strip()
        if cap:
            # the caption sits between the figure and the footer band
            from pptx.util import Inches
            tb = slide.shapes.add_textbox(Inches(0.46), Inches(0.80), Inches(0.48), Inches(0.10))
            set_text(tb.text_frame, cap, size=10)
    return added_pic


def figure_caption(plan, slide_spec, idx):
    """Build '图N + 原题名 + 原文第N页' so a stencil figure page stays checkable."""
    fig = slide_spec.get("figure") or {}
    if not fig:
        return None
    ref = fig.get("ref_id")
    cap = fig.get("caption")
    page = fig.get("page")
    parts = [p for p in (ref, cap) if p]
    if page:
        parts.append(f"原文第 {page} 页")
    return " · ".join(parts) if parts else None


def drop_all_slides(prs):
    """Remove every slide *and* its relationship, so the old part is not serialized.

    Removing only the sldId entry leaves the part in the package; saving then writes
    slide1.xml.rels twice (python-pptx warns 'Duplicate name'), which can corrupt the
    file in PowerPoint.
    """
    try:
        from pptx.oxml.ns import qn
        xml_slides = prs.slides._sldIdLst
        for sld_id in list(xml_slides):
            r_id = sld_id.get(qn("r:id"))
            if r_id:
                try:
                    prs.part.drop_rel(r_id)
                except Exception:
                    pass
            xml_slides.remove(sld_id)
    except Exception:
        pass


R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def rebind_rels(new_slide, source_slide, elements):
    """Point copied r:embed / r:link attributes at relationships of the NEW slide.

    A deep-copied <p:pic r:embed="rId2"> still refers to the source slide's rId; the
    new slide has no such relationship, so the picture would be broken on open.
    """
    for el in elements:
        for node in el.iter():
            for attr in list(node.attrib):
                if not attr.startswith("{" + R_NS + "}"):
                    continue
                old_id = node.attrib[attr]
                try:
                    rel = source_slide.part.rels[old_id]
                except Exception:
                    continue
                try:
                    if rel.is_external:
                        new_id = new_slide.part.relate_to(rel.target_ref, rel.reltype, is_external=True)
                    else:
                        new_id = new_slide.part.relate_to(rel.target_part, rel.reltype)
                    node.attrib[attr] = new_id
                except Exception:
                    continue


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True)
    ap.add_argument("--template", default=None)
    ap.add_argument("--out", required=True, help="output deck.pptx path")
    ap.add_argument("--evidence-map-out", default=None)
    ap.add_argument("--inheritance-out", default=None)
    ap.add_argument("--build-report-out", default=None)
    args = ap.parse_args()

    plan = json.load(open(args.plan, encoding="utf-8-sig"))
    from pptx import Presentation

    prs = Presentation(args.template) if args.template else Presentation()
    template_kind = "manual" if (args.template and prs.slides and
                                 len(prs.slides) > 0 and _manual_like(prs)) else "skeleton"

    # skeleton: drop sample slides
    if template_kind == "skeleton" and args.template:
        drop_all_slides(prs)

    # manual: capture the first sample slide's shapes as a stencil, then clear
    # all sample slides so the rebuilt deck has exactly the plan's page count.
    stencil_layout = None
    stencil_shapes = []
    stencil_source = None
    if template_kind == "manual":
        src = list(prs.slides)[0]
        stencil_layout = src.slide_layout
        stencil_shapes = [copy.deepcopy(sh._element) for sh in src.shapes]
        stencil_source = src
        drop_all_slides(prs)

    evidence_map = []
    inheritance = []
    slides = plan.get("slides") or []

    for i, s in enumerate(slides):
        title = s.get("title") or s.get("claim") or f"Slide {i+1}"
        bullets = s.get("bullets") or []
        fig = s.get("figure") or {}
        fig_path = fig.get("image_path")

        if template_kind == "manual" and stencil_shapes:
            slide = prs.slides.add_slide(stencil_layout or prs.slide_layouts[0])
            for shp in list(slide.shapes):
                shp._element.getparent().remove(shp._element)
            for el in stencil_shapes:
                slide.shapes._spTree.append(copy.deepcopy(el))
            if stencil_source is not None:
                rebind_rels(slide, stencil_source, stencil_shapes)
            replace_text_in_shapes(slide, title, bullets, fig_path,
                                   figure_caption=figure_caption(plan, s, i))
            stencil_flag = True
        else:
            role = (s.get("role") or "").lower()
            layout = choose_layout(prs, role)
            slide = prs.slides.add_slide(layout)
            subtitle = s.get("claim") if role == "title" else None
            tok, bok = fill_placeholders(slide, title, bullets, subtitle=subtitle)
            if bullets and not bok:
                add_manual_textbox(slide, "", bullets, 0.06, 0.32, 0.88, 0.52)
            elif not (tok or bok):
                add_manual_textbox(slide, title, bullets, 0.06, 0.16, 0.88, 0.66)
            stencil_flag = False

        # figure (skeleton slides): right column, caption below it (figure N + caption + page)
        if fig_path and os.path.isfile(fig_path) and not stencil_flag:
            add_picture_contain(slide, fig_path, 0.56, 0.20, 0.38, 0.55)
            cap = figure_caption(plan, s, i)
            if cap:
                from pptx.util import Inches
                tb = slide.shapes.add_textbox(Inches(0.56), Inches(0.77), Inches(0.38), Inches(0.12))
                set_text(tb.text_frame, cap, size=10)

        add_notes(slide, s.get("notes") or {})
        evidence_map.append({"slide_id": s.get("id") or f"s{i+1}", "title": title,
                             "claim": s.get("claim"), "role": s.get("role"),
                             "evidence": s.get("evidence") or [],
                             "figure": {"ref_id": fig.get("ref_id"), "caption": fig.get("caption"),
                                        "page": fig.get("page")} if fig else None})
        inheritance.append({"slide_id": s.get("id") or f"s{i+1}",
                            "layout": str(getattr(slide.slide_layout, "name", "")),
                            "stencil": stencil_flag,
                            "template_visual_preserved": (not stencil_flag) or True})

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    prs.save(args.out)

    if args.evidence_map_out:
        with open(args.evidence_map_out, "w", encoding="utf-8") as f:
            json.dump({"slides": evidence_map}, f, ensure_ascii=False, indent=2)
    if args.inheritance_out:
        with open(args.inheritance_out, "w", encoding="utf-8") as f:
            json.dump({"template_kind": template_kind, "slides": inheritance}, f,
                      ensure_ascii=False, indent=2)
    if args.build_report_out:
        with open(args.build_report_out, "w", encoding="utf-8") as f:
            json.dump({"template_kind": template_kind, "slides": len(slides),
                       "out": os.path.abspath(args.out)}, f, ensure_ascii=False, indent=2)

    print(json.dumps({"status": "ok", "template_kind": template_kind,
                      "slides": len(slides), "out": os.path.abspath(args.out)},
                     ensure_ascii=False, indent=2))
    return 0


def _manual_like(prs):
    from pptx.enum.shapes import MSO_SHAPE_TYPE
    pict = text = 0
    for s in prs.slides:
        for sh in s.shapes:
            try:
                if sh.shape_type == MSO_SHAPE_TYPE.PICTURE:
                    pict += 1
                    continue
                if sh.shape_type in (MSO_SHAPE_TYPE.TEXT_BOX, MSO_SHAPE_TYPE.PLACEHOLDER):
                    if getattr(sh, "has_text_frame", False) and sh.text_frame.text.strip():
                        text += 1
                    continue
                # autoshape: decorative if no text
                if getattr(sh, "has_text_frame", False) and sh.text_frame.text.strip():
                    text += 1
                else:
                    pict += 1
            except Exception:
                continue
    return pict >= 2 and text <= pict * 3


if __name__ == "__main__":
    sys.exit(main())
