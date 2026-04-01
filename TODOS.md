# OpenClaw Fleet - TODO List

## 已完成事项

### 核心基础设施 ✅

| 组件 | 状态 | 说明 |
|------|------|------|
| Fleet Core API | ✅ 已部署 | http://160.202.254.29:34444 |
| Dashboard | ✅ 已部署 | http://160.202.254.29:34445 |
| PostgreSQL | ✅ 运行中 | 端口 5432 |
| Redis | ✅ 运行中 | 端口 6379 |
| Fleet Plugin | ✅ 已发布 | npm: openclaw-fleet-plugin@1.2.0 |

### 已实现功能 ✅

- **实例注册**
  - 预分配 Token 模式
  - 自注册模式（v1.2.0 新增，无需预分配）
- **心跳保活** - 30 秒间隔
- **任务轮询** - 实例主动拉取待执行任务
- **飞书消息发送** - `feishu_send_message` 任务类型
- **Token 持久化** - 自动保存到 `~/.openclaw/fleet/.fleet_token.json`
- **Dashboard** - 实例状态监控、任务列表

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

### 2. 入口网关配置 [HIGH PRIORITY]

**What**: 在火山云 2H2G 上配置 Nginx + Let's Encrypt SSL。

**Why**: 当前通过 IP + 端口访问，需要域名 + HTTPS。

**步骤**:
1. 配置域名 DNS 解析到火山云 IP
2. 安装 Nginx + certbot
3. 配置反向代理到 8核40G 服务器
4. 申请 Let's Encrypt 证书
5. 配置 HTTPS

**Depends on**: 域名、火山云 SSH 访问权限
**Status**: 待执行

---

### 3. 监控系统 [MEDIUM PRIORITY]

**What**: 部署 Prometheus + Grafana 监控。

**Why**: 实时监控实例状态、任务健康度、API 性能。

**步骤**:
1. 部署 Prometheus（指标收集）
2. 部署 Grafana（可视化仪表盘）
3. Fleet Core 添加 `/metrics` 端点
4. 配置飞书告警 webhook
5. 创建监控仪表盘

**Depends on**: 无
**Status**: 待设计

---

### 4. 共享记忆系统 [MEDIUM PRIORITY]

**What**: 实现 Memory Hub，支持跨实例知识共享。

**当前状态**: API 已定义，未实现同步逻辑。

**步骤**:
1. 集成 memos-local-openclaw-plugin（本地记忆）
2. 实现 Memory Gateway（全局记忆同步）
3. 记忆路由与分发逻辑

**Depends on**: memos-local-openclaw-plugin 可用性
**Status**: 待设计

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
| 入口网关 | 火山云 2H2G | 直接访问 8核40G | 待配置 Nginx |
| 实例认证 | 预分配 Token | 预分配 + 自注册 | 更灵活 |
| WebSocket | 实时推送 | HTTP 轮询 | 插件简化实现 |
| 监控 | Prometheus + Grafana | 未实现 | 待部署 |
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
      "fleetUrl": "http://160.202.254.29:34444",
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