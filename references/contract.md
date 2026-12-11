# result.json 契约、审计门与异常分类

## 1. result.json（pack_result.py 生成，评分关键）

- 必含 `case_id`（取不到就 `null` 并在 `uncertainty` 记理由）；
- 必含 `output_contract` 的**全部字段**（自动展开到顶层，无值也要有明确缺失说明）；
- `status` 诚实：`completed` / `completed_with_review` / `partial` / `failed`；
- `sources`：论文/模板/case.json 路径 + SHA-256；`uncertainty`：不确定性与导出告警；
  `change_records`：偏差与版本日志索引。
- 产物全部落 `/app/output/`：`deck.pptx`、`deck.pdf`、`render/slide-*.png`、
  `evidence_map.json`、`inheritance_report.json`、`audit_report.json`、`build_report.json`、
  `version_log.json`、`case_probe.json`、`deviation_report.md`。

## 2. 审计门（audit_render.py，13 项检查，逐项落盘）

① 页数预算 `page_budget`、页数与计划一致 `slide_count_matches_plan`；
② 模板完整性 `template_layout_inherited`（每页版式属于该模板）+ `template_masters_preserved`；
③ 几何 `geometry_bounds`（形状不得出画布）+ `geometry_no_title_overlap`（标题与正文不重叠）；
④ 可读性密度 `density_readable`（单页要点 ≤6、单条 ≤90 字、标题 ≤70 字，超限为 warn）；
⑤ 证据保真：`verify_evidence`（引用页码存在 + 原文短引真的在论文里）与 `verify_deck`（读回 PPTX
   逐页核对标题/要点/备注/独立数字）；
⑥ 备注反重复：`verify_deck.notes_not_verbatim`（备注不得复述标题或复读全部要点）；
⑦ 渲染安全：`render_pdf`、`render_pngs`、`pdf_page_count`（页数从真实 PDF 读回）+ 字体审计
   （`template_inspect.font_audit` 读主题真实字体并报告本机缺失）。

`fail` 必须回 `slide_plan.json` 修后重跑；`warn` 记入 `result.json.uncertainty`。
**技术文件检查通过 ≠ 汇报科学质量**，最终正确性由评审对照论文判断。

## 3. 渲染兜底

- Linux 沙箱通常没有 LibreOffice/PowerPoint。优先用平台 **office-renderer** 工具
  （或 `soffice --headless --convert-to pdf`）出 `deck.pdf`；
  再用 `pdftoppm -png -r 120` / pdf-render-tool 出逐页 PNG。
- 核对 PDF 页数 == PPTX 页数、PNG 数 == 页数；把实际导出器/命令/页数写回
  `export_report.json` 与 `result.json.uncertainty`。
- 渲染工具不可用：保留 PPTX + 明确说明，`status=partial`，**绝不伪造 PDF/PNG**。

### 3.1 渲染器探测顺序（toolchain.py 实测）

`office-renderer`（平台工具）→ `soffice`/`libreoffice`/`unoconv` → 常见绝对路径
（`/usr/lib/libreoffice/program/soffice`、`C:\Program Files\LibreOffice\program\soffice.exe` 等）
→ Windows `PowerPoint.Application` COM（`ppSaveAsPDF=32`）→ 诚实失败。
可用环境变量显式指定：`OFFICE_RENDERER`、`PDF_TEXT_TOOL`、`PDF_RENDER_TOOL`、`OCR_TOOL`。

### 3.2 两条实测踩坑（写在这里省下一次调试）

- **安装路径过长会让 LibreOffice 静默失败**：MSI 管理安装（`msiexec /a`）解到深层
  session 目录时，`--convert-to pdf` 直接退出、无输出、无 PDF。解到短路径（如 `C:\lo26`）后同一
  命令正常产出 PDF。判定方法：命令 rc=0/1 但既无 stdout 也无目标文件 → 换短路径重试。
- **`soffice.exe` 与 `soffice.bin` 行为不同**：前者是启动器，某些场景会挂起（`--version` 都可能
  卡住）；后者可直接执行。转换命令优先用 `soffice.exe`，若挂起则改用同目录 `soffice.bin`，
  并显式传 `-env:UserInstallation=file:///<短路径>/profile`。
- Windows 上 Office 的 `MSO.DLL` 缺失会让 `PowerPoint.Application` 报
  `CO_E_SERVER_EXEC_FAILURE (0x80080005)`，此时不要反复重试 COM，直接走 LibreOffice 或如实标 partial。

## 4. 异常分类（诚实原则）

- 加密 PDF：试空口令；锁死则读 sidecar/摘要，记 `uncertainty`，不编造内容。
- 扫描/低文本 PDF：渲染页 PNG 视觉阅读，转录不确定则标注；判 `scanned_pdf_likely`，
  仍交付可编辑文件，状态 `completed_with_review`，不把残缺冒充 `completed`。
- 公式为图片：≥220 DPI 裁切或谨慎转写并说明变量/单位。
- 模板缺版式 → 回退 `slide_layouts[0]` 记 `fallbacks.type=layout_missing`；
  占位符缺失 → 安全区加文本框记 `*_placeholder_missing`；
  字体缺失 → 测量退化记 `measurement_font_missing`；
  图表源失效 → 标注占位图记 `chart_placeholder_generated`；
  任一步失败 → 保留已完成产物，`version_log.status=failed` 并记失败步骤。
