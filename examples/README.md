# 最小调用示例（合成数据，非官方案例）

本目录演示「论文 + 模板 → slide_plan.json → deck.pptx」的完整接口与调用方式。
`demo_paper.txt` 是**虚构的合成论文**，`demo_plan.json` 是对应的合成页计划，
**均非官方固定案例输出**，只用于说明字段结构与运行流程，不得冒充正式案例结果。

## 本地一条命令跑通（不含模板，生成白底演示册）

```bash
python scripts/paper_ingest.py --input examples/demo_paper.txt --out-dir work/ingest
python scripts/plan_check.py examples/demo_plan.json --out work/plan_check.json
python scripts/build_deck.py --plan examples/demo_plan.json \
  --out work/deck.pptx --evidence-map-out work/evidence_map.json \
  --inheritance-out work/inheritance_report.json --build-report-out work/build_report.json
python scripts/audit_render.py --pptx work/deck.pptx --out-dir work \
  --plan examples/demo_plan.json --evidence-map work/evidence_map.json --out work/audit_report.json
```

## 评测运行时（Harbor）

```bash
python /skills/weekly-skill/scripts/run.py prepare --case /input/case.json --out /app/output
# （Agent 读取 /input 的论文与模板，按 references/ 作者 /app/work/slide_plan.json）
python /skills/weekly-skill/scripts/run.py build --case /input/case.json --out /app/output \
  --plan /app/work/slide_plan.json --paper <论文> --template <模板.pptx>
```

`run.py build` 内部依序执行 paper_ingest → template_inspect → plan_check → build_deck →
audit_render → pack_result，产出 `/app/output/result.json` 及全部可编辑/导出/证据产物。
