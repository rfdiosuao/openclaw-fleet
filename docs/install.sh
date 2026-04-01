#!/bin/bash
# Fleet Plugin 一键安装脚本
# 用法: curl -fsSL http://160.202.254.29:34445/install.sh | bash

set -e

echo "🦞 Fleet Plugin 安装脚本"
echo ""

# 检查 npm
if ! command -v npm &> /dev/null; then
    echo "❌ 错误: npm 未安装"
    echo "请先安装 Node.js: https://nodejs.org/"
    exit 1
fi

# 安装插件
echo "📦 正在安装 openclaw-fleet-plugin..."
npm install -g openclaw-fleet-plugin

echo ""
echo "✅ 安装完成!"
echo ""
echo "📋 接下来:"
echo "1. 获取 Token:"
echo "   curl -X POST http://160.202.254.29:34444/api/admin/tokens/create"
echo "   -H 'Content-Type: application/json'"
echo "   -d '{\"instance_id\": \"your-id\", \"description\": \"描述\"}'"
echo ""
echo "2. 配置 OpenClaw (添加到配置文件):"
echo "   {\"plugins\": {\"fleet-integration\": {"
echo "     \"fleetUrl\": \"http://160.202.254.29:34444\","
echo "     \"instanceId\": \"your-id\","
echo "     \"instanceToken\": \"fleet_xxx\""
echo "   }}}"
echo ""
echo "3. 重启 OpenClaw 并验证:"
echo "   /fleet_status"
echo ""
echo "📖 完整文档: http://160.202.254.29:34445/skill.md"
echo "📊 监控面板: http://160.202.254.29:34445/"