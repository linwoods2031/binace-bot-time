#!/bin/bash

# Configuration (Auto-detected from vps_tool.py if possible, otherwise defaults)
VPS_IP="45.76.50.12"
VPS_USER="root"
REMOTE_DIR="/root/projects/binance-bot"
SSH_OPTS="-o StrictHostKeyChecking=no"

# Try to read key from vps_tool.py
if [ -f "vps_tool.py" ]; then
    DETECTED_KEY=$(grep 'SSH_KEY =' vps_tool.py | grep -o '"[^"]*"' | head -1 | tr -d '"')
    if [ ! -z "$DETECTED_KEY" ]; then
        if [[ "$DETECTED_KEY" == ~* ]]; then DETECTED_KEY="${HOME}${DETECTED_KEY:1}"; fi
        if [ -f "$DETECTED_KEY" ]; then SSH_OPTS="$SSH_OPTS -i $DETECTED_KEY"; fi
    fi
fi

echo "🔍 Diagnosing VPS Services at $VPS_IP..."

echo ""
echo "=== 1. Process Check ==="
ssh $SSH_OPTS $VPS_USER@$VPS_IP "ps aux | grep -E 'streamlit|server.py' | grep -v grep" || echo "❌ Connection Failed"

echo ""
echo "=== 2. Dashboard Log (Last 30 lines) ==="
ssh $SSH_OPTS $VPS_USER@$VPS_IP "tail -n 30 $REMOTE_DIR/logs/dashboard.log"

echo ""
echo "=== 3. RPC Server Log (Last 30 lines) ==="
ssh $SSH_OPTS $VPS_USER@$VPS_IP "tail -n 30 $REMOTE_DIR/logs/server.log"

echo ""
echo "=== Diagnosis Complete ==="
