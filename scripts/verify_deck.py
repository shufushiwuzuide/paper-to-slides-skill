#!/usr/bin/env python3
"""verify_deck.py - read the built .pptx BACK and verify it actually contains
what slide_plan.json promised (the read-back gate, analogous to reading glyph
geometry out of an SVG). Re-opens the real file, per slide compares title /
claim / bullets / notes / verbatim numbers against the plan, and reports any
mismatch. A file that opens is not proof it carries the planned content.
"""
from __future__ import annotations
import argparse, json, os, re, sys

NUM_RE = re.compile(r"(?<![\w.])\d+(?:\.\d+)?%?(?!\w)")


def norm(s):
    return re.sub(r"\s+", "", s or "")


def slide_text(slide):
    parts = []
    for sh in slide.shapes:
        if getattr(sh, "has_text_frame", False):
            parts.append(sh.text_frame.text)
    return "\n".join(parts)


def slide_notes(slide):
    try:
        if slide.has_notes_slide:
            return slide.notes_slide.notes_text_frame.text
    except Exception:
        pass
    return ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True)
    ap.add_argument("--pptx", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    plan = json.load(open(args.plan, encoding="utf-8-sig"))
    from pptx import Presentation
    prs = Presentation(args.pptx)

    checks = []
    fails = []

    def chk(code, ok, detail):
        checks.append({"check": code, "status": "pass" if ok else "fail", "detail": detail})
        if not ok:
            fails.append(code)

    slides = plan.get("slides") or []
    chk("slide_count", len(prs.slides) == len(slides),
        f"deck {len(prs.slides)} slides vs plan {len(slides)}")

    for i, s in enumerate(slides):
        cid = s.get("id") or f"s{i+1}"
        if i >= len(prs.slides):
            chk(f"slide_exists[{cid}]", False, "slide missing in deck")
            continue
        slide = prs.slides[i]
        text = norm(slide_text(slide))
        notes = norm(slide_notes(slide))
        title = norm(s.get("title") or "")
        claim = norm(s.get("claim") or "")
        bullets = [norm(b) for b in (s.get("bullets") or [])]

        # title landed (the title IS the on-slide assertion; check its core chars)
        tcore = title[:8] if title else ""
        chk(f"title_landed[{cid}]", bool(tcore) and tcore in text,
            f"title {s.get('title','')[:30]!r} not found in slide text")
        # bullets landed
        missing_b = [b for b in bullets if b and b not in text]
        chk(f"bullets_landed[{cid}]", not missing_b,
            f"{len(missing_b)} bullets missing: {missing_b[:3]}")
        # notes landed + must not re-read the slide. Repeating a technical term is
        # normal in a talk; repeating the title/claim sentence or every bullet is not.
        has_notes = bool(notes)
        chk(f"notes_landed[{cid}]", has_notes, "no speaker notes in deck")
        dup_title = len(title) >= 6 and title in notes
        dup_claim = len(claim) >= 10 and claim in notes
        long_bullets = [b for b in bullets if len(b) >= 6]
        dup_all_bullets = len(long_bullets) >= 2 and all(b in notes for b in long_bullets)
        dup = dup_title or dup_claim or dup_all_bullets
        chk(f"notes_not_verbatim[{cid}]", not dup,
            "notes re-read the slide (title/claim or every bullet)")
        # verbatim numbers: standalone numbers in title+bullets must appear on slide
        nums = set()
        for src in [s.get("title") or ""] + (s.get("bullets") or []):
            nums.update(NUM_RE.findall(src))
        missing_n = [n for n in nums if norm(n) not in text]
        chk(f"numbers_verbatim[{cid}]", not missing_n,
            f"{len(missing_n)} numbers not verbatim on slide: {missing_n[:5]}")

    report = {"status": "fail" if fails else "pass",
              "slides": len(slides), "fail_count": len(fails),
              "fails": fails, "checks": checks}
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps({"status": report["status"], "fail_count": len(fails),
                      "fails": fails[:20]}, ensure_ascii=False, indent=2))
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
