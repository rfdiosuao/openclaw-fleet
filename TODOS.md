# OpenClaw Fleet - TODO List

## 已完成事项

### 核心基础设施 ✅

| 组件 | 状态 | 说明 |
|------|------|------|
| Fleet Core API | ✅ 已部署 | https://fleet.heang.top |
| Dashboard | ✅ 已部署 | https://fleet.heang.top |
| PostgreSQL | ✅ 运行中 | 端口 5432 |
| Redis | ✅ 运行中 | 端口 6379 |
| Fleet Plugin | ✅ 已发布 | npm: openclaw-fleet-plugin@1.2.0 |
| 入口网关 | ✅ 已配置 | 火山云 2H2G + Nginx + Let's Encrypt SSL |

### 已实现功能 ✅

- **实例注册**
  - 预分配 Token 模式
  - 自注册模式（v1.2.0 新增，无需预分配）
  - 身份信息字段（v1.5.0 新增：owner、environment、project、description、location）
- **心跳保活** - 30 秒间隔
- **任务轮询** - 实例主动拉取待执行任务
- **飞书消息发送** - `feishu_send_message` 任务类型
- **Token 持久化** - 自动保存到 `~/.openclaw/fleet/.fleet_token.json`
- **Dashboard** - 实例状态监控、任务列表、身份信息展示
- **共享记忆系统** - 全文搜索、向量搜索、记忆同步

### 文档 ✅

- `docs/skill.md` - OpenClaw 接入指南
- `docs/guide.html` - HTML 版本指南
- `docs/install.sh` - 一键安装脚本

---

## 待完成事项

### 1. 实例接入 [HIGH PRIORITY]

**What**: 在 22 个 OpenClaw 实例上安装 Fleet Plugin，连接到 Fleet Core。

**步骤**:
1. 在每个 OpenClaw 实例上安装插件
2. 配置 `fleetUrl` 指向协调中心
3. 选择注册模式：
   - 自注册模式：只需 `fleetUrl` + `selfRegister: true`
   - 预分配模式：需要提前创建 Token
4. 验证连接：`/fleet_status`

**Depends on**: 各实例的访问权限
**Status**: 待执行

---

### 2. 监控系统 ✅

**What**: 部署 Prometheus + Grafana 监控。

**Status**: ✅ 已完成
- Prometheus: https://fleet.heang.top/metrics
- Grafana: https://fleet.heang.top/grafana/ (admin / fleet123)
- Redis Exporter: 端口 9121
- PostgreSQL Exporter: 端口 9187
- 告警规则已配置 (InstanceDown, HighLoad, TaskFailures)

---

### 4. 共享记忆系统 ✅

**What**: 实现 Memory Hub，支持跨实例知识共享。

**Status**: ✅ 已完成
- 全文搜索 (PostgreSQL pg_trgm)
- 向量搜索 (pgvector)
- 记忆同步协议 (pull/push/subscribe)
- memos 插件集成接口

**API 端点**:
- `POST /api/memory/save` - 保存记忆
- `GET /api/memory/search` - 全文搜索
- `GET /api/memory/fts` - TSVECTOR 搜索
- `POST /api/memory/vector_search` - 向量搜索
- `GET /api/memory/sync/pull` - 拉取记忆
- `POST /api/memory/sync/batch_save` - 批量保存
- `POST /api/memos/sync` - memos 插件同步

---

### 5. PUA 循环优化 [MEDIUM PRIORITY]

**What**: 实现持续改进模式，驱动 AI 穷尽所有方案。

**当前状态**: API 定义完成，实现待完成。

**步骤**:
1. 实现 PUA 话术生成
2. 实现改进幅度评估
3. 实现终止条件判断
4. Dashboard 显示迭代进度

**Depends on**: 无
**Status**: 待实现

---

### 6. 结果合并策略 [MEDIUM PRIORITY]

**What**: 为每种任务类型定义结果合并策略。

**Why**: 22 个实例并行执行后，需要合并成一个完整报告。

**建议策略**:
- 代码审查 → 按文件合并
- 架构设计 → 投票统计
- Bug 调查 → 按组件拼接
- 文档编写 → 按章节合并

**Depends on**: 无
**Status**: 待设计

---

### 7. 协调中心高可用 [LOW PRIORITY]

**What**: 为协调中心添加热备，消除单点故障。

**Why**: 协调中心挂了会导致全部实例瘫痪。

**方案**:
- 主从切换（Patroni + etcd）
- 负载均衡（多实例 + Nginx upstream）

**Depends on**: 资源预算
**Status**: 待设计

---

## 架构差异说明

### README 原始设计 vs 当前实现

| 组件 | README 设计 | 当前实现 | 差异说明 |
|------|------------|---------|---------|
| 入口网关 | 火山云 2H2G | 火山云 2H2G + Nginx + SSL | ✅ 已配置 |
| 实例认证 | 预分配 Token | 预分配 + 自注册 | 更灵活 |
| WebSocket | 实时推送 | HTTP 轮询 | 插件简化实现 |
| 监控 | Prometheus + Grafana | ✅ 已部署 | fleet.heang.top/grafana |
| 共享记忆 | 混合架构 | API 已定义 | 待实现同步 |
| PUA 循环 | 完整实现 | API 已定义 | 待实现逻辑 |

### 端口映射

| 服务 | 内部端口 | 外部端口 | 说明 |
|------|---------|---------|------|
| Fleet Core API | 8000 | 34444 | NAT 映射 |
| Dashboard | 80 | 34445 | NAT 映射 |
| PostgreSQL | 5432 | 5432 | 直通 |
| Redis | 6379 | 6379 | 直通 |

---

## 快速参考

### Fleet Core API 端点

```
POST /api/instance/self_register  - 自注册（推荐）
POST /api/instance/register        - 预分配注册
POST /api/instance/heartbeat       - 心跳上报
GET  /api/instance/list            - 实例列表
GET  /api/task/pending/{id}        - 获取待执行任务
POST /api/task/report/{id}         - 上报任务结果
GET  /health                       - 健康检查
```

### 插件配置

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

### 命令

```
/fleet_status    - 查看连接状态
/fleet_reconnect - 重新连接
/fleet_info      - 实例详情
/fleet_poll      - 手动轮询任务
/fleet_send      - 发送飞书消息
```