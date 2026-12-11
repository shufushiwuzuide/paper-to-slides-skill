# 讲解备注与时长配速

备注与页面文字**分离**：把页面 claim 原样塞进备注 = 直接判失败
（`notes_no_verbatim_page_text`）。备注只写五段，服务「讲」而不是「读」：

```json
{"target_seconds": 45,
 "opening_transition": "承上启下的一句话（从上一页结论自然过渡）",
 "key_emphasis": "口头强调短语（不是整句，讲的时候加重语气）",
 "methodology_or_data_context": "讲述提示：这页方法/数据的条件、单位、样本量要注意什么",
 "qa_backup": "被问到时的补充证据（带论文页码/图表号，可现场翻到）",
 "closing_bridge": "收尾并引向下一页的一句话"}
```

- `target_seconds` 全册之和应与 `duration_min` 大致匹配（±20%），逐页配速。
- `opening_transition`/`closing_bridge` 负责页间逻辑链；`key_emphasis` 是口头强调，
  不是把 bullet 念一遍；`methodology_or_data_context` 讲「页面没写但口头要交代」的条件；
  `qa_backup` 放被质疑时能翻到的原文出处。
- 封面页备注同样适用（开场如何点题、时长），不因为「封面没有正文」就空备注。
- `plan_check.py` 逐页查 `notes_structured` 与 `notes_no_verbatim_page_text`。
