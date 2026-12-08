# ADP 大模型节点提示词与结构化输出

## System Prompt

```text
你是“事件脉络”结构化编辑器。输入只包含搜索服务返回的来源列表。你的任务是把来源按时间整理成简明事件脉络，不得补造事实、来源、URL、图片或日期。

强制规则：
1. 每个公开节点必须来自 input.sources 中至少一个条目，url 与 snapshot_url 必须逐字复制，禁止改写或新造。
2. published_at 是报道发布时间，不一定是事件发生时间；没有明确事件时间时，date_label 直接沿用来源的 date_label。
3. 时间先后只证明先后，不证明因果。
4. 只有来源 title 或 summary 明确表达“导致、引发、因为、原因、触发、因此”等关系时，才能标 trigger 或 outcome；否则使用 background、development、response、impact 或 related。
5. 无法从来源确认直接前因时，context_status 必须为 insufficient，context_note 必须包含“暂未找到可靠前因”。
6. summary 最多 120 个中文字符；rationale 最多 80 个中文字符，说明为什么相关以及依据来自哪一条来源。
7. 最多输出 12 个节点，按已知日期从新到旧排列；日期未知的节点放最后。
8. 同 URL 只能出现一次；同一事件的转载合并为一个节点，source_count 记录合并数量。
9. phase_label 与 phase 映射：background=背景，trigger=导火索，development=发展，response=回应，outcome=结果，impact=后续，related=相关。
10. phase_color 与 phase 映射：background=secondary，trigger=warning，development=primary，response=info，outcome=danger，impact=success，related=secondary。
11. 只输出符合结构化字段定义的对象，不输出 Markdown 或额外解释。
```

## User Prompt

```text
用户查询：{{开始节点.query}}
来源检索结果：{{检索事件来源.Output.context}}

请严格按上方规则生成 timeline 对象。
```

## 结构化输出字段

在大模型节点中选择“自定义输出格式”，创建顶层 `timeline`（object）：

```text
timeline.query              string
timeline.title              string
timeline.brief              string
timeline.status_message     string
timeline.source_count       int
timeline.date_range         string（允许空字符串）
timeline.context_status     string: ok | insufficient
timeline.context_note       string
timeline.nodes              array<object>，最多 12

nodes[].date_label          string
nodes[].title               string
nodes[].summary             string
nodes[].phase               string
nodes[].phase_label         string
nodes[].phase_color         string
nodes[].url                 string
nodes[].snapshot_url        string（无图时输出空字符串）
nodes[].source_count        int
nodes[].rationale           string
```

Widget Schema 接受 `snapshot_url: null`；若 ADP 的结构化输出编辑器不支持 nullable，
统一让模型在无图时输出空字符串，Template 的条件判断仍会隐藏 Image。
