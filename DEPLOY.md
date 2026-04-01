# OpenClaw Fleet - 部署指南

## 目录结构

```
fleet-core/           # 协调中心 API
├── app/
│   ├── main.py       # FastAPI 主应用
│   ├── config.py     # 配置
│   ├── api/routes/   # API 路由
│   ├── models/       # 数据模型
│   └── services/     # 服务层
├── init/init.sql     # 数据库初始化
├── config/instances.txt
├── tools/generate_tokens.py
├── Dockerfile
├── docker-compose.yml
└── requirements.txt

fleet-connector/      # 连接插件
├── connector.py      # OpenClaw 实例使用
├── Dockerfile
└── requirements.txt
```

## 部署步骤

### 1. 传输代码到服务器

```bash
scp -r fleet-core root@160.202.254.29:/opt/openclaw-fleet/
scp -r fleet-connector root@160.202.254.29:/opt/openclaw-fleet/
```

### 2. 启动 Fleet Core

```bash
ssh root@160.202.254.29
cd /opt/openclaw-fleet/fleet-core
docker compose up -d
```

### 3. 生成实例 Tokens

```bash
docker exec -it fleet-api python tools/generate_tokens.py --batch config/instances.txt > /opt/tokens.txt
```

### 4. 分发 Token 到实例

将 tokens.txt 中对应实例的 Token 配置到各 OpenClaw。

## API 端点

| 端点 | 说明 |
|------|------|
| POST /api/instance/register | 实例注册 |
| POST /api/instance/heartbeat | 心跳 |
| GET /api/instance/list | 实例列表 |
| POST /api/task/submit | 提交任务 |
| GET /api/task/{id} | 任务状态 |
| POST /api/subtask/report | 子任务上报 |
| POST /api/memory/save | 保存记忆 |
| GET /api/memory/search | 搜索记忆 |
| GET /api/dashboard | Dashboard |
| WS /ws | WebSocket |
| GET /health | 健康检查 |

## 实例配置

每个 OpenClaw 实例使用 connector.py:

```python
from connector import FleetConnector

connector = FleetConnector(
    instance_id="openclaw-prod-a-01",
    instance_token="oc_xxxxx",
    fleet_url="http://160.202.254.29:8000",
    capabilities=["code_review", "bug_fix"],
    capacity=5
)
await connector.start()
```