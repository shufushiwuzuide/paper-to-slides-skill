# Figure handling: reference, re-plot, or omit

Every figure on a slide must be traceable. Decide for each figure one of three
actions and record the decision in `deck-model.json` (`assets[].kind`:
`source_figure` / `source_table` / `schematic` / `equation`; reference it from the
page via `asset_refs`).

## 1. `reference` — use the original figure image

Use when the figure exists as an image (or a clean page crop) and conveys the
claim without editing.

- Prefer the original embedded image extracted by `parse_paper.py --extract-images-dir`.
- If no embedded image, render the page and crop the figure region with
  `extract_asset.py` (normalized `[left, top, width, height]`); keep the crop
  un-retouched so the axes, labels, and legend remain exactly as published.
- Keep the original caption text verbatim as the figure caption on the slide, and
  keep the figure number (e.g. "Figure 3") identical to the paper.

## 2. `replot` — re-draw from data actually extracted from the source

Use only when numeric data can be read from the paper (a table in the text, a
machine-readable data file, or digitized points that are recorded as real numbers).

- The replot is a *derived* artifact: label it "Re-plotted from data in [Fig N /
  Table M]" and never present it as the original.
- Keep units and axis labels identical to the source; do not smooth, extend, or
  "improve" the data. If a replot introduces any transformation, record it in
  `uncertainty`.

## 3. `omit` — with an explicit reason

Use when the figure is a bitmap with no extractable data, no embedded image, and no
clean crop. The slide then states in its notes (and in `notes.limits` or an
`unavailable` asset entry) that the figure is omitted and why. **Never substitute a
generated placeholder curve that looks like data.** A blank "figure unavailable"
label is correct; a fabricated curve is not.

## Decision rule

1. Does a faithful original image exist? → `reference`.
2. Else, is the underlying numeric data extractable without guessing? → `replot`.
3. Else → `omit` + reason.

## Caption and numbering invariants

- Figure/table numbers on slides equal the paper's numbering. Do not renumber.
- A slide caption must be the paper's caption or an explicit, short reformulation that
  preserves the number, units, and meaning; never paraphrase away a unit or a number.
- If the paper's figure and its caption appear on different pages, the evidence entry
  must carry both locators.
