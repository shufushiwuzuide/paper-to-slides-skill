# 论文转学术 PPT：断言—证据结构与模板保真的学术汇报 Skill

## 好任务

把一篇论文做成组会或学术汇报的 PPT，难点不是"生成幻灯片"，而是**结构重写**。论文是
连续叙述，读者能来回翻页；PPT 是页级离散表达，一页一个主张，主张背后要挂论文里某张图、
某张表或某段结论，还要在给定模板里排得下、讲得通、打开就能放映。常见失败是：把摘要和
正文按段落贴进页面导致主线丢失；图表编号与正文引用错位；把示意图当实验数据；数值单位被
改写；长句溢出或缩成小字；模板配色页脚被覆盖；备注缺失或把页面文字重念一遍。

这个问题的价值在于：学术 PPT 是要进真实科研流程的产物，评审会核对页内结论是否被论文的
图表支持，也会看版式和引用在转换中是否丢失。因此本 Skill 只对"论文内容如何变成可讲、
可核验、可编辑的学术 PPT"负责，不负责精读结论生成、科研绘图美化或写作润色。

## 好作品

本 Skill 接收一份论文（PDF/DOCX/TXT/MD/LaTeX）和一份 PPTX 模板，产出：可编辑的
`deck.pptx`、逐页证据映射 `evidence_map.json`、渲染导出 `deck.pdf` 与逐页 PNG、
模板继承记录、审计报告和契约完整的 `result.json`。

关键流程（单入口 `scripts/run.py`）：

1. `prepare`：读 `case.json`，第一时间落一个诚实的 `result.json` 骨架并探测论文/模板路径；
2. 作者 `slide_plan.json`：把论文重组成**断言—证据**结构——主线页取论文自己的贡献句
   （"本研究提出/通过…方法…"），每页一句主张（≤22 字），每条证据带 `page`+原文短引+
   图/表编号，并区分 `support`（直接/综合/推断/背景）、`source_attribution`（本文/前人/
   对照）、`content_nature`（实验数据/示意图/推导/方案/局限），从机制上防止"示意图当数据、
   前人结果当本文结果"；讲解备注单独生成五段（承上启下/口头强调/讲述提示/问答备份/收尾），
   不与页面文字重复；
3. `build`：`template_inspect` 判模板是骨架型还是手工排版型——骨架型按版式新建并写占位符，
   手工排版型克隆模板自带页的形状树只换文字（保留校徽/色块/装饰），含图页按 44:56 切分；
   建册前先 `verify_evidence` 逐条核对引用页码存在、原文短引确实在论文文本中出现，
   建册后 `verify_deck` 把 PPTX **读回来**逐页核对标题/要点/备注/逐字数字确实落地；
4. `audit_render`：用 office-renderer 出 PDF、pdftoppm 出逐页 PNG，跑 13 项审计
   （页数/页数与计划一致/模板版式继承/母版保留/越界/标题重叠/密度/证据保真/备注反重复/
   真实 PDF/逐页 PNG/PDF 页数一致/时长配速）；
5. `pack_result`：组装含 `case_id`、`output_contract` 全部字段、诚实 `status`、
   `sources`、`uncertainty`、`change_records` 的 `result.json`。

起始 deck 编辑/适配（case 给的是要改的现成 deck）走 `run.py edit`：`retitle`/`set_points`/
`set_notes`/`replace_image`/`add_evidence_footer`/`delete_slide` 源保留定点编辑，每步记
`{before, after, reason}`，master/layout 不动、原 deck 哈希备份。

适用条件：输入含一份科研材料与一份 PPTX 模板，需要覆盖封面/主线/问题/方法/结果/限制/结论
等页型。不含 OCR，扫描版 PDF 会诚实标注并要求先 OCR；不负责虚构数据或补写论文没有的结果。

## 好效果

相对基础 Agent 的典型失败，本 Skill 用可机器核验的约束兜住三件事：主线与论文贡献一致
（不是流程约定）、每页能回溯到论文图/表/章节/页码、成品在指定模板中可打开可编辑可复跑。
`plan_check.py` 逐页强制"一句主张、跨页不复读、备注不复述页面文字"，`template_inspect`/
`inheritance_report` 保证模板外观进入成品而不是退化成白纸，`audit_render` 保证 PDF 页数与
PPTX 一致并诚实报告渲染是否可用。这些检查项都落到产物 JSON 中，评审可逐项复核。
