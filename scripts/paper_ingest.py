#!/usr/bin/env python3
"""paper_ingest.py - extract paper text + evidence assets from a real paper file.

Never assumes a pre-parsed answer layer. Text is taken from the tool the platform
provides (pdf-text-tool / pdftotext / PyMuPDF / pypdf, in that order, see
toolchain.py). When the text layer is empty or garbled (a scanned PDF), the pages
are rasterized and read with the platform ocr-tool instead of giving up, and the
degradation is recorded so the caller can put it in result.json.uncertainty.

Outputs:
  paper_text.json        page -> lines, plus method/degradation record
  evidence_catalog.json  embedded images + rendered page PNGs
  toolchain_report.json  which tools were actually available/used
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

PAGE_MARK = "=== PAGE "


def parse_blocks(text):
    """Split into page -> lines. Handles form-feed separators (pdftotext, PyMuPDF)
    and the '=== PAGE n ===' markers, and drops the marker lines themselves."""
    pages = {}
    if not text:
        return pages
    if "\f" in text:
        pageno = 0
        for chunk in text.split("\f"):
            lines = []
            for l in chunk.split("\n"):
                if l.strip().startswith(PAGE_MARK) and l.strip().endswith("==="):
                    continue
                if l.strip():
                    lines.append(l)
            if lines:
                pageno += 1
                pages[pageno] = lines
        return pages
    cur = 0
    for line in text.split("\n"):
        s = line.strip()
        if s.startswith(PAGE_MARK) and s.endswith("==="):
            try:
                cur = int(s.split()[2])
            except (ValueError, IndexError):
                cur += 1
            pages.setdefault(cur, [])
            continue
        pages.setdefault(cur if cur else 1, []).append(line)
    return {k: v for k, v in pages.items() if v}


def extract_images(pdf, out_dir):
    """Embedded raster images via pypdf, if available. Never invents figures."""
    imgs = []
    try:
        from pypdf import PdfReader
    except Exception:
        try:
            import pymupdf as fitz  # type: ignore
            doc = fitz.open(pdf)
            os.makedirs(out_dir, exist_ok=True)
            for pi, page in enumerate(doc):
                for ii, info in enumerate(page.get_images(full=True)):
                    xref = info[0]
                    pix = fitz.Pixmap(doc, xref)
                    if pix.n > 4:
                        pix = fitz.Pixmap(fitz.csRGB, pix)
                    if pix.width < 40 or pix.height < 40:
                        continue
                    path = os.path.join(out_dir, f"page{pi + 1}_{ii}.png")
                    pix.save(path)
                    imgs.append({"page": pi + 1, "path": os.path.abspath(path)})
            return imgs
        except Exception:
            return []
    try:
        reader = PdfReader(pdf)
        os.makedirs(out_dir, exist_ok=True)
        for pi, page in enumerate(reader.pages):
            try:
                res = getattr(page, "images", None) or []
            except Exception:
                continue
            for ii, im in enumerate(res):
                try:
                    data = im.data
                    if len(data) < 3000:  # skip tiny repeated logos
                        continue
                    ext = os.path.splitext(im.name or "")[1] or ".png"
                    path = os.path.join(out_dir, f"page{pi + 1}_{ii}{ext}")
                    with open(path, "wb") as f:
                        f.write(data)
                    imgs.append({"page": pi + 1, "path": os.path.abspath(path),
                                 "bytes": len(data), "name": im.name})
                except Exception:
                    continue
    except Exception:
        pass
    return imgs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True, help="paper PDF/DOCX/TXT/MD")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--ocr-dpi", type=int, default=200)
    args = ap.parse_args()
    os.makedirs(args.out_dir, exist_ok=True)

    log = []
    ext = os.path.splitext(args.input)[1].lower()
    method = "none"
    text = ""
    degradation = []

    if ext == ".pdf":
        text, method = toolchain.extract_text(args.input, args.out_dir, log)
        if not text:
            text = ""
    elif ext in (".txt", ".md"):
        text = open(args.input, encoding="utf-8", errors="replace").read()
        method = "text"
    elif ext == ".docx":
        try:
            from docx import Document
            text = "\n".join(p.text for p in Document(args.input).paragraphs)
            method = "docx"
        except Exception as e:  # noqa: BLE001
            degradation.append({"item": "docx_read", "reason": f"{type(e).__name__}: {e}"})
    elif ext == ".tex":
        text = open(args.input, encoding="utf-8", errors="replace").read()
        method = "latex"

    pages = parse_blocks(text)

    # scanned / low-text PDF -> rasterize and OCR with the platform ocr-tool
    if ext == ".pdf":
        n_chars = sum(len(" ".join(v)) for v in pages.values())
        sparse = (not pages) or n_chars < 200 * max(1, len(pages))
        if sparse:
            log.append(f"sparse text layer ({n_chars} chars over {len(pages)} pages) -> OCR attempt")
            pngs_abs, png_method, png_reason = toolchain.pdf_to_pngs(
                args.input, args.out_dir, dpi=args.ocr_dpi)
            if pngs_abs:
                abs_pngs = [p if os.path.isabs(p) else os.path.join(args.out_dir, p) for p in pngs_abs]
                ocr_text, ocr_method = toolchain.ocr_pages(abs_pngs)
                if ocr_text:
                    text, method = ocr_text, f"ocr:{ocr_method}"
                    pages = parse_blocks(text)
                    degradation.append({"item": "scanned_pdf_likely",
                                        "reason": f"text layer sparse; recovered with {ocr_method}"})
                else:
                    degradation.append({"item": "scanned_pdf_likely",
                                        "reason": f"text layer sparse and OCR unavailable ({png_reason})"})
            else:
                degradation.append({"item": "scanned_pdf_likely",
                                    "reason": f"text layer sparse; rasterize failed ({png_reason})"})

    paper_text = {
        "path": os.path.abspath(args.input),
        "method": method,
        "pages": {str(k): v for k, v in pages.items()},
        "raw": text,
        "degradation": degradation,
        "log": log,
    }

    images = extract_images(args.input, os.path.join(args.out_dir, "images")) if ext == ".pdf" else []
    rendered = []
    if ext == ".pdf":
        rel, rmethod, rreason = toolchain.pdf_to_pngs(args.input, os.path.join(args.out_dir, "pages"), dpi=110)
        rendered = [p if os.path.isabs(p) else os.path.join(args.out_dir, "pages", p) for p in rel]

    catalog = {
        "figures": images,
        "rendered_pages": rendered,
        "note": ("figure/table ref_ids are resolved by the Agent from the captions in "
                 "paper_text; raw extractions must be matched to captions, never guessed. "
                 "A vector schematic that cannot be cropped is replaced by an explicitly "
                 "labelled placeholder and recorded in the deviation report."),
    }

    with open(os.path.join(args.out_dir, "paper_text.json"), "w", encoding="utf-8") as f:
        json.dump(paper_text, f, ensure_ascii=False, indent=2)
    with open(os.path.join(args.out_dir, "evidence_catalog.json"), "w", encoding="utf-8") as f:
        json.dump(catalog, f, ensure_ascii=False, indent=2)
    tc_report = toolchain.probe_all()
    tc_report["log"] = log
    with open(os.path.join(args.out_dir, "toolchain_report.json"), "w", encoding="utf-8") as f:
        json.dump(tc_report, f, ensure_ascii=False, indent=2)

    print(json.dumps({"status": "ok", "method": method, "pages": len(pages),
                      "images": len(images), "rendered": len(rendered),
                      "degradation": degradation,
                      "paper_text": os.path.abspath(os.path.join(args.out_dir, "paper_text.json")),
                      "catalog": os.path.abspath(os.path.join(args.out_dir, "evidence_catalog.json"))},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
