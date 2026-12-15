# Q&A preparation: anticipated questions, citable pages, and consistent answers

A deck is not "ready to present" until the speaker can answer the likely questions
without overclaiming. Prepare Q&A per page (and a cross-page appendix) so every
answer traces to a source and every claim keeps its evidence strength.

## Anticipated question kinds

- `mechanism` — "为什么会有这个效应？" Answer with the mechanism the paper states;
  if the paper only labels a mechanism, say so and do not add a pathway.
- `data` — "样本/重复/误差棒/显著性?" Quote the numbers actually supplied; state
  what was not supplied rather than inventing.
- `control` — "和什么基线比？对照是什么？" Cite the comparison group and its source.
- `limitation` — "这个结论的边界在哪？" Point to the limitations page and the exact
  source sentence.
- `impact` — "这能推广/落地吗？" Answer within the stated scope; mark any
  generalization as the speaker's inference, not the paper's claim.

## Structure of one Q&A item

```json
{"qid":"Q1","kind":"data","question":"How many replicates?",
 "answer":"The paper reports N replicates (see source); no error bars were supplied.",
 "answer_points":["N = ...","uncertainty not reported"],
 "evidence":{"quote":"verbatim sentence","locator":"Methods, sentence k","source":"paper.pdf"},
 "backup_page":"s05"}
```

- `answer` must not exceed what `evidence.quote` says.
- `backup_page` points to the slide that already carries the citable material; the
  backup page is a slide in the deck, not a hidden answer sheet.
- Per-page `qa[]` lives on the slide that raises the question; cross-page
  `qa_appendix[]` collects recurring questions (e.g. "why this baseline", "what is
  the failure mode").

## Consistency rules

1. Every quantitative answer uses the verbatim number from `paper.json`.
2. An answer that goes beyond the source is marked in `notes.limits` as the
   speaker's inference; it is never presented as the paper's result.
3. The same question answered on two pages must use the same wording and the same
   number (single source of truth = `paper.json`).
4. `build_deck.py` writes the Q&A into the speaker notes so the citable page,
   answer points, and evidence travel with the deck; `verify_deck.py` re-reads the
   notes to confirm they are present.
