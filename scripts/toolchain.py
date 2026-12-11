#!/usr/bin/env python3
"""toolchain.py - detect the tools the platform actually provides.

The challenge statement says preinstalled tools are listed in
`environment/resources.yaml` (pdf-text-tool, pdf-render-tool, ocr-tool,
office-renderer, font-discovery, scientific-python). This module:

  1. reads that file when present and records which tools it declares;
  2. probes real executables for each job (text / render / png / ocr), trying
     the platform tool name first, then conventional binaries, then Python
     modules;
  3. reports honestly which one was used, so a caller can put it in
     result.json.uncertainty instead of pretending a tool exists.

Every probe is exception-safe: a missing tool degrades, never crashes.
"""
from __future__ import annotations
import json
import os
import shutil
import subprocess
import sys

RESOURCE_PATHS = (
    "/input/environment/resources.yaml",
    "/app/environment/resources.yaml",
    "environment/resources.yaml",
    "../environment/resources.yaml",
)

# job -> (platform tool names, conventional binaries, python modules)
CANDIDATES = {
    "text": (("pdf-text-tool",), ("pdftotext",), ("pymupdf", "pypdf", "pdfplumber", "fitz")),
    "render": (("office-renderer",), ("soffice", "libreoffice", "unoconv"), ()),
    "png": (("pdf-render-tool",), ("pdftoppm", "mutool"), ("pymupdf", "fitz")),
    "ocr": (("ocr-tool",), ("tesseract",), ("pytesseract",)),
    "fonts": (("font-discovery",), ("fc-list",), ()),
}

# absolute locations worth probing when a tool is not on PATH
# entries may contain Windows environment variables; they are expanded at probe time
FALLBACK_PATHS = {
    "text": ("/usr/bin/pdftotext", "/usr/local/bin/pdftotext"),
    "render": (
        "/usr/bin/soffice", "/usr/local/bin/soffice",
        "/usr/lib/libreoffice/program/soffice", "/opt/libreoffice/program/soffice",
        "/opt/office-renderer/office-renderer", "/opt/office-renderer/bin/render",
        "/usr/local/bin/office-renderer",
        r"%PROGRAMFILES%\LibreOffice\program\soffice.exe",
        r"%PROGRAMFILES(X86)%\LibreOffice\program\soffice.exe",
        r"%LOCALAPPDATA%\Programs\LibreOffice\program\soffice.exe",
    ),
    "png": (
        "/usr/bin/pdftoppm", "/usr/local/bin/pdftoppm",
        "/usr/local/bin/pdf-render-tool", "/opt/pdf-renderer/bin/render",
    ),
    "ocr": ("/usr/bin/tesseract", "/usr/local/bin/tesseract", "/usr/local/bin/ocr-tool"),
    "fonts": ("/usr/bin/fc-list",),
}

# environment overrides: OFFICE_RENDERER, PDF_TEXT_TOOL, PDF_RENDER_TOOL, OCR_TOOL
ENV_OVERRIDE = {
    "text": "PDF_TEXT_TOOL",
    "render": "OFFICE_RENDERER",
    "png": "PDF_RENDER_TOOL",
    "ocr": "OCR_TOOL",
}


def read_declared():
    """Return (path, [tool names]) from environment/resources.yaml, best effort."""
    for p in RESOURCE_PATHS:
        if not os.path.isfile(p):
            continue
        names = []
        try:
            with open(p, "r", encoding="utf-8", errors="replace") as f:
                for line in f:
                    s = line.strip()
                    if not s or s.startswith("#"):
                        continue
                    low = s.lower()
                    if low.startswith("- name:") or low.startswith("name:"):
                        names.append(s.split(":", 1)[1].strip().strip("'\""))
                    elif low.startswith("- ") and ":" not in s:
                        names.append(s[2:].strip().strip("'\""))
        except OSError:
            continue
        return os.path.abspath(p), names
    return None, []


def _module_available(name):
    if name in ("fitz", "pymupdf"):
        for m in ("pymupdf", "fitz"):
            try:
                __import__(m)
                return m
            except Exception:
                continue
        return None
    try:
        __import__(name)
        return name
    except Exception:
        return None


def probe(job):
    """Return {'kind': 'binary'|'module'|None, 'name': str|None, 'path': str|None}."""
    platforms, binaries, modules = CANDIDATES[job]

    # 1) explicit environment override wins
    env_name = ENV_OVERRIDE.get(job)
    if env_name and os.environ.get(env_name):
        val = os.environ[env_name]
        if os.path.isfile(val):
            return {"kind": "override", "name": os.path.basename(val), "path": val}
        got = shutil.which(val)
        if got:
            return {"kind": "override", "name": val, "path": got}

    # 2) platform tool name, then conventional binaries, on PATH
    for n in platforms + binaries:
        p = shutil.which(n)
        if p:
            kind = "platform" if n in platforms else "binary"
            return {"kind": kind, "name": n, "path": p}

    # 3) known absolute locations (Windows env vars expanded)
    for p in FALLBACK_PATHS.get(job, ()):
        p = os.path.expandvars(p)
        if os.path.isfile(p):
            return {"kind": "binary", "name": os.path.basename(p), "path": p}

    # 4) Python modules
    for m in modules:
        got = _module_available(m)
        if got:
            return {"kind": "module", "name": got, "path": None}
    return {"kind": None, "name": None, "path": None}


def probe_all():
    declared_path, declared = read_declared()
    out = {"resources_yaml": declared_path, "declared_tools": declared, "jobs": {}}
    for job in CANDIDATES:
        out["jobs"][job] = probe(job)
    return out


def run(cmd, timeout=180):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except Exception as e:  # noqa: BLE001 - degrade honestly
        class R:
            returncode = 1
            stdout = ""
            stderr = f"{type(e).__name__}: {e}"
        return R()


def extract_text(pdf, out_dir, log=None):
    """Extract PDF text. Returns (text, method) or (None, reason)."""
    os.makedirs(out_dir, exist_ok=True)
    txt = os.path.join(out_dir, "raw.txt")
    tc = probe("text")

    def note(msg):
        if log is not None:
            log.append(msg)

    if tc["kind"] in ("platform", "binary", "override"):
        name = tc["name"]
        if name == "pdftotext":
            r = run([tc["path"], "-layout", pdf, txt])
        else:
            # platform tool: try common signatures, keep the first that works
            r = run([tc["path"], "--layout", pdf, txt])
            if r.returncode != 0 or not os.path.isfile(txt):
                r = run([tc["path"], pdf, "-o", txt])
            if r.returncode != 0 or not os.path.isfile(txt):
                r = run([tc["path"], pdf])
                if r.returncode == 0 and r.stdout.strip():
                    with open(txt, "w", encoding="utf-8") as f:
                        f.write(r.stdout)
        if os.path.isfile(txt) and os.path.getsize(txt) > 0:
            note(f"text via {name}")
            return open(txt, encoding="utf-8", errors="replace").read(), name
        note(f"text tool {name} produced nothing (rc={r.returncode})")

    if tc["kind"] == "module":
        m = tc["name"]
        try:
            if m in ("pymupdf", "fitz"):
                import pymupdf as fitz  # type: ignore
                doc = fitz.open(pdf)
                parts = []
                for i, page in enumerate(doc):
                    parts.append(f"\f\n=== PAGE {i + 1} ===\n" + (page.get_text() or ""))
                note("text via pymupdf")
                return "".join(parts), "pymupdf"
            if m == "pypdf":
                from pypdf import PdfReader
                reader = PdfReader(pdf)
                parts = []
                for i, p in enumerate(reader.pages):
                    parts.append(f"\f\n=== PAGE {i + 1} ===\n" + (p.extract_text() or ""))
                note("text via pypdf")
                return "".join(parts), "pypdf"
            if m == "pdfplumber":
                import pdfplumber
                parts = []
                with pdfplumber.open(pdf) as doc:
                    for i, page in enumerate(doc.pages):
                        parts.append(f"\f\n=== PAGE {i + 1} ===\n" + (page.extract_text() or ""))
                note("text via pdfplumber")
                return "".join(parts), "pdfplumber"
        except Exception as e:  # noqa: BLE001
            note(f"module {m} failed: {type(e).__name__}: {e}")

    return None, "no_text_backend"


def render_pdf(pptx, out_dir):
    """Convert PPTX -> PDF. Returns (pdf_path|None, method|None, reason).

    Order: platform office-renderer -> soffice/libreoffice -> PowerPoint COM
    (Windows only). A failure returns None and is reported, never faked.
    """
    os.makedirs(out_dir, exist_ok=True)
    tc = probe("render")
    expected = os.path.join(out_dir, os.path.splitext(os.path.basename(pptx))[0] + ".pdf")
    if tc["kind"] in ("platform", "binary", "override"):
        name = tc["name"]
        run([tc["path"], "--headless", "--convert-to", "pdf", "--outdir", out_dir, pptx], timeout=300)
        if not os.path.isfile(expected):
            # some platform wrappers use a simpler signature
            run([tc["path"], pptx, expected], timeout=300)
        if os.path.isfile(expected) and os.path.getsize(expected) > 0:
            return expected, name, None
        # LibreOffice launcher can hang while the real binary works; try the sibling
        if name.lower().startswith("soffice"):
            sibling = os.path.join(os.path.dirname(tc["path"]), "soffice.bin")
            if os.path.isfile(sibling):
                prof = os.path.join(out_dir, "_lo_profile")
                os.makedirs(prof, exist_ok=True)
                prof_url = "file:///" + prof.replace("\\", "/").lstrip("/")
                run([sibling, f"-env:UserInstallation={prof_url}", "--headless", "--norestore",
                     "--convert-to", "pdf", "--outdir", out_dir, pptx], timeout=300)
                if os.path.isfile(expected) and os.path.getsize(expected) > 0:
                    return expected, "soffice.bin", None
        fallback_reason = f"{name}_failed"
    else:
        fallback_reason = "no_render_tool"

    com_pdf, com_method = render_pdf_com(pptx, out_dir)
    if com_pdf:
        return com_pdf, com_method, None
    return None, None, f"{fallback_reason}; {com_method}"


def render_pdf_com(pptx, out_dir):
    """Windows PowerPoint COM fallback (ppSaveAsPDF=32). Honest on failure."""
    if sys.platform != "win32":
        return None, "com_skipped_non_windows"
    try:
        import win32com.client  # type: ignore
    except Exception:
        return None, "com_pywin32_missing"
    expected = os.path.join(out_dir, os.path.splitext(os.path.basename(pptx))[0] + ".pdf")
    app = None
    try:
        app = win32com.client.Dispatch("PowerPoint.Application")
        pres = app.Presentations.Open(os.path.abspath(pptx), WithWindow=False)
        pres.SaveAs(os.path.abspath(expected), 32)
        pres.Close()
        if os.path.isfile(expected) and os.path.getsize(expected) > 0:
            return expected, "powerpoint_com"
        return None, "com_no_output"
    except Exception as e:  # noqa: BLE001
        return None, f"com_failed:{type(e).__name__}"
    finally:
        if app is not None:
            try:
                app.Quit()
            except Exception:
                pass


def pdf_to_pngs(pdf, out_dir, dpi=120):
    """Rasterize PDF pages. Returns ([png paths], method|None, reason)."""
    pdir = os.path.join(out_dir, "render")
    os.makedirs(pdir, exist_ok=True)
    tc = probe("png")
    if tc["kind"] in ("platform", "binary", "override"):
        name = tc["name"]
        if name == "pdftoppm":
            r = run([tc["path"], "-png", "-r", str(dpi), pdf, os.path.join(pdir, "slide")], timeout=300)
        else:
            r = run([tc["path"], pdf, "--out-dir", pdir, "--dpi", str(dpi)], timeout=300)
            if r.returncode != 0:
                run([tc["path"], pdf, os.path.join(pdir, "slide")], timeout=300)
        pngs = sorted(os.path.join("render", f) for f in os.listdir(pdir) if f.lower().endswith(".png"))
        if pngs:
            return pngs, name, None
        return [], name, f"{name}_produced_no_png"
    if tc["kind"] == "module":
        try:
            import pymupdf as fitz  # type: ignore
            doc = fitz.open(pdf)
            pngs = []
            for i, page in enumerate(doc):
                pix = page.get_pixmap(dpi=dpi)
                rel = os.path.join("render", f"slide-{i + 1:02d}.png")
                pix.save(os.path.join(out_dir, rel))
                pngs.append(rel)
            return pngs, "pymupdf", None
        except Exception as e:  # noqa: BLE001
            return [], "pymupdf", f"pymupdf_png_failed: {type(e).__name__}"
    return [], None, "no_png_tool"


def ocr_pages(png_paths):
    """OCR rendered page images when the text layer is empty. Returns (text, method)."""
    tc = probe("ocr")
    if not png_paths:
        return None, "no_pages_to_ocr"
    parts = []
    if tc["kind"] in ("platform", "binary", "override"):
        for i, p in enumerate(png_paths):
            r = run([tc["path"], p, "stdout"], timeout=180)
            if r.returncode != 0 or not r.stdout.strip():
                r = run([tc["path"], "--image", p], timeout=180)
            if r.returncode == 0 and r.stdout.strip():
                parts.append(f"\f\n=== PAGE {i + 1} ===\n" + r.stdout)
        if parts:
            return "".join(parts), tc["name"]
    elif tc["kind"] == "module":
        try:
            import pytesseract  # type: ignore
            from PIL import Image
            for i, p in enumerate(png_paths):
                parts.append(f"\f\n=== PAGE {i + 1} ===\n" + pytesseract.image_to_string(Image.open(p)))
            return "".join(parts), "pytesseract"
        except Exception:
            pass
    return None, "ocr_unavailable"


def main():
    report = probe_all()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
