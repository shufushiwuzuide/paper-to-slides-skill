#!/usr/bin/env python3
"""Build an editable .pptx deck from a deck model (source-bound-academic-presentation/1.0).

Primary path uses python-pptx to fill the template's layouts/placeholders: the
master, theme, fonts, and footers are preserved. Each slide gets:
  * title -> title placeholder
  * primary claim -> first body paragraph (bold)
  * supporting claims -> following body paragraphs (quantitative claims render
    their verbatim display + unit)
  * native table (when the model has one)
  * figure assets (source_figure/schematic/equation images)
  * speaker notes -> non-repetitive prose (transition/emphasis/backup/limits)
    plus a source block (eid + source + locator + verbatim quote)
  * a concise source footer

Fallback (no python-pptx and it cannot be installed): a minimal but valid PPTX
from the same model using only the standard library; template fidelity is then
recorded as a limitation. The slide_manifest.json is the per-page gold standard.

Exit non-zero on hard failure.
"""
import argparse
import json
import os
import subprocess
import sys

PLACEHOLDER = {"title": 0, "body": 1, "ctrTitle": 2, "subTitle": 3,
               "pic": 14, "obj": 8, "ftr": 6, "sldNum": 5}

ROLE_LAYOUT_PREFS = {
    "title": ["Title Slide", "Title", "Title Only"],
    "section": ["Section Header", "Title Only"],
    "problem": ["Title and Content", "Title Only"],
    "method": ["Title and Content", "Two Content", "Title Only"],
    "results": ["Title and Content", "Two Content", "Title Only"],
    "conclusion": ["Title and Content", "Section Header", "Title Only"],
    "limitations": ["Title and Content", "Title Only"],
    "evidence": ["Picture with Caption", "Title and Content", "Two Content", "Title Only"],
    "references": ["Title and Content", "Title Only"],
}


def load_model(path):
    with open(path, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def try_import_pptx():
    try:
        import pptx  # noqa: F401
        return True
    except ImportError:
        pass
    try:
        subprocess.run([sys.executable, "-m", "pip", "install", "--quiet",
                        "python-pptx"], check=False, timeout=120)
        import pptx  # noqa: F401
        return True
    except Exception:
        return False


# --------------------------------------------------------------------------
# helpers (schema-aware)
# --------------------------------------------------------------------------
def claim_text(c):
    """Render a supporting claim as a short, verbatim bullet."""
    if c.get("kind") == "quantitative" and c.get("display"):
        label = c.get("label")
        unit = c.get("unit")
        return " ".join(x for x in [label + ":" if label else None, c["display"], unit] if x)
    return c.get("text") or c.get("display") or ""


def compose_notes(page):
    """Speaker notes = non-repetitive prose + evidence strength + source block +
    anticipated Q&A. Never copies the slide title/claim/bullets verbatim."""
    n = page.get("notes") or {}
    parts = []
    for key in ("transition", "emphasis", "backup", "limits"):
        v = (n.get(key) or "").strip()
        if v:
            parts.append(v)
    strength = page.get("evidence_strength")
    if strength:
        parts.append("Evidence strength: %s" % strength)
    evs = []
    ce = page.get("claim_evidence")
    if ce:
        evs.append((page.get("evidence_id") or "P", ce))
    for c in page.get("claims") or []:
        e = c.get("evidence")
        if e:
            evs.append((c.get("eid") or "E", e))
    if evs:
        parts.append("Sources:")
        for eid, e in evs:
            src = e.get("source", "")
            loc = e.get("locator", "")
            q = e.get("quote", "")
            parts.append('- %s · %s · %s · "%s"' % (eid, src, loc, q))
    qa = page.get("qa") or []
    if qa:
        parts.append("Anticipated questions:")
        for q in qa:
            parts.append("- %s: %s" % (q.get("question") or "", q.get("answer") or ""))
            if q.get("backup_page"):
                parts.append("  (citable page: %s)" % q["backup_page"])
    return "\n".join(parts)


def source_footer_text(page):
    ce = page.get("claim_evidence")
    if not ce:
        return ""
    return "Source: %s · %s" % (ce.get("source", ""), ce.get("locator", ""))


# --------------------------------------------------------------------------
# python-pptx path
# --------------------------------------------------------------------------
def choose_layout(prs, page):
    layouts = prs.slide_layouts
    pref = page.get("template_layout")
    if pref:
        for lay in layouts:
            if lay.name == pref:
                return lay
    role = (page.get("role") or "content").lower()
    for name in ROLE_LAYOUT_PREFS.get(role, ["Title and Content"]):
        for lay in layouts:
            if lay.name == name:
                return lay
    for lay in layouts:
        if any(ph.placeholder_format.type == PLACEHOLDER["body"] for ph in lay.placeholders):
            return lay
    return layouts[0]


def fill_body(slide, page):
    points = []
    if page.get("claim"):
        points.append(("claim", page["claim"]))
    for c in page.get("claims") or []:
        t = claim_text(c)
        if t:
            points.append(("claim_item", t))
    if not points:
        return
    for ph in slide.placeholders:
        if ph.placeholder_format.type == PLACEHOLDER["body"]:
            tf = ph.text_frame
            tf.word_wrap = True
            tf.clear()
            for i, (kind, text) in enumerate(points):
                p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
                run = p.add_run()
                run.text = text
                if kind == "claim":
                    run.font.bold = True
            break


def add_table(slide, tbl, W, H):
    rows = tbl.get("rows") or []
    cols = tbl.get("columns") or []
    if not cols or not rows:
        return False
    from pptx.util import Inches, Pt
    ncols = len(cols)
    nrows = len(rows) + 1
    gfx = slide.shapes.add_table(nrows, ncols, int(W * 0.08), int(H * 0.28),
                                 int(W * 0.84), int(H * 0.5))
    table = gfx.table
    for j, cname in enumerate(cols):
        table.cell(0, j).text = str(cname)
    for i, row in enumerate(rows, start=1):
        cells = row.get("cells") or []
        for j in range(ncols):
            table.cell(i, j).text = str(cells[j]) if j < len(cells) else ""
    return True


def place_assets(slide, page, W, H):
    placed = []
    assets = page.get("assets") or []
    pic_ph = None
    for ph in slide.placeholders:
        if ph.placeholder_format.type == PLACEHOLDER["pic"]:
            pic_ph = ph
            break
    for a in assets:
        img = a.get("path")
        if not img or not os.path.isfile(img):
            continue
        if pic_ph is not None:
            try:
                pic_ph.insert_picture(img)
                placed.append(img)
                pic_ph = None
                continue
            except Exception:
                pass
        from pptx.util import Inches
        slide.shapes.add_picture(img, int(W * 0.60), int(H * 0.18),
                                 width=int(W * 0.36))
        placed.append(img)
    return placed


def add_source_footer(slide, text, W, H):
    if not text:
        return False
    from pptx.util import Inches, Pt
    box = slide.shapes.add_textbox(int(W * 0.05), int(H * 0.93), int(W * 0.90), int(H * 0.06))
    tf = box.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    run = p.add_run()
    run.text = text
    run.font.size = Pt(11)
    return True


def build_with_pptx(model, template, out, manifest_path):
    from pptx import Presentation
    prs = Presentation(template)
    W, H = prs.slide_width, prs.slide_height
    pages = model.get("slides") or []
    manifest = {"deck": out, "engine": "python-pptx", "template": template,
                "schema": model.get("schema"), "pages": []}
    for i, page in enumerate(pages, start=1):
        layout = choose_layout(prs, page)
        slide = prs.slides.add_slide(layout)
        title = page.get("title") or page.get("claim") or ""
        if title:
            try:
                slide.shapes.title.text = title
            except Exception:
                pass
        fill_body(slide, page)
        sub = page.get("claim") if page.get("role") == "title" else None
        if sub:
            for ph in slide.placeholders:
                if ph.placeholder_format.type == PLACEHOLDER["subTitle"]:
                    ph.text = sub
                    break
        has_table = add_table(slide, page.get("table") or {}, W, H)
        placed = place_assets(slide, page, W, H)
        footer = source_footer_text(page)
        add_source_footer(slide, footer, W, H)
        notes = compose_notes(page)
        if notes:
            try:
                slide.notes_slide.notes_text_frame.text = notes
            except Exception:
                pass
        manifest["pages"].append({
            "slide": i, "id": page.get("id"), "role": page.get("role"),
            "title": title, "claim": page.get("claim"),
            "evidence_strength": page.get("evidence_strength"),
            "claims": [claim_text(c) for c in (page.get("claims") or [])],
            "evidence": [page.get("claim_evidence")] + [c.get("evidence") for c in (page.get("claims") or []) if c.get("evidence")],
            "table": has_table,
            "assets": page.get("assets") or [],
            "assets_placed": placed,
            "qa": page.get("qa") or [],
            "notes": notes,
            "source_footer": footer,
            "layout_used": layout.name,
        })
    prs.save(out)
    return manifest


# --------------------------------------------------------------------------
# minimal stdlib fallback
# --------------------------------------------------------------------------
_XML_ESCAPES = {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&apos;"}


def esc(s):
    return "".join(_XML_ESCAPES.get(c, c) for c in str(s))


def _content_types(n):
    ov = []
    for i in range(1, n + 1):
        ov.append('<Override PartName="/ppt/slides/slide%d.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>' % i)
        ov.append('<Override PartName="/ppt/notesSlides/notesSlide%d.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.notesSlide+xml"/>' % i)
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>'
            '<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/>'
            '<Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/>'
            '<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>'
            '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
            '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>'
            + "".join(ov) + "</Types>")


def _root_rels():
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
            '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>'
            '</Relationships>')


def _presentation_xml(n):
    ids = "".join('<p:sldId id="%d" r:id="rId%d"/>' % (255 + i, i + 2) for i in range(n))
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<p:presentation xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
            'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
            '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>'
            '<p:sldIdLst>' + ids + '</p:sldIdLst>'
            '<p:sldSz cx="12192000" cy="6858000" type="screen16x9"/>'
            '<p:notesSz cx="6858000" cy="9144000"/>'
            '</p:presentation>')


def _presentation_rels(n):
    rels = ['<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="slideMasters/slideMaster1.xml"/>']
    for i in range(n):
        rels.append('<Relationship Id="rId%d" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide%d.xml"/>' % (i + 2, i + 1))
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            + "".join(rels) + "</Relationships>")


def _master_xml():
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<p:sldMaster xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
            'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
            '<p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
            '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
            '<p:sp><p:nvSpPr><p:cNvPr id="2" name="Title Placeholder 1"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr><p:ph type="title"/></p:nvPr></p:nvSpPr>'
            '<p:spPr/><p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:t/></a:r></a:p></p:txBody></p:sp>'
            '<p:sp><p:nvSpPr><p:cNvPr id="3" name="Body Placeholder 2"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr><p:ph type="body" idx="1"/></p:nvPr></p:nvSpPr>'
            '<p:spPr/><p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:t/></a:r></a:p></p:txBody></p:sp>'
            '</p:spTree></p:cSld>'
            '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
            '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst>'
            '<p:txStyles><p:titleStyle/><p:bodyStyle/><p:otherStyle/></p:txStyles></p:sldMaster>')


def _master_rels():
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="../theme/theme1.xml"/>'
            '</Relationships>')


def _layout_xml():
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<p:sldLayout xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
            'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" type="obj" preserve="1">'
            '<p:cSld name="Blank"><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
            '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr></p:spTree></p:cSld>'
            '<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>')


def _layout_rels():
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="../slideMasters/slideMaster1.xml"/>'
            '</Relationships>')


def _theme_xml():
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="Minimal">'
            '<a:themeElements><a:clrScheme name="Minimal"><a:dk1><a:srgbClr val="000000"/></a:dk1>'
            '<a:lt1><a:srgbClr val="FFFFFF"/></a:lt1><a:dk2><a:srgbClr val="1F3864"/></a:dk2>'
            '<a:lt2><a:srgbClr val="EEECE1"/></a:lt2>'
            '<a:accent1><a:srgbClr val="2E74B5"/></a:accent1><a:accent2><a:srgbClr val="C00000"/></a:accent2>'
            '<a:accent3><a:srgbClr val="70AD47"/></a:accent3><a:accent4><a:srgbClr val="7030A0"/></a:accent4>'
            '<a:accent5><a:srgbClr val="FFC000"/></a:accent5><a:accent6><a:srgbClr val="4472C4"/></a:accent6>'
            '<a:hlink><a:srgbClr val="0563C1"/></a:hlink><a:folHlink><a:srgbClr val="954F72"/></a:folHlink>'
            '</a:clrScheme><a:fontScheme name="Minimal"><a:majorFont><a:latin typeface="Calibri"/></a:majorFont>'
            '<a:minorFont><a:latin typeface="Calibri"/></a:minorFont></a:fontScheme>'
            '<a:fmtScheme name="Minimal"><a:fillStyleLst/><a:lnStyleLst/><a:effectStyleLst/><a:bgFillStyleLst/></a:fmtScheme>'
            '</a:themeElements></a:theme>')


def _shape_xml(shape_id, name, x, y, cx, cy, text_lines, bold_first=False, font_size=1800):
    paras = []
    for j, line in enumerate(text_lines):
        bold = ' b="1"' if (bold_first and j == 0) else ""
        sz = ' sz="%d"' % font_size
        paras.append('<a:p><a:r><a:rPr lang="en-US" dirty="0"%s%s/><a:t>%s</a:t></a:r></a:p>' % (bold, sz, esc(line)))
    head = ('<p:sp><p:nvSpPr><p:cNvPr id="%d" name="%s"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr>'
            '<p:spPr><a:xfrm><a:off x="%d" y="%d"/><a:ext cx="%d" cy="%d"/></a:xfrm>'
            '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>'
            '<p:txBody><a:bodyPr wrap="square" rtlCol="0"><a:normAutofit/></a:bodyPr>'
            '<a:lstStyle/><a:txBodyPr/>') % (shape_id, esc(name), x, y, cx, cy)
    return head + "".join(paras) + '</p:txBody></p:sp>'


def _slide_xml(idx, page):
    title = page.get("title") or page.get("claim") or ""
    body = []
    if page.get("claim"):
        body.append(page["claim"])
    for c in page.get("claims") or []:
        t = claim_text(c)
        if t:
            body.append(t)
    shapes = [_shape_xml(2, "Title", 457200, 274638, 11277600, 1028700, [title], bold_first=True, font_size=2800)]
    if body:
        shapes.append(_shape_xml(3, "Body", 685800, 1600200, 8229600, 4686300, body, bold_first=True, font_size=1800))
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
            'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
            '<p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
            '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
            + "".join(shapes) + "</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>")


def _slide_rels(idx):
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/notesSlide" Target="../notesSlides/notesSlide%d.xml"/>'
            '</Relationships>') % idx


def _notes_xml(idx, notes):
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<p:notes xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
            'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
            '<p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
            '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
            + _shape_xml(2, "Notes", 685800, 685800, 5486400, 7772400, [notes], font_size=1400)
            + "</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:notes>")


def _core_xml():
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
            'xmlns:dcmitype="http://purl.org/dc/dcmitype/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"/>')


def _app_xml():
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties" '
            'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes"/>')


def build_minimal(model, out, manifest_path):
    import zipfile
    pages = model.get("slides") or []
    n = len(pages)
    entries = {
        "[Content_Types].xml": _content_types(n),
        "_rels/.rels": _root_rels(),
        "ppt/presentation.xml": _presentation_xml(n),
        "ppt/_rels/presentation.xml.rels": _presentation_rels(n),
        "ppt/slideMasters/slideMaster1.xml": _master_xml(),
        "ppt/slideMasters/_rels/slideMaster1.xml.rels": _master_rels(),
        "ppt/slideLayouts/slideLayout1.xml": _layout_xml(),
        "ppt/slideLayouts/_rels/slideLayout1.xml.rels": _layout_rels(),
        "ppt/theme/theme1.xml": _theme_xml(),
        "docProps/core.xml": _core_xml(),
        "docProps/app.xml": _app_xml(),
    }
    manifest = {"deck": out, "engine": "stdlib-minimal", "template": None, "pages": []}
    for i, page in enumerate(pages, start=1):
        entries["ppt/slides/slide%d.xml" % i] = _slide_xml(i, page)
        entries["ppt/slides/_rels/slide%d.xml.rels" % i] = _slide_rels(i)
        notes = compose_notes(page)
        entries["ppt/notesSlides/notesSlide%d.xml" % i] = _notes_xml(i, notes)
        manifest["pages"].append({
            "slide": i, "id": page.get("id"), "role": page.get("role"),
            "title": page.get("title") or page.get("claim"),
            "claim": page.get("claim"),
            "evidence_strength": page.get("evidence_strength"),
            "claims": [claim_text(c) for c in (page.get("claims") or [])],
            "evidence": [page.get("claim_evidence")] + [c.get("evidence") for c in (page.get("claims") or []) if c.get("evidence")],
            "table": False, "assets": [], "assets_placed": [],
            "qa": page.get("qa") or [],
            "notes": notes, "source_footer": "",
            "layout_used": "Blank (minimal fallback)",
        })
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in entries.items():
            z.writestr(name, data)
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    return manifest


# --------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("model")
    ap.add_argument("--template", default=None)
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--manifest", required=True)
    args = ap.parse_args()

    model = load_model(args.model)
    manifest = None
    engine = "stdlib-minimal"
    limitation = None
    if args.template and os.path.isfile(args.template) and try_import_pptx():
        try:
            manifest = build_with_pptx(model, args.template, args.out, args.manifest)
            engine = "python-pptx"
        except Exception as e:
            limitation = "python-pptx build failed (%s); fell back to minimal builder" % e
    elif args.template and not try_import_pptx():
        limitation = "python-pptx unavailable; used stdlib minimal builder (template not applied)"

    if manifest is None:
        manifest = build_minimal(model, args.out, args.manifest)

    if limitation:
        manifest["limitations"] = [limitation]

    with open(args.manifest, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    print(json.dumps({"status": "ok", "engine": engine, "out": args.out,
                      "n_slides": len(manifest["pages"]),
                      "limitations": manifest.get("limitations", [])}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
