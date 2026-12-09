#!/usr/bin/env python3
"""Inspect an editable .pptx template (or starting deck) without modifying it.

Reports slide size, layouts with their placeholder geometry, theme colors/fonts,
and — for a starting deck — existing slides. Used by the planning step so the
Agent can choose the right layout for each page role and never edits the master.

Primary: python-pptx. Fallback: zipfile + XML read-only (limited).
"""
import argparse
import json
import re
import sys
import zipfile

PLACEHOLDER_KINDS = {
    0: "title", 1: "body", 2: "ctrTitle", 3: "subTitle", 4: "dt", 5: "sldNum",
    6: "ftr", 7: "hdr", 8: "obj", 9: "chart", 10: "tbl", 11: "clipArt",
    12: "dgm", 13: "media", 14: "pic", 15: "orgChart", 16: "clipArt2",
}


def inspect_pptx(path):
    from pptx import Presentation
    from pptx.util import Emu
    prs = Presentation(path)
    W, H = prs.slide_width, prs.slide_height
    layouts = []
    for li, layout in enumerate(prs.slide_layouts):
        phs = []
        for ph in layout.placeholders:
            phs.append({
                "idx": ph.placeholder_format.idx,
                "type": ph.placeholder_format.type,
                "kind": PLACEHOLDER_KINDS.get(ph.placeholder_format.type, "?"),
                "name": ph.name,
                "left": Emu(ph.left).emu if ph.left is not None else None,
                "top": Emu(ph.top).emu if ph.top is not None else None,
                "width": Emu(ph.width).emu if ph.width is not None else None,
                "height": Emu(ph.height).emu if ph.height is not None else None,
            })
        layouts.append({"index": li, "name": layout.name, "placeholders": phs})
    theme = None
    try:
        theme = prs.slide_masters[0].element.getparent()
    except Exception:
        theme = None
    slides = []
    for si, slide in enumerate(prs.slides, start=1):
        slides.append({
            "index": si,
            "layout": slide.slide_layout.name,
            "n_shapes": len(slide.shapes),
        })
    return {
        "engine": "python-pptx",
        "slide_width": Emu(W).emu,
        "slide_height": Emu(H).emu,
        "slide_size_in": [Emu(W).inches, Emu(H).inches],
        "n_layouts": len(layouts),
        "layouts": layouts,
        "n_slides": len(slides),
        "slides": slides,
    }


def inspect_zip(path):
    """Fallback: read layout names and dimensions from raw XML."""
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if n.startswith("ppt/slideLayouts/slideLayout") and n.endswith(".xml")]
        pres = [n for n in z.namelist() if n == "ppt/presentation.xml"]
        size = None
        if pres:
            xml = z.read(pres[0]).decode("utf-8", "ignore")
            m = re.search(r'sldSz[^>]*cx="(\d+)"[^>]*cy="(\d+)"', xml)
            if m:
                size = [int(m.group(1)), int(m.group(2))]
        layouts = []
        for n in sorted(names):
            xml = z.read(n).decode("utf-8", "ignore")
            nm = re.search(r'name="([^"]+)"', xml)
            phs = len(re.findall(r"<p:ph[^>]*type=", xml))
            layouts.append({"name": nm.group(1) if nm else n, "placeholders": phs})
        return {"engine": "zipfile", "slide_size": size, "layouts": layouts,
                "n_layouts": len(layouts), "n_slides": None}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("template")
    ap.add_argument("-o", "--out", required=True)
    args = ap.parse_args()
    try:
        import pptx  # noqa: F401
        result = inspect_pptx(args.template)
    except Exception as e:
        try:
            result = inspect_zip(args.template)
            result["python_pptx_error"] = str(e)
            result["warning"] = ("python-pptx unavailable; layout geometry limited. "
                                 "Install python-pptx for full placeholder geometry.")
        except Exception as e2:
            print(json.dumps({"status": "error", "error": str(e2)}))
            return 2
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(json.dumps({"status": "ok", "engine": result.get("engine"),
                      "n_layouts": result.get("n_layouts"),
                      "n_slides": result.get("n_slides"),
                      "out": args.out}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
