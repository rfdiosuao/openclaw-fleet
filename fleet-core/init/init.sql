-- OpenClaw Fleet Database Init
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Instances table (use VARCHAR to match SQLAlchemy model)
CREATE TABLE IF NOT EXISTS instances (
    id VARCHAR(64) PRIMARY KEY,
    name VARCHAR(255),
    token_hash VARCHAR(128) NOT NULL,
    session_token VARCHAR(256),
    url VARCHAR(256),
    capacity INTEGER DEFAULT 1,
    capabilities JSONB DEFAULT '[]',
    tags JSONB DEFAULT '[]',
    status VARCHAR(32) DEFAULT 'offline',
    current_load INTEGER DEFAULT 0,
    last_heartbeat TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Instance tokens (pre-allocated)
CREATE TABLE IF NOT EXISTS instance_tokens (
    id SERIAL PRIMARY KEY,
    instance_id VARCHAR(64) UNIQUE NOT NULL,
    token_hash VARCHAR(128) NOT NULL,
    description VARCHAR(256),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Tasks table
CREATE TABLE IF NOT EXISTS tasks (
    id VARCHAR(64) PRIMARY KEY,
    type VARCHAR(100) NOT NULL,
    payload JSONB DEFAULT '{}',
    strategy VARCHAR(32) DEFAULT 'best_fit',
    status VARCHAR(32) DEFAULT 'pending',
    user_id VARCHAR(64),
    retry_count INTEGER DEFAULT 0,
    last_error TEXT,
    result JSONB,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    started_at TIMESTAMP,
    completed_at TIMESTAMP
);

-- Subtasks table (task assigned to specific instance)
CREATE TABLE IF NOT EXISTS subtasks (
    id VARCHAR(64) PRIMARY KEY,
    task_id VARCHAR(64) NOT NULL REFERENCES tasks(id),
    instance_id VARCHAR(64) REFERENCES instances(id),
    payload JSONB,
    status VARCHAR(32) DEFAULT 'pending',
    result JSONB,
    error TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    started_at TIMESTAMP,
    completed_at TIMESTAMP
);

-- Memory table (global memory store)
CREATE TABLE IF NOT EXISTS memories (
    id SERIAL PRIMARY KEY,
    instance_id VARCHAR(64) REFERENCES instances(id),
    task_id VARCHAR(64),
    memory_type VARCHAR(32) NOT NULL,
    content TEXT NOT NULL,
    tags JSONB DEFAULT '[]',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Heartbeat logs
CREATE TABLE IF NOT EXISTS heartbeat_logs (
    id SERIAL PRIMARY KEY,
    instance_id VARCHAR(64) NOT NULL,
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    load INTEGER,
    status VARCHAR(32)
);

-- Indexes
CREATE INDEX IF NOT EXISTS idx_instances_status ON instances(status);
CREATE INDEX IF NOT EXISTS idx_instances_token_hash ON instances(token_hash);
CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status);
CREATE INDEX IF NOT EXISTS idx_tasks_type ON tasks(type);
CREATE INDEX IF NOT EXISTS idx_subtasks_task_id ON subtasks(task_id);
CREATE INDEX IF NOT EXISTS idx_subtasks_instance_id ON subtasks(instance_id);
CREATE INDEX IF NOT EXISTS idx_memories_type ON memories(memory_type);
CREATE INDEX IF NOT EXISTS idx_memories_instance_id ON memories(instance_id);
CREATE INDEX IF NOT EXISTS idx_heartbeat_instance_id ON heartbeat_logs(instance_id);