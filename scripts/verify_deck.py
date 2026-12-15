#!/usr/bin/env python3
"""Independently re-read a generated PPTX and verify it against the deck model.

Checks: native pptx package, slide count, title + primary claim per slide,
speaker notes carrying quote/source/locator, and notes being non-repetitive
prose. Reads the actual PPTX (not the model) for the title/notes checks so the
verification is independent of the build inputs. Requires python-pptx.
"""
import argparse
import json
import re
import sys
import zipfile


def is_native_pptx(path):
    try:
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
            return ("[Content_Types].xml" in names and
                    "ppt/presentation.xml" in names and
                    any(n.startswith("ppt/slides/slide") and n.endswith(".xml") for n in names))
    except Exception:
        return False


def notes_from_zip(deck_path, slide_index):
    """Fallback for the stdlib-minimal engine, whose notes XML python-pptx may
    not expose through the notes_slide API. Read the notes text straight from
    the package so verification works for both engines."""
    try:
        with zipfile.ZipFile(deck_path) as z:
            name = "ppt/notesSlides/notesSlide%d.xml" % slide_index
            if name not in z.namelist():
                return ""
            xml = z.read(name).decode("utf-8", "replace")
        return "\n".join(t for t in re.findall(r"<a:t>(.*?)</a:t>", xml, re.S))
    except Exception:
        return ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("model")
    ap.add_argument("deck")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    try:
        from pptx import Presentation
    except ImportError:
        print(json.dumps({"status": "fail",
                          "error": "python-pptx required for verification"}))
        return 2

    with open(args.model, "r", encoding="utf-8-sig") as f:
        model = json.load(f)
    pages = model.get("slides") or []

    checks = []
    failures = 0

    native = is_native_pptx(args.deck)
    checks.append({"status": "pass" if native else "fail", "check": "native_pptx"})
    if not native:
        failures += 1

    try:
        prs = Presentation(args.deck)
    except Exception as e:
        checks.append({"status": "fail", "check": "open_pptx", "error": str(e)})
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump({"status": "fail", "checks": checks, "failures": failures + 1}, f, indent=2)
        print(json.dumps({"status": "fail"}))
        return 1

    slides = list(prs.slides)
    n_actual = len(slides)
    n_expected = len(pages)
    ok_count = n_actual == n_expected
    checks.append({"status": "pass" if ok_count else "fail", "check": "slide_count",
                   "expected": n_expected, "actual": n_actual})
    if not ok_count:
        failures += 1

    for i, (page, slide) in enumerate(zip(pages, slides), start=1):
        sid = page.get("id") or ("s%02d" % i)
        # title (prefer the title placeholder; fall back to the first text shape)
        title_text = ""
        try:
            if slide.shapes.title is not None:
                title_text = slide.shapes.title.text.strip()
        except Exception:
            pass
        all_text = []
        for sh in slide.shapes:
            if sh.has_text_frame:
                all_text.append(sh.text_frame.text.strip())
        if not title_text and all_text:
            title_text = all_text[0].split("\n")[0].strip()
        joined = "\n".join(all_text)
        claim = (page.get("claim") or "").strip()
        has_title = bool(title_text)
        has_claim = bool(claim) and (claim in joined or claim in title_text)
        ok = has_title and has_claim
        checks.append({"status": "pass" if ok else "fail",
                       "check": "title_and_primary_claim", "slide": sid,
                       "has_title": has_title, "has_claim": has_claim})
        if not ok:
            failures += 1

        # notes
        notes = ""
        try:
            notes = slide.notes_slide.notes_text_frame.text
        except Exception:
            pass
        if not notes:
            notes = notes_from_zip(args.deck, i)
        evs = [page.get("claim_evidence")] + [c.get("evidence") for c in (page.get("claims") or []) if c.get("evidence")]
        evs = [e for e in evs if e]
        n_ev = 0
        for e in evs:
            if (e.get("source") or "") in notes and (e.get("locator") or "") in notes and (e.get("quote") or "") in notes:
                n_ev += 1
        ok_ev = n_ev >= 1 if evs else True
        checks.append({"status": "pass" if ok_ev else "fail",
                       "check": "notes_quote_source_locator", "slide": sid,
                       "evidence_items": n_ev})
        if not ok_ev:
            failures += 1

        # notes must not repeat title/claim verbatim, and should be prose-length
        ok_repeat = (title_text not in notes) and (claim not in notes)
        ok_len = len(notes) >= 80
        ok_notes = ok_repeat and ok_len
        checks.append({"status": "pass" if ok_notes else "fail",
                       "check": "notes_not_discrete", "slide": sid,
                       "notes_characters": len(notes),
                       "repeats": not ok_repeat})
        if not ok_notes:
            failures += 1

        # anticipated Q&A must be written into the notes when modeled
        qa = page.get("qa") or []
        if qa:
            ok_qa = all((q.get("question") or "") in notes or (q.get("answer") or "") in notes for q in qa)
            checks.append({"status": "pass" if ok_qa else "fail",
                           "check": "notes_qa", "slide": sid, "qa_items": len(qa)})
            if not ok_qa:
                failures += 1

    report = {"status": "pass" if failures == 0 else "fail", "pptx": args.deck,
              "checks": checks, "failures": failures,
              "checked_slide_ids": [p.get("id") or ("s%02d" % (i + 1)) for i, p in enumerate(pages)],
              "source_boundary": "PPTX structure/evidence placement only; not proof of paper interpretation or actual Office/PDF rendering"}
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps({"status": report["status"], "failures": failures,
                      "n_checks": len(checks), "out": args.out}, ensure_ascii=False))
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
