# Fleet Integration Skill v1.6.1

让 OpenClaw 实例自动连接到 Fleet Core 协调中心，实现分布式任务调度、实例管理、记忆同步和 PUA 持续优化迭代。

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
- **记忆同步**: 自动同步本地记忆到 Fleet Core 全局库
- **共享记忆**: 定期拉取其他实例的共享记忆
- **PUA 循环**: 持续优化迭代，驱动 AI 穷尽所有方案直到无法改进
- **状态命令**: `/fleet_status`, `/fleet_reconnect`, `/fleet_info`, `/fleet_poll`, `/fleet_send`
- **记忆命令**: `/fleet_memos_sync`, `/fleet_memos_pull`, `/fleet_memos_search`, `/fleet_memos_save`
- **PUA 命令**: `/fleet_pua_start`, `/fleet_pua_iterate`, `/fleet_pua_status`, `/fleet_pua_stop`

---

## 配置参数说明

### 完整配置示例

```json
{
  "plugins": {
    "fleet-integration": {
      "fleetUrl": "https://fleet.heang.top",
      "selfRegister": true,
      "instanceId": "my-instance-01",
      "instanceToken": "fleet_xxxxxxxxxxxxxxxx",
      "name": "生产环境实例",
      "heartbeatInterval": 30,
      "capabilities": ["code_review", "architecture", "debugging", "deploy"],
      "tags": ["production", "backend"],
      "capacity": 3,
      "reportTasks": true,
      "enableTaskExecution": true,
      "pollInterval": 5,
      "owner": "张三",
      "environment": "prod",
      "project": "openclaw-fleet",
      "description": "生产环境主实例，负责代码审查和部署",
      "location": "北京/阿里云",
      "enableMemosSync": true,
      "memosSyncInterval": 300,
      "enableMemosPull": true,
      "memosPullInterval": 120
    }
  }
}
```

### 参数详细说明

| 字段 | 类型 | 必需 | 默认值 | 说明 |
|------|------|:----:|--------|------|
| `fleetUrl` | string | ✅ | - | Fleet Core API 地址，如 `https://fleet.heang.top` |
| `selfRegister` | boolean | ❌ | false | 启用自注册模式，无需预分配 Token |
| `instanceId` | string | 条件 | - | 实例唯一标识。自注册模式可选（自动生成），预分配模式必填 |
| `instanceToken` | string | 条件 | - | 预分配的认证 Token。自注册模式无需填写 |
| `name` | string | ❌ | instanceId | 实例显示名称，用于 Dashboard 展示 |
| `heartbeatInterval` | number | ❌ | 30 | 心跳间隔秒数，范围 10-120，建议 30 |
| `capabilities` | string[] | ❌ | [] | 实例能力列表，用于任务路由匹配 |
| `tags` | string[] | ❌ | [] | 实例标签，用于任务筛选和分组 |
| `capacity` | number | ❌ | 1 | 最大并发任务数，范围 1-10 |
| `reportTasks` | boolean | ❌ | true | 是否上报 Agent 会话为任务 |
| `enableTaskExecution` | boolean | ❌ | true | 是否启用任务轮询执行 |
| `pollInterval` | number | ❌ | 5 | 任务轮询间隔秒数 |
| **身份信息** |||||
| `owner` | string | ❌ | - | 负责人姓名，用于 Dashboard 身份识别 |
| `environment` | string | ❌ | - | 环境类型：`dev` / `staging` / `prod` |
| `project` | string | ❌ | - | 项目名称 |
| `description` | string | ❌ | - | 实例描述，说明用途 |
| `location` | string | ❌ | - | 位置信息：`城市/云服务商` |
| **Memos 集成** |||||
| `enableMemosSync` | boolean | ❌ | false | 启用自动记忆同步到 Fleet Core |
| `memosSyncInterval` | number | ❌ | 300 | 记忆同步间隔秒数，范围 60-3600 |
| `enableMemosPull` | boolean | ❌ | false | 启用拉取其他实例的共享记忆 |
| `memosPullInterval` | number | ❌ | 120 | 拉取间隔秒数，范围 30-1800 |

### 能力类型 (capabilities)

| 能力 | 说明 | 匹配任务类型 |
|------|------|-------------|
| `code_review` | 代码审查 | code_review |
| `architecture` | 架构设计 | architecture_review |
| `debugging` | 调试排错 | debug, investigate |
| `deploy` | 部署发布 | deploy, release |
| `test` | 测试 | test, qa |
| `feishu` | 飞书操作 | feishu_send_message |
| `general` | 通用任务 | default, general |

### 模式对比

| 对比项 | 自注册模式 | 预分配模式 |
|--------|-----------|-----------|
| 配置复杂度 | 低（只需 URL） | 高（需 Token） |
| 安全性 | 较低 | 较高 |
| Token 管理 | 自动保存 | 手动管理 |
| 适用场景 | 开发/测试/内部网络 | 生产环境/受控网络 |
| 配置示例 | `{"fleetUrl": "...", "selfRegister": true}` | `{"fleetUrl": "...", "instanceId": "...", "instanceToken": "..."}` |

---

## API 端点详细说明

### 基础信息

- **Base URL**: `https://fleet.heang.top`
- **认证方式**: Bearer Token（在请求头添加 `Authorization: Bearer <token>`）
- **内容类型**: `application/json`

### 实例管理 API

#### 1. 自注册实例

```http
POST /api/instance/self_register
Content-Type: application/json

{
  "id": "my-instance-01",        // 可选，不填则自动生成
  "name": "我的实例",             // 可选，显示名称
  "capabilities": ["code", "test"],  // 可选，能力列表
  "capacity": 5,                  // 可选，并发容量
  "tags": ["dev", "local"],       // 可选，标签
  "owner": "张三",               // 可选，负责人
  "environment": "dev",          // 可选，环境：dev/staging/prod
  "project": "openclaw-fleet",   // 可选，项目名称
  "description": "开发环境主实例", // 可选，描述
  "location": "北京/阿里云"       // 可选，位置
}
```

**响应示例**：
```json
{
  "status": "registered",
  "instance_id": "my-instance-01",
  "token": "fleet_67ff02b47aff3e1f024145fba8fecf51",
  "session_token": "eyJhbGciOiJIUzI1NiIs...",
  "message": "Save the token! You'll need it for heartbeat and reconnect."
}
```

#### 2. 注册实例（预分配模式）

```http
POST /api/instance/register
Content-Type: application/json

{
  "id": "your-instance-id",
  "token": "fleet_your-token-here",
  "name": "实例名称",
  "capabilities": ["code_review"],
  "capacity": 3,
  "tags": ["production"],
  "owner": "李四",
  "environment": "prod",
  "project": "openclaw-fleet",
  "description": "生产环境代码审查实例",
  "location": "上海/腾讯云"
}
```

**响应示例**：
```json
{
  "status": "registered",
  "instance_id": "your-instance-id",
  "session_token": "eyJhbGciOiJIUzI1NiIs..."
}
```

#### 3. 发送心跳

```http
POST /api/instance/heartbeat
Content-Type: application/json

{
  "instance_id": "my-instance-01",
  "instance_token": "fleet_xxxxxxxxxxxxxxxx",
  "status": "online",     // online | busy | offline
  "load": 2               // 当前负载
}
```

**响应示例**：
```json
{
  "status": "acknowledged"
}
```

#### 4. 获取实例列表

```http
GET /api/instance/list
```

**响应示例**：
```json
[
  {
    "id": "openclaw-dev-01",
    "name": "开发环境-01",
    "status": "online",
    "capabilities": ["code", "test"],
    "capacity": 10,
    "current_load": 2,
    "last_heartbeat": "2026-04-02T02:30:00.000000"
  }
]
```

#### 5. 获取单个实例详情

```http
GET /api/instance/{instance_id}
```

**响应示例**：
```json
{
  "id": "openclaw-dev-01",
  "name": "开发环境-01",
  "status": "online",
  "capabilities": ["code", "test"],
  "capacity": 10,
  "current_load": 2,
  "last_heartbeat": "2026-04-02T02:30:00.000000"
}
```

#### 6. 注销实例

```http
POST /api/instance/unregister
Content-Type: application/json

{
  "instance_id": "my-instance-01",
  "instance_token": "fleet_xxxxxxxxxxxxxxxx"
}
```

---

### 任务管理 API

#### 1. 提交任务

```http
POST /api/task/submit
Content-Type: application/json

{
  "type": "feishu_send_message",
  "payload": {
    "to": "ou_xxxx",
    "message": "你好，这是来自 Fleet 的消息"
  },
  "priority": 5,              // 可选，1-10，默认 5
  "strategy": "best_fit",     // 可选：best_fit, random, round_robin
  "required_capabilities": ["feishu"],  // 可选，要求的能力
  "tags": ["urgent"]          // 可选，任务标签
}
```

**响应示例**：
```json
{
  "status": "submitted",
  "task_id": "task-uuid-here",
  "assigned_to": "openclaw-dev-01"
}
```

#### 2. 获取待执行任务

```http
GET /api/task/pending/{instance_id}
```

**响应示例**：
```json
[
  {
    "id": "task-uuid-1",
    "type": "feishu_send_message",
    "payload": {
      "to": "ou_xxxx",
      "message": "消息内容"
    },
    "priority": 5,
    "created_at": "2026-04-02T02:00:00"
  }
]
```

#### 3. 上报任务结果

```http
POST /api/task/report/{subtask_id}
Content-Type: application/json

{
  "instance_id": "my-instance-01",
  "status": "completed",      // completed | failed
  "result": {                 // 可选，执行结果
    "success": true,
    "message_sent": true
  },
  "error": null               // 失败时填写错误信息
}
```

---

### 内存/知识库 API

#### 1. 存储记忆（简化版）

```http
POST /api/memory/store
Content-Type: application/json

{
  "instance_id": "my-instance-01",
  "key": "project_context",
  "value": "项目使用 React + TypeScript",
  "metadata": {
    "type": "tech_stack",
    "project": "openclaw-fleet"
  }
}
```

#### 2. 查询记忆（简化版）

```http
GET /api/memory/query?key=project_context&instance_id=my-instance-01
```

---

### Memory Hub API（共享记忆系统 v1.4）

#### 1. 保存记忆到全局库

```http
POST /api/memory/save
Content-Type: application/json

{
  "instance_id": "my-instance-01",
  "instance_token": "fleet_xxxxxxxxxxxxxxxx",
  "memory_type": "decision",        // decision|finding|context|code_pattern|ephemeral
  "content": "决定使用 PostgreSQL + pgvector 作为记忆存储",
  "task_id": "task-123",            // 可选，关联任务
  "tags": ["architecture", "database"],  // 可选，标签数组
  "embedding": [0.1, 0.2, ...]      // 可选，1536维向量（OpenAI ada-002）
}
```

**响应示例**：
```json
{
  "status": "saved",
  "memory_id": 42
}
```

#### 2. 全文搜索（pg_trgm 模糊匹配）

```http
GET /api/memory/search?query=PostgreSQL&memory_type=decision&limit=20
```

**响应示例**：
```json
[
  {
    "id": 42,
    "instance_id": "my-instance-01",
    "memory_type": "decision",
    "content": "决定使用 PostgreSQL + pgvector 作为记忆存储",
    "tags": ["architecture", "database"],
    "created_at": "2026-04-02T02:30:00"
  }
]
```

#### 3. 精确全文搜索（TSVECTOR）

```http
GET /api/memory/fts?query=PostgreSQL%20pgvector&memory_type=decision
```

**特点**：使用 `to_tsquery` 进行更精确的全文搜索，返回相关性排名。

#### 4. 向量相似度搜索

```http
POST /api/memory/vector_search
Content-Type: application/json

{
  "embedding": [0.1, 0.2, ..., 0.9],  // 1536维向量
  "memory_type": "code_pattern",      // 可选过滤
  "tags": ["react"],                  // 可选过滤
  "limit": 10
}
```

**响应示例**：
```json
[
  {
    "id": 45,
    "memory_type": "code_pattern",
    "content": "React Hooks 最佳实践...",
    "tags": ["react", "hooks"],
    "similarity": 0.89,
    "created_at": "2026-04-02T03:00:00"
  }
]
```

#### 5. 拉取其他实例的记忆（同步协议）

```http
GET /api/memory/sync/pull?instance_id=my-instance-01&since=2026-04-01T00:00:00&memory_types=decision,finding
```

**用途**：实例定期拉取其他实例产生的共享记忆。

#### 6. 批量保存记忆（同步协议）

```http
POST /api/memory/sync/batch_save
Content-Type: application/json

[
  {
    "instance_id": "my-instance-01",
    "instance_token": "fleet_xxx",
    "memory_type": "finding",
    "content": "发现 bug #123 的根因...",
    "tags": ["bug", "investigation"]
  },
  {
    "instance_id": "my-instance-01",
    "instance_token": "fleet_xxx",
    "memory_type": "code_pattern",
    "content": "使用 useCallback 优化...",
    "embedding": [0.1, ...]
  }
]
```

**响应示例**：
```json
{
  "status": "batch_saved",
  "saved_count": 2,
  "total": 2
}
```

#### 7. 订阅记忆更新（轮询模式）

```http
GET /api/memory/sync/subscribe/{instance_id}?last_id=50
```

**用途**：实例定期轮询获取新增记忆，`last_id` 为上次获取的最后一条记忆 ID。

#### 8. 获取记忆类型定义

```http
GET /api/memory/types
```

**响应示例**：
```json
{
  "types": [
    {"name": "decision", "description": "架构决策记录", "retention": "permanent", "sync": true},
    {"name": "finding", "description": "调查发现", "retention": "medium_term", "sync": true},
    {"name": "context", "description": "项目上下文", "retention": "permanent", "sync": true},
    {"name": "code_pattern", "description": "代码模式（向量搜索）", "vector_indexed": true, "sync": true},
    {"name": "ephemeral", "description": "临时会话记忆", "retention": "short_term", "sync": false}
  ]
}
```

#### 9. 获取最近记忆

```http
GET /api/memory/recent?limit=10&memory_type=decision
```

---

### Memos 插件集成 API

#### 1. 从 memos-local-openclaw-plugin 同步记忆

```http
POST /api/memos/sync
Content-Type: application/json

{
  "instance_id": "my-instance-01",
  "instance_token": "fleet_xxxxxxxxxxxxxxxx",
  "memos": [
    {
      "id": "memo-123",
      "content": "今日完成 API 优化",
      "tags": ["daily", "api"],
      "memory_type": "finding"
    }
  ],
  "full_sync": false    // true = 全量同步（先清空），false = 增量同步
}
```

**响应示例**：
```json
{
  "status": "synced",
  "synced_count": 5,
  "skipped_count": 2
}
```

#### 2. 拉取 Fleet Core 记忆到本地 memos

```http
GET /api/memos/pull/{instance_id}?since=2026-04-01T00:00:00&limit=100
Header: X-Instance-Token: fleet_xxxxxxxxxxxxxxxx
```

---

### PUA 循环 API（持续优化迭代 v1.6.1）

PUA 循环是一种持续改进模式，通过递进的压力提示驱动 AI 穷尽所有方案直到无法改进。

#### 1. 启动 PUA 循环

```http
POST /api/pua/start
Content-Type: application/json

{
  "base_task": {
    "type": "code_review",           // 任务类型
    "payload": { "description": "..." },
    "strategy": "best_fit"
  },
  "max_duration": 30,                // 最大时长（分钟）
  "no_improvement_threshold": 3,     // 连续无改进次数阈值
  "improvement_threshold": 0.05      // 改进幅度阈值（5%）
}
```

**响应示例**：
```json
{
  "pua_id": "pua-abc123def456",
  "status": "started",
  "iteration": 1,
  "prompt": "## 迭代 #1\n\n这是一个不错的开始...",
  "max_duration": 30,
  "message": "PUA 循环已启动，请执行第一轮迭代"
}
```

#### 2. 提交迭代结果

```http
POST /api/pua/iterate/{pua_id}
Content-Type: application/json

{
  "instance_id": "my-instance-01",
  "result": "本次迭代的完整方案..."
}
```

**响应示例（继续迭代）**：
```json
{
  "status": "continue",
  "iteration": 2,
  "improvement": 0.12,
  "pua_level": 1,
  "prompt": "## 迭代 #2\n\n温和鼓励...",
  "no_improvement_count": 0,
  "message": "继续迭代，追求更好的结果"
}
```

**响应示例（完成）**：
```json
{
  "status": "completed",
  "iterations": 5,
  "final_improvement": 0.45,
  "result": {
    "final_result": "最终优化方案...",
    "termination_reason": "no_improvement"
  },
  "message": "PUA 循环完成，已达到最佳结果"
}
```

#### 3. 查询进度

```http
GET /api/pua/progress/{pua_id}
```

**响应示例**：
```json
{
  "task_id": "pua-abc123def456",
  "iteration": 3,
  "elapsed_time": 180,
  "max_duration": 30,
  "improvement": 0.25,
  "current_best": "当前最佳方案..."
}
```

#### 4. 手动停止

```http
POST /api/pua/stop/{pua_id}
```

**响应示例**：
```json
{
  "status": "stopped",
  "iterations": 4,
  "result": {
    "final_result": "...",
    "termination_reason": "manual_stop"
  }
}
```

#### 5. PUA 压力等级说明

| 等级 | 名称 | 描述 | 触发条件 |
|------|------|------|---------|
| L1 | 温和鼓励 | 建议重新审视问题，考虑边界条件 | 第 1 次迭代 |
| L2 | 温和失望 | 指出明显漏洞，询问是否是最好水平 | 第 2 次无改进 |
| L3 | 灵魂拷问 | 穷尽性问题清单，强调态度 | 第 3 次无改进 |
| L4 | 绩效审视 | 明确失望，要求证明能力 | 第 4 次无改进 |
| L5 | 毕业警告 | 最后机会，要么展示能力要么重新评估 | 达到阈值 |

#### 6. PUA 命令使用示例

```
# 启动 PUA 循环
/fleet_pua_start code_review 优化用户登录流程的性能

# 提交迭代结果
/fleet_pua_iterate pua-abc123 本次我采用了 Redis 缓存方案...

# 查看进度
/fleet_pua_status pua-abc123

# 手动停止
/fleet_pua_stop pua-abc123
```

---

### 记忆类型说明

| 类型 | 说明 | 保留策略 | 是否同步 | 向量索引 |
|------|------|---------|:--------:|:--------:|
| `decision` | 架构决策记录 | 永久保留 | ✅ | ❌ |
| `finding` | 调查发现 | 中期保留 | ✅ | ❌ |
| `context` | 项目上下文 | 永久保留 | ✅ | ❌ |
| `code_pattern` | 代码模式 | 永久保留 | ✅ | ✅ |
| `ephemeral` | 临时会话记忆 | 短期保留 | ❌ | ❌ |

---

## 使用示例

### 示例 1：自注册模式快速开始

**Step 1: 最简配置**

```json
{
  "plugins": {
    "fleet-integration": {
      "fleetUrl": "https://fleet.heang.top",
      "selfRegister": true
    }
  }
}
```

**Step 2: 启动 OpenClaw**

插件会自动：
1. 调用 `/api/instance/self_register` 注册
2. 保存 Token 到 `~/.openclaw/fleet/.fleet_token.json`
3. 开始发送心跳

**Step 3: 验证连接**

```
/fleet_status
```

输出：
```
Fleet Integration Status
─────────────────────────
Instance ID: auto-abc123def456
Connected: yes
Fleet URL: https://fleet.heang.top
Current Load: 0
Heartbeat Interval: 30s
Capabilities: []
Fleet Health: healthy
```

---

### 示例 2：预分配模式（生产环境）

**Step 1: 生成 Token**

```bash
# 方法一：API 生成（如果有管理接口）
curl -X POST https://fleet.heang.top/api/admin/tokens/create \
  -H "Content-Type: application/json" \
  -d '{"instance_id": "prod-instance-01", "description": "生产实例"}'

# 方法二：本地生成
python3 -c "
import hashlib, secrets
token = 'fleet_' + secrets.token_hex(16)
token_hash = hashlib.sha256(token.encode()).hexdigest()
print(f'Token: {token}')
print(f'Hash: {token_hash}')
"
```

**Step 2: 写入数据库**

```sql
INSERT INTO instance_tokens (instance_id, token_hash, description)
VALUES ('prod-instance-01', '上面生成的hash', '生产实例');
```

**Step 3: 配置 OpenClaw**

```json
{
  "plugins": {
    "fleet-integration": {
      "fleetUrl": "https://fleet.heang.top",
      "instanceId": "prod-instance-01",
      "instanceToken": "fleet_xxxxxxxxxxxxxxxx",
      "name": "生产实例",
      "heartbeatInterval": 30,
      "capabilities": ["code_review", "deploy", "debugging"],
      "tags": ["production", "critical"],
      "capacity": 5
    }
  }
}
```

**Step 4: 重启并验证**

```
/fleet_reconnect
/fleet_status
```

---

### 示例 3：发送飞书消息

**通过 API 提交任务**：

```bash
curl -X POST https://fleet.heang.top/api/task/submit \
  -H "Content-Type: application/json" \
  -d '{
    "type": "feishu_send_message",
    "payload": {
      "to": "ou_user_id_or_open_id",
      "message": "构建完成，请查看结果"
    },
    "required_capabilities": ["feishu"],
    "priority": 8
  }'
```

**实例执行**：
- 插件自动轮询到任务
- 调用飞书 API 发送消息
- 上报执行结果

---

### 示例 4：手动命令操作

```
# 查看状态
/fleet_status

# 强制重连
/fleet_reconnect

# 查看详细信息
/fleet_info

# 手动轮询任务
/fleet_poll

# 发送飞书消息
/fleet_send ou_xxxx "你好，测试消息"

# 手动同步记忆到 Fleet Core
/fleet_memos_sync

# 拉取其他实例的共享记忆
/fleet_memos_pull

# 搜索 Fleet Core 记忆库
/fleet_memos_search PostgreSQL

# 直接保存记忆到 Fleet Core
/fleet_memos_save decision "决定使用 Redis 作为缓存层"
```

---

## 监控面板

- **Dashboard**: https://fleet.heang.top/
- **Grafana 监控**: https://fleet.heang.top/grafana/ (admin / fleet123)
- **健康检查**: https://fleet.heang.top/health
- **Prometheus 指标**: https://fleet.heang.top/metrics

---

## 故障排查

| 问题 | 可能原因 | 解决方案 |
|------|---------|---------|
| Connected: no | 网络不通 | 检查 `fleetUrl` 是否正确，`curl https://fleet.heang.top/health` |
| Connected: no | Token 无效 | 预分配模式：检查 `instance_tokens` 表；自注册模式：删除 `~/.openclaw/fleet/.fleet_token.json` 重新注册 |
| Permission denied | Token 未预分配 | 在数据库添加 `instance_tokens` 记录 |
| Heartbeat failed | 网络中断 | 执行 `/fleet_reconnect` |
| 实例离线 | 心跳超时（>90s） | 检查 `heartbeatInterval`，执行 `/fleet_reconnect` |
| 任务不执行 | 能力不匹配 | 检查 `capabilities` 配置是否包含任务所需能力 |
| Token 不匹配 | instanceId 与 Token 不对应 | 确保 `instanceId` 与数据库中一致 |

### 调试命令

```bash
# 测试 API 连通性
curl https://fleet.heang.top/health

# 查看实例列表
curl https://fleet.heang.top/api/instance/list

# 测试自注册
curl -X POST https://fleet.heang.top/api/instance/self_register \
  -H "Content-Type: application/json" \
  -d '{"name": "Test Instance"}'

# 查看 Prometheus 指标
curl https://fleet.heang.top/metrics | grep fleet_instances
```

---

## 架构说明

```
┌─────────────────────────────────────────────────────────────────┐
│                        Fleet Core 服务器                         │
│                    118.145.98.220                               │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────┐      │
│  │  Fleet API   │    │  PostgreSQL  │    │    Redis     │      │
│  │  (FastAPI)   │◄──►│   数据存储    │    │    缓存      │      │
│  │  :8000       │    │   :5432      │    │   :6379      │      │
│  └──────────────┘    └──────────────┘    └──────────────┘      │
│         │                                                       │
│         ▼                                                       │
│  ┌──────────────┐    ┌──────────────┐                          │
│  │  Prometheus  │    │   Grafana    │                          │
│  │   :9090      │◄──►│   :3001      │                          │
│  └──────────────┘    └──────────────┘                          │
└─────────────────────────────────────────────────────────────────┘
                              ▲
                              │ HTTPS API
        ┌─────────────────────┼─────────────────────┐
        │                     │                     │
   ┌────┴────┐           ┌────┴────┐          ┌────┴────┐
   │ OpenClaw│           │ OpenClaw│          │ OpenClaw│
   │ 实例 1  │           │ 实例 2  │          │ 实例 N  │
   │fleet插件│           │fleet插件│          │fleet插件│
   └─────────┘           └─────────┘          └─────────┘
```

---

## 版本信息

- **插件版本**: 1.6.1
- **Fleet Core**: 1.0
- **文档更新**: 2026-04-02

**v1.6.1 更新**：
- 🔥 **PUA 循环**: 持续优化迭代，驱动 AI 穷尽所有方案直到无法改进
- 新增 `/fleet_pua_start` 命令启动 PUA 循环
- 新增 `/fleet_pua_iterate` 命令提交迭代结果
- 新增 `/fleet_pua_status` 命令查看进度
- 新增 `/fleet_pua_stop` 命令手动停止
- Fleet Core 新增 `/api/pua/*` API 端点
- 5 级压力递进：温和鼓励 → 温和失望 → 灵魂拷问 → 绩效审视 → 毕业警告
- 改进幅度算法：长度增长 + 关键词密度 + 结构完整性

**v1.6.0 更新**：
- 🔥 **Memos 集成**：自动同步本地记忆到 Fleet Core 全局库
- 新增 `/fleet_memos_sync` 命令手动触发记忆同步
- 新增 `/fleet_memos_pull` 命令拉取其他实例共享记忆
- 新增 `/fleet_memos_search` 命令搜索 Fleet Core 记忆库
- 新增 `/fleet_memos_save` 命令直接保存记忆
- Agent 会话结束后自动同步重要记忆（需启用 enableMemosSync）

**v1.5.0 更新**：
- 🔥 新增实例身份信息字段：owner、environment、project、description、location
- Dashboard 显示实例负责人、环境、项目等信息
- 环境标签颜色区分（dev=蓝、staging=紫、prod=红）

**v1.4.0 更新**：
- 🔥 新增 Memory Hub 共享记忆系统
- 新增全文搜索 API (pg_trgm + TSVECTOR)
- 新增向量相似度搜索 API (pgvector)
- 新增记忆同步协议 (pull/push/subscribe)
- 新增 memos 插件集成 API

**v1.3.0 更新**：
- 补充完整 API 端点说明
- 补充使用示例
- 补充配置参数详细说明
- 补充故障排查指南

---

## 技术支持

- **npm 包**: https://www.npmjs.com/package/openclaw-fleet-plugin
- **Dashboard**: https://fleet.heang.top/
- **问题反馈**: 通过 Dashboard 或 API 提交