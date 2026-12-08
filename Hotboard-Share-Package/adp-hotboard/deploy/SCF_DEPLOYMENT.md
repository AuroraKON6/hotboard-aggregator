# 腾讯云部署清单

本项目使用两个 SCF Event 函数，共用同一个 ZIP 包。传统 API 网关触发器已经停止新建，因此查询入口使用 SCF“函数 URL”。

## 1. 构建上传包

在项目根目录执行：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\build_scf.ps1
```

输出：

- `dist/adp-hotboard-scf.zip`
- `dist/adp-hotboard-scf.zip.sha256`

## 2. 创建 COS 存储桶

1. 创建私有读写存储桶，地域与云函数一致。
2. 记下完整 Bucket 名称，例如 `adp-hotboard-1250000000`。
3. 为前缀 `hotboard/snapshots/` 创建生命周期规则：对象上传 7 天后删除。
4. 不要把 Bucket 设置为公共读。

## 3. 创建运行角色

分别创建 collector 和 API 两个 SCF 运行角色：

- collector：根据 `collector-cos-policy.json` 替换地域、APPID、Bucket，只允许读取和写入 `hotboard/*`。
- API：根据 `api-cos-policy.json` 替换占位符，只允许读取 `hotboard/latest/*`。

不要把永久 SecretId/SecretKey 写入函数环境变量。SCF 运行角色会注入临时凭据。

## 4. 创建采集函数

建议配置：

| 配置 | 值 |
|---|---|
| 函数名 | `adp-hotboard-collector` |
| 函数类型 | Event 函数 |
| 运行环境 | Python 3.10，x86_64 |
| 上传方式 | 本地 ZIP |
| 执行方法 | `index.collector_handler` |
| 超时 | 60 秒 |
| 内存 | 256 MB |
| 运行角色 | collector COS 最小权限角色 |

环境变量：

```text
STORAGE_BACKEND=cos
COS_REGION=ap-guangzhou
COS_BUCKET=你的完整Bucket名称
COS_PREFIX=hotboard
HOTBOARD_LIMIT=50
MIN_SOURCE_ITEMS=20
REQUEST_TIMEOUT_SECONDS=10
STALE_AFTER_MINUTES=15
TZ=Asia/Shanghai
```

八平台版本的上游配置：

```text
DAILYHOT_API_BASE_URL=https://你的-DailyHotApi-公网域名
DAILYHOT_API_FALLBACK_DIRECT=true
```

云函数不能访问 `localhost:6688`，因此这里只接受公网 HTTPS 地址。不配置时只有微博、百度、头条使用项目内置采集器，新增五个平台会不可用。配置后，微博、百度、头条的 DailyHotApi 调用失败会自动回退到内置直采；其他五个平台保留上次成功榜单并标记延迟。

添加定时触发器：

```text
0 */5 * * * * *
```

这是腾讯云 SCF 七段 Cron，表示每 5 分钟执行一次。

先在控制台手动测试一次，期望返回：

```json
{
  "ok": true,
  "stale": false,
  "counts": {
    "combined": 50,
    "weibo": 50,
    "baidu": 50,
    "toutiao": 50,
    "douyin": 49,
    "bilibili": 50,
    "thepaper": 20,
    "netease": 50,
    "tencent": 50
  }
}
```

## 5. 创建查询函数

建议配置：

| 配置 | 值 |
|---|---|
| 函数名 | `adp-hotboard-api` |
| 函数类型 | Event 函数 |
| 运行环境 | Python 3.10，x86_64 |
| 上传方式 | 与采集函数相同的 ZIP |
| 执行方法 | `index.api_handler` |
| 超时 | 10 秒 |
| 内存 | 128 MB |
| 运行角色 | API COS 只读角色 |

环境变量：

```text
STORAGE_BACKEND=cos
COS_REGION=ap-guangzhou
COS_BUCKET=你的完整Bucket名称
COS_PREFIX=hotboard
API_BEARER_TOKEN=至少32位随机字符串
STALE_AFTER_MINUTES=15
TZ=Asia/Shanghai
```

创建“函数 URL”：

- 公网访问：开启。
- 授权类型：开放。ADP 不签名 CAM 请求，由应用层 Bearer Token 鉴权。
- CORS：关闭，ADP 工具是服务端调用。

记录生成的 HTTPS URL，并验证：

```powershell
$token = "替换为API_BEARER_TOKEN"
$baseUrl = "替换为函数URL，末尾不要重复斜杠"
Invoke-RestMethod `
  -Uri "$baseUrl/v1/board/latest?platform=combined" `
  -Headers @{ Authorization = "Bearer $token" }
```

无 Token 调用必须返回 HTTP 401。

## 6. 接入 ADP

完成函数验证后，按 `../adp/WORKFLOW_SETUP.md` 配置 ADP。需要替换：

- `adp/openapi.yaml` 中的函数 URL。
- ADP 工具中的 Bearer Token 隐藏值。

## 7. 生产检查

- COS 中存在 `hotboard/latest/board.json` 和 `hotboard/latest/status.json`。
- `hotboard/snapshots/` 生命周期规则为 7 天。
- 采集函数日志没有记录密钥。
- API 角色不能写 COS。
- API 函数 URL 匿名请求返回 401，正确 Bearer Token 返回 200。
- 任一平台连续 3 次失败时，在 SCF/CLS 监控中配置告警。

## 8. 24 小时验收

部署和 ADP 调试完成后，在项目根目录运行：

```powershell
$env:HOTBOARD_API_TOKEN = "与 API 函数一致的 Token"
.\scripts\verify_deployed.ps1 -BaseUrl "你的函数 URL"
```

脚本默认每 5 分钟检查一次，共 288 次（24 小时），同时验证匿名请求为 401、综合榜及八个来源达到各自最低条数、八个来源状态正常、数据更新时间不超过 10 分钟，最终成功率必须达到 95%。明细和汇总写入 `soak-results/`，该目录不会进入 Git。
