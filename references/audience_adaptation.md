# Audience adaptation: goal, prior knowledge, concerns, and evidence depth

The same paper needs a different deck for each audience. Before planning pages, fix
the report goal and the audience, then let them drive page count, background
proportion, term-explanation scope, and how deep the evidence goes.

## 1. Make the goal checkable

A goal like "让评委认可方法新颖性" is only useful when written so it can be checked.
Write `goal.statement` plus `goal.checkable` outcomes, e.g.:

- statement: "使评审委员会认可方法的创新性并接受其适用边界"
- checkable: ["评委能复述本方法与最接近基线的差异", "评委不把描述性比较当作因果结论",
  "答辩人能指出方法不适用的输入范围"]

Set `goal.conclusion_strength` (`conservative` / `balanced` / `forward`) from what the
source actually supports; never promise a stronger conclusion than the evidence.

## 2. Audience profile

Record `audience.type` and, per audience, the prior knowledge, concerns, and likely
questions. Defaults (override with the actual task.md / case.json):

| audience | prior knowledge | core concerns | background | terms | evidence depth |
|-|-|-|-|-|-|
| group_meeting (组会) | same-lab peers | progress, next steps, blockers | low (0.15) | minimal | standard |
| thesis_defense (答辩) | expert committee | novelty, contribution boundary, rigor | medium (0.2) | moderate | deep |
| review (评审) | domain reviewers | evidence strength, controls, limitations | low (0.15) | moderate | deep |
| peers (同行) | peer researchers | method soundness, reproducibility | low (0.1) | moderate | standard |
| collaborators (合作者) | project partners | schedule risk, interface, dependencies | higher (0.25) | minimal | standard |

`background_proportion` caps how many pages go to context before the question; the
rest of the arc budget goes to method/results/limitations.

## 3. What the audience changes

- **Background/术语**: explain only what this audience does not already know; keep
  paper terminology and symbols verbatim, and add a plain-language gloss only when
  `term_explanation_scope` calls for it (and then in the notes, not by altering the
  paper's symbol).
- **Evidence depth**: `headline` = one number per finding; `standard` = the headline
  plus its control/baseline; `deep` = also the confidence/uncertainty and the exact
  figure/table. Match `evidence_strength` to the evidence actually shown.
- **Conclusion strength**: a review/defense audience needs the limitation stated on
  the same page as the result, not deferred; a group meeting tolerates a progress
  framing but still must not overclaim.

## 4. Page budget from time

Estimate 1 slide ≈ 45–75 s. A 15-minute talk ≈ 12–18 content slides. Allocate:
`background * budget` pages to context, then one page per independent finding,
then limitations and takeaway. Cut in this order when over budget: extra
references, a second method page, a corroborating (non-decisive) evidence page,
then the weakest subsidiary result.
