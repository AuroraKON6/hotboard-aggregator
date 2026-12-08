# 事件脉络检索服务

本服务只为集成 ADP 工作流提供历史来源检索接口：

```http
GET /api/adp/search?query=<事件或年份>&url=<当前热点原文>&limit=12
Authorization: Bearer <ECT_ADP_API_BEARER_TOKEN>
```

返回标题、发布时间、短摘要、原网页 URL 和可选公开缩略图，不返回新闻正文。ADP 的结构化
大模型节点只允许使用这些返回值生成时间线，禁止新造 URL。

## 本地运行

```powershell
cd .\backend
python -m pip install -e ".[test]"
$env:ECT_DATABASE_URL = "sqlite:///./data.db"
$env:ECT_ADP_API_BEARER_TOKEN = "replace-with-at-least-32-characters"
$env:ECT_PROVIDERS = "local,gdelt,manual"
python -m alembic upgrade head
python -m uvicorn app.main:app --host 127.0.0.1 --port 8001
```

验证：

```powershell
$headers = @{ Authorization = "Bearer replace-with-at-least-32-characters" }
Invoke-RestMethod -Headers $headers -Uri "http://127.0.0.1:8001/api/adp/search?query=2019%20%E5%B9%B4%20%E6%9F%90%E4%BA%8B%E4%BB%B6&limit=5"
```

## 部署

生产环境使用 PostgreSQL 和公网 HTTPS：

```powershell
docker build -f .\deploy\backend.Dockerfile -t event-context-service .
```

必须配置：

- `ECT_DATABASE_URL=postgresql+psycopg://...`
- `ECT_ADP_API_BEARER_TOKEN=<至少32位随机字符串>`
- `ECT_PROVIDERS=local,gdelt,manual`

详细步骤见 `deploy/ADP_DEPLOYMENT.md`。只在 ADP 中使用即时历史检索时，不需要为本服务
配置大模型密钥；时间线结构化由 ADP 工作流内的大模型节点完成。

