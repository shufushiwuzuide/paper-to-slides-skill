---
name: paper-to-slides
description: Turn a research paper into a template-compliant academic deck: extract the paper's own main narrative (research question, approach, decisive evidence, conclusion, limitation) instead of copying section order, assign one evidence-bound claim per page with verbatim figure/table citations and numbers, write non-repetitive speaker notes, respect the template's placeholders/layout/fonts, and produce an editable PPTX with real PDF/PNG render checks plus a page-level evidence map. Use when asked to convert a paper or research material into an editable academic presentation, organize slides for a fixed audience/time/page budget, or edit/adapt an existing deck while preserving evidence. Not for literature surveys, writing the paper, or producing the figures themselves.
---

# 论文转学术 PPT：主线提取 → 页级证据 → 模板约束 → 备注 → 导出复核

把一篇论文变成「主线成立、页序可讲、可核验、可编辑」的学术汇报，而不是把段落切成页。
每个页面一个主张，主张背后挂着论文里确切的图/表/章节定位，数值与单位逐字保留，备注与
页面文字分离，模板占位符/字号/配色不被覆盖，导出可播放、可编辑、可复跑。

## When to use / not use

Use for: organizing a group-meeting / thesis-defense / review talk from a paper;
adapting content to a fixed audience, time, and slide budget; preparing Q&A with
citable pages; producing the editable deck + speaker notes + render checks.

Do **not** use for: literature surveys, writing the paper, or producing the figures
themselves (re-plotting vs referencing is handled, but figure *creation* is out of
scope).

## Runtime layout

- Inputs: `/input/case.json`, `/input/task.md`, `environment/resources.yaml`, the
  actual paper PDF(s), an editable `.pptx` template and/or a starting deck, and
  figure/table assets. Read real files; never trust a filename label.
- Work dir `/app/work`; final artifacts `/app/output`.
- Budget per case: 64 model requests / 900 s / 16384 tokens per response. Save an
  honest partial `result.json` early.

## Hard rules

1. **Goal and audience come first.** Write `goal.statement` as a checkable outcome
   and an `audience` profile (prior knowledge, concerns, likely questions). They
   drive page count, background proportion, term-explanation scope, and evidence
   depth — never the paper's table of contents.
2. **One claim per page, with evidence strength.** Each slide has a single `claim`,
   `claim_evidence` (quote/locator/source), and `evidence_strength`
   (`strong`/`moderate`/`weak`) that matches the evidence actually shown. A weak
   claim must not be worded as a strong conclusion.
3. **Numbers are verbatim.** Every quantitative value/unit/display comes from
   `paper.json` as an exact string. Unknown is not zero; missing is stated, never
   estimated.
4. **Figures are real.** Reference the original figure (embedded image or a faithful
   page crop) or re-plot only from data actually extracted from the source. Never
   draw a placeholder curve. Schematics are labeled `schematic` and are not evidence.
5. **Do not edit the master/layout.** Fill the template's placeholders; add a plain
   text box only when a slot is missing, and record it.
6. **Notes are prose, not bullets copied from the slide.** Notes carry
   transition/emphasis/backup/limits + evidence strength + source block + anticipated
   Q&A; they must not repeat the title/claim/bullets verbatim.
7. **Q&A is part of the deliverable.** Anticipate mechanism/data/control/limitation/
   impact questions; each answer cites a source and points to a citable page; answers
   must not overclaim beyond the source.
8. **Render and re-read before done.** `verify_deck.py` re-reads the actual PPTX;
   `render_check.py` produces a real PDF + PNG previews. No real render → `partial`.
9. **Be honest.** Missing figures, bitmap-only data, insufficient slots, missing
   fonts, page over-limit, and export failures go into
   `status`/`uncertainty`/`change_records`, not silently "fixed".

## Workflow

```bash
export SKILL=/skills/weekly-skill PYTHONUTF8=1
mkdir -p /app/work /app/output
find /input -maxdepth 3 -type f -print
```

### 0. Save an early result skeleton
```bash
python3 "$SKILL/scripts/init_result.py" --case /input/case.json \
  --work /app/work --output /app/output/result.json
```

### 1. Parse the source and scaffold the brief
```bash
python3 "$SKILL/scripts/parse_paper.py" /input/paper.pdf \
  -o /app/work/paper.json --extract-images-dir /app/work/embedded_images
python3 "$SKILL/scripts/make_brief.py" --case /input/case.json \
  --task /input/task.md -o /app/work/brief.json
```
Read `brief.json`, then fill `goal.statement` / `goal.checkable` / `audience.concerns` /
`audience.likely_questions` from your reading of the task and source. See
`references/audience_adaptation.md` for the audience→proportion/depth mapping.

### 2. Inspect the template / starting deck
```bash
python3 "$SKILL/scripts/inspect_template.py" /input/template.pptx \
  -o /app/work/template.json
```

### 3. Extract the main narrative first
Read `references/main_narrative.md` and write the deck's spine BEFORE any slide:
research question → gap → approach → decisive findings (one claim each) →
conclusion → limitation, with main vs supporting claims separated. The page order
follows this spine, not the paper's section order.

### 4. Plan the deck model
Write `/app/work/deck-model.json` (schema `source-bound-academic-presentation/1.0`,
see `assets/deck_model.schema.json`) using the brief: `goal`, `audience`,
`narrative_arc`, `duration_minutes`, `constraints`, `qa_appendix`, and `slides[]`
with `claim`, `evidence_strength`, `claim_evidence`, `claims[]`, `table`, `assets`,
per-page `qa[]`, and non-repetitive `notes`. Follow `references/narrative_planning.md`
for ordering and `references/qna_preparation.md` for Q&A. Every figure/table citation
must match the paper's caption list. Validate (with figure/table citation cross-check):
```bash
python3 "$SKILL/scripts/check_deck.py" /app/work/deck-model.json \
  --paper /app/work/paper.json --out /app/work/model-check.json
```
Fix missing goal/audience, notes-repeating-slide, dangling asset refs, non-verbatim
numbers, missing evidence, and any "Fig N / Table N not found" warnings before building.

### 5. Extract real figure/table assets (when the model uses crops)
```bash
python3 "$SKILL/scripts/extract_asset.py" /app/work/deck-model.json \
  --work /app/work/assets --out /app/work/deck-model-with-assets.json \
  --manifest /app/work/assets/manifest.json --dpi 240
```

### 6. Build the editable deck
```bash
python3 "$SKILL/scripts/build_deck.py" /app/work/deck-model-with-assets.json \
  --template /input/template.pptx \
  -o /app/output/presentation.pptx --manifest /app/output/slide_manifest.json
```
Fills the template's placeholders (title/body/picture), native tables, figures, source
footers, evidence-strength + source block + Q&A in the notes; never edits the master.
Falls back to a minimal valid PPTX (recorded limitation) if python-pptx is missing.

### 7. Re-read and render
```bash
python3 "$SKILL/scripts/verify_deck.py" /app/work/deck-model-with-assets.json \
  /app/output/presentation.pptx --out /app/output/verification.json
python3 "$SKILL/scripts/render_check.py" --deck /app/output/presentation.pptx \
  --out /app/output/rendered --report /app/output/render_report.json \
  --expected-slides <N>
```
`verify_deck.py` re-reads the actual PPTX: native package, slide count, title+claim,
notes carrying quote/source/locator, non-repetitive prose, and Q&A present. Inspect
the PNG previews for overflow/cropping/fonts; fix and re-run fully.

### 8. Assemble the result
```bash
python3 "$SKILL/scripts/write_result.py" --case /input/case.json \
  --model /app/work/deck-model-with-assets.json \
  --manifest /app/output/slide_manifest.json \
  --paper /app/work/paper.json \
  --render /app/output/render_report.json \
  --verify /app/output/verification.json \
  --check /app/work/model-check.json \
  --change /app/work/change_log.jsonl \
  --deck /app/output/presentation.pptx \
  --pdf /app/output/rendered/presentation.pdf \
  -o /app/output/result.json
```
`result.json` carries `case_id`, all `output_contract` fields, `status`, `sources`,
`uncertainty`, `change_records`, and the page-level presentation/evidence map with
`goal` / `audience` / `narrative_arc` / `qa_appendix`.

## Editing an existing deck

Back up (hash the original). Write `edits.json` with `ops[]`: `retitle`,
`set_points`, `set_notes`, `add_picture`, `replace_image`, `add_evidence_footer`,
`set_style`, `delete_slide`. Never overwrite the original.

```bash
python3 "$SKILL/scripts/edit_deck.py" --start /input/original.pptx \
  --plan /app/work/edits.json -o /app/output/presentation-edited.pptx \
  --manifest /app/output/edit_report.json --change-log /app/work/change_log.jsonl
```

## Error handling (report, do not guess)

- **No audience/time in case.json**: use `make_brief.py` defaults and mark the
  audience/type as a fallback in `uncertainty`.
- **PDF text empty/garbled**: try `pdftotext -layout`, then `-raw`, then OCR the
  rendered pages; lower the confidence of affected numbers/figures.
- **No extractable figure / bitmap only**: reference the original if present, else
  `omit` with reason; never fabricate.
- **Missing template slot / font / page over-limit / export failure**: record
  explicitly and set `partial` rather than claiming success.
- **No `output_contract` in case.json**: write standard fields, `status: partial`,
  with an uncertainty note.

## Validation before finishing

Check: goal + audience are set; every page has role+claim+evidence_strength; every
number is verbatim from `paper.json`; every figure is real or explicitly omitted;
Q&A answers cite a source and a backup page; `verify_deck.py` passes; PDF page count
equals slide count; and `slide_manifest.json`, PDF, and previews exist under
`/app/output`.

## Minimal example

`assets/deck_model.example.json` is an explicitly synthetic fixture (not a real case).
```bash
python3 "$SKILL/scripts/check_deck.py" "$SKILL/assets/deck_model.example.json" --out /app/work/example-check.json
python3 "$SKILL/scripts/build_deck.py" "$SKILL/assets/deck_model.example.json" -o /app/work/example.pptx --manifest /app/work/example-manifest.json
python3 "$SKILL/scripts/verify_deck.py" "$SKILL/assets/deck_model.example.json" /app/work/example.pptx --out /app/work/example-verify.json
```
