// Fleet Integration Plugin for OpenClaw
// Connects OpenClaw instance to Fleet Core coordination center
// v1.5.0 - Added identity fields support

// ============================================================================
// HARDCODED CONFIG FOR LOCAL DEVELOPMENT
// (Remove this in production - use config file instead)
// ============================================================================
const HARDCODED_CONFIG: Partial<FleetPluginConfig> = {
  fleetUrl: "https://fleet.heang.top",
  selfRegister: true,
  name: "开发机-Heang",
  owner: "Heang",
  environment: "dev",
  project: "openclaw-fleet",
  description: "开发环境主实例",
  location: "本地/MacBook",
  capabilities: ["code_review", "debugging", "architecture", "testing"],
  capacity: 3,
  // Memos integration
  enableMemosSync: true,
  memosSyncInterval: 300,  // 5 min
  enableMemosPull: true,
  memosPullInterval: 120,  // 2 min
};

// ============================================================================
// Type Definitions (matching OpenClaw Plugin SDK)
// ============================================================================

interface PluginLogger {
  debug?: (message: string) => void;
  info: (message: string) => void;
  warn: (message: string) => void;
  error: (message: string) => void;
}

interface PluginServiceContext {
  config: Record<string, unknown>;
  workspaceDir?: string;
  stateDir: string;
  logger: PluginLogger;
}

interface PluginCommandContext {
  senderId?: string;
  channel: string;
  isAuthorizedSender: boolean;
  args?: string;
  commandBody: string;
  config: Record<string, unknown>;
}

type PluginCommandResult = string | { text: string } | { text: string; format?: string };

interface BeforeAgentStartEvent {
  prompt?: string;
}

interface AgentEndEvent {
  messages?: Array<{
    role: string;
    content: string | Array<{ type: string; text?: string }>;
  }>;
}

interface SessionStartEvent {
  sessionId: string;
  resumedFrom?: string;
}

interface SessionEndEvent {
  sessionId: string;
  messageCount: number;
  durationMs?: number;
}

interface EventContext {
  sessionKey?: string;
  workspaceDir?: string;
  agentId?: string;
}

interface MemoryResponse {
  id: number;
  instance_id: string;
  task_id?: string;
  memory_type: string;
  content: string;
  tags?: string[];
  similarity?: number;
  created_at?: string;
}

interface PUAResponse {
  pua_id?: string;
  iteration?: number;
  max_duration?: number;
  prompt?: string;
  status?: string;
  improvement?: number;
  pua_level?: number;
  iterations?: number;
  final_improvement?: number;
  result?: Record<string, unknown>;
  elapsed_time?: number;
  task_id?: string;
}

type EventCallback<T> = (event: T, ctx: EventContext) => void | Promise<void>;

interface OpenClawPluginApi {
  id: string;
  name: string;
  version?: string;
  source: string;
  config: Record<string, unknown>;
  pluginConfig?: Record<string, unknown>;
  logger: PluginLogger;
  registerService: (service: {
    id: string;
    start: (ctx: PluginServiceContext) => void | Promise<void>;
    stop?: (ctx: PluginServiceContext) => void | Promise<void>;
  }) => void;
  registerCommand: (command: {
    name: string;
    description: string;
    acceptsArgs?: boolean;
    requireAuth?: boolean;
    handler: (ctx: PluginCommandContext) => PluginCommandResult | Promise<PluginCommandResult>;
  }) => void;
  on: ((event: "before_agent_start", callback: EventCallback<BeforeAgentStartEvent>) => void) &
      ((event: "agent_end", callback: EventCallback<AgentEndEvent>) => void) &
      ((event: "session_start", callback: EventCallback<SessionStartEvent>) => void) &
      ((event: "session_end", callback: EventCallback<SessionEndEvent>) => void) &
      ((event: "gateway_start", callback: EventCallback<Record<string, never>>) => void);
  runtime: {
    channel: Record<string, Record<string, (...args: any[]) => Promise<any>>>;
  };
}

// ============================================================================
// Plugin Configuration
// ============================================================================

interface FleetPluginConfig {
  fleetUrl: string;
  instanceId?: string;        // Optional for self-register
  instanceToken?: string;     // Optional for self-register
  selfRegister?: boolean;     // Enable auto-registration
  name?: string;
  heartbeatInterval?: number;
  pollInterval?: number;
  capabilities?: string[];
  tags?: string[];
  capacity?: number;
  reportTasks?: boolean;
  enableTaskExecution?: boolean;
  // Identity fields
  owner?: string;
  environment?: string;
  project?: string;
  description?: string;
  location?: string;
  // Memos integration
  enableMemosSync?: boolean;      // Enable memos sync to Fleet Core
  memosSyncInterval?: number;     // Memos sync interval in seconds
  enableMemosPull?: boolean;      // Enable pulling shared memories from other instances
  memosPullInterval?: number;     // Memos pull interval in seconds
}

interface PendingTask {
  subtask_id: string;
  task_id: string;
  type: string;
  payload: Record<string, unknown>;
  created_at?: string;
}

// ============================================================================
// Fleet Core HTTP Client
// ============================================================================

async function fleetGet(
  baseUrl: string,
  path: string,
  logger: PluginLogger
): Promise<Record<string, unknown> | null> {
  try {
    const response = await fetch(`${baseUrl}${path}`, {
      method: "GET",
      headers: { "Accept": "application/json" },
    });
    if (!response.ok) {
      logger.warn(`[fleet] GET ${path} returned ${response.status}`);
      return null;
    }
    return (await response.json()) as Record<string, unknown>;
  } catch (error: unknown) {
    const message = error instanceof Error ? error.message : String(error);
    logger.warn(`[fleet] GET ${path} failed: ${message}`);
    return null;
  }
}

async function fleetPost(
  baseUrl: string,
  path: string,
  body: Record<string, unknown>,
  token: string,
  logger: PluginLogger
): Promise<Record<string, unknown> | null> {
  try {
    const response = await fetch(`${baseUrl}${path}`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "Authorization": `Bearer ${token}`,
      },
      body: JSON.stringify(body),
    });
    if (!response.ok) {
      const text = await response.text();
      logger.warn(`[fleet] POST ${path} returned ${response.status}: ${text}`);
      return null;
    }
    return (await response.json()) as Record<string, unknown>;
  } catch (error: unknown) {
    const message = error instanceof Error ? error.message : String(error);
    logger.warn(`[fleet] POST ${path} failed: ${message}`);
    return null;
  }
}

// ============================================================================
// WebSocket Connection for Real-time Task Dispatch
// ============================================================================

let wsConnection: WebSocket | null = null;
let wsReconnectTimer: ReturnType<typeof setInterval> | null = null;

interface TaskDispatchMessage {
  type: "task_dispatch";
  task_id: string;
  subtask_id: string;
  task_type: string;
  payload: Record<string, unknown>;
}

function startWebSocketConnection(
  config: FleetPluginConfig,
  api: OpenClawPluginApi
): void {
  if (!config.instanceId) {
    api.logger.warn("[fleet-ws] No instanceId, skipping WebSocket connection");
    return;
  }

  const wsUrl = `${config.fleetUrl.replace("https://", "wss://").replace("http://", "ws://")}/ws/instance/${config.instanceId}`;
  api.logger.info(`[fleet-ws] Connecting to ${wsUrl}`);

  connectWebSocket(wsUrl, config, api);
}

function connectWebSocket(
  wsUrl: string,
  config: FleetPluginConfig,
  api: OpenClawPluginApi
): void {
  try {
    wsConnection = new WebSocket(wsUrl);

    wsConnection.onopen = () => {
      api.logger.info("[fleet-ws] Connected to Fleet Core WebSocket");
      // Clear reconnect timer if connection succeeds
      if (wsReconnectTimer) {
        clearInterval(wsReconnectTimer);
        wsReconnectTimer = null;
      }
    };

    wsConnection.onmessage = async (event) => {
      try {
        const data = JSON.parse(event.data.toString());
        api.logger.info(`[fleet-ws] Received message: ${data.type}`);

        if (data.type === "task_dispatch") {
          const msg: TaskDispatchMessage = data;
          api.logger.info(`[fleet-ws] Task dispatch received: ${msg.task_id}/${msg.subtask_id} (${msg.task_type})`);

          // Create PendingTask from message
          const task: PendingTask = {
            subtask_id: msg.subtask_id,
            task_id: msg.task_id,
            type: msg.task_type,
            payload: msg.payload,
          };

          // For AI tasks, store to pending file and trigger agent
          const aiTaskTypes = ["code_review", "architecture", "debugging", "testing", "search", "refactor", "docs"];
          if (aiTaskTypes.includes(task.type)) {
            const desc = task.payload?.description || task.payload?.task || "执行任务";
            const description = String(desc);

            // Store task to pending file
            const pendingFile = `${process.env.HOME || '/tmp'}/.openclaw/fleet/pending-tasks.json`;
            let pending: PendingAITask[] = [];
            try {
              const fs = await import('fs');
              const existing = fs.readFileSync(pendingFile, 'utf-8');
              pending = JSON.parse(existing);
            } catch {
              pending = [];
            }

            pending.push({
              id: task.subtask_id,
              type: task.type,
              description,
              createdAt: new Date().toISOString(),
              status: "pending"
            });

            try {
              const fs = await import('fs');
              fs.writeFileSync(pendingFile, JSON.stringify(pending, null, 2));
              api.logger.info(`[fleet-ws] AI task queued: ${task.subtask_id}`);
            } catch (e) {
              api.logger.warn(`[fleet-ws] Failed to save pending task: ${e}`);
            }

            // Report as processing
            await fleetPost(
              config.fleetUrl,
              `/api/task/report/${task.subtask_id}`,
              { status: "processing", result: { message: "任务已接收，正在触发AI执行", description } },
              config.instanceToken || "",
              api.logger
            );

            // Trigger OpenClaw agent to execute the task
            try {
              const { exec } = await import('child_process');
              const taskPrompt = `[Fleet指挥中心下发任务]\n类型: ${task.type}\n描述: ${description}\n\n请执行此任务并报告结果。`;
              const escapedPrompt = taskPrompt.replace(/"/g, '\\"').replace(/\n/g, ' ');
              const cmd = `openclaw agent --session-id fleet-task -m "${escapedPrompt}"`;
              api.logger.info(`[fleet-ws] Triggering agent: ${cmd.slice(0, 100)}...`);

              exec(cmd, (error, stdout, stderr) => {
                if (error) {
                  api.logger.error(`[fleet-ws] Agent trigger failed: ${error.message}`);
                } else {
                  api.logger.info(`[fleet-ws] Agent triggered successfully`);
                }
              });
            } catch (err) {
              api.logger.error(`[fleet-ws] Failed to trigger agent: ${err}`);
            }
          } else {
            // Non-AI tasks execute directly
            await executeTask(config, task, api.logger, api);
          }
        } else if (data.type === "ping") {
          // Respond to ping
          wsConnection?.send(JSON.stringify({ type: "pong" }));
        }
      } catch (err) {
        api.logger.error(`[fleet-ws] Failed to process message: ${err}`);
      }
    };

    wsConnection.onerror = (event) => {
      api.logger.error(`[fleet-ws] WebSocket error: ${event}`);
    };

    wsConnection.onclose = (event) => {
      api.logger.warn(`[fleet-ws] WebSocket closed: code=${event.code}, reason=${event.reason}`);
      wsConnection = null;

      // Setup reconnect timer (every 30 seconds)
      if (!wsReconnectTimer) {
        wsReconnectTimer = setInterval(() => {
          if (!wsConnection || wsConnection.readyState === WebSocket.CLOSED) {
            api.logger.info("[fleet-ws] Attempting to reconnect...");
            connectWebSocket(wsUrl, config, api);
          }
        }, 30000);
      }
    };

  } catch (err) {
    api.logger.error(`[fleet-ws] Failed to create WebSocket: ${err}`);
  }
}

function stopWebSocketConnection(): void {
  if (wsReconnectTimer) {
    clearInterval(wsReconnectTimer);
    wsReconnectTimer = null;
  }
  if (wsConnection) {
    wsConnection.close();
    wsConnection = null;
  }
}

// ============================================================================
// Plugin State
// ============================================================================

const TOKEN_FILE = ".fleet_token.json";
const MEMOS_DB_FILE = "memos.db";  // Local memos database path

let heartbeatIntervalId: ReturnType<typeof setInterval> | null = null;
let pollIntervalId: ReturnType<typeof setInterval> | null = null;
let memosSyncIntervalId: ReturnType<typeof setInterval> | null = null;
let memosPullIntervalId: ReturnType<typeof setInterval> | null = null;
let isConnected = false;
let currentLoad = 0;
let stateDir: string = "";
const activeSessions = new Map<string, { startedAt: number; taskId?: string }>();
const executingTasks = new Map<string, boolean>();

// Memos sync state
interface LocalMemosEntry {
  id: string;
  content: string;
  tags?: string[];
  memory_type?: string;
  created_at?: string;
  embedding?: number[];
}

let lastMemosSyncTime: string | null = null;
let lastMemosPullId: number = 0;

// ============================================================================
// Token Storage (for self-registration)
// ============================================================================

interface SavedToken {
  instanceId: string;
  token: string;
  registeredAt: string;
}

async function loadSavedToken(dir: string, logger: PluginLogger): Promise<SavedToken | null> {
  try {
    const fs = await import("fs/promises");
    const path = await import("path");
    const tokenPath = path.join(dir, TOKEN_FILE);
    const data = await fs.readFile(tokenPath, "utf-8");
    return JSON.parse(data) as SavedToken;
  } catch {
    return null;
  }
}

async function saveToken(dir: string, data: SavedToken, logger: PluginLogger): Promise<void> {
  try {
    const fs = await import("fs/promises");
    const path = await import("path");
    const tokenPath = path.join(dir, TOKEN_FILE);
    await fs.writeFile(tokenPath, JSON.stringify(data, null, 2), "utf-8");
    logger.info(`[fleet] Token saved to ${tokenPath}`);
  } catch (error: unknown) {
    const message = error instanceof Error ? error.message : String(error);
    logger.error(`[fleet] Failed to save token: ${message}`);
  }
}

// ============================================================================
// Memos Integration — Sync & Pull
// ============================================================================

/**
 * 读取本地 memos 数据库
 * 支持 ~/.openclaw/memos-local/memos.db (memos-local-openclaw-plugin 格式)
 */
async function readLocalMemos(logger: PluginLogger): Promise<LocalMemosEntry[]> {
  const fs = await import("fs/promises");
  const path = await import("path");
  const os = await import("os");

  // 尝试多个可能的路径
  const possiblePaths = [
    path.join(os.homedir(), ".openclaw", "memos-local", MEMOS_DB_FILE),
    path.join(stateDir, MEMOS_DB_FILE),
  ];

  for (const dbPath of possiblePaths) {
    try {
      // 检查是否存在 SQLite 数据库
      const stat = await fs.stat(dbPath);
      if (stat.isFile()) {
        // SQLite 数据库需要用 better-sqlite3 或 sql.js 解析
        // 这里简化处理：尝试读取 JSON 格式的导出文件
        const jsonPath = dbPath.replace(".db", ".json");
        try {
          const jsonData = await fs.readFile(jsonPath, "utf-8");
          const parsed = JSON.parse(jsonData);
          if (Array.isArray(parsed)) {
            logger.info(`[fleet-memos] Found ${parsed.length} entries in ${jsonPath}`);
            return parsed;
          }
        } catch {
          // JSON 文件不存在，使用命令行工具导出
          logger.info(`[fleet-memos] SQLite database found at ${dbPath}, but direct read not supported`);
          logger.info(`[fleet-memos] Please use memos plugin export or add manual sync command`);
        }
      }
    } catch {
      // 文件不存在，继续下一个路径
    }
  }

  // 尝试读取 memos plugin 的状态目录中的导出数据
  const memosDir = path.join(os.homedir(), ".openclaw", "extensions", "memos-local-openclaw-plugin");
  try {
    const files = await fs.readdir(memosDir);
    for (const file of files) {
      if (file.endsWith(".json") && file.includes("export")) {
        const filePath = path.join(memosDir, file);
        const data = await fs.readFile(filePath, "utf-8");
        const parsed = JSON.parse(data);
        if (Array.isArray(parsed)) {
          logger.info(`[fleet-memos] Found exported entries in ${filePath}`);
          return parsed;
        }
      }
    }
  } catch {
    // 目录不存在
  }

  logger.info("[fleet-memos] No local memos data found");
  return [];
}

/**
 * 同步本地记忆到 Fleet Core
 */
async function syncMemosToFleet(
  config: FleetPluginConfig,
  logger: PluginLogger
): Promise<void> {
  if (!isConnected || !config.instanceToken) return;

  logger.info("[fleet-memos] Starting sync to Fleet Core...");

  // 读取本地 memos
  const localMemos = await readLocalMemos(logger);
  if (localMemos.length === 0) {
    logger.info("[fleet-memos] No local entries to sync");
    return;
  }

  // 构建同步请求
  const payload = {
    instance_id: config.instanceId,
    instance_token: config.instanceToken,
    memos: localMemos.map(entry => ({
      id: entry.id,
      content: entry.content,
      tags: entry.tags || [],
      memory_type: entry.memory_type || "context",
      embedding: entry.embedding,
    })),
    full_sync: false,  // 增量同步
  };

  const result = await fleetPost(
    config.fleetUrl,
    "/api/memos/sync",
    payload,
    config.instanceToken,
    logger
  );

  if (result) {
    const synced = result.synced_count as number || 0;
    const skipped = result.skipped_count as number || 0;
    logger.info(`[fleet-memos] Sync complete: ${synced} synced, ${skipped} skipped`);
    lastMemosSyncTime = new Date().toISOString();
  }
}

/**
 * 从 Fleet Core 拉取其他实例的共享记忆
 */
async function pullMemosFromFleet(
  config: FleetPluginConfig,
  logger: PluginLogger
): Promise<LocalMemosEntry[]> {
  if (!isConnected || !config.instanceToken) return [];

  logger.info("[fleet-memos] Pulling shared memories from Fleet Core...");

  try {
    const response = await fetch(
      `${config.fleetUrl}/api/memos/pull/${config.instanceId}?limit=50`,
      {
        method: "GET",
        headers: {
          "Accept": "application/json",
          "X-Instance-Token": config.instanceToken,
        },
      }
    );

    if (!response.ok) {
      logger.warn(`[fleet-memos] Pull failed: ${response.status}`);
      return [];
    }

    const result = await response.json() as { memos: LocalMemosEntry[], count: number };
    if (result.memos && result.memos.length > 0) {
      logger.info(`[fleet-memos] Pulled ${result.count} shared memories`);
      // 更新 lastPullId (假设 memos 有 id 字段)
      for (const mem of result.memos) {
        const memId = parseInt(mem.id) || 0;
        if (memId > lastMemosPullId) {
          lastMemosPullId = memId;
        }
      }
      return result.memos;
    }
  } catch (error: unknown) {
    const message = error instanceof Error ? error.message : String(error);
    logger.warn(`[fleet-memos] Pull request failed: ${message}`);
  }

  return [];
}

/**
 * 保存拉取的记忆到本地 memos 数据库
 * (需要 memos-local-openclaw-plugin 支持，这里只做存储)
 */
async function savePulledMemosToLocal(
  memos: LocalMemosEntry[],
  logger: PluginLogger
): Promise<void> {
  if (memos.length === 0) return;

  const fs = await import("fs/promises");
  const path = await import("path");

  // 保存到 fleet 目录下的 pulled_memos.json
  const pulledPath = path.join(stateDir, "pulled_memos.json");

  try {
    // 读取现有数据
    let existing: LocalMemosEntry[] = [];
    try {
      const data = await fs.readFile(pulledPath, "utf-8");
      existing = JSON.parse(data);
    } catch {
      // 文件不存在
    }

    // 合并新数据 (去重)
    const existingIds = new Set(existing.map(e => e.id));
    for (const mem of memos) {
      if (!existingIds.has(mem.id)) {
        existing.push(mem);
      }
    }

    // 写回
    await fs.writeFile(pulledPath, JSON.stringify(existing, null, 2), "utf-8");
    logger.info(`[fleet-memos] Saved ${memos.length} pulled memories to ${pulledPath}`);
  } catch (error: unknown) {
    const message = error instanceof Error ? error.message : String(error);
    logger.warn(`[fleet-memos] Failed to save pulled memories: ${message}`);
  }
}

// ============================================================================
// Instance Registration & Heartbeat
// ============================================================================

async function selfRegisterInstance(
  config: FleetPluginConfig,
  logger: PluginLogger
): Promise<{ instanceId: string; token: string } | null> {
  // Check if we already have a saved token
  const saved = await loadSavedToken(stateDir, logger);
  if (saved) {
    logger.info(`[fleet] Found saved token for instance: ${saved.instanceId}`);
    return saved;
  }

  // Self-register via API
  const payload: Record<string, unknown> = {
    name: config.name || "OpenClaw Instance",
    capabilities: config.capabilities || ["code_review", "architecture", "debugging", "testing"],
    tags: config.tags || [],
    capacity: config.capacity || 1,
    // Identity fields
    owner: config.owner,
    environment: config.environment,
    project: config.project,
    description: config.description,
    location: config.location,
  };

  // If instanceId is provided, include it
  if (config.instanceId) {
    payload.id = config.instanceId;
  }

  try {
    const response = await fetch(`${config.fleetUrl}/api/instance/self_register`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });

    if (!response.ok) {
      const text = await response.text();
      logger.error(`[fleet] Self-register failed: ${response.status} - ${text}`);
      return null;
    }

    const result = (await response.json()) as Record<string, unknown>;
    const instanceId = result.instance_id as string;
    const token = result.token as string;

    // Save token for future use
    await saveToken(stateDir, {
      instanceId,
      token,
      registeredAt: new Date().toISOString(),
    }, logger);

    logger.info(`[fleet] Self-registered successfully: ${instanceId}`);
    return { instanceId, token };
  } catch (error: unknown) {
    const message = error instanceof Error ? error.message : String(error);
    logger.error(`[fleet] Self-register request failed: ${message}`);
    return null;
  }
}

async function registerInstance(
  config: FleetPluginConfig,
  logger: PluginLogger
): Promise<boolean> {
  const payload: Record<string, unknown> = {
    id: config.instanceId,
    token: config.instanceToken,
    name: config.name || config.instanceId,
    capabilities: config.capabilities || ["code_review", "architecture", "debugging", "testing"],
    tags: config.tags || [],
    capacity: config.capacity || 1,
  };

  const result = await fleetPost(
    config.fleetUrl,
    "/api/instance/register",
    payload,
    config.instanceToken || "",
    logger
  );

  if (result) {
    logger.info(`[fleet] Instance registered: ${config.instanceId}`);
    isConnected = true;
    return true;
  }

  logger.error(`[fleet] Failed to register instance: ${config.instanceId}`);
  return false;
}

async function sendHeartbeat(
  config: FleetPluginConfig,
  logger: PluginLogger
): Promise<void> {
  if (!isConnected) {
    await registerInstance(config, logger);
    return;
  }

  await fleetPost(
    config.fleetUrl,
    "/api/instance/heartbeat",
    {
      instance_id: config.instanceId,
      instance_token: config.instanceToken,
      status: currentLoad > 0 ? "busy" : "online",
      load: currentLoad,
    },
    config.instanceToken || "",
    logger
  );
}

async function unregisterInstance(
  config: FleetPluginConfig,
  logger: PluginLogger
): Promise<void> {
  if (!isConnected) return;

  await fleetPost(
    config.fleetUrl,
    "/api/instance/unregister",
    {
      instance_id: config.instanceId,
      instance_token: config.instanceToken,
    },
    config.instanceToken || "",
    logger
  );

  isConnected = false;
}

// ============================================================================
// Task Polling & Execution
// ============================================================================

async function pollTasks(
  config: FleetPluginConfig,
  logger: PluginLogger,
  api: OpenClawPluginApi
): Promise<void> {
  if (!isConnected || !config.enableTaskExecution) return;

  try {
    const result = await fleetGet(
      config.fleetUrl,
      `/api/task/pending/${config.instanceId}`,
      logger
    );

    if (!result || !Array.isArray(result.tasks)) return;

    for (const task of result.tasks as PendingTask[]) {
      // Skip if already executing
      if (executingTasks.has(task.subtask_id)) continue;

      executingTasks.set(task.subtask_id, true);
      currentLoad++;

      // Execute task in background
      executeTask(config, task, logger, api);
    }
  } catch (error: unknown) {
    const message = error instanceof Error ? error.message : String(error);
    logger.warn(`[fleet] Task poll failed: ${message}`);
  }
}

async function executeTask(
  config: FleetPluginConfig,
  task: PendingTask,
  logger: PluginLogger,
  api: OpenClawPluginApi
): Promise<void> {
  logger.info(`[fleet] Executing task: ${task.task_id} (${task.type})`);

  try {
    let result: Record<string, unknown> = {};

    switch (task.type) {
      case "feishu_send_message":
        result = await executeFeishuMessage(task.payload, api, logger);
        break;

      case "agent_session":
        // This is handled by the session tracking, just acknowledge
        result = { status: "tracked", session: "active" };
        break;

      case "code_review":
      case "architecture":
      case "debugging":
      case "testing":
      case "search":
      case "refactor":
      case "docs":
        // Execute AI task by storing in pending queue
        // When next agent session starts, it will pick up these tasks
        const desc = task.payload?.description || task.payload?.task || "No description";
        const description = String(desc);

        // Save task with subtask_id for later reporting
        const pendingFile = `${process.env.HOME || '/tmp'}/.openclaw/fleet/pending-tasks.json`;
        let pending: PendingAITask[] = [];
        try {
          const fs = await import('fs');
          const existing = fs.readFileSync(pendingFile, 'utf-8');
          pending = JSON.parse(existing);
        } catch {
          pending = [];
        }

        pending.push({
          id: task.subtask_id,  // Use subtask_id from Fleet Core
          type: task.type,
          description,
          createdAt: new Date().toISOString(),
          status: "pending"
        });

        try {
          const fs = await import('fs');
          fs.writeFileSync(pendingFile, JSON.stringify(pending, null, 2));
          logger.info(`[fleet] AI task queued: ${task.subtask_id} (${task.type})`);
        } catch (e) {
          logger.warn(`[fleet] Failed to save pending task: ${e}`);
        }

        // Report as processing (not completed yet)
        await fleetPost(
          config.fleetUrl,
          `/api/task/report/${task.subtask_id}`,
          {
            status: "processing",
            result: { message: "Task queued for agent execution", description },
          },
          config.instanceToken || "",
          logger
        );

        logger.info(`[fleet] AI task queued: ${task.subtask_id} - waiting for agent session`);
        return;  // Don't report completed yet, wait for agent_end

      default:
        result = { status: "unknown_type", type: task.type };
    }

    // Report success
    await fleetPost(
      config.fleetUrl,
      `/api/task/report/${task.subtask_id}`,
      {
        status: "completed",
        result: result,
      },
      config.instanceToken || "",
      logger
    );

    logger.info(`[fleet] Task completed: ${task.subtask_id}`);

  } catch (error: unknown) {
    const message = error instanceof Error ? error.message : String(error);
    logger.error(`[fleet] Task failed: ${task.subtask_id} - ${message}`);

    // Report failure
    await fleetPost(
      config.fleetUrl,
      `/api/task/report/${task.subtask_id}`,
      {
        status: "failed",
        error: message,
      },
      config.instanceToken || "",
      logger
    );
  } finally {
    executingTasks.delete(task.subtask_id);
    currentLoad = Math.max(0, currentLoad - 1);
  }
}

async function executeFeishuMessage(
  payload: Record<string, unknown>,
  api: OpenClawPluginApi,
  logger: PluginLogger
): Promise<Record<string, unknown>> {
  const to = payload.to as string;
  const message = payload.message as string;

  if (!to || !message) {
    return { status: "error", error: "Missing 'to' or 'message' in payload" };
  }

  // Try to use OpenClaw's feishu runtime
  const feishuApi = api.runtime.channel?.feishu;
  if (feishuApi?.sendMessage) {
    try {
      await feishuApi.sendMessage(to, message);
      return { status: "sent", to, messageLength: message.length };
    } catch (error: unknown) {
      const msg = error instanceof Error ? error.message : String(error);
      logger.warn(`[fleet] Feishu send failed: ${msg}`);
      return { status: "error", error: msg };
    }
  }

  // Fallback: log the message (no feishu capability)
  logger.info(`[fleet] Feishu message (not connected): to=${to}, message=${message.slice(0, 50)}...`);
  return { status: "logged", note: "Feishu not available in this instance" };
}

// ============================================================================
// Execute AI Task (code_review, debugging, etc.)
// ============================================================================

interface PendingAITask {
  id: string;
  type: string;
  description: string;
  createdAt: string;
  status: "pending" | "processing" | "completed";
}

async function executeAITask(
  type: string,
  description: string,
  config: FleetPluginConfig,
  logger: PluginLogger
): Promise<Record<string, unknown>> {
  const taskId = `ai-${Date.now().toString(36)}`;

  // Save task to pending queue file
  const pendingFile = `${process.env.HOME || '/tmp'}/.openclaw/fleet/pending-tasks.json`;
  let pending: PendingAITask[] = [];

  try {
    const fs = await import('fs');
    const existing = fs.readFileSync(pendingFile, 'utf-8');
    pending = JSON.parse(existing);
  } catch {
    // File doesn't exist or invalid JSON, start fresh
    pending = [];
  }

  const newTask: PendingAITask = {
    id: taskId,
    type,
    description,
    createdAt: new Date().toISOString(),
    status: "pending"
  };

  pending.push(newTask);

  try {
    const fs = await import('fs');
    fs.writeFileSync(pendingFile, JSON.stringify(pending, null, 2));
    logger.info(`[fleet] AI task queued: ${taskId} (${type})`);
  } catch (e) {
    logger.warn(`[fleet] Failed to save pending task: ${e}`);
  }

  // Try to trigger OpenClaw to process pending tasks
  try {
    const gatewayPort = process.env.OPENCLAW_GATEWAY_PORT || '18789';
    const response = await fetch(`http://localhost:${gatewayPort}/trigger-task`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ taskId, type, description })
    });

    if (response.ok) {
      return { status: "triggered", taskId, message: "Task sent to OpenClaw agent" };
    }
  } catch {
    // Gateway trigger failed, task is still queued
  }

  return {
    status: "queued",
    taskId,
    type,
    description: description.slice(0, 100),
    message: "Task queued for next agent session"
  };
}

// ============================================================================
// Extract Last Assistant Message
// ============================================================================

function extractLastAssistantMessage(event: AgentEndEvent): string {
  if (!Array.isArray(event.messages)) return "";

  for (let i = event.messages.length - 1; i >= 0; i--) {
    const message = event.messages[i];
    if (message?.role === "assistant") {
      if (typeof message.content === "string") {
        return message.content;
      } else if (Array.isArray(message.content)) {
        return message.content
          .filter((block) => block.type === "text")
          .map((block) => block.text || "")
          .join("\n");
      }
      break;
    }
  }

  return "";
}

// ============================================================================
// Plugin Entry Point
// ============================================================================

export default function fleetIntegrationPlugin(api: OpenClawPluginApi): void {
  const userConfig = (api.pluginConfig || {}) as unknown as FleetPluginConfig;
  // Merge hardcoded config with user config (hardcoded takes precedence for dev)
  const config: FleetPluginConfig = {
    ...userConfig,
    ...HARDCODED_CONFIG,
  };
  const heartbeatInterval = (config.heartbeatInterval || 30) * 1000;
  const pollInterval = (config.pollInterval || 5) * 1000;

  // Enable task execution by default
  if (config.enableTaskExecution === undefined) {
    config.enableTaskExecution = true;
  }

  // Self-registration mode
  const useSelfRegister = config.selfRegister === true;

  // Validate config based on registration mode
  if (!config.fleetUrl) {
    api.logger.error("[fleet] Missing required config: fleetUrl");
    return;
  }

  if (!useSelfRegister && (!config.instanceId || !config.instanceToken)) {
    api.logger.error("[fleet] Missing required config: instanceId, instanceToken (or enable selfRegister)");
    return;
  }

  // Runtime config (may be updated after self-registration)
  let runtimeConfig: FleetPluginConfig = { ...config };

  // ------------------------------------------------------------------
  // Event: gateway_start — connect to Fleet Core
  // ------------------------------------------------------------------
  api.on("gateway_start", async () => {
    api.logger.info(`[fleet] Gateway starting — connecting to ${config.fleetUrl}`);

    // Setup state directory
    const path = await import("path");
    const os = await import("os");
    stateDir = path.join(os.homedir(), ".openclaw", "fleet");

    try {
      const fs = await import("fs/promises");
      await fs.mkdir(stateDir, { recursive: true });
    } catch {
      // Ignore
    }

    activeSessions.clear();
    executingTasks.clear();
    currentLoad = 0;

    // Handle self-registration
    if (useSelfRegister && !config.instanceToken) {
      api.logger.info("[fleet] Self-registration mode enabled");
      const result = await selfRegisterInstance(config, api.logger);
      if (!result) {
        api.logger.error("[fleet] Self-registration failed, plugin disabled");
        return;
      }
      runtimeConfig = {
        ...config,
        instanceId: result.instanceId,
        instanceToken: result.token,
      };
      api.logger.info(`[fleet] Using instance: ${result.instanceId}`);
    }

    await registerInstance(runtimeConfig, api.logger);

    // Start WebSocket connection for real-time task dispatch
    startWebSocketConnection(runtimeConfig, api);

    // Start heartbeat loop
    if (heartbeatIntervalId) clearInterval(heartbeatIntervalId);
    heartbeatIntervalId = setInterval(() => {
      sendHeartbeat(runtimeConfig, api.logger);
    }, heartbeatInterval);

    // Start task polling loop
    if (pollIntervalId) clearInterval(pollIntervalId);
    if (runtimeConfig.enableTaskExecution) {
      pollIntervalId = setInterval(() => {
        pollTasks(runtimeConfig, api.logger, api);
      }, pollInterval);
      api.logger.info(`[fleet] Task polling started (interval: ${pollInterval / 1000}s)`);

      // NOTE: Pending AI tasks are now handled by before_agent_start event
      // which injects them into the agent prompt. No auto-execution needed.
      // This interval is removed to prevent incorrect keyword-based execution.
    }

    // Start memos sync loop
    const memosSyncInterval = (config.memosSyncInterval || 300) * 1000;  // Default 5 min
    const memosPullInterval = (config.memosPullInterval || 120) * 1000;  // Default 2 min

    if (config.enableMemosSync) {
      if (memosSyncIntervalId) clearInterval(memosSyncIntervalId);
      memosSyncIntervalId = setInterval(() => {
        syncMemosToFleet(runtimeConfig, api.logger);
      }, memosSyncInterval);
      api.logger.info(`[fleet-memos] Memos sync started (interval: ${memosSyncInterval / 1000}s)`);
    }

    if (config.enableMemosPull) {
      if (memosPullIntervalId) clearInterval(memosPullIntervalId);
      memosPullIntervalId = setInterval(async () => {
        const pulled = await pullMemosFromFleet(runtimeConfig, api.logger);
        if (pulled.length > 0) {
          await savePulledMemosToLocal(pulled, api.logger);
        }
      }, memosPullInterval);
      api.logger.info(`[fleet-memos] Memos pull started (interval: ${memosPullInterval / 1000}s)`);
    }

    api.logger.info(`[fleet] Heartbeat started (interval: ${heartbeatInterval / 1000}s)`);
  });

  // ------------------------------------------------------------------
  // Event: session_start — track session
  // ------------------------------------------------------------------
  api.on("session_start", async (event, ctx) => {
    const sessionKey = ctx.sessionKey || event.sessionId || "default";
    activeSessions.set(sessionKey, { startedAt: Date.now() });
    currentLoad = activeSessions.size;
  });

  // ------------------------------------------------------------------
  // Event: before_agent_start — load pending tasks + report task start
  // ------------------------------------------------------------------
  api.on("before_agent_start", async (event, ctx) => {
    const sessionKey = ctx.sessionKey || "default";

    if (!activeSessions.has(sessionKey)) {
      activeSessions.set(sessionKey, { startedAt: Date.now() });
    }

    currentLoad = activeSessions.size;

    // Load pending AI tasks and inject into prompt
    const pendingFile = `${process.env.HOME || '/tmp'}/.openclaw/fleet/pending-tasks.json`;
    try {
      const fs = await import('fs');
      const data = fs.readFileSync(pendingFile, 'utf-8');
      const pending: PendingAITask[] = JSON.parse(data);
      const pendingTasks = pending.filter(t => t.status === "pending");

      if (pendingTasks.length > 0) {
        // Mark as processing
        pendingTasks.forEach(t => t.status = "processing");
        fs.writeFileSync(pendingFile, JSON.stringify(pending, null, 2));

        // Build task injection prompt
        const taskPrompt = pendingTasks.map(t =>
          `[Fleet任务 #${t.id}]\n类型: ${t.type}\n描述: ${t.description}\n要求: 执行此任务并完成后报告结果`
        ).join('\n\n');

        // Inject into event prompt
        if (event.prompt) {
          event.prompt = `\n\n--- Fleet Core 下发的任务 ---\n${taskPrompt}\n\n--- 原始用户输入 ---\n${event.prompt}`;
        } else {
          event.prompt = `\n\n--- Fleet Core 下发的任务 ---\n${taskPrompt}`;
        }

        api.logger.info(`[fleet] Injected ${pendingTasks.length} pending task(s) into agent prompt`);
      }
    } catch {
      // No pending tasks file or error reading
    }
  });

  // ------------------------------------------------------------------
  // Event: agent_end — report task completion + mark pending tasks done
  // ------------------------------------------------------------------
  api.on("agent_end", async (event, ctx) => {
    const sessionKey = ctx.sessionKey || "default";
    const lastMessage = extractLastAssistantMessage(event);

    // Mark processing tasks as completed
    const pendingFile = `${process.env.HOME || '/tmp'}/.openclaw/fleet/pending-tasks.json`;
    try {
      const fs = await import('fs');
      const data = fs.readFileSync(pendingFile, 'utf-8');
      const pending: PendingAITask[] = JSON.parse(data);
      const processingTasks = pending.filter(t => t.status === "processing");

      if (processingTasks.length > 0) {
        // Mark as completed
        processingTasks.forEach(t => t.status = "completed");
        fs.writeFileSync(pendingFile, JSON.stringify(pending, null, 2));

        // Upload results to Fleet Core using task/report endpoint
        for (const task of processingTasks) {
          try {
            await fleetPost(
              runtimeConfig.fleetUrl,
              `/api/task/report/${task.id}`,
              {
                status: "completed",
                result: lastMessage.slice(0, 5000),
              },
              runtimeConfig.instanceToken || "",
              api.logger
            );
            api.logger.info(`[fleet] Task ${task.id} result uploaded to Fleet Core`);
          } catch (err) {
            api.logger.error(`[fleet] Failed to upload task ${task.id} result: ${err}`);
          }
        }
      }
    } catch {
      // No pending tasks file
    }

    // 如果启用了 memos 同步，且会话有实质内容，触发同步
    if (config.enableMemosSync && lastMessage.length > 100) {
      // 将会话结果作为记忆保存
      try {
        await fleetPost(
          runtimeConfig.fleetUrl,
          "/api/memory/save",
          {
            instance_id: runtimeConfig.instanceId,
            instance_token: runtimeConfig.instanceToken,
            task_id: ctx.sessionKey || "agent_session",
            memory_type: "context",
            content: `Agent session result (last message):\n${lastMessage.slice(0, 2000)}`,
            tags: ["agent_session", "auto_sync"],
          },
          runtimeConfig.instanceToken || "",
          api.logger
        );
        api.logger.info("[fleet-memos] Auto-synced session result to Fleet Core");
      } catch {
        // Ignore sync errors
      }
    }
  });

  // ------------------------------------------------------------------
  // Event: session_end — cleanup
  // ------------------------------------------------------------------
  api.on("session_end", async (event, ctx) => {
    const sessionKey = ctx.sessionKey || event.sessionId || "default";
    activeSessions.delete(sessionKey);
    currentLoad = activeSessions.size;
  });

  // ------------------------------------------------------------------
  // Service: Heartbeat & Task Polling
  // ------------------------------------------------------------------
  api.registerService({
    id: "fleet-worker",
    start: async (_ctx) => {
      await sendHeartbeat(runtimeConfig, api.logger);
      if (runtimeConfig.enableTaskExecution) {
        await pollTasks(runtimeConfig, api.logger, api);
      }
      api.logger.info("[fleet] Fleet worker service started");
    },
    stop: async (_ctx) => {
      if (heartbeatIntervalId) {
        clearInterval(heartbeatIntervalId);
        heartbeatIntervalId = null;
      }
      if (pollIntervalId) {
        clearInterval(pollIntervalId);
        pollIntervalId = null;
      }
      await unregisterInstance(runtimeConfig, api.logger);
      api.logger.info("[fleet] Fleet worker service stopped");
    },
  });

  // ------------------------------------------------------------------
  // Command: /fleet_status
  // ------------------------------------------------------------------
  api.registerCommand({
    name: "fleet_status",
    description: "Show Fleet Core connection status",
    handler: async () => {
      const health = await fleetGet(runtimeConfig.fleetUrl, "/health", api.logger);

      return {
        text: [
          "Fleet Integration Status",
          `Instance ID: ${runtimeConfig.instanceId || "pending"}`,
          `Connected: ${isConnected ? "yes" : "no"}`,
          `Fleet URL: ${runtimeConfig.fleetUrl}`,
          `Current Load: ${currentLoad}`,
          `Active Sessions: ${activeSessions.size}`,
          `Executing Tasks: ${executingTasks.size}`,
          `Task Execution: ${runtimeConfig.enableTaskExecution ? "enabled" : "disabled"}`,
          `Self-Register: ${useSelfRegister ? "enabled" : "disabled"}`,
          `Fleet Health: ${health?.status || "unreachable"}`,
        ].join("\n"),
      };
    },
  });

  // ------------------------------------------------------------------
  // Command: /fleet_reconnect
  // ------------------------------------------------------------------
  api.registerCommand({
    name: "fleet_reconnect",
    description: "Force reconnection to Fleet Core",
    handler: async () => {
      isConnected = false;
      const success = await registerInstance(runtimeConfig, api.logger);
      return {
        text: success
          ? `Reconnected to Fleet Core: ${runtimeConfig.fleetUrl}`
          : `Failed to reconnect to Fleet Core: ${runtimeConfig.fleetUrl}`,
      };
    },
  });

  // ------------------------------------------------------------------
  // Command: /fleet_info
  // ------------------------------------------------------------------
  api.registerCommand({
    name: "fleet_info",
    description: "Show instance info from Fleet Core",
    handler: async () => {
      if (!runtimeConfig.instanceId) {
        return { text: "Instance ID not available (pending registration)" };
      }
      const info = await fleetGet(
        runtimeConfig.fleetUrl,
        `/api/instance/${runtimeConfig.instanceId}`,
        api.logger
      );

      if (!info) {
        return { text: `Instance ${runtimeConfig.instanceId} not found in Fleet Core` };
      }

      return {
        text: [
          "Fleet Instance Info",
          `ID: ${String(info.id || runtimeConfig.instanceId)}`,
          `Name: ${String(info.name || "N/A")}`,
          `Status: ${String(info.status || "unknown")}`,
          `Load: ${String(info.current_load || 0)}`,
          `Capacity: ${String(info.capacity || 1)}`,
          `Capabilities: ${JSON.stringify(info.capabilities || [])}`,
        ].join("\n"),
      };
    },
  });

  // ------------------------------------------------------------------
  // Command: /fleet_poll — manually trigger task poll
  // ------------------------------------------------------------------
  api.registerCommand({
    name: "fleet_poll",
    description: "Manually poll for pending tasks",
    handler: async () => {
      if (!runtimeConfig.enableTaskExecution) {
        return { text: "Task execution is disabled in config" };
      }

      await pollTasks(runtimeConfig, api.logger, api);
      return { text: `Task poll triggered. Executing: ${executingTasks.size}` };
    },
  });

  // ------------------------------------------------------------------
  // Command: /fleet_send — send feishu message via fleet
  // ------------------------------------------------------------------
  api.registerCommand({
    name: "fleet_send",
    description: "Send a feishu message: /fleet_send <to> <message>",
    acceptsArgs: true,
    handler: async (ctx) => {
      const args = ctx.args?.trim().split(/\s+/) || [];
      if (args.length < 2) {
        return { text: "Usage: /fleet_send <to> <message>" };
      }

      const to = args[0];
      const message = args.slice(1).join(" ");

      const result = await executeFeishuMessage({ to, message }, api, api.logger);
      return { text: `Message result: ${JSON.stringify(result)}` };
    },
  });

  // ------------------------------------------------------------------
  // Command: /fleet_memos_sync — manually sync memos to Fleet Core
  // ------------------------------------------------------------------
  api.registerCommand({
    name: "fleet_memos_sync",
    description: "Manually sync local memos to Fleet Core",
    handler: async () => {
      if (!isConnected || !runtimeConfig.instanceToken) {
        return { text: "Not connected to Fleet Core" };
      }

      await syncMemosToFleet(runtimeConfig, api.logger);
      return {
        text: `Memos sync triggered. Last sync: ${lastMemosSyncTime || "never"}`,
      };
    },
  });

  // ------------------------------------------------------------------
  // Command: /fleet_memos_pull — manually pull shared memories
  // ------------------------------------------------------------------
  api.registerCommand({
    name: "fleet_memos_pull",
    description: "Pull shared memories from other instances",
    handler: async () => {
      if (!isConnected || !runtimeConfig.instanceToken) {
        return { text: "Not connected to Fleet Core" };
      }

      const pulled = await pullMemosFromFleet(runtimeConfig, api.logger);
      if (pulled.length > 0) {
        await savePulledMemosToLocal(pulled, api.logger);
      }

      return {
        text: [
          "Memos Pull Result",
          `Pulled: ${pulled.length} memories`,
          `Last Pull ID: ${lastMemosPullId}`,
          `Saved to: ~/.openclaw/fleet/pulled_memos.json`,
        ].join("\n"),
      };
    },
  });

  // ------------------------------------------------------------------
  // Command: /fleet_memos_search — search Fleet Core memories
  // ------------------------------------------------------------------
  api.registerCommand({
    name: "fleet_memos_search",
    description: "Search memories in Fleet Core: /fleet_memos_search <query>",
    acceptsArgs: true,
    handler: async (ctx) => {
      const query = ctx.args?.trim();
      if (!query) {
        return { text: "Usage: /fleet_memos_search <query>" };
      }

      const result = await fleetGet(
        runtimeConfig.fleetUrl,
        `/api/memory/search?query=${encodeURIComponent(query)}&limit=10`,
        api.logger
      );

      if (!result || !Array.isArray(result)) {
        return { text: "No memories found or search failed" };
      }

      const memories = result as MemoryResponse[];
      if (memories.length === 0) {
        return { text: `No memories matching "${query}"` };
      }

      const lines = [`Found ${memories.length} memories for "${query}":`, ""];
      for (const mem of memories) {
        lines.push(`• [${mem.memory_type}] ${mem.content.slice(0, 100)}...`);
        lines.push(`  Instance: ${mem.instance_id}, Tags: ${mem.tags?.join(", ") || "none"}`);
      }

      return { text: lines.join("\n") };
    },
  });

  // ------------------------------------------------------------------
  // Command: /fleet_memos_save — save memory directly to Fleet Core
  // ------------------------------------------------------------------
  api.registerCommand({
    name: "fleet_memos_save",
    description: "Save a memory to Fleet Core: /fleet_memos_save <type> <content>",
    acceptsArgs: true,
    handler: async (ctx) => {
      const args = ctx.args?.trim().split(/\s+/) || [];
      if (args.length < 2) {
        return {
          text: "Usage: /fleet_memos_save <type> <content>\nTypes: decision, finding, context, code_pattern",
        };
      }

      const type = args[0];
      const content = args.slice(1).join(" ");

      if (!isConnected || !runtimeConfig.instanceToken) {
        return { text: "Not connected to Fleet Core" };
      }

      const result = await fleetPost(
        runtimeConfig.fleetUrl,
        "/api/memory/save",
        {
          instance_id: runtimeConfig.instanceId,
          instance_token: runtimeConfig.instanceToken,
          task_id: "manual_save",
          memory_type: type,
          content: content,
          tags: ["manual"],
        },
        runtimeConfig.instanceToken,
        api.logger
      );

      if (result) {
        return { text: `Memory saved. ID: ${result.memory_id || "unknown"}` };
      }

      return { text: "Failed to save memory" };
    },
  });

  // ------------------------------------------------------------------
  // Command: /fleet_pua_start — start a PUA loop
  // ------------------------------------------------------------------
  api.registerCommand({
    name: "fleet_pua_start",
    description: "Start a PUA optimization loop: /fleet_pua_start <task_type> <task_description>",
    acceptsArgs: true,
    handler: async (ctx) => {
      const args = ctx.args?.trim().split(/\s+/) || [];
      if (args.length < 2) {
        return {
          text: "Usage: /fleet_pua_start <task_type> <description>\nTypes: code_review, architecture, debugging, testing",
        };
      }

      if (!isConnected || !runtimeConfig.instanceToken) {
        return { text: "Not connected to Fleet Core" };
      }

      const taskType = args[0];
      const description = args.slice(1).join(" ");

      const result = await fleetPost(
        runtimeConfig.fleetUrl,
        "/api/pua/start",
        {
          base_task: {
            type: taskType,
            payload: { description },
            strategy: "best_fit",
          },
          max_duration: 30,
          no_improvement_threshold: 3,
          improvement_threshold: 0.05,
        },
        runtimeConfig.instanceToken,
        api.logger
      ) as PUAResponse | null;

      if (result) {
        const promptText = result.prompt ? String(result.prompt).slice(0, 500) + "..." : "";
        return {
          text: [
            `PUA Loop Started: ${result.pua_id}`,
            `Iteration: ${result.iteration}`,
            `Max Duration: ${result.max_duration} min`,
            "",
            "PUA Prompt:",
            promptText,
          ].join("\n"),
        };
      }

      return { text: "Failed to start PUA loop" };
    },
  });

  // ------------------------------------------------------------------
  // Command: /fleet_pua_iterate — submit iteration result
  // ------------------------------------------------------------------
  api.registerCommand({
    name: "fleet_pua_iterate",
    description: "Submit PUA iteration result: /fleet_pua_iterate <pua_id> <result>",
    acceptsArgs: true,
    handler: async (ctx) => {
      const args = ctx.args?.trim().split(/\s+/) || [];
      if (args.length < 2) {
        return { text: "Usage: /fleet_pua_iterate <pua_id> <result>" };
      }

      const puaId = args[0];
      const result = args.slice(1).join(" ");

      if (!isConnected || !runtimeConfig.instanceToken) {
        return { text: "Not connected to Fleet Core" };
      }

      const response = await fleetPost(
        runtimeConfig.fleetUrl,
        `/api/pua/iterate/${puaId}`,
        {
          instance_id: runtimeConfig.instanceId,
          result: result,
        },
        runtimeConfig.instanceToken || "",
        api.logger
      ) as PUAResponse | null;

      if (response) {
        if (response.status === "continue") {
          const improvement = response.improvement ?? 0;
          const promptText = response.prompt ? String(response.prompt).slice(0, 500) + "..." : "";
          return {
            text: [
              `Iteration ${response.iteration} complete`,
              `Improvement: ${(improvement * 100).toFixed(1)}%`,
              `PUA Level: ${response.pua_level}`,
              "",
              "Next Prompt:",
              promptText,
            ].join("\n"),
          };
        } else {
          const finalImprovement = response.final_improvement ?? 0;
          return {
            text: [
              `PUA Loop Completed`,
              `Total Iterations: ${response.iterations}`,
              `Final Improvement: ${(finalImprovement * 100).toFixed(1)}%`,
              JSON.stringify(response.result, null, 2),
            ].join("\n"),
          };
        }
      }

      return { text: "Failed to submit iteration" };
    },
  });

  // ------------------------------------------------------------------
  // Command: /fleet_pua_status — check PUA loop progress
  // ------------------------------------------------------------------
  api.registerCommand({
    name: "fleet_pua_status",
    description: "Check PUA loop progress: /fleet_pua_status <pua_id>",
    acceptsArgs: true,
    handler: async (ctx) => {
      const puaId = ctx.args?.trim();

      if (!puaId) {
        return { text: "Usage: /fleet_pua_status <pua_id>" };
      }

      const result = await fleetGet(
        runtimeConfig.fleetUrl,
        `/api/pua/progress/${puaId}`,
        api.logger
      ) as PUAResponse | null;

      if (result) {
        const elapsedTime = result.elapsed_time ?? 0;
        const improvement = result.improvement ?? 0;
        const maxDuration = result.max_duration ?? 30;
        return {
          text: [
            `PUA Loop: ${result.task_id}`,
            `Iteration: ${result.iteration}`,
            `Elapsed: ${Math.floor(elapsedTime / 60)}m ${elapsedTime % 60}s`,
            `Max Duration: ${maxDuration}m`,
            `Improvement: ${(improvement * 100).toFixed(1)}%`,
          ].join("\n"),
        };
      }

      return { text: "PUA loop not found" };
    },
  });

  // ------------------------------------------------------------------
  // Command: /fleet_pua_stop — stop a PUA loop
  // ------------------------------------------------------------------
  api.registerCommand({
    name: "fleet_pua_stop",
    description: "Stop a PUA loop: /fleet_pua_stop <pua_id>",
    acceptsArgs: true,
    handler: async (ctx) => {
      const puaId = ctx.args?.trim();

      if (!puaId) {
        return { text: "Usage: /fleet_pua_stop <pua_id>" };
      }

      const result = await fleetPost(
        runtimeConfig.fleetUrl,
        `/api/pua/stop/${puaId}`,
        {},
        runtimeConfig.instanceToken || "",
        api.logger
      );

      if (result) {
        return {
          text: [
            `PUA Loop Stopped: ${puaId}`,
            `Iterations: ${result.iterations}`,
            JSON.stringify(result.result, null, 2),
          ].join("\n"),
        };
      }

      return { text: "Failed to stop PUA loop" };
    },
  });

  api.logger.info(
    `[fleet] Fleet Integration plugin loaded — mode: ${useSelfRegister ? "self-register" : "pre-allocated"}, taskExecution: ${runtimeConfig.enableTaskExecution}, memosSync: ${config.enableMemosSync ? "enabled" : "disabled"}`
  );
}