---
name: paper-to-academic-ppt
description: Convert a research paper (PDF/text/DOCX/LaTeX) into a speakable, natively editable, template-compliant academic presentation. Restructures the paper into assertion-evidence slides (one-sentence takeaway per page) anchored to the paper's own contribution, binds every page to figure/table/section/page evidence, writes structured speaker notes separate from slide text, fills a provided .pptx template (skeleton or hand-built) while preserving its master/layout/footer, renders real PDF/PNG previews, runs an automated fidelity audit, and emits an evidence map plus a contract-preserving result.json. Use when turning a paper into a talk, adapting a paper deck to a template/starter deck, or auditing slide evidence and layout.
---

# 论文转学术 PPT：断言—证据结构 + 模板保真 + 逐页证据映射

把「论文 + 模板」重组成**主线成立、每页可讲、每页可回溯、可编辑可复跑**的学术汇报册。
论文是连续叙述，PPT 是页级离散表达；转换不是把段落切成行，而是**结构重写**。本 Skill
对论文内容如何变成可讲、可核验、可编辑的学术 PPT 负责；不负责精读结论生成、科研绘图
美化、学术写作润色。

## 判定做对的三件事（题面原文）

1. **主线与论文自身贡献一致**，而不是按段落顺序搬运——主线页取论文自己的贡献句
   （「本研究提出/构建/验证/旨在/通过…方法…」），不是「问题→方法→结果→限制」的流程约定。
2. **每一页内容能回溯到论文的图、表、章节或数据**——`evidence_map.json` 逐页给 `page`
   + `verbatim`（原文短引）+ `ref_id`（图/表编号）。
3. **成品能在指定模板与软件版本中打开、播放、编辑，并由他人按记录复跑**——继承关系、
   哈希、导出件、`version_log` 齐全。

## 执行流程（单入口，三步）

**第 0 步永远先做**：读 `environment/resources.yaml`，确认平台实际提供哪些工具。
本 Skill 的 `scripts/toolchain.py` 会自动读这张表并按
`pdf-text-tool → pdftotext → PyMuPDF/pypdf`、`office-renderer → soffice → PowerPoint COM`、
`pdf-render-tool → pdftoppm → PyMuPDF`、`ocr-tool → tesseract` 的顺序探测，
把**实际用了哪一个**写进 `toolchain_report.json` 与 `result.json.toolchain`；
某个 job 没有后端时写进 `uncertainty`，**不假装工具存在**。

```bash
export SKILL=/skills/weekly-skill; export PYTHONUTF8=1
python -m pip install -r "$SKILL/requirements.txt"   # python-pptx Pillow pypdf；缺依赖先装
# 1) 保底脚手架 + 环境探测（先跑，越早越好）
python "$SKILL/scripts/run.py" prepare --case /input/case.json --out /app/output
# 2) 读材料、作者 slide_plan.json（智能部分，见下方规则），再校验
python "$SKILL/scripts/plan_check.py" /app/work/slide_plan.json --paper-text /app/work/ingest/paper_text.json
# 3) 一次跑完：建 PPTX → 渲染 → 审计 → 组装 result.json
python "$SKILL/scripts/run.py" build --case /input/case.json --out /app/output \
  --plan /app/work/slide_plan.json --paper /input/<论文> --template /input/<模板.pptx>
```

`run.py build` 内部按序：`template_inspect` → `plan_check` → `verify_evidence`（逐条核对
引用页码存在、原文短引确实在论文文本中出现，warn 不阻断）→ `build_deck` →
`verify_deck`（把建好的 PPTX **读回来**逐页核对 title/claim/bullets/备注/逐字数字确实落地，
与 slide_plan 一致）→ `audit_render` → `pack_result`。改 `slide_plan.json` 后**重跑同一条
命令**即可，不要手动改 PPTX/result 造成失同步。每条命令前先确认输入文件存在；跑完必须读
`version_log.json` 的 `status` 与 `deviation_report.md`，不能只凭「生成了 pptx」判定成功。

**起始 deck 编辑/适配**（case 里给的是要改的现成 deck，不是空白模板）时用 edit 模式：

```bash
python "$SKILL/scripts/run.py" edit --start /input/starting.pptx \
  --plan /app/work/edits.json --out /app/output
```

`edits.json` 的 `ops[]` 支持 `retitle`/`set_points`/`set_notes`/`add_picture`/
`replace_image`/`add_evidence_footer`/`delete_slide`，每步记 `{before, after, reason}`，
master/layout 不动，原 deck 先做 SHA-256 备份、绝不覆盖；改完自动重渲染。

## 不可退让的规则

### A. 主线与页级主张（四条硬规则）

1. **一页一句主张**：每页 `claim` 只能是一个完整句（≤22 个中文字 / ≤15 个英文词），
   标题就是这句主张的缩写，**禁止**「Results」「实验结果」这类流程性标题。中文无空格，
   切句要按标点（「…问题。我们提出…」必须切成两句）；`plan_check` 用
   `claim_single_sentence` 逐页拒绝多句拼接。
2. **主线页锚定论文贡献**：优先取「提出/构建/验证/旨在/通过…方法」的贡献句，保留其
   原文 `locator`；带「研究表明/[数字]角标/局限性/注册号/伦理」的句子不是贡献句。
   跨页 `claims_not_duplicated` 拒绝主线页/问题页/结论页复读同一句。
3. **结论页引用论文自己的小结/结论**：章节识别覆盖「结论/小结/总结与展望」；无独立小结
   才回退讨论末段。讨论中转述他人结果的「研究表明…[83]」降权，不得冒充本文结论。
4. **备注不与页面文字重复**：备注只写四段——`opening_transition`（承上启下）/
   `key_emphasis`（口头强调，短语非整句）/`methodology_or_data_context`（讲述提示）/
   `qa_backup`（被问到时的补充证据），加 `target_seconds` 与 `closing_bridge`。
   把页面 claim 原样塞进备注 = 直接判失败（`notes_no_verbatim_page_text`）。

### B. 证据与图表（防张冠李戴）

每页 `evidence[]` 每条必填：

- `ref_id`：`evidence_catalog.json` 里存在的图/表编号（如 `fig3`/`tab1`）；
- `page`：论文页码；`verbatim`：该页的原文短引（自动核对用）；
- `support`：`direct`（直接支撑）| `bounded_synthesis`（有界综合）| `inference`（推断）| `context`；
- `source_attribution`：`this_paper`（本文）| `prior_work`（前人）| `mixed_comparison`（混合对照）；
- `content_nature`：`empirical_data`（实验数据）| `schematic_illustration`（示意图）| `theoretical_derivation` | `protocol_setup` | `limitation_scope`。

**严禁**把示意图当实验数据、把前人结果当本文结果；数字、±误差、%、单位、样本量 `n`、
实验条件必须逐字保留。图号取论文题注编号，正文引用与图号一致（`plan_check` 用
`figure_ref` 校验）。缺图时生成明确标注的占位并写入 `deviation`，绝不静默丢图或拉伸。

### C. 模板分两类，套法不同（关键）

`template_inspect.py` 输出 `template_profile.json`，判定：

- **骨架型**（颜色/字体/背景在母版/版式上）：删示例页，`add_slide(layout)` 按版式新建，
  优先写占位符。
- **手工排版型**（校徽/吉祥物/色块/装饰线/校训画在具体页上，母版只有空占位符）：
  **整包删页会让成品退化成白纸**，必须走 `stencil`（克隆模板自带页的形状树，只替换文字，
  保留全部装饰）。含图页同样套版：把正文框按 44%:56% 切成文字列+图区，图放右侧
  `contain` 等比缩放，图下方补图注（图N+原题名+原文第N页）。

`inheritance_report.json` 每页记录 `layout`/`master` 关系；套版页 `stencil.template_visual_preserved`
必须为 true，否则属交付失败，不得上报「生成成功」。认不出模具页时兜底：首页当封面、
文字形状最多的一页当正文，避免整套白纸。

### D. 真实渲染与逐项审计

`audit_render.py` 用 **office-renderer**（`soffice --headless --convert-to pdf`）把
`deck.pptx` 导出 `deck.pdf`，再用 `pdftoppm -png -r 120`（或 pdf-render-tool、PyMuPDF）出逐页
`render/slide-*.png`。**渲染工具不可用时保留 PPTX 并诚实标 `partial`，绝不伪造 PDF/PNG**
或声称渲染一致。PDF 页数从产出的 PDF 里**读回**，必须等于 PPTX 页数。

审计 13 项，逐项写进 `audit_report.json`：页数预算、页数与计划一致、模板版式继承、母版保留、
形状不出画布、标题不与正文重叠、密度可读（单页要点 ≤6、单条 ≤90 字、标题 ≤70 字）、
证据保真（`verify_evidence` + `verify_deck` 读回）、备注不复述页面、真实 PDF、逐页 PNG、
PDF 页数一致。`fail` 回 `slide_plan.json` 修后重跑；`warn` 写进 `uncertainty`。
**技术文件检查通过不等于汇报科学质量**——最终正确性由评审对照论文判断。

## result.json 契约

`pack_result.py` 保证 `/app/output/result.json` 含：`case_id`（来自 case.json，取不到就
`null` 并记理由）+ `output_contract` **全部字段**（自动展开到顶层，无值也要有明确缺失说明）+
诚实 `status`（`completed`/`completed_with_review`/`partial`/`failed`）+ `sources`（论文/模板/
case.json 路径与 SHA-256）+ `uncertainty` + `change_records`。可编辑 PPTX、PDF、逐页 PNG、
`evidence_map.json`、`inheritance_report.json`、`audit_report.json`、`build_report.json`、
`version_log.json`、`deviation_report.md` 都落到 `/app/output/`。

## 异常与诚实原则

- 加密 PDF：试空口令；锁死则读 sidecar/摘要，不伪造内容，记 `uncertainty`。
- 扫描/低文本 PDF：用渲染页 PNG 视觉阅读，转录不确定则标注；不含 OCR 时判
  `scanned_pdf_likely`，仍交付可编辑文件但状态 `completed_with_review`，不把残缺冒充 `completed`。
- 公式为图片：≥220 DPI 裁切或谨慎转写并说明变量与单位。
- 占位符不足/字体缺失/页溢出：用 `safe_content_box` 细分、`fc-list` 字体回退、要点压缩进
  `qa_backup`；压不下就删次要要点并记 `body_items_dropped`，**绝不把字号压到不可读**。
- 字号阶梯：正文 ≥16pt、标题 ≥22pt；中文断行标 `lang="zh-CN"` 并 `word_wrap=True`，
  避免「（」结尾、「、」开头的行。
- 渲染器不可用：保留 PPTX，`status=partial`，写 `uncertainty`，**绝不伪造 PDF/PNG**。
  已知两点（实测）：LibreOffice 安装路径过长会让 `--convert-to pdf` 静默失败，放短路径重试；
  `soffice.exe` 挂起时改用同目录 `soffice.bin` 并传 `-env:UserInstallation=file:///<短路径>/profile`；
  Windows Office 缺 `MSO.DLL` 时 COM 必报 `CO_E_SERVER_EXEC_FAILURE`，不要反复重试。
- 任一步失败：保留已完成产物，`version_log.status=failed` 并记失败步骤，不假装完成。

## 预算纪律

单案例 64 请求 / 900s / 16384 tokens。**第 1 步先跑 prepare 落保底 result.json**；第 2 步
在 ~15–20 回合内完成 v1 版 `slide_plan.json` 并 build；再跑一次定向 v2 修审计 warn。
把已完成的产物先保存，余下写清限制。

## 资源索引

- `references/storyline.md`：主线弧、断言—证据规则、贡献句判定、证据分类
- `references/template.md`：骨架/手工模板判定、套版 stencil、安全区、字号阶梯、CJK 字体
- `references/notes.md`：五段备注 schema、反重复阈值、时长配速
- `references/contract.md`：result.json 契约、13 项审计门、异常分类
- `config/layout_rules.json`：字号阶梯、安全区、页脚、页型映射
- `config/font_pairs.json`：中英字体对与测量回退
- `examples/README.md`：合成演示（明确标注非官方案例）
- `requirements.txt`：python-pptx、Pillow、pypdf
