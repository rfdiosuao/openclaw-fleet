// Fleet Integration Plugin for OpenClaw
// Connects OpenClaw instance to Fleet Core coordination center
// v1.2.0 - Added self-registration support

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
// Plugin State
// ============================================================================

const TOKEN_FILE = ".fleet_token.json";

let heartbeatIntervalId: ReturnType<typeof setInterval> | null = null;
let pollIntervalId: ReturnType<typeof setInterval> | null = null;
let isConnected = false;
let currentLoad = 0;
let stateDir: string = "";
const activeSessions = new Map<string, { startedAt: number; taskId?: string }>();
const executingTasks = new Map<string, boolean>();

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
    config.instanceToken,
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
    config.instanceToken,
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
    config.instanceToken,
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
        // These require an agent session - log for now
        result = { status: "queued", message: "Requires agent session" };
        break;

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
      config.instanceToken,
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
      config.instanceToken,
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
  const userConfig = (api.pluginConfig || {}) as FleetPluginConfig;
  const heartbeatInterval = (userConfig.heartbeatInterval || 30) * 1000;
  const pollInterval = (userConfig.pollInterval || 5) * 1000;

  // Enable task execution by default
  if (userConfig.enableTaskExecution === undefined) {
    userConfig.enableTaskExecution = true;
  }

  // Self-registration mode
  const useSelfRegister = userConfig.selfRegister === true;

  // Validate config based on registration mode
  if (!userConfig.fleetUrl) {
    api.logger.error("[fleet] Missing required config: fleetUrl");
    return;
  }

  if (!useSelfRegister && (!userConfig.instanceId || !userConfig.instanceToken)) {
    api.logger.error("[fleet] Missing required config: instanceId, instanceToken (or enable selfRegister)");
    return;
  }

  // Runtime config (may be updated after self-registration)
  let runtimeConfig: FleetPluginConfig = { ...userConfig };

  // ------------------------------------------------------------------
  // Event: gateway_start — connect to Fleet Core
  // ------------------------------------------------------------------
  api.on("gateway_start", async () => {
    api.logger.info(`[fleet] Gateway starting — connecting to ${userConfig.fleetUrl}`);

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
    if (useSelfRegister && !userConfig.instanceToken) {
      api.logger.info("[fleet] Self-registration mode enabled");
      const result = await selfRegisterInstance(userConfig, api.logger);
      if (!result) {
        api.logger.error("[fleet] Self-registration failed, plugin disabled");
        return;
      }
      runtimeConfig = {
        ...userConfig,
        instanceId: result.instanceId,
        instanceToken: result.token,
      };
      api.logger.info(`[fleet] Using instance: ${result.instanceId}`);
    }

    await registerInstance(runtimeConfig, api.logger);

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
  // Event: before_agent_start — report task start
  // ------------------------------------------------------------------
  api.on("before_agent_start", async (event, ctx) => {
    const sessionKey = ctx.sessionKey || "default";

    if (!activeSessions.has(sessionKey)) {
      activeSessions.set(sessionKey, { startedAt: Date.now() });
    }

    currentLoad = activeSessions.size;
  });

  // ------------------------------------------------------------------
  // Event: agent_end — report task completion
  // ------------------------------------------------------------------
  api.on("agent_end", async (event, ctx) => {
    const sessionKey = ctx.sessionKey || "default";
    extractLastAssistantMessage(event);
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

  api.logger.info(
    `[fleet] Fleet Integration plugin loaded — mode: ${useSelfRegister ? "self-register" : "pre-allocated"}, taskExecution: ${runtimeConfig.enableTaskExecution}`
  );
}