# Fleet Integration Skill v1.2

让 OpenClaw 实例自动连接到 Fleet Core 协调中心，实现分布式任务调度和实例管理。

## 快速安装

```bash
# 一键安装 Fleet 插件
npx openclaw-fleet-plugin
```

或通过 npm 安装：

```bash
npm install openclaw-fleet-plugin
```

## 功能特性

- **自动注册**: 启动时自动向 Fleet Core 注册实例
- **自注册模式**: 无需预分配 Token，实例可自己注册并保存凭证
- **心跳保活**: 定期上报状态，维持连接
- **任务轮询**: 自动获取分配的任务并执行
- **飞书消息**: 支持执行飞书消息发送任务
- **状态命令**: `/fleet_status`, `/fleet_reconnect`, `/fleet_info`, `/fleet_poll`, `/fleet_send`

## 配置方式

### 方式一：自注册模式（推荐，无需预分配 Token）

**最简配置**：只需指定 Fleet URL，插件自动注册并保存 Token：

```json
{
  "plugins": {
    "fleet-integration": {
      "fleetUrl": "http://160.202.254.29:34444",
      "selfRegister": true
    }
  }
}
```

启动后插件会：
1. 自动调用 `/api/instance/self_register` 获取 instance_id 和 token
2. 将凭证保存到 `~/.openclaw/fleet/.fleet_token.json`
3. 后续启动自动读取保存的凭证，无需再次注册

**自注册 API 测试**：

```bash
curl -X POST http://160.202.254.29:34444/api/instance/self_register \
  -H "Content-Type: application/json" \
  -d '{"name": "My OpenClaw", "capabilities": ["code_review"]}'

# 返回：
# {"instance_id":"auto-xxx","token":"fleet_xxx","message":"Save the token!"}
```

### 方式二：预分配 Token 模式（生产环境）

在连接前需要预分配 Token。两种方式：

**方式一：API 生成**
```bash
curl -X POST http://160.202.254.29:34444/api/admin/tokens/create \
  -H "Content-Type: application/json" \
  -d '{"instance_id": "your-instance-id", "description": "实例描述"}'
```

**方式二：数据库写入**
```python
# 生成 Token (本地执行)
import hashlib, secrets
token = "fleet_" + secrets.token_hex(16)
token_hash = hashlib.sha256(token.encode()).hexdigest()
print(f"Token (保存): {token}")
print(f"Hash (存数据库): {token_hash}")
```

```sql
-- 写入 PostgreSQL
INSERT INTO instance_tokens (instance_id, token_hash, description)
VALUES ('your-instance-id', '上面计算的hash', '实例描述');
```

### Step 2: 配置 OpenClaw

在 OpenClaw 配置文件中添加：

```json
{
  "plugins": {
    "fleet-integration": {
      "fleetUrl": "http://160.202.254.29:34444",
      "instanceId": "your-instance-id",
      "instanceToken": "fleet_your-token-here",
      "name": "实例显示名称",
      "heartbeatInterval": 30,
      "capabilities": ["code_review", "architecture", "debugging"],
      "tags": ["production", "backend"],
      "capacity": 1,
      "reportTasks": true,
      "enableTaskExecution": true,
      "pollInterval": 5
    }
  }
}
```

### Step 3: 重启验证

重启 OpenClaw 后执行：

```
/fleet_status
```

预期输出：
```
Fleet Integration Status
Instance ID: your-instance-id
Connected: yes
Fleet URL: http://160.202.254.29:34444
Current Load: 0
Fleet Health: healthy
```

## 配置字段说明

| 字段 | 必需 | 默认值 | 说明 |
|------|------|--------|------|
| `fleetUrl` | ✅ | - | Fleet Core API 地址 |
| `selfRegister` | ❌ | false | 启用自注册模式（无需预分配 Token） |
| `instanceId` | 自注册时可选 | - | 实例唯一标识（自注册时自动生成） |
| `instanceToken` | 自注册时可选 | - | 预分配的认证 Token |
| `name` | ❌ | instanceId | 实例显示名称 |
| `heartbeatInterval` | ❌ | 30 | 心跳间隔秒数 (10-120) |
| `capabilities` | ❌ | [] | 实例能力列表 |
| `tags` | ❌ | [] | 实例标签 (任务路由) |
| `capacity` | ❌ | 1 | 最大并发任务数 (1-10) |
| `reportTasks` | ❌ | true | 上报 Agent 会话为任务 |
| `enableTaskExecution` | ❌ | true | 启用任务轮询执行 |
| `pollInterval` | ❌ | 5 | 任务轮询间隔秒数 |

**自注册模式 vs 预分配模式**：

| 模式 | 配置 | 适用场景 |
|------|------|----------|
| **自注册** | 只需 `fleetUrl` + `selfRegister: true` | 开发测试、内部网络、快速部署 |
| **预分配** | 需要 `instanceId` + `instanceToken` | 生产环境、受控网络、安全审计 |

## 使用命令

安装后可用以下命令：

| 命令 | 说明 |
|------|------|
| `/fleet_status` | 查看连接状态 |
| `/fleet_reconnect` | 强制重新连接 |
| `/fleet_info` | 查看实例详细信息 |
| `/fleet_poll` | 手动轮询任务 |
| `/fleet_send <to> <message>` | 发送飞书消息 |

## 任务类型支持

| 类型 | 说明 | 执行方式 |
|------|------|----------|
| `feishu_send_message` | 发送飞书消息 | 调用 OpenClaw 飞书能力 |
| `agent_session` | Agent 会话追踪 | 自动记录 |
| `code_review` | 代码审查 | 需要 Agent 会话 |

## 提交任务示例

通过 API 向实例提交任务：

```bash
curl -X POST http://160.202.254.29:34444/api/task/submit \
  -H "Content-Type: application/json" \
  -d '{
    "type": "feishu_send_message",
    "payload": {
      "to": "ou_xxxx",
      "message": "你好，这是来自 Fleet 的消息"
    },
    "strategy": "best_fit"
  }'
```

## 更新插件

```bash
# 更新到最新版本
npm update openclaw-fleet-plugin

# 或指定版本
npm install openclaw-fleet-plugin@latest
```

## 故障排查

| 问题 | 原因 | 解决方案 |
|------|------|----------|
| Connected: no | 网络不通或 Token 无效 | 检查 fleetUrl，验证 Token |
| Permission denied | Token 未预分配 | 在 instance_tokens 表添加记录 |
| Heartbeat failed | 网络中断 | 使用 `/fleet_reconnect` |
| Token 不匹配 | instanceId 与 Token 不对应 | 确保 instanceId 一致 |

## 监控面板

访问 Dashboard 查看所有实例状态：

- **面板地址**: http://160.202.254.29:34445/
- **API 健康检查**: http://160.202.254.29:34444/health
- **实例列表**: http://160.202.254.29:34444/api/instance/list

## API 端点

| 端点 | 方法 | 说明 |
|------|------|------|
| `/api/instance/register` | POST | 注册实例 |
| `/api/instance/heartbeat` | POST | 发送心跳 |
| `/api/instance/unregister` | POST | 注销实例 |
| `/api/instance/{id}` | GET | 获取实例信息 |
| `/api/instance/list` | GET | 列出所有实例 |
| `/api/task/submit` | POST | 提交任务 |
| `/api/task/pending/{instance_id}` | GET | 获取待执行任务 |
| `/api/task/report/{subtask_id}` | POST | 上报任务结果 |

## 架构说明

```
┌─────────────────────────────────────────────────────────────────┐
│                        Fleet Core 服务器                         │
│                    160.202.254.29:34444                         │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────┐      │
│  │  Fleet API   │    │  PostgreSQL  │    │    Redis     │      │
│  │  (FastAPI)   │◄──►│   数据存储    │    │    缓存      │      │
│  └──────────────┘    └──────────────┘    └──────────────┘      │
└─────────────────────────────────────────────────────────────────┘
                              ▲
                              │ HTTP API
        ┌─────────────────────┼─────────────────────┐
        │                     │                     │
   ┌────┴────┐           ┌────┴────┐          ┌────┴────┐
   │ OpenClaw│           │ OpenClaw│          │ OpenClaw│
   │ 实例 1  │           │ 实例 2  │          │ 实例 N  │
   │fleet插件│           │fleet插件│          │fleet插件│
   └─────────┘           └─────────┘          └─────────┘
```

## 版本信息

- **插件版本**: 1.2.0（新增自注册模式）
- **Fleet Core**: 1.0
- **文档更新**: 2026-04-02

**v1.2.0 新功能**：
- `selfRegister` 模式：无需预分配 Token，实例自动注册
- Token 自动保存到 `~/.openclaw/fleet/.fleet_token.json`
- 重启后自动读取保存的凭证

## 技术支持

- **npm 包**: https://www.npmjs.com/package/openclaw-fleet-plugin
- **问题反馈**: 通过 Dashboard 或 API 提交