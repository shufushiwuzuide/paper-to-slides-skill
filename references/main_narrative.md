# Main narrative extraction: from paper narrative to slide narrative

A paper is a continuous argument the reader can re-read; a deck is page-level.
The conversion is a structural rewrite, not a paragraph cut-and-paste. This
reference gives the Agent the skeleton it must fill, so the deck states the
paper's own contribution rather than mirroring its section order.

## The narrative skeleton (always derive in this order)

1. **Research question** — the specific question the paper answers, in one
   sentence. Distinguish it from the field's motivation.
2. **Gap / why now** — what prior work left open, and only as far as the paper
   states it.
3. **Approach in one line** — the method or idea, not the protocol detail.
4. **Key evidence** — one claim per decisive figure/table/experiment, each with
   its own `claim_evidence` (quote/locator/source). This is the body.
5. **Conclusion** — what the evidence supports, at the strength the paper
   states it.
6. **Limitation** — the boundary the paper itself states (a defense/review
   audience needs it on the page, not deferred to an appendix).

The deck's `narrative_arc` and page roles must follow this skeleton, not the
paper's table of contents. A paper with six results figures does not become six
result slides: it becomes question → approach → the 2–3 decisive findings →
limitation → takeaway, with non-decisive figures as backup pages.

## Main claim vs supporting detail

- A **main claim** is a conclusion the paper's own argument depends on. It gets
  its own page.
- A **supporting detail** (control, replicate, secondary panel) goes into the
  same page's `claims[]` or a backup page, never a headline of its own.
- Every page has exactly one `claim`; if a page carries two unrelated findings,
  split it or demote one.

## Figure/table citation alignment (the "张冠李戴" failure)

- Cite `Fig N` / `Table N` only if the paper's caption list (from
  `parse_paper.py`) actually contains that number. A slide that says "Fig 3"
  when the paper's figure 3 is a different result is a wrong claim, not a typo.
- The claim's `evidence.locator` must carry the exact figure/table number and
  the section/page where the paper states it.
- A schematic is not experimental data: if a figure is a cartoon, label it
  `schematic` and never present it as a measured result.
- Numbers and units are copied verbatim from `paper.json`; the talk never
  re-types, rounds, or re-derives them.

## Page budget from audience and time

1 slide ≈ 45–75 s. Allocate background → question → approach → findings →
limitation → takeaway; cut in this order: extra references, a second method
page, a corroborating (non-decisive) result, then the weakest subsidiary
result. A 12-minute talk is ~12–18 content slides, not 30.

## What "主线成立" is not

- Not the abstract pasted onto the title slide.
- Not a slide per paper section.
- Not a chronological list of everything the paper did.
- Not conclusions stronger than the paper's own wording.
