# 论文转学术 PPT Skill

把「论文 + 模板」重组为**主线成立、每页可讲、每页可回溯、可编辑可复跑**的学术汇报册。
详细规则见 `SKILL.md` 与 `references/`，评分对齐见 `SUBMISSION.md`。

## 安装与依赖

```bash
python -m pip install -r requirements.txt   # python-pptx Pillow pypdf
```

渲染依赖 office-renderer（`soffice --headless`）+ poppler（`pdftoppm`/`pdftotext`）。
`scripts/toolchain.py` 会读 `environment/resources.yaml` 并按
`office-renderer → soffice → 常见绝对路径 → PowerPoint COM` 顺序真实探测，把用到的那个写进
`toolchain_report.json`；也可用环境变量强制指定：`OFFICE_RENDERER`、`PDF_TEXT_TOOL`、
`PDF_RENDER_TOOL`、`OCR_TOOL`。Linux 沙箱无 LibreOffice 时自动回退平台 office-renderer 工具；
仍不可用则保留 PPTX 并诚实标注 `partial`，不伪造 PDF/PNG。

> 实测提示：LibreOffice 解压/安装路径过长会让 `--convert-to pdf` 静默失败，请放短路径
> （如 `C:\lo26`）；`soffice.exe` 挂起时改用同目录 `soffice.bin` 并显式指定
> `-env:UserInstallation=file:///<短路径>/profile`。

## 调用

```bash
# 1) 保底脚手架
python scripts/run.py prepare --case /input/case.json --out /app/output
# 2) （Agent）按 references/ 作者 /app/work/slide_plan.json
# 3) 一次跑完：建册 → 渲染 → 审计 → 组装 result.json
python scripts/run.py build --case /input/case.json --out /app/output \
  --plan /app/work/slide_plan.json --paper <论文> --template <模板.pptx>
```

各脚本也可单独调用（`--help` 看参数）：`paper_ingest` / `template_inspect` /
`plan_check` / `build_deck` / `audit_render` / `pack_result`。

## 目录

- `scripts/`：全部可执行脚本，`run.py` 为单入口
- `references/`：主线/模板/备注/契约四条方法规则
- `config/`：字号阶梯、安全区、字体对
- `examples/`：合成演示（**非官方案例**）
- `SUBMISSION.md`：好任务/好作品/好效果说明

## 限制

- 不含 OCR，扫描版 PDF 判 `scanned_pdf_likely` 并诚实降级；
- 输出以继承给定模板为前提，不做自由视觉设计；
- 不虚构数据、不补写论文没有的结果；
- 提交包只含文本，运行产物（pptx/pdf/png）在运行时生成。

## 自查（交付前逐项确认）

- `result.json` 含 `case_id`、`output_contract` 全部字段、`sources`/`uncertainty`/`change_records`；
- `version_log.status` 为 `completed` 或 `completed_with_review`；
- `plan_check.json` 无 `claim_single_sentence`/`claims_not_duplicated`/`notes_*` 失败；
- `inheritance_report.json` 套版页 `template_visual_preserved=true`；
- `evidence_map.json` 每页至少一条带页码与原文短引的证据；
- 若未跳过导出，`deck.pdf` 页数等于 PPTX 页数，`render/` 有逐页 PNG。
