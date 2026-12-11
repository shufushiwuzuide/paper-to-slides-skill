# 主线、断言—证据与证据分类（作者 slide_plan.json 前必读）

## 1. 主线 = 论文自己的贡献，不是流程清单

- 主线页 `claim` 必须来自论文自己的贡献句：**「本研究/我们提出/构建/验证/旨在/通过…方法…」**。
- 整句过长时，取含「通过/采用…方法…」的分句，保留该句在原文的 `page` 与 `verbatim`。
- 带「研究表明 / [数字] 角标 / 局限性 / 注册号 / 伦理」的句子**不是**贡献句，不得当主线页。
- 页序按「题目 → 问题与缺口 → 核心框架(示意图) → 关键机制/方法 → 实验方案 →
  主要结果(实证) → 消融/机制 → 限制与结论」压缩到 `page_limit` 内；这只是默认骨架，
  具体页型以论文的实际贡献为主，缺哪类就跳哪类，不硬凑。

## 2. 一页一句主张（断言—证据结构）

- 每页 `title` 是主张的**一句话缩写**（≤22 中文字 / ≤15 英文词），是「结论」不是「栏目名」。
  禁止 `Results` / `实验结果` 这类标题。
- 每页 `claim` 是完整单句，来自原文句子，只做 `truncate_only` 截断，**不补写论文没有的数字**。
- `bullets` 是支撑该主张的 ≤5 条短语，同样来自原文，保留数值/单位/条件。
- 跨页不得复读同一句（`claims_not_duplicated`）；中文无空格，切句按 `。！？` 标点。

## 3. 证据条目（每页至少一条，逐条必填）

```json
{"ref_id": "fig3", "page": 5, "verbatim": "原文短引",
 "support": "direct|bounded_synthesis|inference|context",
 "source_attribution": "this_paper|prior_work|mixed_comparison",
 "content_nature": "empirical_data|schematic_illustration|theoretical_derivation|protocol_setup|limitation_scope"}
```

- `support=direct` 只给「页面结论被该图/表直接支持」的情况；跨段综合用 `bounded_synthesis`；
  推测用 `inference`；背景用 `context`。
- **严禁**：示意图标 `empirical_data`；前人结果标 `this_paper`；数字/±误差/%/单位/`n`/
  条件在搬运中被改写。图号取论文题注编号，正文引用必须与图号一致。

## 4. 结论页

- 结论页引用论文**自己的**「结论/小结/总结与展望」章节；无独立小结才回退讨论末段。
- 讨论中转述他人的「研究表明…[83]」在结论池降权，不得冒充本文结论。

## 5. 图/表定位

- `evidence_catalog.json` 的 `figures` 是 `pypdf` 抽出的原始图片，必须按题注文字匹配到
  `figN`，**不许按顺序硬套**；匹配不上的图宁可写明确占位并记 `deviation`。
- 矢量图（流程图/线框图）在能栅格化时按题注区域裁切；否则用「写明原因的占位图」。
- 图页之间证据去重：前页已当主张讲过的原句，后页不复读；三张图页不要挂同一句话。
