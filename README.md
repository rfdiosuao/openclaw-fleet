<p align="center"><strong>简体中文</strong> · <a href="README.en.md">English</a></p>

# OpenClaw 多实例协同系统需求方案 v2.0

> **当前实现状态**: 核心基础设施已部署，入口网关已配置 SSL，监控系统已上线
> 
> - **Fleet Core API**: https://fleet.heang.top/api/ ✅
> - **Dashboard**: https://fleet.heang.top/ ✅
> - **Grafana 监控**: https://fleet.heang.top/grafana/ ✅
> - **Plugin**: `npx openclaw-fleet-plugin` ✅
> - **文档**: https://fleet.heang.top/skill.md ✅
> 
> 详见 [TODOS.md](./TODOS.md) 了解已完成/待完成事项。

---

## 1. 资产盘点（更新）

### 1.1 OpenClaw 实例分布

| 编号 | 位置 | 系统环境 | 实例数 | 访问方式 | 备注 |
|------|------|---------|--------|---------|------|
| #1 | Mac 本地 | macOS | 1 只 | localhost:18789 | 开发环境 |
| #2 | Mac 虚拟机 | Ubuntu 24.04 Docker | 5 只 | 192.168.64.2:18789 | 已配置 SSH |
| #3 | Windows 虚拟机 | Linux 子系统 | 13 只 | 待确认 | 最大集群 |
| #4 | 飞书秒搭 | 飞书云平台 | 1 只 | 云端 API | 待确认接口 |
| #5 | U盘设备 | Windows 主机 | 1 只 | 待确认 | 便携式 |
| #6 | 火山云 2H2G | 云服务器 | 1 只 | 公网IP+域名 | 轻量实例 |
| **总计** | - | - | **22 只** | - | - |

### 1.2 云服务器资源

| 服务器 | 配置 | 特点 | 定位 |
|--------|------|------|------|
| 火山云 2H2G | 2核2G内存 | 公网IP + 域名 | 入口网关 / 反向代理 |
| 8核40G 云服务器 | 8核40G内存 | 高配置 | **协调中心服务器** |

---

## 2. 核心需求

### 2.1 功能目标

| 功能 | 状态 | 说明 |
|------|------|------|
| 跨地域协作 | ✅ 已实现 | 22 只实例可通过插件连接协调中心 |
| 任务分发 | ✅ 已实现 | 任务轮询 API + 子任务分配 |
| 结果聚合 | ⏳ 部分实现 | 任务结果上报完成，合并策略待实现 |
| 状态可视 | ✅ 已实现 | Dashboard 显示实例状态、任务列表 |
| 记忆共享 | ⏳ API 已定义 | 同步逻辑待实现 |
| 自注册模式 | ✅ v1.2.0 新增 | 无需预分配 Token |

### 2.2 约束条件

- 协调层部署在云服务器（8核40G）上 ✅
- 各 OpenClaw 通过插件/Agent 对接协调中心 ✅
- 技术方案不限，选最合适的 ✅
- 方案定好后再行动 ✅

---

## 3. 推荐架构方案

### 3.1 整体架构图

```
                              用户（浏览器/CLI）
                                     │
                                     ▼
                    ┌────────────────────────────────┐
                    │    火山云 2H2G（入口网关）       │
                    │    域名: xxx.com               │
                    │    Nginx 反向代理 + SSL        │
                    └────────────────┬───────────────┘
                                     │
                                     ▼
        ┌────────────────────────────────────────────────────────┐
        │           8核40G 云服务器（协调中心）                    │
        │                                                        │
        │   ┌─────────────┐  ┌─────────────┐  ┌─────────────┐   │
        │   │ Fleet Core  │  │ Memory Hub  │  │  Dashboard  │   │
        │   │ 任务调度引擎 │  │ 共享记忆库   │  │  Web UI     │   │
        │   └─────────────┘  └─────────────┘  └─────────────┘   │
        │                                                        │
        │   ┌─────────────┐  ┌─────────────┐                    │
        │   │ Agent Pool  │  │ Task Queue  │                    │
        │   │ 实例连接池   │  │ 任务队列     │                    │
        │   └─────────────┘  └─────────────┘                    │
        │                                                        │
        │   数据存储: PostgreSQL / Redis                        │
        └────────────────────────────┬───────────────────────────┘
                                     │
              ┌──────────────────────┼──────────────────────┐
              │                      │                      │
        ┌─────┴─────┐          ┌─────┴─────┐          ┌─────┴─────┐
        │ Connector │          │ Connector │          │ Connector │
        │ Plugin    │          │ Plugin    │          │ Plugin    │
        └───────────┘          └───────────┘          └───────────┘
              │                      │                      │
              ▼                      ▼                      ▼
        ┌───────────┐          ┌───────────┐          ┌───────────┐
        │ Mac 本地  │          │ Mac 虚拟机 │          │ Win 虚拟机 │
        │ 龙虾 #1   │          │ 龙虾 #1-5 │          │ 龙虾 #1-13│
        └───────────┘          └───────────┘          └───────────┘
              │                      │                      │
              │                      │                      │
              ▼                      ▼                      ▼
        ┌───────────┐          ┌───────────┐          ┌───────────┐
        │ 飞书秒搭  │          │ U盘龙虾   │          │ 火山云龙虾 │
        │ 龙虾 #4   │          │ 龙虾 #5   │          │ 龙虾 #6   │
        └───────────┘          └───────────┘          └───────────┘
```

### 3.2 核心组件说明

| 组件 | 部署位置 | 功能 | 技术选型 |
|------|---------|------|---------|
| **入口网关** | 火山云 2H2G | 域名访问、SSL、反向代理 | Nginx + Let's Encrypt |
| **协调中心** | 8核40G 云服务器 | 任务调度、记忆管理、Dashboard | Python FastAPI + PostgreSQL |
| **Connector Plugin** | 各 OpenClaw 本地 | 连接协调中心、上报状态、接收任务 | OpenClaw Plugin / Agent |
| **数据存储** | 8核40G 云服务器 | 任务记录、共享记忆、实例状态 | PostgreSQL + Redis |

---

## 3.3 认证与授权设计

### 3.3.1 双入口架构

```
用户交互入口：
├── 飞书机器人 — 快捷操作，随时随地
│   └── 飞书 OAuth 用户认证
└── Web Dashboard — 详细控制，完整状态
    └── 用户名密码 / 飞书扫码登录
```

### 3.3.2 实例认证

每个 OpenClaw 实例注册时需要提供预分配的 Token：

```yaml
# connector-config.json
{
  "center_url": "https://your-domain.com/api",
  "instance_id": "mac-local-001",
  "instance_token": "token_abc123...",  # 预分配的实例 Token
  "capabilities": ["code_review", "architecture", "debugging"]
}
```

**认证流程**：
1. 实例启动 → 读取配置文件中的 Token
2. 调用 `/api/instance/register` 携带 Token
3. 协调中心验证 Token → 注册成功 → 返回会话 Token
4. 后续心跳和请求携带会话 Token

### 3.3.3 用户认证

**飞书入口**：利用飞书 OAuth，用户身份由飞书验证
**Web 入口**：支持飞书扫码登录 或 用户名密码

```python
# API 认证中间件
@app.middleware("http")
async def verify_auth(request, call_next):
    # 实例请求：验证实例 Token
    if request.url.path.startswith("/api/instance/"):
        token = request.headers.get("X-Instance-Token")
        if not verify_instance_token(token):
            return JSONResponse(status_code=401, content={"error": "Invalid instance token"})

    # 用户请求：验证用户 Token
    elif request.url.path.startswith("/api/task/") or request.url.path.startswith("/api/dashboard"):
        token = request.headers.get("Authorization")
        if not verify_user_token(token):
            return JSONResponse(status_code=401, content={"error": "Invalid user token"})

    return await call_next(request)
```

---

## 4. 连接方案详解

### 4.1 各实例如何连接协调中心

```
┌─────────────────────────────────────────────────────────────┐
│                    协调中心 API 端点                          │
│                                                             │
│  POST /api/task/submit      - 提交新任务                    │
│  GET  /api/task/{id}        - 查询任务状态                   │
│  POST /api/instance/register - 实例注册                     │
│  POST /api/instance/heartbeat - 心跳上报                    │
│  POST /api/instance/result   - 上报执行结果                  │
│  GET  /api/memory/query      - 查询共享记忆                  │
│  POST /api/memory/save       - 保存记忆                     │
│  GET  /api/dashboard         - 获取全局状态                  │
└─────────────────────────────────────────────────────────────┘
```

### 4.2 实例连接方式

| 实例位置 | 网络特点 | 连接方式 | 说明 |
|---------|---------|---------|------|
| Mac 本地 | 可直接访问公网 | **主动连接** | 安装 Connector Plugin，主动向协调中心注册 |
| Mac 虚拟机 | 通过 Mac 网络出公网 | **主动连接** | 同上，通过 Mac 网络访问协调中心 |
| Win 虚拟机 | 可访问公网 | **主动连接** | 安装 Connector Plugin |
| 飞书秒搭 | 云端封闭环境 | **Webhook 回调** | 需确认是否支持外部 webhook |
| U盘设备 | 依赖宿主机网络 | **主动连接** | Windows 宿主机网络出公网 |
| 火山云龙虾 | 公网可达 | **主动连接** | 直接连接 8核40G 服务器 |

### 4.3 Connector Plugin 功能

```python
# Connector Plugin 核心逻辑（伪代码）

class ConnectorPlugin:
    def __init__(self, config):
        self.center_url = config["center_url"]  # 协调中心地址
        self.instance_id = config["instance_id"]
        self.token = config["token"]

    def on_load(self):
        # 启动时注册到协调中心
        self.register_to_center()

    def register_to_center(self):
        # 发送注册请求
        response = http_post(f"{self.center_url}/api/instance/register", {
            "id": self.instance_id,
            "name": self.name,
            "capacity": self.capacity,
            "tags": self.tags,
            "capabilities": self.get_capabilities()
        })

    def heartbeat_loop(self):
        # 每 30 秒发送心跳
        while True:
            status = self.get_current_status()
            http_post(f"{self.center_url}/api/instance/heartbeat", {
                "id": self.instance_id,
                "status": status,
                "load": self.current_load
            })
            sleep(30)

    def on_task_received(self, task):
        # 从协调中心收到任务
        result = self.execute_task(task)
        # 上报结果
        http_post(f"{self.center_url}/api/instance/result", {
            "instance_id": self.instance_id,
            "task_id": task["id"],
            "result": result
        })

    def query_shared_memory(self, query):
        # 查询共享记忆
        return http_get(f"{self.center_url}/api/memory/query", {
            "query": query
        })

    def save_memory(self, memory):
        # 保存关键记忆
        http_post(f"{self.center_url}/api/memory/save", {
            "instance_id": self.instance_id,
            "memory": memory
        })
```

### 4.4 Connector Plugin 开发规范

#### 4.4.1 插件目录结构

```
openclaw-connector/
├── plugin.json              # 插件元数据
├── connector.py             # 主逻辑
├── config.json              # 配置文件（用户编辑）
├── requirements.txt         # Python 依赖
└── README.md                # 使用说明
```

#### 4.4.2 插件元数据 (plugin.json)

```json
{
  "name": "openclaw-connector",
  "version": "1.0.0",
  "description": "连接 OpenClaw 实例到协调中心",
  "main": "connector.py",
  "author": "OpenClaw Team",
  "hooks": {
    "on_load": "ConnectorPlugin.on_load",
    "on_unload": "ConnectorPlugin.on_unload",
    "on_task": "ConnectorPlugin.on_task_received"
  },
  "config_schema": {
    "center_url": { "type": "string", "required": true },
    "instance_id": { "type": "string", "required": true },
    "instance_token": { "type": "string", "required": true },
    "capabilities": { "type": "array", "default": ["code_review"] }
  }
}
```

#### 4.4.3 配置文件 (config.json)

```json
{
  "center_url": "https://your-domain.com/api",
  "instance_id": "mac-local-001",
  "instance_token": "token_abc123...",
  "instance_name": "Mac 本地龙虾",
  "capabilities": ["code_review", "architecture", "debugging"],
  "capacity": 2,
  "tags": ["macos", "local", "development"],
  "heartbeat_interval": 30,
  "retry_interval": 5,
  "max_retry": 3
}
```

#### 4.4.4 插件完整实现

```python
# connector.py
import json
import time
import threading
import requests
from pathlib import Path

class ConnectorPlugin:
    """
    OpenClaw Connector Plugin
    连接本地 OpenClaw 实例到协调中心
    """
    
    def __init__(self):
        self.config = self._load_config()
        self.center_url = self.config["center_url"]
        self.instance_id = self.config["instance_id"]
        self.token = self.config["instance_token"]
        self.running = False
        self.heartbeat_thread = None
        self.current_load = 0
        self.session_token = None
        
    def _load_config(self):
        """加载配置文件"""
        config_path = Path(__file__).parent / "config.json"
        with open(config_path) as f:
            return json.load(f)
    
    # ============ 生命周期钩子 ============
    
    def on_load(self):
        """插件加载时调用"""
        print(f"[Connector] Loading plugin for instance: {self.instance_id}")
        
        # 1. 注册到协调中心
        if not self._register():
            print("[Connector] Registration failed, will retry...")
            self._retry_register()
        
        # 2. 启动心跳线程
        self.running = True
        self.heartbeat_thread = threading.Thread(target=self._heartbeat_loop, daemon=True)
        self.heartbeat_thread.start()
        
        print("[Connector] Plugin loaded successfully")
    
    def on_unload(self):
        """插件卸载时调用"""
        print("[Connector] Unloading plugin...")
        self.running = False
        if self.heartbeat_thread:
            self.heartbeat_thread.join(timeout=5)
        print("[Connector] Plugin unloaded")
    
    def on_task_received(self, task):
        """收到任务时调用"""
        print(f"[Connector] Received task: {task.get('id', 'unknown')}")
        self.current_load += 1
        
        try:
            # 执行任务（调用本地 OpenClaw）
            result = self._execute_task(task)
            
            # 上报结果
            self._report_result(task["id"], result)
            
        except Exception as e:
            print(f"[Connector] Task execution failed: {e}")
            self._report_error(task["id"], str(e))
        finally:
            self.current_load -= 1
    
    # ============ 协调中心交互 ============
    
    def _register(self):
        """注册到协调中心"""
        try:
            response = requests.post(
                f"{self.center_url}/api/instance/register",
                json={
                    "id": self.instance_id,
                    "token": self.token,
                    "name": self.config.get("instance_name", self.instance_id),
                    "capabilities": self.config.get("capabilities", []),
                    "capacity": self.config.get("capacity", 1),
                    "tags": self.config.get("tags", [])
                },
                timeout=10
            )
            
            if response.status_code == 200:
                data = response.json()
                self.session_token = data.get("session_token")
                print("[Connector] Registered successfully")
                return True
            else:
                print(f"[Connector] Registration failed: {response.text}")
                return False
                
        except Exception as e:
            print(f"[Connector] Registration error: {e}")
            return False
    
    def _retry_register(self):
        """重试注册"""
        retry_count = 0
        max_retry = self.config.get("max_retry", 3)
        retry_interval = self.config.get("retry_interval", 5)
        
        while retry_count < max_retry and not self.session_token:
            time.sleep(retry_interval)
            retry_count += 1
            print(f"[Connector] Retry registration ({retry_count}/{max_retry})")
            if self._register():
                return
            retry_interval *= 2  # 指数退避
        
        print("[Connector] Registration failed after max retries")
    
    def _heartbeat_loop(self):
        """心跳循环"""
        interval = self.config.get("heartbeat_interval", 30)
        
        while self.running:
            try:
                self._send_heartbeat()
            except Exception as e:
                print(f"[Connector] Heartbeat error: {e}")
            
            time.sleep(interval)
    
    def _send_heartbeat(self):
        """发送心跳"""
        if not self.session_token:
            return
            
        response = requests.post(
            f"{self.center_url}/api/instance/heartbeat",
            headers={"X-Session-Token": self.session_token},
            json={
                "instance_id": self.instance_id,
                "instance_token": self.token,
                "status": "online",
                "load": self.current_load
            },
            timeout=10
        )
        
        if response.status_code == 401:
            # Session 过期，重新注册
            print("[Connector] Session expired, re-registering...")
            self._register()
    
    def _report_result(self, task_id, result):
        """上报任务结果"""
        response = requests.post(
            f"{self.center_url}/api/instance/result",
            headers={"X-Session-Token": self.session_token},
            json={
                "instance_id": self.instance_id,
                "instance_token": self.token,
                "task_id": task_id,
                "status": "completed",
                "result": result
            },
            timeout=30
        )
        print(f"[Connector] Result reported: {response.status_code}")
    
    def _report_error(self, task_id, error):
        """上报任务错误"""
        requests.post(
            f"{self.center_url}/api/instance/result",
            headers={"X-Session-Token": self.session_token},
            json={
                "instance_id": self.instance_id,
                "instance_token": self.token,
                "task_id": task_id,
                "status": "failed",
                "error": error
            },
            timeout=10
        )
    
    # ============ 本地 OpenClaw 交互 ============
    
    def _execute_task(self, task):
        """
        执行任务 - 调用本地 OpenClaw
        
        这里需要根据 OpenClaw 的实际接口进行调整
        """
        task_type = task.get("type", "unknown")
        payload = task.get("payload", {})
        
        # 方式 1: 通过 OpenClaw CLI
        # result = subprocess.run(
        #     ["openclaw", "execute", "--type", task_type, "--input", json.dumps(payload)],
        #     capture_output=True, text=True
        # )
        
        # 方式 2: 通过 OpenClaw API
        # response = requests.post(
        #     "http://localhost:18789/api/execute",
        #     json={"type": task_type, "payload": payload}
        # )
        # result = response.json()
        
        # 方式 3: 通过 OpenClaw Plugin SDK
        # result = openclaw.execute(task_type, payload)
        
        # 临时返回（实际实现需要对接 OpenClaw）
        return {
            "task_id": task.get("id"),
            "type": task_type,
            "output": "Task executed successfully"
        }
    
    # ============ 共享记忆 API ============
    
    def query_shared_memory(self, query, tags=None):
        """查询共享记忆"""
        response = requests.get(
            f"{self.center_url}/api/memory/query",
            headers={"X-Session-Token": self.session_token},
            params={"query": query, "tags": tags},
            timeout=10
        )
        return response.json().get("results", [])
    
    def save_memory(self, memory_type, content, tags=None):
        """保存记忆到共享库"""
        response = requests.post(
            f"{self.center_url}/api/memory/save",
            headers={"X-Session-Token": self.session_token},
            json={
                "instance_id": self.instance_id,
                "instance_token": self.token,
                "memory_type": memory_type,
                "content": content,
                "tags": tags or []
            },
            timeout=10
        )
        return response.json()


# ============ 插件入口 ============

plugin = ConnectorPlugin()

def on_load():
    plugin.on_load()

def on_unload():
    plugin.on_unload()

def on_task(task):
    plugin.on_task_received(task)
```

#### 4.4.5 安装与部署

```bash
# 1. 复制插件到 OpenClaw 插件目录
cp -r openclaw-connector/ ~/.openclaw/plugins/

# 2. 编辑配置文件
vim ~/.openclaw/plugins/openclaw-connector/config.json

# 3. 安装依赖
cd ~/.openclaw/plugins/openclaw-connector
pip install -r requirements.txt

# 4. 重启 OpenClaw 使插件生效
openclaw restart
```

#### 4.4.6 与 OpenClaw 的交互方式（待确认）

| 方式 | 说明 | 适用场景 |
|------|------|---------|
| **CLI 调用** | 通过 `subprocess` 调用 `openclaw` 命令 | 简单场景 |
| **本地 API** | OpenClaw 暴露本地 HTTP API (如 localhost:18789) | 推荐方式 |
| **Plugin SDK** | OpenClaw 提供 Python SDK | 最优集成 |

**需要确认**：OpenClaw 是否支持插件系统？接口是什么？

---

## 5. 任务协作流程

### 5.1 典型任务流程

```
用户提交任务
     │
     ▼
┌─────────────────────────────────────────────────────────┐
│ Step 1: 协调中心接收任务                                  │
│   - 解析任务类型和参数                                    │
│   - 确定执行策略（并行/串行/广播）                         │
│   - 生成任务 ID                                          │
└────────────────────────┬────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────┐
│ Step 2: 实例选择与分发                                    │
│   - 检查各实例状态（在线/离线/负载）                       │
│   - 根据策略选择目标实例                                  │
│   - 拆分任务（如需要）                                    │
│   - 发送子任务到选中实例                                  │
└────────────────────────┬────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────┐
│ Step 3: 实例执行                                          │
│   - 各 Connector Plugin 接收任务                          │
│   - 本地 OpenClaw 执行任务                                │
│   - 保存关键决策到共享记忆                                │
│   - 上报执行进度（可选）                                  │
└────────────────────────┬────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────┐
│ Step 4: 结果收集与聚合                                    │
│   - 协调中心收集各实例结果                                │
│   - 合并/汇总结果                                         │
│   - 生成最终输出                                          │
│   - 通知用户完成                                          │
└─────────────────────────────────────────────────────────┘
```

### 5.2 能力匹配与任务分发规则

#### 5.2.1 实例能力标签

每个 OpenClaw 实例根据其专长标记能力：

```yaml
# 实例能力定义
capabilities:
  - code_review      # 代码审查
  - architecture     # 架构设计
  - debugging        # 调试问题
  - documentation    # 文档编写
  - testing          # 测试编写

# 实例配置示例
instance:
  id: mac-local-001
  name: Mac 本地龙虾
  capabilities: [code_review, architecture, debugging]
  capacity: 2              # 最大并发任务数
  current_load: 0          # 当前执行中任务数
  tags: [macos, local]
```

#### 5.2.2 任务类型与匹配规则

```
任务类型          → 需要能力        → 分发策略
─────────────────────────────────────────────────────
代码审查         → code_review    → 按文件拆分，多实例并行
架构设计         → architecture   → 广播收集多实例意见
Bug 调查         → debugging      → 按组件分配
文档编写         → documentation  → 按章节拆分
测试编写         → testing        → 按模块分配
```

#### 5.2.3 任务分发算法

```python
def select_instances(task_type: str, strategy: str) -> list[str]:
    """
    根据任务类型和策略选择目标实例
    """
    # 1. 找到所有有能力处理该任务的实例
    capable_instances = [
        i for i in instances_db.values()
        if task_type in i["capabilities"]
        and i["status"] == "online"
        and i["current_load"] < i["capacity"]
    ]

    if not capable_instances:
        raise NoAvailableInstanceError(f"No instance available for {task_type}")

    # 2. 根据策略选择
    if strategy == "parallel":
        # 并行执行：选择所有可用实例，按负载排序
        return sorted(capable_instances, key=lambda x: x["current_load"])
    elif strategy == "best_fit":
        # 最佳匹配：选择负载最低的单个实例
        return [min(capable_instances, key=lambda x: x["current_load"])]
    elif strategy == "broadcast":
        # 广播：发送给所有有能力且在线的实例
        return capable_instances
    else:
        return capable_instances[:1]  # 默认选择第一个
```

### 5.3 容错与重试机制

#### 5.3.1 实例离线检测

```python
# 心跳超时配置
HEARTBEAT_INTERVAL = 30    # 实例心跳间隔（秒）
HEARTBEAT_TIMEOUT = 90     # 离线判定阈值（3 个心跳周期）

async def check_stale_instances():
    """
    定期检查离线实例，转移其任务
    """
    now = datetime.now()
    for instance in instances_db.values():
        if instance["status"] == "offline":
            continue

        elapsed = (now - instance["last_heartbeat"]).total_seconds()
        if elapsed > HEARTBEAT_TIMEOUT:
            # 标记离线
            instance["status"] = "offline"
            log.warning(f"Instance {instance['id']} marked offline")

            # 转移该实例的进行中任务
            await transfer_instance_tasks(instance["id"])

async def transfer_instance_tasks(instance_id: str):
    """
    将离线实例的任务转移到其他实例
    """
    running_tasks = get_tasks_by_instance(instance_id, status="running")
    for task in running_tasks:
        task["status"] = "transferring"
        await redispatch_task(task)
```

#### 5.3.2 任务状态机

```
任务状态流转：

  pending ──▶ dispatched ──▶ running ──▶ completed
     │            │             │
     │            │             ▼
     │            │         failed ──▶ retrying ──▶ dispatched
     │            │             │                    (最多3次)
     │            │             ▼
     │            │         cancelled
     │            │
     │            ▼
     │        timeout ──▶ retrying
     │
     ▼
  cancelled
```

```python
# 任务状态定义
TASK_STATES = [
    "pending",      # 等待分发
    "dispatched",   # 已分发到实例
    "running",      # 实例执行中
    "completed",    # 执行完成
    "failed",       # 执行失败
    "retrying",     # 重试中
    "timeout",      # 执行超时
    "cancelled",    # 已取消
    "transferring"  # 实例离线，任务转移中
]

MAX_RETRIES = 3
TASK_TIMEOUT = 3600  # 任务超时时间（秒）

async def handle_task_failure(task_id: str, instance_id: str, error: str):
    """
    处理任务失败
    """
    task = get_task(task_id)
    task["retry_count"] = task.get("retry_count", 0) + 1
    task["last_error"] = error

    if task["retry_count"] < MAX_RETRIES:
        task["status"] = "retrying"
        await redispatch_task(task)
    else:
        task["status"] = "failed"
        await notify_user_task_failed(task, error)
```

#### 5.3.3 协调中心状态持久化

**关键设计**：所有状态存 PostgreSQL，协调中心重启后自动恢复

```python
# 启动时恢复状态
@app.on_event("startup")
async def startup():
    # 从数据库加载实例状态
    instances = await db.fetch_all("SELECT * FROM instances")
    for inst in instances:
        if inst["status"] == "online":
            # 重启后需要实例重新注册
            inst["status"] = "reconnecting"

    # 从数据库加载未完成任务
    pending_tasks = await db.fetch_all(
        "SELECT * FROM tasks WHERE status IN ('pending', 'dispatched', 'running', 'retrying')"
    )
```

### 5.4 协作场景示例

#### 场景 A：大规模代码审查（22 只并行）

```
任务: 审查一个 1000 文件的项目

协调中心:
  1. 将 1000 文件按能力分配给 22 只龙虾
     - Mac 本地: 45 文件（macOS 相关）
     - Mac 虚拟机: 225 文件（5只 × 45）
     - Win 虚拟机: 585 文件（13只 × 45）
     - 其他: 各 45 文件
  2. 分发子任务
  3. 收集 22 个审查报告
  4. 合并生成总报告
```

#### 场景 B：跨实例知识共享

```
任务: 分析一个新项目架构

流程:
  1. Mac 本地龙虾分析项目结构 → 保存关键发现到共享记忆
  2. Win 虚拟机龙虾查询共享记忆 → 获知项目结构
  3. Win 虚拟机基于已知结构深入分析 → 保存更多发现
  4. 后续其他龙虾可查询记忆，避免重复工作
```

#### 场景 C：PUA 循环优化（持续改进模式）

```
任务: 优化代码质量 / 完善文档 / 重构架构

特点: 设定时间预算，不停迭代直到时间结束或无法改进

流程:
  1. 用户提交任务 + 设定时间限制（如 30 分钟）
  2. 实例执行任务 → 返回结果
  3. PUA 批评 → 指出不足，要求改进
  4. 实例改进 → 返回新结果
  5. 评估改进幅度
     - 有显著改进 → 继续迭代
     - 无改进（< 5%）→ 计数 +1
     - 连续 3 次无改进 → 自动停止
  6. 循环直到：时间到 / 无改进 / 用户手动停止
  7. 返回最佳结果
```

---

## 5.5 PUA 循环优化功能

### 5.5.1 功能概述

**核心理念**：用大厂管理话术驱动 AI 穷尽所有方案，不允许轻易放弃，持续改进直到达到极限。

**适用场景**：
- 代码质量优化
- 文档完善
- 架构重构
- 测试覆盖率提升
- 性能优化

### 5.5.2 终止条件

| 条件 | 说明 | 配置方式 |
|------|------|---------|
| **时间限制** | 达到用户设定的时间上限 | 必选，默认 30 分钟 |
| **无改进阈值** | 连续 N 次改进幅度 < 5% | 可选，默认 N=3 |
| **手动终止** | 用户说"停下"或点击停止按钮 | 随时可用 |

### 5.5.3 执行流程图

```
┌─────────────────────────────────────────────────────────────────┐
│                    PUA 迭代优化循环                              │
│                                                                 │
│  ┌──────────┐    ┌──────────┐    ┌──────────┐    ┌──────────┐ │
│  │ 任务提交  │───▶│ 实例执行  │───▶│ PUA批评  │───▶│ 改进版本  │ │
│  │ +时间预算 │    │          │    │          │    │          │ │
│  └──────────┘    └──────────┘    └──────────┘    └──────────┘ │
│       ▲                                                │       │
│       │                                                │       │
│       └────────────────────────────────────────────────┘       │
│                          循环直到终止                           │
│                                                                 │
│  终止条件：⏰ 时间到 | 📉 无改进 | 🛑 手动停止                    │
└─────────────────────────────────────────────────────────────────┘
```

### 5.5.4 PUA 话术等级

| 迭代次数 | 等级 | 话术示例 |
|---------|------|---------|
| 1-2 | L1 温和 | "这个结果你觉得用户会满意吗？" |
| 3-4 | L2 挑战 | "你确定这是最优解？底层逻辑是什么？" |
| 5-7 | L3 压力 | "这个质量我只能给你 3.25，明年加油" |
| 8+ | L4 警告 | "如果你不能改进，我可能需要考虑其他方案" |

### 5.5.5 API 定义

```python
# PUA 循环任务提交
class PUALoopTask(BaseModel):
    type: str = "pua_loop"
    base_task: TaskSubmit           # 原始任务
    max_duration: int = 30          # 最大时间（分钟）
    no_improvement_threshold: int = 3
    improvement_threshold: float = 0.05

# API 端点
POST /api/task/pua-loop     # 提交 PUA 循环任务
GET  /api/task/pua-loop/{id} # 查询进度
POST /api/task/pua-loop/{id}/stop  # 手动停止
GET  /api/task/pua-loop/{id}/best  # 获取当前最佳结果
```

### 5.5.6 Dashboard 实时显示

```
┌─────────────────────────────────────────────────────────────────────┐
│  🔄 PUA 循环优化任务 #001                                            │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│  状态: 运行中                    迭代: 第 7 次                      │
│  已用时间: 12:35 / 30:00         改进: +23.5%                       │
│                                                                     │
│  改进趋势                                                            │
│  ┌────────────────────────────────────────────────────────────┐    │
│  │  0%   10%   20%   23.5%                                    │    │
│  │  ▂▄▆███████████████████████████████████████░░░░░           │    │
│  │  ↑ 迭代 1  ↑ 迭代 3  ↑ 迭代 5  ← 当前最佳                   │    │
│  └────────────────────────────────────────────────────────────┘    │
│                                                                     │
│  最新 PUA 话术: "你确定这是最优解？底层逻辑是什么？"                 │
│                                                                     │
│  ┌────────────────────────────────────────────────────────────┐    │
│  │  [🛑 停止优化]  [📊 查看历史]  [📥 获取当前最佳结果]        │    │
│  └────────────────────────────────────────────────────────────┘    │
└─────────────────────────────────────────────────────────────────────┘
```

### 5.5.7 实例选择策略

PUA 循环任务建议分配给：
- **专用优化实例**：避免长时间运行影响其他任务
- **高能力实例**：选择 `architecture` + `code_review` 能力的实例
- **低负载实例**：选择当前负载最低的实例

---

## 6. 部署方案

### 6.1 云服务器部署清单

| 组件 | 部署位置 | 端口 | Docker 容器 |
|------|---------|------|------------|
| Nginx | 火山云 2H2G | 80, 443 | nginx |
| Fleet Core | 8核40G | 8000 | fleet-core |
| PostgreSQL | 8核40G | 5432 | postgres |
| Redis | 8核40G | 6379 | redis |
| Dashboard | 8核40G | 3000 | dashboard |
| Prometheus | 8核40G | 9090 | prometheus |
| Grafana | 8核40G | 3001 | grafana |

### 6.2 部署步骤概览

```
Phase 1: 云服务器环境准备
  ├── 8核40G: 安装 Docker + Docker Compose
  ├── 火山云: 安装 Nginx + 配置域名 SSL
  └── 配置两台服务器网络互通

Phase 2: 协调中心部署
  ├── 部署 PostgreSQL + Redis
  ├── 部署 Fleet Core API
  ├── 部署 Dashboard Web UI
  └── 配置 Nginx 反向代理

Phase 3: 监控系统部署
  ├── 部署 Prometheus（指标收集）
  ├── 部署 Grafana（可视化仪表盘）
  ├── 配置飞书告警 webhook
  └── 创建监控仪表盘

Phase 4: Connector Plugin 开发与分发
  ├── 开发 Connector Plugin
  ├── 分发到各 OpenClaw 实例
  ├── 配置各实例连接参数
  └── 测试连接

Phase 5: 系统测试与优化
  ├── 单实例连接测试
  ├── 多实例并行任务测试
  ├── 共享记忆测试
  ├── 性能优化
```

### 6.3 监控与告警设计

#### 6.3.1 关键监控指标

```
实例健康指标：
├── 在线实例数 / 总实例数
├── 心跳延迟（p99）
└── 实例负载分布

任务健康指标：
├── 待处理任务数
├── 任务成功率
├── 任务平均耗时
└── 重试次数分布

系统健康指标：
├── API 响应时间（p99）
├── 数据库连接池使用率
├── Redis 内存使用
└── 错误日志频率
```

#### 6.3.2 告警阈值配置

| 指标 | 阈值 | 告警级别 | 通知渠道 |
|------|------|---------|---------|
| 在线实例数 < 18 | 80% | Warning | 飞书 |
| 在线实例数 < 11 | 50% | Critical | 飞书 + 电话 |
| 任务失败率 > 10% | - | Warning | 飞书 |
| 任务失败率 > 30% | - | Critical | 飞书 + 电话 |
| API p99 > 5s | - | Warning | 飞书 |
| 心跳延迟 > 60s | - | Warning | 飞书 |

#### 6.3.3 Grafana 仪表盘

```
┌─────────────────────────────────────────────────────────────────────┐
│  OpenClaw Fleet Monitor                                    🟢 系统   │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│  实例状态                       任务状态                            │
│  ┌────────────────────┐        ┌────────────────────┐              │
│  │ 在线: 21/22        │        │ 待处理: 3          │              │
│  │ 离线: 1            │        │ 执行中: 8          │              │
│  │ 总负载: 45%        │        │ 今日完成: 127      │              │
│  └────────────────────┘        │ 成功率: 98.5%      │              │
│                                └────────────────────┘              │
│                                                                     │
│  API 响应时间 (p99)              错误趋势                           │
│  ┌────────────────────┐        ┌────────────────────┐              │
│  │ ▁▂▃▄▅▆▇█▇▆▅▄▃▂    │        │ ▂▁▁▂▁▁▁▁▂▁▁▁      │              │
│  │ 当前: 230ms        │        │ 最近 1h: 3 errors  │              │
│  └────────────────────┘        └────────────────────┘              │
│                                                                     │
└─────────────────────────────────────────────────────────────────────┘
```

### 6.4 混合共享记忆架构

基于 OpenClaw 的 `memos-local-openclaw-plugin` 实现本地记忆存储，
结合协调中心的全局记忆同步，实现分布式协作中的知识共享。

#### 6.4.1 架构设计

```
┌─────────────────────────────────────────────────────────────────────┐
│                     混合共享记忆架构                                  │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│  本地记忆层（每个 OpenClaw 实例）                                    │
│  ┌────────────────────────────────────────────────────────────┐    │
│  │  memos-local-openclaw-plugin                               │    │
│  │  ├── SQLite + FTS5 全文检索                                 │    │
│  │  ├── 向量检索（支持语义搜索）                                │    │
│  │  ├── 热数据缓存（最近 24h）                                  │    │
│  │  └── 实例独占记忆（私密 context）                            │    │
│  └────────────────────────────────────────────────────────────┘    │
│                              │                                      │
│                              │ Memory Sync API                      │
│                              ▼                                      │
│  全局记忆层（协调中心服务器）                                        │
│  ┌────────────────────────────────────────────────────────────┐    │
│  │  Global Memory Gateway                                     │    │
│  │  ├── PostgreSQL（持久化存储）                               │    │
│  │  ├── Redis（热点记忆缓存）                                  │    │
│  │  ├── 跨实例记忆聚合                                         │    │
│  │  └── 记忆路由与分发                                         │    │
│  └────────────────────────────────────────────────────────────┘    │
│                                                                     │
└─────────────────────────────────────────────────────────────────────┘
```

#### 6.4.2 记忆分类

| 记忆类型 | 存储位置 | 共享范围 | 用途 |
|---------|---------|---------|------|
| **热记忆** | 本地 SQLite | 实例独占 | 当前任务 context、最近对话 |
| **协作记忆** | 全局 PostgreSQL | 全实例共享 | 任务决策、代码发现、架构共识 |
| **私密记忆** | 本地 SQLite | 实例独占 | 个人偏好、敏感配置 |

#### 6.4.3 Memory Gateway API

```python
# 记忆同步 API 定义

class MemorySync(BaseModel):
    instance_id: str
    memory_type: str  # "decision" | "finding" | "context" | "code_pattern"
    content: str
    tags: List[str]  # ["auth", "security", "refactoring"]
    task_id: Optional[str] = None
    timestamp: datetime

class MemoryQuery(BaseModel):
    query: str
    scope: str = "global"  # "local" | "global" | "all"
    tags: Optional[List[str]] = None
    instance_filter: Optional[List[str]] = None
    limit: int = 20

# API 端点
POST /api/memory/sync        # 上传记忆到全局
GET  /api/memory/search      # 全局记忆检索
GET  /api/memory/instance/{id}  # 获取特定实例的共享记忆
POST /api/memory/batch-sync  # 批量同步（定时任务）
```

#### 6.4.4 本地插件集成

每个 OpenClaw 实例部署 `memos-local-openclaw-plugin`：

```yaml
# plugin-config.yaml
plugin:
  name: memos-local-openclaw-plugin
  config:
    # 本地存储
    storage_path: ~/.openclaw/memory/local.db
    fts_enabled: true
    vector_search_enabled: true
    
    # 全局同步
    sync_enabled: true
    gateway_url: https://fleet.example.com/api/memory
    sync_interval: 60  # 秒
    sync_types: ["decision", "finding", "code_pattern"]  # 仅同步协作记忆
    
    # 隐私控制
    private_tags: ["config", "credential", "personal"]
    auto_exclude_private: true
```

#### 6.4.5 记忆同步流程

```
本地实例                    协调中心
   │                           │
   │  1. 新记忆写入本地 SQLite  │
   │  2. 判断是否协作记忆       │
   │                           │
   │  ──── POST /memory/sync ──▶│
   │                           │  3. 写入 PostgreSQL
   │                           │  4. 更新 Redis 缓存
   │                           │
   │◀── GET /memory/search ────│
   │  5. 获取全局相关记忆       │  6. 返回匹配结果
   │                           │
   │  7. 合并到本地 context     │
```

#### 6.4.6 记忆检索优化

**本地优先策略：**
```python
def retrieve_memory(query: str) -> List[Memory]:
    # 1. 先查本地热记忆（毫秒级）
    local_results = local_plugin.search(query, limit=5)
    
    # 2. 本地不足则查询全局（秒级）
    if len(local_results) < 3:
        global_results = gateway.search(query, scope="global", limit=10)
        # 合并结果，去重
        results = merge_and_rank(local_results, global_results)
    
    return results
```

**缓存策略：**
- Redis 缓存热点记忆（最近 1 小时被访问 > 3 次）
- 缓存过期时间：30 分钟
- 缓存命中率目标：> 60%

#### 6.4.7 部署要求

| 组件 | 部署位置 | 资源需求 |
|------|---------|---------|
| memos-local-plugin | 每个 OpenClaw 实例 | 本地磁盘 ~500MB |
| PostgreSQL 记忆表 | 8核40G 协调中心 | 共用 PostgreSQL，新增 memory 表 |
| Redis 缓存 | 8核40G 协调中心 | 共用 Redis，分配 ~2GB |
| Memory Gateway | 8核40G 协调中心 | API 服务，复用 Fleet Core |

---

## 7. 技术实现细节

### 7.1 协调中心 API（FastAPI）

```python
# main.py - 协调中心核心 API

from fastapi import FastAPI, HTTPException, Depends
from pydantic import BaseModel
from datetime import datetime
import hashlib

app = FastAPI(title="OpenClaw Fleet Manager")

# ============ 认证 ============
INSTANCE_TOKENS = {
    # 预分配的实例 Token（生产环境存数据库）
    "mac-local-001": "token_abc123",
    "mac-vm-001": "token_def456",
    # ...
}

def verify_instance_token(instance_id: str, token: str) -> bool:
    """验证实例 Token"""
    expected = INSTANCE_TOKENS.get(instance_id)
    return expected is not None and expected == token

# ============ 数据模型 ============
class InstanceRegister(BaseModel):
    id: str
    name: str
    token: str                    # 实例认证 Token
    url: str
    capacity: int = 1
    capabilities: list[str] = []  # 能力标签
    tags: list[str] = []

class TaskSubmit(BaseModel):
    type: str
    payload: dict
    strategy: str = "parallel"  # parallel | sequential | broadcast
    user_token: str             # 用户认证 Token
    target_instances: list[str] | None = None

class MemorySave(BaseModel):
    instance_id: str
    instance_token: str          # 实例认证 Token
    task_id: str
    memory_type: str  # decision | finding | context
    content: str
    tags: list[str]

# ============ 实例管理 ============
# 生产环境用 PostgreSQL
instances_db = {}

@app.post("/api/instance/register")
async def register_instance(data: InstanceRegister):
    # 验证 Token
    if not verify_instance_token(data.id, data.token):
        raise HTTPException(status_code=401, detail="Invalid instance token")

    instances_db[data.id] = {
        "info": data,
        "status": "online",
        "capabilities": data.capabilities,
        "last_heartbeat": datetime.now(),
        "current_load": 0
    }
    return {"status": "registered", "instance_id": data.id}

@app.post("/api/instance/heartbeat")
async def heartbeat(instance_id: str, instance_token: str, status: str, load: int):
    # 验证 Token
    if not verify_instance_token(instance_id, instance_token):
        raise HTTPException(status_code=401, detail="Invalid instance token")

    if instance_id in instances_db:
        instances_db[instance_id]["status"] = status
        instances_db[instance_id]["last_heartbeat"] = datetime.now()
        instances_db[instance_id]["current_load"] = load
    return {"status": "acknowledged"}

# 任务管理
@app.post("/api/task/submit")
async def submit_task(data: TaskSubmit):
    task_id = generate_task_id()

    # 选择实例
    if data.target_instances:
        targets = data.target_instances
    else:
        targets = select_instances(data.strategy, data.payload)

    # 分发任务
    for instance_id in targets:
        send_task_to_instance(instance_id, task_id, data.payload)

    return {"task_id": task_id, "dispatched_to": targets}

@app.get("/api/task/{task_id}")
async def get_task_status(task_id: str):
    # 从数据库查询任务状态
    return get_task_from_db(task_id)

# 共享记忆
@app.post("/api/memory/save")
async def save_memory(data: MemorySave):
    save_to_memory_db(data)
    return {"status": "saved"}

@app.get("/api/memory/query")
async def query_memory(query: str, tags: list[str] | None = None):
    results = search_memory_db(query, tags)
    return {"results": results}

# Dashboard 数据
@app.get("/api/dashboard")
async def get_dashboard():
    return {
        "instances": list(instances_db.values()),
        "tasks": get_recent_tasks(),
        "memory_stats": get_memory_stats()
    }
```

### 7.2 数据库设计（PostgreSQL）

```sql
-- 实例表
CREATE TABLE instances (
    id VARCHAR(64) PRIMARY KEY,
    name VARCHAR(128),
    url VARCHAR(256),
    capacity INTEGER DEFAULT 1,
    tags TEXT[],  -- JSON array
    status VARCHAR(32) DEFAULT 'offline',
    last_heartbeat TIMESTAMP,
    current_load INTEGER DEFAULT 0,
    created_at TIMESTAMP DEFAULT NOW()
);

-- 任务表
CREATE TABLE tasks (
    id VARCHAR(64) PRIMARY KEY,
    type VARCHAR(64),
    payload JSONB,
    strategy VARCHAR(32),
    status VARCHAR(32) DEFAULT 'pending',
    created_at TIMESTAMP DEFAULT NOW(),
    started_at TIMESTAMP,
    completed_at TIMESTAMP,
    result JSONB
);

-- 子任务表（任务拆分后的子任务）
CREATE TABLE subtasks (
    id VARCHAR(64) PRIMARY KEY,
    task_id VARCHAR(64) REFERENCES tasks(id),
    instance_id VARCHAR(64) REFERENCES instances(id),
    payload JSONB,
    status VARCHAR(32) DEFAULT 'pending',
    result JSONB,
    created_at TIMESTAMP DEFAULT NOW(),
    completed_at TIMESTAMP
);

-- 共享记忆表
CREATE TABLE memories (
    id SERIAL PRIMARY KEY,
    instance_id VARCHAR(64),
    task_id VARCHAR(64),
    memory_type VARCHAR(32),  -- decision | finding | context | artifact
    content TEXT,
    tags TEXT[],
    created_at TIMESTAMP DEFAULT NOW()
);

-- 心跳日志（可选，用于监控）
CREATE TABLE heartbeat_logs (
    id SERIAL PRIMARY KEY,
    instance_id VARCHAR(64),
    status VARCHAR(32),
    load INTEGER,
    timestamp TIMESTAMP DEFAULT NOW()
);
```

### 7.3 Connector Plugin 配置文件

```json
// connector-config.json - 各实例本地配置
{
  "center_url": "https://your-domain.com/api",
  "instance_id": "mac-local-001",
  "instance_name": "Mac 本地龙虾",
  "capacity": 1,
  "tags": ["macos", "local", "development"],
  "heartbeat_interval": 30,
  "retry_interval": 5,
  "max_retry": 3
}
```

---

## 8. Dashboard 界面设计

```
┌─────────────────────────────────────────────────────────────────────┐
│  🦞 OpenClaw Fleet Manager                          your-domain.com  │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│  实例总览 (22 只)                                                    │
│                                                                     │
│  ┌─────────────────────────────────────────────────────────────┐   │
│  │  🟢 Mac 本地      🟢 Mac 虚拟机(5)   🟡 Win 虚拟机(13)       │   │
│  │  🟢 飞书秒搭      🟢 U盘龙虾        🟢 火山云龙虾            │   │
│  │                                                              │   │
│  │  在线: 21   繁忙: 8   空闲: 13   离线: 1                      │   │
│  └─────────────────────────────────────────────────────────────┘   │
│                                                                     │
│  当前任务                                                            │
│                                                                     │
│  ┌─────────────────────────────────────────────────────────────┐   │
│  │  Task #001: 全项目代码审查                                    │   │
│  │  状态: 运行中 ████████████████░░░░░  75%                     │   │
│  │  已完成: 16/22 实例                                          │   │
│  │                                                              │   │
│  │  [Mac 本地 ✓] [Mac VM ✓] [Win VM #1-8 ✓] [Win VM #9-13 运行]│   │
│  └─────────────────────────────────────────────────────────────┘   │
│                                                                     │
│  共享记忆                                                            │
│                                                                     │
│  ┌─────────────────────────────────────────────────────────────┐   │
│  │  🔍 搜索记忆...                                              │   │
│  │                                                              │   │
│  │  最新记忆:                                                   │   │
│  │  • [Decision] Win VM #3: 建议重构 auth 模块                  │   │
│  │  • [Finding] Mac VM #2: 发现 5 处潜在安全问题                 │   │
│  │  • [Context] Mac 本地: 已完成核心模块分析                     │   │
│  └─────────────────────────────────────────────────────────────┘   │
│                                                                     │
│  ┌─────────────────────────────────────────────────────────────┐   │
│  │  [+ 提交新任务]  [查看任务历史]  [记忆管理]  [系统设置]       │   │
│  └─────────────────────────────────────────────────────────────┘   │
│                                                                     │
└─────────────────────────────────────────────────────────────────────┘
```

---

## 9. 待确认事项

### 9.1 网络访问确认

| 实例 | 需确认信息 |
|------|-----------|
| Windows 虚拟机 | IP 地址 / 是否能访问公网 |
| 飞书秒搭 | 是否支持外部 webhook / API 调用方式 |
| U盘设备 | 宿主机 IP / 是否能通过网络访问 |
| 火山云 2H2G | 域名 / 公网 IP |
| 8核40G 云服务器 | 是否有公网 IP / 内网 IP |

### 9.2 服务器信息确认

| 服务器 | 需确认信息 |
|--------|-----------|
| 火山云 2H2G | SSH 登录信息 / 操作系统 |
| 8核40G 云服务器 | SSH 登录信息 / 操作系统 / 是否已有 Docker |

### 9.3 OpenClaw 信息确认

- 各实例的 API Token
- OpenClaw 版本是否一致
- 是否已安装任何现有插件

---

## 10. 决策点

在开始实施前，请确认以下选择：

### A. Connector 形式选择

| 方案 | 优点 | 缺点 |
|------|------|------|
| **OpenClaw Plugin** | 原生集成、自动加载 | 需要开发插件代码 |
| **独立 Agent 脚本** | 简单、不依赖 OpenClaw | 需要手动运行 |
| **MCP Server 对接** | 标准协议、可复用 | 需要配置 MCP |

**推荐：OpenClaw Plugin**（原生集成，自动运行）

### B. 通信协议选择

| 方案 | 优点 | 缺点 |
|------|------|------|
| **HTTP REST** | 简单、通用 | 无实时推送 |
| **WebSocket** | 实时双向 | 稍复杂 |
| **gRPC** | 高性能 | 配置复杂 |

**推荐：HTTP REST + WebSocket 实时推送**（平衡简单和实时性）

### C. 数据存储选择

| 方案 | 优点 | 缺点 |
|------|------|------|
| **PostgreSQL** | 功能完整、可靠 | 需要单独部署 |
| **SQLite** | 轻量、单文件 | 不适合高并发 |
| **Redis + PostgreSQL** | 缓存 + 持久化 | 需要两个服务 |

**推荐：PostgreSQL + Redis**（8核40G 内存充足，可同时运行）

---

## 11. 下一步行动

确认方案后，按以下顺序执行：

```
1. 收集各实例和服务器信息（填入待确认表格）
2. 搭建云服务器环境（Docker + 基础服务）
3. 开发协调中心 API
4. 开发 Connector Plugin
5. 部署 Dashboard
6. 分发 Connector 到各实例
7. 部署监控系统（Prometheus + Grafana）
8. 系统联调测试
```

---

## 12. 审查结论

### 12.1 方案可行性评估

| 维度 | 评估 | 说明 |
|------|------|------|
| 架构设计 | ✅ 可行 | 双服务器架构合理，组件职责清晰 |
| 技术选型 | ✅ 可行 | FastAPI + PostgreSQL + Redis 成熟稳定 |
| 连接方案 | ✅ 可行 | 主动连接模式避免 NAT 穿透问题 |
| 能力匹配 | ✅ 已设计 | 按技能类型标签分发任务 |
| 容错机制 | ✅ 已设计 | 心跳检测 + 任务重试 + 状态持久化 |
| 安全认证 | ✅ 已设计 | 实例 Token + 用户 OAuth |
| 监控告警 | ✅ 已设计 | Prometheus + Grafana + 飞书通知 |
| PUA 循环优化 | ✅ 已设计 | 时间限制 + 无改进阈值 + 手动终止 |
| Connector Plugin | ✅ 已设计 | 完整插件开发规范 + 生命周期管理 |
| 混合共享记忆 | ✅ 已设计 | 本地热记忆 + 全局协作记忆 + 同步 API |

### 12.2 待确认事项

| 事项 | 负责人 | 状态 |
|------|--------|------|
| 云服务器 SSH 登录信息 | - | 待确认 |
| 域名和 SSL 证书 | - | 待确认 |
| 各实例 API Token | - | 待确认 |
| 飞书机器人配置 | - | 待确认 |
| **OpenClaw 插件接口规范** | - | 待确认 |

---

*文档版本：v2.4*
*更新时间：2026-04-01*
*状态：已审查通过，待收集服务器信息后实施*

### 更新日志

**v2.3 (2026-04-01)**
- 新增：Connector Plugin 完整开发规范（Section 4.4）
  - 插件目录结构和元数据定义
  - 完整 Python 实现（生命周期钩子、心跳、任务执行）
  - 与 OpenClaw 的三种交互方式
  - 安装部署说明
- 更新：待确认事项添加 OpenClaw 插件接口规范

**v2.2 (2026-04-01)**
- 新增：PUA 循环优化功能（Section 5.5）
  - 终止条件：时间限制 + 无改进阈值 + 手动终止
  - PUA 话术等级：L1 温和 → L4 警告
  - API 端点和 Dashboard 实时显示
- 新增：场景 C - PUA 循环优化协作模式

**v2.1 (2026-04-01)**
- 新增：认证与授权设计（Section 3.3）
- 新增：能力匹配与任务分发规则（Section 5.2）
- 新增：容错与重试机制（Section 5.3）
- 新增：监控与告警设计（Section 6.3）
- 更新：API 代码添加认证和能力标签
- 更新：部署清单添加 Prometheus 和 Grafana
- 新增：审查结论章节（Section 12）
