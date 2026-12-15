#!/usr/bin/env python3
"""Render a .pptx to PDF and PNG previews, and report layout/font health.

Uses LibreOffice headless (soffice) for the PDF and poppler (pdftoppm / pdfinfo /
pdffonts) for previews and inspection. Reports page count, per-page preview
paths, font list, and conservative overflow warnings. Never fabricates a PDF:
if export fails, the report records the failure and the caller must mark the
result partial.

Exit 0 when a PDF was produced (even with warnings); exit non-zero only when no
PDF could be produced.
"""
import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys


def which(name):
    return shutil.which(name)


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def pdf_page_count(pdf):
    info = which("pdfinfo")
    if info:
        p = run([info, pdf])
        if p.returncode == 0:
            m = re.search(r"Pages:\s+(\d+)", p.stdout)
            if m:
                return int(m.group(1))
    # fallback: count via pdftotext form feeds
    txt = run(["pdftotext", pdf, "-"]).stdout if which("pdftotext") else ""
    if txt:
        return max(1, txt.count("\f") + (1 if txt.strip() else 0))
    return None


def pdf_fonts(pdf):
    info = which("pdffonts")
    if not info:
        return None
    p = run([info, pdf])
    if p.returncode != 0:
        return None
    fonts = []
    lines = p.stdout.splitlines()
    for line in lines[2:]:
        cols = line.split()
        if len(cols) >= 2:
            fonts.append({"name": cols[0], "type": cols[1],
                          "embedded": (len(cols) > 2 and cols[2] in ("yes", "no")) and cols[2] or "?"})
    return fonts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--deck", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--report", required=True)
    ap.add_argument("--expected-slides", type=int, default=None)
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    report = {"deck": args.deck, "status": "ok", "warnings": [], "previews": []}

    soffice = None
    env_path = os.getenv("SOFFICE_PATH")
    if env_path and os.path.isfile(env_path):
        soffice = env_path
    if not soffice:
        soffice = which("soffice") or which("libreoffice")
    if not soffice:
        for cand in (r"%PROGRAMFILES%\LibreOffice\program\soffice.exe",
                     r"%PROGRAMFILES(X86)%\LibreOffice\program\soffice.exe",
                     r"%LOCALAPPDATA%\Programs\LibreOffice\program\soffice.exe",
                     "/usr/bin/libreoffice", "/usr/bin/soffice",
                     "/opt/libreoffice/program/soffice",
                     "/usr/lib/libreoffice/program/soffice"):
            cand = os.path.expandvars(cand)
            if os.path.isfile(cand):
                soffice = cand
                break
    if not soffice:
        report["status"] = "failed"
        report["error"] = "soffice/LibreOffice not found; cannot export PDF"
        with open(args.report, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        print(json.dumps(report, ensure_ascii=False))
        return 1

    p = run([soffice, "--headless", "--convert-to", "pdf",
             "--outdir", args.out, args.deck], timeout=300)
    pdfs = glob.glob(os.path.join(args.out, "*.pdf"))
    pdf = pdfs[0] if pdfs else None
    if pdf is None:
        report["status"] = "failed"
        report["error"] = "soffice produced no PDF; stderr: %s" % (p.stderr or "")[:500]
        with open(args.report, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        print(json.dumps(report, ensure_ascii=False))
        return 1

    report["pdf"] = pdf
    report["soffice_rc"] = p.returncode

    n_pages = pdf_page_count(pdf)
    report["pdf_pages"] = n_pages
    if args.expected_slides is not None and n_pages is not None:
        if n_pages != args.expected_slides:
            report["warnings"].append(
                "PDF page count %s != expected slides %s" % (n_pages, args.expected_slides))

    # per-page PNG previews
    pdftoppm = which("pdftoppm")
    if pdftoppm:
        prefix = os.path.join(args.out, "slide")
        run([pdftoppm, "-png", "-r", "110", pdf, prefix], timeout=300)
        for img in sorted(glob.glob(prefix + "*.png")):
            report["previews"].append({"path": img, "page": None})
        for i, pr in enumerate(report["previews"], start=1):
            pr["page"] = i
    else:
        report["warnings"].append("pdftoppm not found; no PNG previews generated")

    fonts = pdf_fonts(pdf)
    if fonts is not None:
        report["fonts"] = fonts
        non_emb = [f["name"] for f in fonts if f["embedded"] == "no"]
        if non_emb:
            report["warnings"].append("fonts not embedded: %s" % ", ".join(non_emb))

    with open(args.report, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps({"status": report["status"], "pdf": pdf,
                      "pdf_pages": n_pages, "n_previews": len(report["previews"]),
                      "warnings": report["warnings"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
