#!/usr/bin/env python3
"""Parse a research-paper PDF into a structured, evidence-traceable JSON.

Design goals:
  * exact strings, not normalized values (numbers are never re-typed or rounded);
  * every extracted item carries its source location (section / page / context);
  * deterministic and self-contained: uses pdftotext first, PyMuPDF as an
    optional enhancement for embedded-image extraction, and reports clearly
    when a source cannot be read.

Exit code 0 on success, non-zero on hard failure. Writes one JSON file.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import unicodedata


# --------------------------------------------------------------------------
# text extraction
# --------------------------------------------------------------------------
def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def extract_text_pdftotext(pdf):
    # -layout keeps columns/indentation, which makes section and caption lines
    # more reliable than raw mode.
    for args in (["-layout"], ["-raw"]):
        p = run(["pdftotext", *args, pdf, "-"])
        if p.returncode == 0 and p.stdout.strip():
            return p.stdout
    return None


def extract_text_fitz(pdf):
    try:
        import fitz  # PyMuPDF
    except Exception:
        return None
    doc = fitz.open(pdf)
    parts = []
    for page in doc:
        parts.append(page.get_text("text"))
    doc.close()
    return "\n".join(parts)


def extract_text(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".md", ".txt", ".text"):
        for enc in ("utf-8-sig", "utf-8", "latin-1"):
            try:
                with open(path, "r", encoding=enc) as f:
                    txt = f.read()
                if txt.strip():
                    return txt, "plain:" + enc
            except (UnicodeDecodeError, LookupError):
                continue
    txt = extract_text_pdftotext(path)
    method = "pdftotext"
    if txt is None:
        txt = extract_text_fitz(path)
        method = "fitz"
    if txt is None or not txt.strip():
        raise RuntimeError("could not extract text from %s" % path)
    return txt, method


def page_numbered_text(text):
    """Split text into pages using form-feed separators; fall back to one page."""
    pages = text.split("\f")
    pages = [p for p in pages if p.strip()]
    return pages if len(pages) > 1 else [text]


# --------------------------------------------------------------------------
# section parsing
# --------------------------------------------------------------------------
SECTION_HEAD = re.compile(
    r"^\s*(?:"
    r"(?:abstract|introduction|background|related work|methods?|materials?\s*and\s*methods"
    r"|methodology|results?(?:\s*and\s*discussions?)?|discussions?|conclusions?|"
    r"experimental|implementation|evaluation|limitations?|acknowledg|references|appendix)"
    r"|(?:[0-9]{1,3}(?:\.[0-9]{1,3})*\.?\s+\S+)"
    r"|(?:[IVX]{1,5}\.\s+\S+)"
    r")\s*$",
    re.IGNORECASE,
)


def parse_sections(text):
    """Split text into ordered (heading, body) sections with start offsets."""
    lines = text.splitlines()
    sections = []
    current = {"heading": "Preamble", "body": [], "start_line": 0}
    for i, line in enumerate(lines):
        s = line.strip()
        if not s:
            continue
        if SECTION_HEAD.match(line) and len(s) < 120:
            if current["body"] or current["heading"] != "Preamble":
                sections.append(current)
            current = {"heading": s, "body": [], "start_line": i}
        else:
            current["body"].append(s)
    if current["body"] or current["heading"] != "Preamble":
        sections.append(current)
    for sec in sections:
        sec["text"] = "\n".join(sec["body"]).strip()
        sec["n_words"] = len(sec["text"].split())
    return sections


# --------------------------------------------------------------------------
# captions (figures and tables)
# --------------------------------------------------------------------------
FIG_CAP = re.compile(
    r"^\s*(?:Fig(?:ure)?\.?\s*(\d+[a-zA-Z]?)|图\s*(\d+[a-zA-Z]?))\b",
    re.IGNORECASE,
)
TBL_CAP = re.compile(
    r"^\s*(?:Table\.?\s*(\d+[a-zA-Z]?)|表\s*(\d+[a-zA-Z]?))\b",
    re.IGNORECASE,
)


def _caption_id(m):
    return (m.group(1) or m.group(2) or "").strip()


def find_captions(pages):
    figures = []
    tables = []
    for pno, page in enumerate(pages, start=1):
        for line in page.splitlines():
            s = line.strip()
            m = FIG_CAP.match(s)
            if m and len(s) < 500:
                figures.append({"id": _caption_id(m), "caption": s, "page": pno})
                continue
            m = TBL_CAP.match(s)
            if m and len(s) < 500:
                tables.append({"id": _caption_id(m), "caption": s, "page": pno})
    return figures, tables


# --------------------------------------------------------------------------
# numbers (exact strings, never normalized)
# --------------------------------------------------------------------------
# A numeric token: digits with thousands separators, decimal point, exponent,
# or Unicode superscript exponent (10⁻⁴ / 10⁻⁶). Percent and sign captured in
# context, not merged into the value, so the stored value is verbatim.
NUM = re.compile(r"[0-9][0-9,]*(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?|10[⁻⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺]+")
UNIT = re.compile(r"[%‰μµ×x±]|\b(?:nm|μm|um|mm|cm|m|km|s|ms|μs|ns|min|h|Hz|kHz|MHz|GHz|"
                  r"V|mV|μV|eV|keV|MeV|GeV|A|mA|nA|W|mW|K|C|F|M|G|T|dB|mol|M\b|L|mL|g|mg|kg|"
                  r"Pa|bar|Torr|J|N|deg|°)\b")


def _norm_ctx(s):
    return unicodedata.normalize("NFKC", s)


def find_numbers(text):
    """Return exact numeric tokens with a short context window and location."""
    out = []
    lines = text.splitlines()
    for lno, line in enumerate(lines):
        for m in NUM.finditer(line):
            tok = m.group(0)
            # extend context to include a trailing unit / percent / uncertainty
            ctx_start = max(0, m.start() - 40)
            ctx_end = min(len(line), m.end() + 24)
            ctx = line[ctx_start:ctx_end].strip()
            # skip page numbers in isolation (single short integers on their own line)
            if len(line.strip()) == len(tok) and re.fullmatch(r"\d{1,3}", tok):
                continue
            out.append({
                "value": tok,
                "context": ctx,
                "line": lno + 1,
                "norm_value": _norm_ctx(tok),
            })
    return out


# --------------------------------------------------------------------------
# equations (display math heuristics)
# --------------------------------------------------------------------------
EQ_RE = re.compile(r"^\s*(?:\((\d+)\)|\[(\d+)\])?\s*$")


def find_equations(lines):
    eqs = []
    for lno, line in enumerate(lines):
        s = line.strip()
        # heuristic: line contains heavy math and a trailing equation number
        if len(s) > 6 and re.search(r"[=<>≤≥≈±∑∏∫√]", s) and re.search(r"\(\d+\)\s*$", s):
            eqs.append({"line": lno + 1, "text": s})
    return eqs


# --------------------------------------------------------------------------
# embedded image extraction (optional; PyMuPDF)
# --------------------------------------------------------------------------
def extract_images(pdf, out_dir):
    try:
        import fitz
    except Exception:
        return {"status": "unavailable", "reason": "PyMuPDF not installed", "images": []}
    os.makedirs(out_dir, exist_ok=True)
    doc = fitz.open(pdf)
    images = []
    for pno, page in enumerate(doc, start=1):
        for idx, img in enumerate(page.get_images(full=True)):
            xref = img[0]
            try:
                pix = fitz.Pixmap(doc, xref)
                if pix.n - pix.alpha >= 4:
                    pix = fitz.Pixmap(fitz.csRGB, pix)
                path = os.path.join(out_dir, "p%02d_img%02d.png" % (pno, idx))
                pix.save(path)
                images.append({"page": pno, "index": idx, "path": path,
                               "w": pix.width, "h": pix.height})
                pix = None
            except Exception:
                continue
    doc.close()
    return {"status": "ok", "images": images}


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--extract-images-dir", default=None,
                    help="optional dir to write embedded figure images")
    args = ap.parse_args()

    text, method = extract_text(args.pdf)
    pages = page_numbered_text(text)
    sections = parse_sections(text)
    figures, tables = find_captions(pages)
    numbers = find_numbers(text)
    equations = find_equations(text.splitlines())

    # title heuristic: first non-empty short line before the abstract/first section
    title = ""
    authors = ""
    first_lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if first_lines:
        title = first_lines[0]
    for ln in first_lines[1:8]:
        if re.search(r"@|\buniversity\b|\blaboratory\b|\bdepartment\b|[\u4e00-\u9fff]{2,}", ln, re.IGNORECASE) and len(ln) < 160:
            authors = ln
            break

    images = {}
    if args.extract_images_dir:
        images = extract_images(args.pdf, args.extract_images_dir)

    result = {
        "source": os.path.abspath(args.pdf),
        "text_method": method,
        "n_pages": len(pages),
        "title": title,
        "authors": authors,
        "sections": sections,
        "figures": figures,
        "tables": tables,
        "numbers": numbers,
        "equations": equations,
        "images": images,
        "warnings": [],
    }
    if method == "fitz":
        result["warnings"].append("pdftotext unavailable; used PyMuPDF text extraction")
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(json.dumps({
        "status": "ok",
        "out": args.out,
        "n_pages": len(pages),
        "n_sections": len(sections),
        "n_figures": len(figures),
        "n_tables": len(tables),
        "n_numbers": len(numbers),
        "n_equations": len(equations),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
