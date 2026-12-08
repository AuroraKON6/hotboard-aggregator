# 全网实时热点榜：转交说明

> 本目录已加入“事件脉络”能力。ADP 中仍是一个应用、一个工作流，但工作流会在
> “查看榜单”和“搜索/查看事件脉络”两条分支之间路由。首次配置请优先阅读
> `adp-hotboard/adp/INTEGRATED_EVENT_CONTEXT_SETUP.md`。

这个交付包包含可本地运行的完整项目、腾讯 ADP 配置素材、腾讯云 SCF 上传包，以及项目依赖的 DailyHotApi 源码。包内不包含真实密钥、`.env`、运行缓存、历史榜单、测试截图或 `node_modules`。

## 目录说明

```text
Hotboard-Share-Package/
├─ START_HERE.md                       本说明
├─ adp-hotboard/                       热点采集、综合排名、API、预览页与 ADP 素材
│  ├─ adp/                             OpenAPI、Widget Schema/Template/Default
│  ├─ deploy/                          腾讯云部署说明和权限策略
│  └─ dist/adp-hotboard-scf.zip        可直接上传到腾讯云 SCF 的后端代码包
├─ event-context-service/              历史报道检索 API（供同一 ADP 工作流调用）
└─ DailyHotApi/                        第三方热点数据聚合服务源码（MIT License）
```

当前支持：微博、百度、今日头条、抖音、B站、澎湃新闻、网易新闻、腾讯新闻，以及跨平台综合榜。

## Windows 本地启动

需要安装：Node.js 20 或更高版本、pnpm、Python 3.8 或更高版本。

先在第一个 PowerShell 窗口启动 DailyHotApi：

```powershell
cd .\DailyHotApi
pnpm install
pnpm dev
```

服务正常时监听 `http://127.0.0.1:6688`。

再在第二个 PowerShell 窗口启动热点榜：

```powershell
cd .\adp-hotboard
python -m pip install -e .
$env:STORAGE_BACKEND = "local"
$env:LOCAL_DATA_DIR = ".data"
$env:API_BEARER_TOKEN = "local-preview-token-change-me"
$env:DAILYHOT_API_BASE_URL = "http://127.0.0.1:6688"
$env:DAILYHOT_API_FALLBACK_DIRECT = "true"
$env:REQUEST_TIMEOUT_SECONDS = "30"

python -m hotboard collect
python -m hotboard serve --host 127.0.0.1 --port 8080
```

浏览器打开 `http://127.0.0.1:8080/preview/`。预览页可以从下拉框切换综合榜或任一平台，并可刷新榜单。

如果 PowerShell 找不到 `pnpm`，可先执行 `corepack enable`，或按 pnpm 官方方式安装。

## 测试

```powershell
cd .\adp-hotboard
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

## 部署到腾讯云 ADP

外层交付 ZIP 不是直接上传到 ADP 的 Skill。这个项目采用“单工作流 + HTTP 工具 + Widget”方式：

1. 将 `adp-hotboard/dist/adp-hotboard-scf.zip` 上传到腾讯云 SCF。
2. 按 `adp-hotboard/deploy/SCF_DEPLOYMENT.md` 配置 COS、定时触发器和函数环境变量。
3. 云端还要部署 DailyHotApi，并提供公网 HTTPS 地址；SCF 无法访问本机的 `127.0.0.1:6688`。
4. 在 ADP 中按 `adp-hotboard/adp/WORKFLOW_SETUP.md` 创建单工作流。
5. 用 `adp-hotboard/adp/openapi.yaml` 配置 HTTP 工具，并把 `adp-hotboard/adp/widget/` 内的 Schema、Template、Default 填入 Widget。

正式环境必须自行生成新的高强度 Bearer Token，并放入 SCF/ADP 的安全配置中。不要把真实 Token、腾讯云 SecretId 或 SecretKey 写进源码或再次打包。

## 数据与合规边界

- 本项目只读取公开页面或 DailyHotApi 提供的数据，不处理登录、验证码、403/429 绕过、Cookie 池、代理池或浏览器指纹伪装。
- 页面结构可能变化；某一来源失败时会沿用其上一次成功榜单，其余来源仍可更新。
- 抖音通常返回约 49 条、澎湃新闻约 20 条；这是当前上游公开数据量，不是打包缺失。
- DailyHotApi 为第三方 MIT 开源项目，包内已保留原始 `LICENSE`、作者和仓库信息；再次分发时请保留这些文件。
