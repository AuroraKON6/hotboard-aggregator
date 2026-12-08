# 公网服务部署与 ADP 接入

ADP 工具节点只能调用可访问的 HTTP(S) API。生产环境必须把本项目 API 部署到公网 HTTPS，
并使用 Bearer Token 保护 `/api/adp/search`。

## 推荐拓扑

```text
公网 HTTPS 域名
  ├─ /              React 前端（热榜辅助入口）
  └─ /api/*         FastAPI
                       ├─ PostgreSQL
                       ├─ GDELT / 其他来源
                       └─ 独立 Worker（Web 深度分析）

腾讯 ADP 单工作流
  └─ HTTP 工具调用 /api/adp/search
```

ADP 的即时搜索只调用来源检索接口，不依赖 Worker；热榜按钮打开的 Web 深度分析页使用
API + Worker。生产环境不要使用 SQLite 多实例部署。

## 本地容器验收

1. 复制根目录 `.env.example` 为 `.env`，额外设置：

```text
POSTGRES_PASSWORD=随机数据库密码
ECT_ADP_API_BEARER_TOKEN=至少32位随机字符串
```

2. 启动：

```powershell
docker compose up --build -d
```

3. 验证：

```powershell
$token = "与 ECT_ADP_API_BEARER_TOKEN 相同"
Invoke-RestMethod `
  -Uri "http://localhost:8080/api/adp/search?query=2019%20%E5%B9%B4%20%E6%9F%90%E4%BA%8B%E4%BB%B6&limit=5" `
  -Headers @{ Authorization = "Bearer $token" }
```

匿名请求在配置 Token 后必须返回 401。浏览器打开 <http://localhost:8080> 应显示 Web 辅助程序。

## 腾讯云生产部署

可以使用腾讯云容器服务/云托管部署两个镜像，并使用 TencentDB for PostgreSQL：

1. 把 `deploy/backend.Dockerfile` 与 `deploy/frontend.Dockerfile` 构建后推送到 TCR。
2. 创建 PostgreSQL，启用 TLS、自动备份与最小权限账号。
3. 部署 `backend` 服务；启动命令保持 Dockerfile 默认命令。
4. 以同一 backend 镜像创建 `worker` 服务，启动命令改为
   `alembic upgrade head && python -m app.worker`，不开放公网端口。
5. 部署 `frontend`，让 `/api/*` 反向代理到 backend；或使用云负载均衡配置相同路由。
6. 绑定已备案/可用的 HTTPS 域名，证书有效，禁止只暴露 HTTP。
7. 在后端设置环境变量：

```text
ECT_DATABASE_URL=postgresql+psycopg://...
ECT_ADP_API_BEARER_TOKEN=<至少32位随机字符串>
ECT_HOTBOARD_BASE_URL=<原热榜公网HTTPS API，可选>
ECT_HOTBOARD_BEARER_TOKEN=<原热榜Token，可选>
ECT_PROVIDERS=local,gdelt,manual
ECT_GDELT_BASE_URL=https://api.gdeltproject.org/api/v2/doc/doc
```

Web 深度分析如需后端 LLM，再配置 `ECT_LLM_BASE_URL/API_KEY/MODEL`。ADP Widget 时间线由 ADP
大模型节点生成，因此只使用 ADP 功能时不需要给后端配置 LLM 密钥。

## ADP 接入

1. 将 `../adp/openapi.yaml` 的 server URL 替换为生产 HTTPS 根地址。
2. 在 ADP 导入工具并配置隐藏 Header：
   `Authorization: Bearer <ECT_ADP_API_BEARER_TOKEN>`。
3. 按 `../adp/WORKFLOW_SETUP.md` 创建三个 Widget 和工作流。
4. 正式发布前轮换一次测试 Token，确认旧 Token 返回 401、新 Token 返回 200。

## 运行监控

- `/api/health` 成功率与 P95 延迟。
- `/api/adp/search` 401、422、5xx 比例以及 provider report 中的 error。
- GDELT 外部超时；单 provider 失败不应导致整个响应 5xx。
- Worker failed 任务数与最长 pending 时间。
- PostgreSQL 连接数、空间与备份恢复演练。
