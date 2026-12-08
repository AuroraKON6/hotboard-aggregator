# 全网实时热点榜 · Hotboard Aggregator

多平台热榜聚合 + 事件脉络检索，落地为腾讯云 ADP 的一个应用、一个工作流（工作流内部在「查看榜单」和「搜索事件脉络」两条分支之间路由）。

## 仓库结构

```text
Hotboard-Share-Package/
├─ START_HERE.md                交付总说明（先看这个）
├─ adp-hotboard/                热点采集、综合排名、API、预览页与 ADP 素材
│  ├─ adp/                      OpenAPI、Widget Schema / Template / Default
│  ├─ deploy/                   SCF 部署说明与 COS 权限策略
│  └─ src/hotboard/             采集器、排序、存储、HTTP 客户端
├─ event-context-service/       历史报道检索 API（供同一工作流调用）
└─ DailyHotApi/                 第三方热点数据聚合服务源码（MIT License，见其目录内 LICENSE）
```

## 能力

- **多平台榜单**：微博、百度、今日头条、抖音、B 站、澎湃新闻、网易新闻、腾讯新闻，外加跨平台综合榜（去重 + 加权排序）。
- **事件脉络**：给定事件名 / 旧新闻标题 / 新闻链接，返回带来源链接的事件时间线，供同一 ADP 工作流第二分支调用。
- **工程化交付**：后端提供 SCF 上传包与定时触发器说明；前端以 Widget（Schema + Template + Default）形式挂到 ADP 应用里，预览页可本地打开。

## 运行与部署

```bash
# 本地跑采集与预览
cd Hotboard-Share-Package/adp-hotboard
pip install -r requirements.txt
python -m hotboard --help

# 打包 SCF 上传包
powershell -File Hotboard-Share-Package/adp-hotboard/scripts/build_scf.ps1
```

ADP 侧的配置步骤见 `adp-hotboard/adp/WORKFLOW_SETUP.md` 与 `adp-hotboard/adp/INTEGRATED_EVENT_CONTEXT_SETUP.md`。

## 边界

- 只读取公开页面与公开 RSS，不处理验证码绕过、Cookie 池、代理池。
- 仓库不含任何密钥、`.env`、历史榜单与运行缓存；部署时凭证由 SCF 运行角色或 ADP 环境变量注入。
- `DailyHotApi` 为第三方 MIT 项目源码，仅作为依赖与参考保留，版权归原作者。
