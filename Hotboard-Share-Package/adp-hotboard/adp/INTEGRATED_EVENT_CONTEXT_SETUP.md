# Hotboard + 事件脉络：ADP 单应用集成

## 集成结果

用户只进入一个 ADP 应用：

- 发送“查看实时榜单”时展示原 Hotboard 综合榜或平台榜。
- 在榜单顶部输入任意热点、人物、机构或历史年份，可搜索不在当前热榜里的旧事件。
- 每条热点提供“原报道”和“事件脉络”两个按钮。
- 点击“事件脉络”后仍在同一对话中展示竖向时间线、可选快照和原报道链接。
- 页面不展示可信度分数，只保留来源数量和“为什么相关”。

Hotboard 与事件检索使用两个独立 HTTP 服务，但由同一个 ADP 工作流编排，避免热榜的
5 分钟采集任务被历史检索拖慢。

## 文件

| 文件 | 用途 |
|---|---|
| `widget/template.jsx` | 已加入顶部事件搜索框、原报道按钮和事件脉络按钮 |
| `openapi.yaml` | Hotboard 的 `getLatestHotBoard` 工具 |
| `event-context-openapi.yaml` | 历史来源的 `searchEventSources` 工具 |
| `widget-event-timeline/` | 竖向事件脉络 Widget |
| `widget-event-error/` | 无结果或检索异常 Widget |
| `EVENT_TIMELINE_LLM_PROMPT.md` | 来源列表转安全时间线的结构化提示词 |
| `../../event-context-service/` | 事件检索服务最小可部署源码 |

## 部署两个工具服务

1. 按原说明部署 Hotboard SCF 与 DailyHotApi，得到 Hotboard HTTPS 地址。
2. 按 `../../event-context-service/README.md` 部署事件检索 API，得到另一个 HTTPS 地址。
3. 分别生成高强度 Bearer Token；两个服务不要共用 Token。
4. 将 `openapi.yaml` 的 server URL 替换为 Hotboard 地址。
5. 将 `event-context-openapi.yaml` 的 server URL 替换为事件检索地址。
6. 在 ADP 导入两个 HTTP 工具，并把各自 Authorization Header 设为隐藏。

## 创建 Widget

创建三个代码 Widget：

1. “全网实时热点榜”：使用 `widget/`。
2. “事件脉络时间线”：使用 `widget-event-timeline/`。
3. “事件脉络无结果”：使用 `widget-event-error/`。

逐个使用 Default 数据预览。榜单每条应有“原报道/事件脉络”按钮；时间线应为蓝色空心
节点、灰色时间、黑色标题，第一条带“新”标签。

## 开始节点输入

除系统用户输入外，增加四个可选字段：

| 字段 | 类型 | 说明 |
|---|---|---|
| `intent` | string | Widget 事件搜索固定传 `event_timeline` |
| `query` | string | 平台选择、热点标题或自由搜索词 |
| `url` | string | 当前热点原报道，可空 |
| `platform` | string | Hotboard 平台键，可空 |

变量赋值节点应优先使用 Widget payload 的 `query`，为空时使用系统用户输入。

## 路由

```text
开始
  ↓
规范化 query / intent / url / platform
  ├─ intent = event_timeline ───────────────────────────┐
  ├─ query 不含“榜/热搜/热榜”且 platform 为空 ─────────┤
  │                                                     ↓
  │                                           searchEventSources
  │                                             ├─ 异常或 0 条 → 事件脉络无结果
  │                                             └─ 有来源 → 生成安全时间线
  │                                                            ↓
  │                                                    事件脉络时间线
  │
  └─ 其他 → getLatestHotBoard
                ├─ 异常 → 原热点榜错误 Widget
                └─ 成功 → 全网实时热点榜
```

这样“查看微博热搜”“刷新实时榜单”和平台下拉框仍进入榜单；用户直接输入一个历史事件，
以及搜索框或热点按钮提交的 `event_timeline`，会进入事件脉络。

## 事件分支

1. 调用 `searchEventSources`：
   - query：规范化后的 query
   - url：开始节点 url
   - limit：12
2. `context.count = 0` 或工具异常时进入“事件脉络无结果”。
3. 有来源时增加一个大模型结构化节点：
   - 提示词使用 `EVENT_TIMELINE_LLM_PROMPT.md`
   - 温度 0.1
   - 不开启额外联网搜索
   - 输入只能引用工具返回的 `context`
4. 把 `Output.timeline` 直接交给“事件脉络时间线” Widget。

## 榜单分支

保持原工作流参数映射：

- query：规范化后的 query
- platform：开始节点 platform
- 输出 `board` 直接交给修改后的 `widget/`

榜单行不再整行跳转，避免与“事件脉络”按钮冲突；“原报道”按钮仍使用
`sys.go_to_url` 打开 `item.url`。

## 验收

1. “查看实时榜单”显示综合榜。
2. 平台下拉框仍可切换八个平台。
3. 点击任一热点的“事件脉络”，在同一对话中得到时间线。
4. 顶部搜索框输入带年份的旧事件，能够返回历史来源。
5. 时间线不显示可信度；节点可查看原报道，有公开图片时显示快照。
6. 随机无结果词进入错误 Widget，不由模型编造事件。
7. 分别改错两个 Token，确认只影响对应分支且不泄露 Token。

