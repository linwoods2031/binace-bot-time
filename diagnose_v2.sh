#!/bin/bash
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

echo "🔍 DEEP DIAGNOSIS for $VPS_IP..."

echo ""
echo "--- [1] Process Check (Is python running?) ---"
ssh $SSH_OPTS $VPS_USER@$VPS_IP "ps aux | grep -E 'streamlit|server.py' | grep -v grep"

echo ""
echo "--- [2] Port Check (Is port 8501 open?) ---"
ssh $SSH_OPTS $VPS_USER@$VPS_IP "netstat -tulpn | grep 8501 || ss -tulpn | grep 8501"

echo ""
echo "--- [3] Local Connectivity (Can VPS access itself?) ---"
ssh $SSH_OPTS $VPS_USER@$VPS_IP "curl -I http://localhost:8501 2>&1 | head -n 5"

echo ""
echo "--- [4] Firewall Check (UFW) ---"
ssh $SSH_OPTS $VPS_USER@$VPS_IP "ufw status | grep 8501"

echo ""
echo "--- [5] Log Check (Last 20 lines of dashboard.log) ---"
ssh $SSH_OPTS $VPS_USER@$VPS_IP "tail -n 20 $REMOTE_DIR/logs/dashboard.log"
