# ADP 单工作流配置

> 此文件保留原始纯榜单工作流说明。集成目录已经加入“事件脉络”搜索、热点条目按钮和
> 时间线 Widget；部署集成版请改用
> [INTEGRATED_EVENT_CONTEXT_SETUP.md](INTEGRATED_EVENT_CONTEXT_SETUP.md)。

## 交付类型与文件边界

本项目在 ADP 中应创建为**单工作流应用**，不是 Skill。它的结果是一个确定性的实时榜单 Widget，不需要智能体调用 Skill，也不经过大模型。

- `dist/adp-hotboard-scf.zip`：上传到腾讯云函数 SCF，不是上传到 ADP。
- `openapi.yaml`：在 ADP 中导入或据此创建 HTTP 工具。
- `widget/` 与 `widget-error/`：分别复制到 ADP 的正常榜单和异常提示 Widget。
- ADP 调用的是本项目聚合接口 `/v1/board/latest`，不会直接调用 DailyHotApi。

首次需要在 ADP 控制台按本文手动编排。ADP 的“批量导入工作流”只接受由 ADP 导出的工作流 ZIP，不能把本项目源码 ZIP 或 SCF ZIP 当成工作流导入。首次搭建并发布后，可从 ADP 导出该工作流 ZIP，供后续环境复用。

## 1. 创建 Widget

在“Widget 开发”中新建两个代码 Widget。

### 正常榜单 Widget

- 名称：`全网实时热点榜`
- Template：复制 `widget/template.jsx`
- Schema：复制 `widget/schema.json`
- Default：复制 `widget/default.json`

保存前先在预览中确认：八个平台状态、平台下拉框、“查看榜单”按钮和 3 条默认数据均可显示。

平台选择使用 ADP 官方 `Select` 组件。`Select` 位于 `Form` 中，选择平台后点击“查看榜单”；表单会通过 `sys.chat` 把 `platform` 字段送回同一个工作流，结果仍然只有榜单 Widget。

### 错误 Widget

- 名称：`热点榜加载失败`
- Template：复制 `widget-error/template.jsx`
- Schema：复制 `widget-error/schema.json`
- Default：复制 `widget-error/default.json`

## 2. 创建应用

- 应用名称：`全网实时热点榜`
- 应用模式：`单工作流模式`
- 欢迎语：`微博、百度、头条、抖音、B站、澎湃、网易、腾讯新闻实时热点，每 5 分钟更新一次。`
- 推荐问题只保留：`查看实时榜单`
- 不添加知识库、联网搜索、大模型生成节点或新闻总结节点。

## 3. 创建工具节点

可以导入 `openapi.yaml`，也可以手动创建 GET 工具。

关键配置：

- URL：`<SCF函数URL>/v1/board/latest`
- Method：GET
- Query 参数 `query`：引用开始节点中代表本轮用户输入的系统变量。
- Query 参数 `platform`：引用开始节点中的可选字符串变量 `platform`。没有值时留空，不要写固定平台。
- Header：`Authorization: Bearer <API_BEARER_TOKEN>`，值设置为隐藏。
- 输出变量：响应体的 `board`，类型 `object`。
- 超时/调用异常：进入异常流程，不中断并输出模型文本。

`query` 由后端确定性解析：

- 包含“微博” → 微博热搜。
- 包含“百度” → 百度热搜。
- 包含“头条” → 头条热榜。
- 包含“抖音” → 抖音热榜。
- 包含“B站”或“哔哩哔哩” → B站热门榜。
- 包含“澎湃” → 澎湃热榜。
- 包含“网易” → 网易热榜。
- 包含“腾讯新闻” → 腾讯新闻热榜。
- 其他内容 → 综合榜。

显式 `platform` 的优先级高于 `query`。Widget 下拉表单提交以下字段：

```json
{
  "query": "切换热点榜单",
  "platform": "douyin"
}
```

因此开始节点必须接收可选输入 `platform`，再原样绑定到工具节点的同名查询参数。刷新按钮也会带上当前 `platform`，刷新后不会跳回综合榜。

所以自由输入任何文字都只会得到一个榜单，不会得到问答内容。

## 4. 编排工作流

正常路径：

```text
开始节点 → 获取榜单工具节点 → 全网实时热点榜 Widget → 结束节点
```

异常路径：

```text
获取榜单工具节点异常分支 → 热点榜加载失败 Widget → 同一个结束节点
```

正常 Widget 节点配置：

- 输入变量名：`board`
- 类型：`object`
- 来源：工具节点输出 `board`
- 下发方式：直接向后流转

结束节点不添加文字回复，避免 Widget 后出现模型文本。

## 5. 调试用例

依次发送：

1. `查看实时榜单`：应显示综合榜。
2. `查看微博热搜`：应显示微博榜。
3. `查看百度热搜`：应显示百度榜。
4. `查看头条热榜`：应显示头条榜。
5. 依次从下拉框选择抖音、B站、澎湃、网易和腾讯新闻，并点击“查看榜单”。
6. `随便输入一句话`：仍应显示综合榜，不应回答这句话。

同时检查：

- 每个榜单最多 50 条；DailyHotApi 当前澎湃源通常提供 20 条、抖音约 49 条。
- 点击列表项打开其来源 URL。
- 点击刷新生成一张新的最新榜单 Widget。
- API 失败时只显示错误 Widget。

## 6. 发布

1. 工作流调试成功后启用并发布到测试环境。
2. 在应用调试窗口完成上述 6 个用例。
3. 发布应用正式版本。
4. 在“应用发布 → 服务状态”复制体验链接。
5. 分享访问控制选择“内部访问”。
6. 使用企业内普通账号打开链接验证，不要只用应用管理员账号验收。
