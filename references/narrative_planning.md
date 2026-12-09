# Narrative planning: page roles, ordering, and page budget

The deck must tell the paper's research story, not reproduce its prose. Each page
has exactly one narrative role and one claim. Ordering follows the causal chain the
audience needs: why it matters → what is unknown → what was done → what was found →
what it means → what it cannot yet say.

## Page roles

| role | narrative function | typical content |
|-|-|-|
| `title` | name the work and the speaker/frame | title, authors/venue, date, audience |
| `context` | why the problem matters | 1–2 stakes, prior work gap |
| `question` | the research question / gap | the explicit question or hypothesis |
| `methods` | how the question was answered | 3–6 compressed method items, key setup |
| `results` | a single main finding per page | the finding as a claim + exact numbers |
| `evidence` | a figure/table that supports a finding | the figure + caption + one reading |
| `limitations` | what the work cannot claim | 2–4 honest limits |
| `takeaway` | the contribution and next step | 1–3 conclusions |
| `references` | source traceability | the cited material + locators |
| `section` | a transition header between parts | short part title |

## Canonical order (adjust to the fixed audience/time, never to hide gaps)

1. `title`
2. `context` (motivation + prior-work gap)
3. `question` (research question / hypothesis)
4. `methods` (one or two pages; compressed, not exhaustive)
5. `results` (one page per *independent* finding, in the paper's logical order)
6. `evidence` (the figure/table pages, ordered as the results they support; Figure 3
   appears only after the result that needs it, even if the paper numbers it earlier)
7. `limitations`
8. `takeaway`
9. `references` (only when the audience needs to re-check sources)

Do **not** put the abstract into one "Summary" page and stop. Split by findings.

## Page budget

- Estimate slides from time: 1 slide ≈ 45–75 s of talk. A 15-minute talk ≈ 12–18
  content slides. Respect the fixed slide-count budget in `task.md` when one is given.
- If the budget forces cuts, drop in this priority order (lowest value first):
  1. extra `references` page;
  2. a second `methods` page (merge into one);
  3. a corroborating (not decisive) `evidence` page;
  4. a subsidiary `results` page — keep the finding with the strongest evidence.
- Record every cut in the change log with the reason.

## Density rules (audience comprehension)

- One claim per page, stated as a full sentence in `claim`.
- 2–4 bullet points per page; each bullet ≤ ~15 words in the speaker's language.
- A `results` or `evidence` page carries **at most one** figure plus its reading.
- Numbers appear as exact strings from `paper.json`; a bullet may be a short clause
  around a number, never a re-typed or rounded value.
- Speaker notes (`notes.transition/emphasis/backup/limits`) are prose, not a copy of
  the page's title, claim, or bullets. Each slide also carries a source block
  (eid + source + locator + quote) for re-verification.

## Page-level claim template

For each page write a claim of the form: *"<Subject> <verb> <finding> [<exact number>]
(<source>)"*. If a claim cannot be tied to a specific figure/table/section/number, it is
not a page claim — it is speculation and must be removed or marked as the speaker's
interpretation in `uncertainty`, not presented as the paper's result.

In the deck model (`deck-model.json`), the page claim is `slide.claim`, backed by
`slide.claim_evidence`; supporting `claims[]` carry their own `evidence` entries,
and quantitative claims carry a verbatim `display` plus `unit`.
