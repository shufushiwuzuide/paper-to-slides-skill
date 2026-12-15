# Output contract and honest result.json

This is the contract between the Skill run and the verifier. `write_result.py`
implements it; this file explains the fields and the honesty rules.

## Where the contract comes from

At execution time `/input/case.json` carries the case id and an `output_contract`
(key may also be `outputContract`, `output`, or `output_schema`). `result.json` must
contain `case_id` plus **every field the contract names**. `write_result.py`:

- reads the contract and echoes it under `output_contract`;
- fills any contract field it can map to a computed artifact;
- sets unmapped contract fields to the contract's own spec/default (or `null`), and
  records that a field was not computable in `uncertainty`;
- if no contract is found, writes the standard fields below and sets
  `status: partial` with an explanatory uncertainty entry.

## Standard result fields

- `case_id` — the case identifier from `case.json`.
- `status` — `complete` (deck + PDF + previews produced, no blocking limitation),
  `partial` (produced but with identified limits), `failed` (no editable deck).
- `sources` — every input file actually read, with its role and path.
- `uncertainty` — a list of *specific* items: what could not be determined and why.
  Keep it empty when there is nothing to flag; do not pad it.
- `change_records` — the version/edit log: what changed, on which page, before/after,
  and why. This is what makes rollback and cross-version comparison possible.
- `deliverables` — paths and counts for the editable deck, rendered PDF, per-page
  previews, the evidence map (`slide_manifest.json`), the deck model, the
  verification report, the model check, and the render report.
- `presentation` — the deck summary: `goal`, `audience`, `duration_minutes`,
  `narrative_arc`, `qa_appendix`, and `pages`.
- `presentation.pages` — the page-level evidence map: per page, `id`, `role`,
  `title`, `claim`, `evidence_strength`, `claim_evidence` (quote/locator/source),
  supporting `claims[]` (each with `evidence` and optional `evidence_strength`),
  `table`, `assets[]`, `qa[]`, and `notes` (prose + source block + Q&A).
- `limitations` — build/render limitations (template not applied, python-pptx
  missing, render warnings).

## Honesty rules (do not "fix" silently)

- A number not found in the source is reported as "not found in source", never
  estimated from memory.
- A figure that cannot be faithfully shown is `omit`ed with a reason, never replaced
  by a fabricated plot.
- A template that could not be applied is recorded in `limitations`; do not claim
  template compliance.
- A failed export leaves the `.pptx` intact and marks `status: partial` (or `failed`),
  with the actual error; do not fabricate a PDF.
- Every `replot` and every dropped page/claim is recorded in `change_records` with
  the reason.

## Re-verification checklist (a third party must be able to repeat it)

1. `result.json` lists the same sources the run actually read.
2. Each `presentation.pages[i].evidence` entry points to a real section/figure/table/
   number present in `paper.json`.
3. Each number on a slide is a verbatim string from `paper.json["numbers"]`.
4. `slide_manifest.json` lists the exact text placed per slide (the per-page gold
   standard) and matches the rendered previews.
5. `render_report.json` shows the PDF page count equals the slide count.
6. `change_records` explains every edit and every dropped page.
