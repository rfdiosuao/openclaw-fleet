# OpenClaw Fleet 部署脚本
# 在 赔钱云 服务器上执行

echo "=== OpenClaw Fleet 部署 ==="

# 检查 Docker
if ! command -v docker &> /dev/null; then
    echo "Docker not installed"
    exit 1
fi

# 创建目录
mkdir -p /opt/openclaw-fleet
cd /opt/openclaw-fleet

# 复制代码（假设已通过 scp 或 rsync 传输）
# scp -r fleet-core root@160.202.254.29:/opt/openclaw-fleet/

# 设置环境变量
export SECRET_KEY="$(openssl rand -hex 32)"
export CORS_ORIGINS="*"

# 启动服务
cd fleet-core
docker compose up -d

# 等待数据库就绪
sleep 10

# 生成实例 Tokens
python tools/generate_tokens.py --batch config/instances.txt > /opt/openclaw-fleet/tokens.txt

echo "=== 部署完成 ==="
echo "API: http://160.202.254.29:8000"
echo "Dashboard: http://160.202.254.29:8000/api/dashboard"
echo "WebSocket: ws://160.202.254.29:8000/ws"
echo ""
echo "实例 Tokens 保存在: /opt/openclaw-fleet/tokens.txt"
echo "请将对应的 Token 分发给各实例！"