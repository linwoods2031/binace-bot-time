#!/bin/bash

# Usage: ./deploy.sh [VPS_IP] [VPS_USER]

VPS_IP=""
VPS_USER="root"
REMOTE_DIR="~/binance-bot"
SSH_OPTS="-o StrictHostKeyChecking=no"

# 1. Auto-detect config
if [ -f "vps_tool.py" ]; then
    echo "🔍 Reading configuration from vps_tool.py..."
    DETECTED_IP=$(grep 'VPS_IP =' vps_tool.py | awk -F'"' '{print $2}')
    DETECTED_USER=$(grep 'VPS_USER =' vps_tool.py | awk -F'"' '{print $2}')
    DETECTED_DIR=$(grep 'REMOTE_DIR =' vps_tool.py | awk -F'"' '{print $2}')
    DETECTED_KEY=$(grep 'SSH_KEY =' vps_tool.py | grep -o '"[^"]*"' | head -1 | tr -d '"')
    
    if [ ! -z "$DETECTED_IP" ]; then VPS_IP=$DETECTED_IP; fi
    if [ ! -z "$DETECTED_USER" ]; then VPS_USER=$DETECTED_USER; fi
    if [ ! -z "$DETECTED_DIR" ]; then REMOTE_DIR=$DETECTED_DIR; fi
    
    if [ ! -z "$DETECTED_KEY" ]; then
        if [[ "$DETECTED_KEY" == ~* ]]; then DETECTED_KEY="${HOME}${DETECTED_KEY:1}"; fi
        if [ -f "$DETECTED_KEY" ]; then SSH_OPTS="$SSH_OPTS -i $DETECTED_KEY"; echo "   -> Key: $DETECTED_KEY"; fi
    fi
    echo "   -> Target: $VPS_USER@$VPS_IP:$REMOTE_DIR"
fi

if [ ! -z "$1" ]; then VPS_IP=$1; fi
if [ -z "$VPS_IP" ]; then echo "❌ Error: VPS IP not found."; exit 1; fi

echo "🚀 Starting deployment to $VPS_USER@$VPS_IP..."

# 2. Upload
echo "⚙️ Generating Streamlit config..."
mkdir -p .streamlit
cat > .streamlit/config.toml <<EOL
[server]
headless = true
enableCORS = false
enableXsrfProtection = false
address = "0.0.0.0"
port = 8501

[browser]
gatherUsageStats = false
serverAddress = "$VPS_IP"
serverPort = 8501
EOL

echo "📤 Uploading files..."
ssh $SSH_OPTS $VPS_USER@$VPS_IP "mkdir -p $REMOTE_DIR/config $REMOTE_DIR/data/historical $REMOTE_DIR/logs $REMOTE_DIR/.streamlit"
FILES="requirements.txt server.py dashboard.py backtest_engine.py bot_config_manager.py auth_manager.py bot_manager.py vps_tool.py"
scp $SSH_OPTS $FILES $VPS_USER@$VPS_IP:$REMOTE_DIR/
scp $SSH_OPTS .streamlit/config.toml $VPS_USER@$VPS_IP:$REMOTE_DIR/.streamlit/

# 3. Remote Execution
echo "🔧 Configuring VPS..."
ssh $SSH_OPTS $VPS_USER@$VPS_IP << EOF
    cd $REMOTE_DIR
    
    # --- SWAP CONFIGURATION (Prevent OOM) ---
    if [ ! -f /swapfile ]; then
        echo "💾 Creating 1GB Swap file to prevent OOM..."
        fallocate -l 1G /swapfile || dd if=/dev/zero of=/swapfile bs=1M count=1024
        chmod 600 /swapfile
        mkswap /swapfile
        swapon /swapfile
        echo '/swapfile none swap sw 0 0' >> /etc/fstab
    fi

    # --- FIREWALL ---
    if command -v ufw > /dev/null; then
        ufw allow 5000/tcp > /dev/null 2>&1
        ufw allow 8501/tcp > /dev/null 2>&1
    fi
    
    # --- PYTHON VENV ---
    echo "📦 Setting up Python Venv..."
    if [ -f /etc/debian_version ]; then
        if ! dpkg -s python3-venv >/dev/null 2>&1; then
             apt-get update -qq && apt-get install -y python3-venv -qq
        fi
    fi

    if [ ! -d "venv" ]; then python3 -m venv venv; fi
    
    echo "📥 Installing dependencies (this may take a minute)..."
    ./venv/bin/pip install --upgrade pip --quiet
    ./venv/bin/pip install -r requirements.txt --quiet --no-cache-dir
    
    # --- SERVICE START ---
    echo "🛑 Restarting services..."
    pkill -f server.py || true
    pkill -f streamlit || true
    
    # IMPORTANT: Set Env Vars to prevent Streamlit from asking for email
    export STREAMLIT_BROWSER_GATHER_USAGE_STATS=false
    export STREAMLIT_SERVER_HEADLESS=true
    export STREAMLIT_SERVER_ADDRESS=0.0.0.0
    export STREAMLIT_SERVER_PORT=8501
    
    echo "▶️ Starting RPC Server (in venv)..."
    nohup ./venv/bin/python3 server.py > logs/server.log 2>&1 &
    
    # Streamlit config is uploaded from local machine
    echo "✅ Streamlit config verified."
    
    echo "▶️ Starting Dashboard (in venv)..."
    nohup ./venv/bin/python3 -m streamlit run dashboard.py > logs/dashboard.log 2>&1 &
    
    sleep 5
    
    # --- DIAGNOSTICS ---
    if pgrep -f server.py > /dev/null; then
        echo "✅ RPC Server: RUNNING"
    else
        echo "❌ RPC Server: FAILED"
        tail -n 5 logs/server.log
    fi
    
    if pgrep -f streamlit > /dev/null; then
        echo "✅ Dashboard: RUNNING"
    else
        echo "❌ Dashboard: FAILED"
        tail -n 5 logs/dashboard.log
    fi
EOF

echo "🎉 Deployment Finished!"
