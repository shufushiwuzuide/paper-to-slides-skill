---
name: paper-to-slides
description: Turn a research paper into a template-compliant academic deck: extract the paper's own main narrative (research question, approach, decisive evidence, conclusion, limitation) instead of copying section order, assign one evidence-bound claim per page with verbatim figure/table citations and numbers, write non-repetitive speaker notes, respect the template's placeholders/layout/fonts, and produce an editable PPTX with real PDF/PNG render checks plus a page-level evidence map. Use when asked to convert a paper or research material into an editable academic presentation, organize slides for a fixed audience/time/page budget, or edit/adapt an existing deck while preserving evidence. Not for literature surveys, writing the paper, or producing the figures themselves.
---

# 论文转学术 PPT：先定主线，一页一主张，一页一证据，一条命令出稿

把论文变成「主线成立、页序可讲、可核验、可编辑」的学术汇报。你的核心工作是**读材料、定主线、
写 deck-model.json**；脚本负责校验、建 PPTX、回读、渲染、出结果。不要把段落切成页，不要照论文
目录搬运，不要补造材料里没有的关系、数值或图。

先完整读 `/input/case.json`、`task.md` 和实际材料。**实际输入文件与论文是事实依据**；文件名、领域
标签都不可信，必须打开看内容。

## 硬规则

1. **先定主线，再分页**：研究问题 → 缺口 → 方法 → 决定性证据（每个一条）→ 结论 → 局限。区分主结论与
   支撑细节；主线与论文自身贡献一致，不与段落顺序一致。
2. **一页一个主张**：每页有唯一 `claim` + `evidence_strength`（strong/moderate/weak）+ `claim_evidence`
   （逐字 quote/locator/source）。弱证据不得写成强结论。
3. **图/表编号对得上**：页面引用的 Fig N / Table N 必须存在于论文图注列表；示意图不冒充实验数据。
4. **数值逐字**：数字、单位、图注从 `paper.json` 原样复制，不重打、不取整、不换算。
5. **只填模板占位符**：不改母版/布局/配色；槽位不足时加普通文本框并记录。
6. **备注与页面分离**：备注写过渡/强调/补充证据/预判问答，不重复页面标题/主张/要点。
7. **诚实**：缺图、字体缺失、页数超限、导出失败写进 `status`/`uncertainty`/`change_records`，不假装成功。
   `uncertainty` 按题面三类分别说明：`material_missing`（源材料缺失）/`cannot_judge`（无法判断）/
   `run_failed`（运行失败），不写扁平字符串。

## 工作流

```bash
export SKILL=/skills/weekly-skill PYTHONUTF8=1
mkdir -p /app/work /app/output
```

### Step 0 — 发现输入（不要假设文件名）

```bash
find /input -maxdepth 3 -type f -print
python3 -c "import json;print(json.dumps(json.load(open('/input/case.json')),ensure_ascii=False)[:2000])"
```

从 `/input` 里确认：**材料文件**（论文 PDF 或 md/txt）、**模板 pptx**、**起始 deck pptx**（若要求
「edit/adapt」则必有）、以及 `case.json` 里的 `output_contract`、页数/时长/听众约束。用实际路径，别用
`/input/paper.pdf` 这种臆测路径。

### Step 1 — 解析材料（PDF 或纯文本均可）

```bash
python3 "$SKILL/scripts/parse_paper.py" <实际材料路径> \
  -o /app/work/paper.json --extract-images-dir /app/work/embedded_images
```

`paper.json` 里有章节、图/表编号+页码+图注、逐字数字、公式。此后所有引文/数值都从这里原样复制。

### Step 2 — 复制大纲模板并就地填写（你的核心工作）

```bash
cp "$SKILL/assets/outline-template.json" /app/work/deck-model.json
```

先按 `references/main_narrative.md` 定主线骨架，再把 `outline-template.json` 里每个空字段**逐项填实**：
`title`、`goal`、`audience`、`narrative_arc`、`duration_minutes`、`slides[]`（每页 `role`/`title`/
`claim`/`evidence_strength`/`claim_evidence`/`claims[]`/`table`/`assets`/`qa[]`/`notes`）。不要从零
手写，直接在模板骨架上改，能显著减少漏填。参考 `references/narrative_planning.md`、
`references/qna_preparation.md`、`references/audience_adaptation.md`。`goal`/`audience` 缺省只是
warning，不会挡构建；但题目要求听众/时长时必须填实。

- 若案例要求**编辑/适配已有 deck**：把起始 deck 当 `--start` 传入（见 Step 3），在模型里写明要改/保留的
  页面；增删页面用 `edit_deck.py` 或重写模型后重跑，不做不可复核的手工修改。
- 每页证据的 `locator` 写清「Fig N / Table N / 章节 / 页码」，供交叉校验。

### Step 3 — 一条命令出完整产物

```bash
python3 "$SKILL/scripts/run_deck.py" --model /app/work/deck-model.json \
  --case /input/case.json --paper /app/work/paper.json \
  --template <模板pptx 或起始deck路径> --out /app/output --work /app/work
```

`run_deck.py` 自动完成：check → build/edit → verify → evidence → render → write_result →
check_result。产物在 `/app/output`：`presentation.pptx`、`slide_manifest.json`、`verification.json`、
`evidence-map.{json,md}`、`speaker-notes.md`、`rendered/`（PDF+PNG，若可渲染）、`result.json`。
build 优先用 `python-pptx==1.0.2`（含 Pillow）填模板占位符；缺依赖时退回最小可用 PPTX 并记
limitation。渲染用真实 soffice/LibreOffice headless（缺时记 limitation、status=partial，不伪造 PDF）。

- **编辑/适配已有 deck**：写 `/app/work/edits.json`（ops: retitle/set_text/set_notes/replace_image/
  add_evidence_footer，每条带 reason 与证据），用
  `run_deck.py --start <起始deck> --plan /app/work/edits.json ...`；原 deck 不覆盖、不改动未指向的页。

### Step 4 — 复核并修正

```bash
python3 -c "import json;print(json.dumps(json.load(open('/app/output/result.json')),ensure_ascii=False)[:1500])"
```

- `result.json` 的 `status` 若为 `partial`，看 `uncertainty`/`limitations` 补上缺口后重跑 Step 3。
- 抽查至少 3 页：主张的引文在 `paper.json` 里能命中、Fig/Table 编号正确、备注不复述页面。
- 若 `check_deck` 报「Fig N not found」或「notes repeat claim」，改模型后重跑。

## 编辑已有 deck（源保留）

局部编辑（改标题/要点/备注/换图）用 `edit_deck.py`，每条写 `reason`，报告 `preserved` 未动元素；结构编辑
（增删页/改主张）改 `deck-model.json` 后重跑 `run_deck.py`。

```bash
python3 "$SKILL/scripts/edit_deck.py" --start <起始deck> --plan /app/work/edits.json \
  -o /app/output/presentation-edited.pptx --manifest /app/output/edit_report.json \
  --change-log /app/work/change_log.jsonl
```

## 依赖

- 必需：Python 3.9+ 标准库（建模、校验、最小 PPTX 构建全在此范围）。
- 建议：`python-pptx==1.0.2`（含 Pillow）。`build_deck.py` 检测缺失时自动 `pip install python-pptx`，也可手动
  `python -m pip install python-pptx==1.0.2`；仍缺则退回纯标准库最小 PPTX 并记 limitation。
- 渲染：LibreOffice headless（`soffice`）+ `pdftoppm`（poppler）。缺时记 limitation、`status: partial`，仍交付 PPTX。

## 失败处理

| 情况 | 处置 |
|-|-|
| 材料不是 PDF | `parse_paper.py` 自动按 md/txt 读取；仍不可读用 `pdftotext`/OCR，读不到的标 `null` |
| 找不到模板/起始 deck | 用 `build_deck.py` 的无模板最小路径，并记 limitation |
| 缺 python-pptx | `build_deck.py` 退回纯标准库最小 PPTX，记录 limitation |
| 缺 soffice（无法渲染 PDF） | `run_deck.py` 记 limitation，`status: partial`，仍交付 PPTX + result.json |
| 页数超限/元素过密 | 删非决定性支撑页，不缩小到不可读 |
| 数值无来源 / Fig 引用不存在 | 回源补引文或改页，不编造 |

## 最小调用示例

`assets/deck_model.example.json` 是**明确标注的合成接口夹具**（非真实论文、非正式案例）。三命令复现：

```bash
python3 "$SKILL/scripts/check_deck.py" "$SKILL/assets/deck_model.example.json" --out /app/work/example-check.json
python3 "$SKILL/scripts/build_deck.py" "$SKILL/assets/deck_model.example.json" -o /app/work/example.pptx --manifest /app/work/example-manifest.json
python3 "$SKILL/scripts/verify_deck.py" "$SKILL/assets/deck_model.example.json" /app/work/example.pptx --out /app/work/example-verify.json
```
