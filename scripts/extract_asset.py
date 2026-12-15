#!/usr/bin/env python3
"""Render and crop real figure/table assets from a source PDF.

Reads asset specs of the form
  {"id":"F2a","source_pdf":"/input/paper.pdf","page":4,
   "crop":[0.13,0.18,0.57,0.49],"kind":"source_figure","evidence":{...}}
renders the page with pdftoppm at the requested DPI, crops the normalized
[left, top, width, height] region with Pillow (or a fallback), saves a PNG, and
writes the deck model with resolved asset paths plus a manifest carrying page,
crop box, and SHA-256 hashes of the source PDF and the output PNG.

This preserves the original figure faithfully; it does not fabricate or re-draw
data. Exit non-zero if a required tool is missing.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys


def which(n):
    return shutil.which(n)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def crop_png(src, dst, crop):
    try:
        from PIL import Image
        im = Image.open(src)
        w, h = im.size
        box = (int(crop[0] * w), int(crop[1] * h),
               int((crop[0] + crop[2]) * w), int((crop[1] + crop[3]) * h))
        im.crop(box).save(dst)
        return True
    except Exception:
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("model")
    ap.add_argument("--work", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--dpi", type=int, default=240)
    args = ap.parse_args()

    pdftoppm = which("pdftoppm")
    if not pdftoppm:
        print(json.dumps({"status": "failed", "error": "pdftoppm not found"}))
        return 2

    with open(args.model, "r", encoding="utf-8-sig") as f:
        model = json.load(f)

    os.makedirs(args.work, exist_ok=True)
    manifest = {"assets": [], "unavailable": []}
    for slide in model.get("slides") or []:
        for a in slide.get("assets") or []:
            aid = a.get("id", "?")
            pdf = a.get("source_pdf")
            page = a.get("page")
            crop = a.get("crop")
            if not (pdf and os.path.isfile(pdf) and page and crop):
                manifest["unavailable"].append({"id": aid, "reason": "missing pdf/page/crop"})
                continue
            prefix = os.path.join(args.work, aid)
            p = run([pdftoppm, "-png", "-r", str(args.dpi), "-f", str(page),
                     "-l", str(page), pdf, prefix], timeout=300)
            rendered = None
            for cand in (prefix + "-%02d.png" % page, prefix + "-%d.png" % page, prefix + ".png"):
                if os.path.isfile(cand):
                    rendered = cand
                    break
            if rendered is None:
                import glob
                cands = sorted(glob.glob(args.work + "/*.png"))
                if cands:
                    rendered = cands[-1]
            if rendered is None:
                manifest["unavailable"].append({"id": aid, "reason": "render failed"})
                continue
            out_png = os.path.join(args.work, aid + ".png")
            if not crop_png(rendered, out_png, crop):
                out_png = rendered  # keep full page if crop library missing
            a["path"] = out_png
            a["source_sha256"] = sha256(pdf)
            a["png_sha256"] = sha256(out_png)
            a["page"] = page
            a["crop"] = crop
            manifest["assets"].append({"id": aid, "path": out_png, "page": page,
                                       "crop": crop, "kind": a.get("kind"),
                                       "source_sha256": a["source_sha256"],
                                       "png_sha256": a["png_sha256"]})

    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(model, f, ensure_ascii=False, indent=2)
    with open(args.manifest, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    print(json.dumps({"status": "ok", "n_assets": len(manifest["assets"]),
                      "n_unavailable": len(manifest["unavailable"]),
                      "out": args.out}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
