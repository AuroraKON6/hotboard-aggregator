# ADP 全网实时热点榜

面向腾讯云 ADP 单工作流应用的纯榜单后端。每 5 分钟采集微博、百度、今日头条、抖音、B站、澎湃新闻、网易新闻和腾讯新闻热榜，生成综合榜和八个平台分榜；ADP 只负责调用只读 API 并渲染 Widget，不调用大模型回答问题。

## 已实现

- 微博、百度、头条三个内置公开页面适配器。
- 通过自建 `DailyHotApi` 接入全部八个平台；前三个平台失败时自动回退到内置直采。
- 每个平台最多 50 条、跨平台标题聚类和综合排名。
- 与上一轮榜单比较的升降名次。
- 单来源失败时保留该来源上一版数据。
- COS 和本地 JSON 两种存储。
- Bearer Token 保护的只读 SCF 函数 URL 接口。
- ADP Widget Template、Schema、Default 和 OpenAPI 文件。
- 腾讯云 SCF ZIP 构建脚本与最小权限策略模板。
- 不暴露 Token 的本地浏览器榜单预览页。

## 本地运行

源码兼容 Python 3.8 及以上版本；构建脚本生成的云端依赖包明确面向 SCF Python 3.10 / Linux x86_64，避免把 Windows 动态库打入云函数。

```powershell
python -m pip install -e .
$env:STORAGE_BACKEND = "local"
$env:LOCAL_DATA_DIR = ".data"
$env:API_BEARER_TOKEN = "replace-with-at-least-16-characters"
$env:DAILYHOT_API_BASE_URL = "http://127.0.0.1:6688"
$env:DAILYHOT_API_FALLBACK_DIRECT = "true"

python -m hotboard smoke
python -m hotboard collect
python -m hotboard serve --port 8080
```

打开 `http://127.0.0.1:8080/preview/` 可查看完整榜单页面。预览页通过仅限本机访问的代理读取 API，不会把 Bearer Token 写入网页。

`DAILYHOT_API_BASE_URL` 设置后调用 `/weibo`、`/baidu`、`/toutiao`、`/douyin`、`/bilibili`、`/thepaper`、`/netease-news` 和 `/qq-news`。百度接口的置顶项会在适配层移除。DailyHotApi 当前实际返回中，抖音通常为 49 条、澎湃为 20 条，其余来源最多展示 50 条。

未设置 `DAILYHOT_API_BASE_URL` 时，微博、百度、头条仍可使用内置采集器；新增的五个平台会显示“不可用”，因此八平台正式部署必须提供可访问的 DailyHotApi。

另一个 PowerShell 窗口测试：

```powershell
$headers = @{ Authorization = "Bearer replace-with-at-least-16-characters" }
Invoke-RestMethod `
  -Uri "http://127.0.0.1:8080/v1/board/latest?query=查看微博热搜" `
  -Headers $headers
```

## 自动化测试

```powershell
python -m pytest
```

实时源烟测不会写数据：

```powershell
$env:PYTHONPATH = "src"
python -m hotboard smoke
```

## 云端部署

1. 阅读 [腾讯云部署清单](deploy/SCF_DEPLOYMENT.md)。
2. 构建 `dist/adp-hotboard-scf.zip`。
3. 创建采集函数、API 函数、COS 和函数 URL。
4. 阅读 [ADP 工作流配置](adp/WORKFLOW_SETUP.md)。
5. 在 ADP 创建 Widget、单工作流应用并发布体验链接。
6. 发布后运行 `scripts/verify_deployed.ps1`；默认执行 24 小时、288 次稳定性验收。

## 接口

```http
GET /v1/board/latest?query=查看实时榜单
Authorization: Bearer <token>
```

也可使用显式参数：

```text
platform=combined|weibo|baidu|toutiao|douyin|bilibili|thepaper|netease|tencent
```

响应顶层始终为：

```json
{
  "board": {
    "generated_at": "2026-08-17T17:00:00+08:00",
    "stale": false,
    "source_status": {},
    "combined": [],
    "weibo": [],
    "baidu": [],
    "toutiao": [],
    "douyin": [],
    "bilibili": [],
    "thepaper": [],
    "netease": [],
    "tencent": [],
    "view": {
      "key": "combined",
      "title": "综合榜",
      "count": 50,
      "items": []
    }
  }
}
```

## 数据边界

- 不使用平台官方 API。
- 不绕过登录、验证码、403、429 或平台访问控制。
- 不使用代理池、Cookie 池或浏览器指纹轮换。
- 网页结构发生变化时，对应适配器会失败并保留上一版数据，需更新解析逻辑。
- 使用前应由实际运营方确认目标页面条款和企业内部合规要求。
- SCF 无法访问本机 `localhost:6688`；云端八平台版本必须为 DailyHotApi 提供公网 HTTPS 地址。未配置时只有微博、百度、头条可以使用内置采集器。
