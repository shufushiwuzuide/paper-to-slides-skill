#!/usr/bin/env python3
"""template_inspect.py - forensic profile of a .pptx template.

Classifies the template as 'skeleton' (design on master/layouts) vs 'manual'
(design drawn on concrete slides: logos, mascots, color blocks, decorative lines)
and reports layouts, placeholders, theme colors, fonts, safe content box, and
existing slides (for a starter deck). Build deck uses this to decide add_slide
vs stencil cloning.
"""
from __future__ import annotations
import argparse, json, os, sys


def _shape_kind(sh):
    from pptx.enum.shapes import MSO_SHAPE_TYPE
    try:
        st = sh.shape_type
        return str(st) if st is not None else "unknown"
    except Exception:
        return "unknown"


def _is_decorative(sh):
    """A shape counts as design decoration if it is a picture, or a non-text
    autoshape (logo/color block/rule) with little or no text."""
    from pptx.enum.shapes import MSO_SHAPE_TYPE
    try:
        if sh.shape_type == MSO_SHAPE_TYPE.PICTURE:
            return True
        if sh.shape_type in (MSO_SHAPE_TYPE.TEXT_BOX, MSO_SHAPE_TYPE.PLACEHOLDER):
            return False
        has_text = getattr(sh, "has_text_frame", False) and bool(sh.text_frame.text.strip())
        return not has_text
    except Exception:
        return False


def read_theme_fonts(prs):
    """Read the theme's major/minor Latin and East-Asian typefaces (real values)."""
    fonts = {"major_latin": None, "minor_latin": None,
             "major_ea": None, "minor_ea": None}
    try:
        import zipfile
        import xml.etree.ElementTree as ET
        part = None
        for rel in prs.slide_masters[0].part.rels.values():
            if str(rel.reltype).endswith("/theme"):
                part = rel.target_part
                break
        if part is None:
            return fonts
        root = ET.fromstring(part.blob)
        ns = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
        for scheme in root.iter("{http://schemas.openxmlformats.org/drawingml/2006/main}fontScheme"):
            for kind in ("majorFont", "minorFont"):
                el = scheme.find(f"a:{kind}", ns)
                if el is None:
                    continue
                latin = el.find("a:latin", ns)
                ea = el.find("a:ea", ns)
                if latin is not None and latin.get("typeface"):
                    fonts[f"{kind[:-4]}_latin"] = latin.get("typeface")
                if ea is not None and ea.get("typeface"):
                    fonts[f"{kind[:-4]}_ea"] = ea.get("typeface")
    except Exception as e:  # noqa: BLE001
        fonts["error"] = f"{type(e).__name__}: {e}"
    return fonts


def installed_font_names():
    """Best-effort list of installed font files' names (fc-list on Linux, registry-free
    directory scan on Windows). Used only to warn, never to change the design."""
    names = set()
    try:
        import glob
        for d in (r"C:\Windows\Fonts", os.path.expanduser("~/.fonts"),
                  "/usr/share/fonts", "/usr/local/share/fonts"):
            if not os.path.isdir(d):
                continue
            for f in glob.glob(os.path.join(d, "**", "*"), recursive=True):
                base = os.path.basename(f)
                if base.lower().endswith((".ttf", ".otf", ".ttc")):
                    names.add(os.path.splitext(base)[0].lower())
    except Exception:
        pass
    return names


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--template", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    from pptx import Presentation
    prs = Presentation(args.template)
    slide_w = prs.slide_width
    slide_h = prs.slide_height

    # theme colors
    theme_colors = []
    try:
        import xml.etree.ElementTree as ET
        theme = prs.slide_masters[0].element
        ns = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
        for e in theme.iter():
            tag = e.tag.split("}")[-1]
            if tag in ("accent1", "accent2", "accent3", "accent4", "accent5", "accent6",
                       "dk1", "lt1", "dk2", "lt2"):
                val = e.find("{http://schemas.openxmlformats.org/drawingml/2006/main}srgbClr")
                if val is not None and val.get("val"):
                    theme_colors.append({"name": tag, "value": val.get("val")})
    except Exception:
        pass

    masters = []
    for mi, m in enumerate(prs.slide_masters):
        layouts = []
        for li, lay in enumerate(m.slide_layouts):
            phs = []
            for ph in lay.placeholders:
                phs.append({"idx": ph.placeholder_format.idx, "type": str(ph.placeholder_format.type),
                            "name": ph.name, "left": ph.left, "top": ph.top,
                            "width": ph.width, "height": ph.height})
            layouts.append({"idx": li, "name": lay.name, "placeholders": phs})
        masters.append({"idx": mi, "layouts": layouts})

    # classify skeleton vs manual: manual = design drawn on concrete slides
    # (pictures/non-text decorative shapes) while master/layouts stay generic.
    existing = []
    for si, s in enumerate(prs.slides):
        shapes = []
        for sh in s.shapes:
            shapes.append({"name": sh.name, "kind": _shape_kind(sh),
                           "has_text": bool(getattr(sh, "has_text_frame", False) and sh.text_frame.text.strip()),
                           "decorative": _is_decorative(sh),
                           "left": sh.left, "top": sh.top, "width": sh.width, "height": sh.height})
        existing.append({"idx": si, "shape_count": len(shapes), "shapes": shapes[:40]})

    concrete_pict = sum(1 for s in existing for sh in s["shapes"] if sh["decorative"])
    concrete_text = sum(1 for s in existing for sh in s["shapes"] if sh["has_text"])
    manual_like = concrete_pict >= 2 and concrete_text <= concrete_pict * 3 and existing
    template_kind = "manual" if manual_like else "skeleton"

    # safe content box: title placeholder area, with footer band reserved
    safe = {"left": 0.06, "top": 0.16, "right": 0.94, "bottom": 0.88}  # fractions of slide
    theme_fonts = read_theme_fonts(prs)
    have = installed_font_names()
    missing_fonts = []
    for slot, name in theme_fonts.items():
        if not isinstance(name, str) or not name:
            continue
        # exact file name match is imperfect (families vs files); only warn on no match
        if have and not any(name.lower().replace(" ", "") in h.replace(" ", "") for h in have):
            missing_fonts.append({"slot": slot, "font": name})
    profile = {
        "kind": template_kind,
        "slide_size": {"width": slide_w, "height": slide_h},
        "theme_colors": theme_colors[:12],
        "masters": masters,
        "existing_slides": existing,
        "safe_content_box": safe,
        "font_audit": {"theme_fonts": theme_fonts,
                       "installed_font_count": len(have),
                       "missing_from_this_machine": missing_fonts,
                       "note": "a missing font is reported, never silently replaced in the deck"},
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(profile, f, ensure_ascii=False, indent=2)
    print(json.dumps({"status": "ok", "kind": template_kind,
                      "layouts": sum(len(m["layouts"]) for m in masters),
                      "existing_slides": len(existing),
                      "concrete_pict": concrete_pict, "concrete_text": concrete_text,
                      "out": os.path.abspath(args.out)}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
